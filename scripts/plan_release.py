"""Read protected main and GitHub metadata, then plan a publication or the next version PR."""

import json
import os
import re
import subprocess
import time
from functools import cache
from pathlib import Path

from scripts.release_version import STATE, bump, changed_files, classify, components, notes

SHA = re.compile(r"[0-9a-f]{40}")
BRANCH = re.compile(r"release/lara-v\d+\.\d+\.\d+-[0-9a-f]{12}")


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], text=True).strip()


def api(path: str):
    repo = os.environ["GITHUB_REPOSITORY"]
    return json.loads(subprocess.check_output(["gh", "api", f"repos/{repo}/{path}"]))


@cache
def merged_pr(sha: str) -> dict:
    """Commits may appear in several PRs. Only the actual merge on this main counts."""
    if not SHA.fullmatch(sha):
        raise ValueError("Invalid merge commit")
    matches = [
        pr
        for pr in api(f"commits/{sha}/pulls")
        if pr["base"]["ref"] == "main"
        and pr["base"]["repo"]["full_name"] == os.environ["GITHUB_REPOSITORY"]
        and pr["merged_at"]
        and pr["merge_commit_sha"] == sha
    ]
    if len(matches) != 1:
        raise ValueError(f"Expected one merged PR for {sha}")
    return matches[0]


def release_pr(pr: dict) -> bool:
    return (
        pr["user"]["login"] == "github-actions[bot]"
        and pr["head"]["repo"] is not None
        and pr["head"]["repo"]["id"] == pr["base"]["repo"]["id"]
        and BRANCH.fullmatch(pr["head"]["ref"]) is not None
    )


def changes(start: str, end: str) -> list[dict]:
    """Process ordinary merges in first-parent order, ignoring the bot's version-only PRs."""
    commits = git("rev-list", "--first-parent", "--reverse", "--merges", f"{start}..{end}")
    return [pr for sha in commits.splitlines() if not release_pr(pr := merged_pr(sha))]


def publication(state: dict, latest: str) -> str:
    """Only promote the actual protected version merge. Never promote a contributor revision."""
    version = state["version"]
    if version == latest:
        return ""
    if components(version) <= components(latest) or state.get("previous") != latest:
        raise ValueError("Latest release and tracked version disagree")
    revision = git("log", "--first-parent", "-1", "--format=%H", "--", STATE)
    pr = merged_pr(revision)
    base = git("rev-parse", revision + "^1")
    if (
        not release_pr(pr)
        or state["base"] != base
        or pr["head"]["ref"] != f"release/lara-v{version}-{base[:12]}"
        or pr["head"]["sha"] != git("rev-parse", revision + "^2")
        or git("rev-parse", revision + "^{tree}") != git("rev-parse", revision + "^2^{tree}")
        or git("rev-parse", revision + "^2^1") != base
    ):
        raise ValueError("Expected a protected release PR merged with its checked tree intact")
    return revision


def version_tree(root: Path, current: dict, head: str, pr: dict) -> tuple[dict, dict]:
    old = current["version"]
    source = pr["merge_commit_sha"]
    commits = git("log", "--no-merges", "--format=%B%x00", f"{source}^1..{source}^2")
    level = classify(pr, [msg.strip() for msg in commits.split("\0")])
    new = bump(old, level)
    state = {
        "version": new,
        "previous": old,
        "source": source,
        "pull": pr["number"],
        "base": head,
    }
    # Include changes predating installation in the first changelog, without backfilling tags.
    prior = [] if "previous" in current else changes(f"v{old}", current["source"])
    url = os.environ["GITHUB_SERVER_URL"] + "/" + os.environ["GITHUB_REPOSITORY"]
    files = changed_files(root, state, notes(new, old, [pr, *prior], url))
    return state, {
        "base_tree": git("rev-parse", head + "^{tree}"),
        "tree": [
            {"path": name, "mode": "100644", "type": "blob", "content": text}
            for name, text in files.items()
        ],
    }


def plan(root: Path, head: str, verify_only: bool) -> dict:
    state = json.loads((root / STATE).read_bytes())
    version = state["version"]
    components(version)
    if json.loads((root / "frontend/package.json").read_bytes())["version"] != version:
        raise ValueError("Version state does not match the workbench")
    if verify_only:
        return {"version": version, "revision": head}
    source = state["source"]
    if not SHA.fullmatch(source) or git("merge-base", source, head) != source:
        raise ValueError("Release cursor must identify a merge on main")
    latest = api("releases/latest")["tag_name"]
    if not latest.startswith("v"):
        raise ValueError("Expected a stable LARA release")
    components(latest[1:])
    if git("merge-base", latest, head) != git("rev-parse", latest + "^{commit}"):
        raise ValueError("Latest release is not on this main branch")
    revision = publication(state, latest[1:])
    outputs = {"version": version, "revision": revision, "previous": latest}
    pending = changes(source, head)
    if pending:
        # One cursor advance per ordinary merge. A newer main build picks up stale attempts.
        updated, tree = version_tree(root, state, head, pending[0])
        (Path(os.environ["RUNNER_TEMP"]) / "release-tree.json").write_text(json.dumps(tree))
        outputs["next"] = updated["version"]
        outputs["pull"] = str(updated["pull"])
    return outputs


def delivery(revision: str, requested: str = "", *, wait: bool = False) -> str:
    """A successful workflow on another branch, including the PR, cannot sign a release."""
    if not requested:
        data = api(
            "actions/workflows/portable-build.yml/runs"
            f"?head_sha={revision}&branch=main&status=success&per_page=50"
        )
        runs = [r for r in data["workflow_runs"] if r["event"] in ("push", "workflow_dispatch")]
        if not runs:
            raise ValueError(f"Wait for signed main delivery of {revision} or rerun that build")
        requested = str(max(runs, key=lambda run: run["run_number"])["id"])
    if not re.fullmatch(r"[1-9][0-9]*", requested):
        raise ValueError("Invalid delivery run ID")
    # The dispatch is the final job of this build. Never publish while GitHub
    # is still recording its result, even if all three artifacts are available.
    for attempt in range(21):
        run = api(f"actions/runs/{requested}")
        if not wait or run["status"] != "in_progress" or attempt == 20:
            break
        time.sleep(3)
    if (
        run["path"] != ".github/workflows/portable-build.yml"
        or run["head_repository"]["full_name"] != os.environ["GITHUB_REPOSITORY"]
        or run["head_branch"] != "main"
        or run["head_sha"] != revision
        or run["event"] not in ("push", "workflow_dispatch")
        or run["status"] != "completed"
        or run["conclusion"] != "success"
    ):
        raise ValueError(f"Run {requested} did not successfully deliver main at {revision}")
    return requested


def main():
    head = os.environ["GITHUB_SHA"]
    if os.environ["GITHUB_REF"] != "refs/heads/main" or git("rev-parse", "HEAD") != head:
        raise ValueError("Run from the protected main checkout")
    if api("git/ref/heads/main")["object"]["sha"] != head:
        print("A newer protected commit superseded this build.")
        return
    run = delivery(head, os.environ.get("BUILD_RUN", ""), wait=True)
    result = plan(Path.cwd(), head, os.environ["VERIFY_ONLY"] == "true")
    if revision := result.get("revision"):
        result["run_id"] = run if revision == head else delivery(revision)
    with Path(os.environ["GITHUB_OUTPUT"]).open("a") as out:
        for key, value in result.items():
            if not re.fullmatch(r"[a-zA-Z0-9.]*", value):
                raise ValueError("Invalid release output")
            print(f"{key}={value}", file=out)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
