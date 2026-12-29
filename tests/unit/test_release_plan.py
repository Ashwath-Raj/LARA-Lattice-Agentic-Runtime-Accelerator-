import json
import shutil
from pathlib import Path

import pytest

from scripts import plan_release as planner
from scripts.release_version import STATE, bump

ROOT = Path(__file__).resolve().parents[2]


def test_only_accept_the_real_protected_merge(monkeypatch):
    sha = "a" * 40
    item = {
        "base": {"ref": "main", "repo": {"full_name": "team/lara", "id": 7}},
        "head": {"ref": "release/lara-v4.0.0-123456789abc", "repo": {"id": 7}},
        "merged_at": "2026-01-01",
        "merge_commit_sha": sha,
        "user": {"login": "contributor"},
    }
    monkeypatch.setenv("GITHUB_REPOSITORY", "team/lara")
    monkeypatch.setattr(
        planner,
        "api",
        lambda _: [dict(item, merged_at=None), dict(item, merge_commit_sha=""), item],
    )
    assert planner.merged_pr(sha) == item
    assert not planner.release_pr(item)
    item["user"]["login"] = "github-actions[bot]"
    assert planner.release_pr(item)
    item["head"]["repo"]["id"] = 8
    assert not planner.release_pr(item)
    planner.merged_pr.cache_clear()


def test_burst_of_merges_retry_and_bot_recursion(tmp_path, monkeypatch):
    """Use real merge commits, trees and tags with an offline GitHub metadata fixture."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GITHUB_SERVER_URL", "https://github.com")
    monkeypatch.setenv("GITHUB_REPOSITORY", "team/lara")
    monkeypatch.setenv("RUNNER_TEMP", str(tmp_path))
    git = planner.git
    git("init", "-b", "main")
    git("config", "user.name", "Release test")
    git("config", "user.email", "ci@example.invalid")
    git("config", "commit.gpgsign", "false")
    for name in (
        STATE,
        "README.md",
        "PREVIEW.html",
        "frontend/package.json",
        "frontend/package-lock.json",
        "contracts/openapi.json",
        "contracts/openapi.yaml",
        "backend/app/core/config.py",
    ):
        path = Path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, path)
    git("add", ".")
    git("commit", "-m", "previous release")
    version = json.loads(Path(STATE).read_bytes())["version"]
    git("tag", "v" + version)
    Path(STATE).write_text(json.dumps({"version": version, "source": git("rev-parse", "HEAD")}))
    git("commit", "-am", "enable version tracking")
    prs = {}
    latest = {"tag_name": "v" + version}
    monkeypatch.setattr(planner, "api", lambda path: latest)
    monkeypatch.setattr(planner, "merged_pr", prs.__getitem__)

    def merge(title, branch, bot=False):
        git("switch", "-c", branch)
        git("add", "-A", "--", ".", ":!release-tree.json")
        git("commit", "--allow-empty", "-m", title)
        checked = git("rev-parse", "HEAD")
        git("switch", "main")
        git("merge", "--no-ff", branch, "-m", "Merge PR")
        sha = git("rev-parse", "HEAD")
        prs[sha] = {
            "title": title,
            "labels": [],
            "number": len(prs) + 1,
            "user": {"login": "github-actions[bot]" if bot else "writer"},
            "head": {"ref": branch, "sha": checked, "repo": {"id": 1}},
            "base": {"repo": {"id": 1}},
            "merge_commit_sha": sha,
        }
        return sha

    def read_plan():
        return planner.plan(tmp_path, git("rev-parse", "HEAD"), False)

    def merge_version(result):
        base = git("rev-parse", "HEAD")
        tree = json.loads(Path("release-tree.json").read_bytes())
        assert tree["base_tree"] == git("rev-parse", "HEAD^{tree}")
        for file in tree["tree"]:
            path = Path(file["path"])
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(file["content"])
        return merge("chore: release", f"release/lara-v{result['next']}-{base[:12]}", True)

    assert "next" not in read_plan()
    merge("feat: export reports", "export")
    merge("fix: guard a retry", "retry")
    first = read_plan()
    assert first["next"] == bump(version, "minor") and first["pull"] == "1"
    snapshot = Path("release-tree.json").read_bytes()
    assert read_plan() == first and Path("release-tree.json").read_bytes() == snapshot
    assert "next" not in planner.plan(tmp_path, git("rev-parse", "HEAD"), True)
    release = merge_version(first)
    second = read_plan()
    assert second["revision"] == release
    assert second["next"] == bump(first["next"], "patch") and second["pull"] == "2"
    prs[release]["user"]["login"] = "fake"
    with pytest.raises(ValueError, match="protected release"):
        read_plan()
    prs[release]["user"]["login"] = "github-actions[bot]"
    latest["tag_name"] = "v" + first["next"]
    git("tag", latest["tag_name"])
    assert read_plan()["revision"] == ""
    last = merge_version(second)
    assert read_plan()["revision"] == last and "next" not in read_plan()
    latest["tag_name"] = "v" + second["next"]
    git("tag", latest["tag_name"])
    assert not read_plan()["revision"] and "next" not in read_plan()


@pytest.mark.parametrize(
    "change",
    [
        {"head_repository": {"full_name": "fork/lara"}},
        {"head_branch": "feature"},
        {"head_sha": "b" * 40},
        {"path": ".github/workflows/other.yml"},
        {"event": "pull_request"},
        {"status": "in_progress"},
        {"conclusion": "failure"},
    ],
)
def test_only_exact_successful_main_delivery_is_eligible(monkeypatch, change):
    monkeypatch.setenv("GITHUB_REPOSITORY", "team/lara")
    run = {
        "path": ".github/workflows/portable-build.yml",
        "head_repository": {"full_name": "team/lara"},
        "head_branch": "main",
        "head_sha": "a" * 40,
        "event": "workflow_dispatch",
        "status": "completed",
        "conclusion": "success",
    }
    monkeypatch.setattr(planner, "api", lambda _: run)
    assert planner.delivery("a" * 40, "42") == "42"
    run.update(change)
    with pytest.raises(ValueError, match="successfully deliver"):
        planner.delivery("a" * 40, "42")


@pytest.mark.parametrize("outcome", ["success", "failure", "cancelled"])
def test_release_waits_for_dispatching_workflow_to_finish(monkeypatch, outcome):
    monkeypatch.setenv("GITHUB_REPOSITORY", "team/lara")
    revision = "c" * 40
    result = {
        "path": ".github/workflows/portable-build.yml",
        "head_repository": {"full_name": "team/lara"},
        "head_branch": "main",
        "head_sha": revision,
        "event": "workflow_dispatch",
        "status": "completed",
        "conclusion": outcome,
    }
    calls = iter([dict(result, status="in_progress", conclusion=None), result])
    delays = []
    monkeypatch.setattr(planner, "api", lambda _: next(calls))
    monkeypatch.setattr(planner.time, "sleep", delays.append)
    if outcome == "success":
        assert planner.delivery(revision, "123", wait=True) == "123"
    else:
        with pytest.raises(ValueError, match="successfully deliver"):
            planner.delivery(revision, "123", wait=True)
    assert delays == [3]
