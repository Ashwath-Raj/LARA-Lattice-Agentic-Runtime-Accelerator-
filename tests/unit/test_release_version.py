import json
from pathlib import Path

import pytest

from scripts.release_version import (
    ASSETS,
    STATE,
    bump,
    changed_files,
    classify,
    components,
    notes,
    update_links,
)

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize(
    ("title", "commits", "level", "expected"),
    [
        ("Update the installation guide", [], "patch", "2.19.10"),
        ("fix(api): allow retries", ["docs: usage"], "patch", "2.19.10"),
        ("feat(ui): filter", ["fix: bug"], "minor", "2.20.0"),
        ("Polish", ["feat: add search", "test: add coverage"], "minor", "2.20.0"),
        ("feat!: replace endpoint", [], "major", "3.0.0"),
        ("fix(api)!: remove v1", ["feat: add v2"], "major", "3.0.0"),
        ("Upgrade", ["fix: remove token\n\nBREAKING CHANGE: rotate keys"], "major", "3.0.0"),
        ("Upgrade", ["chore: setup\n\nBREAKING-CHANGE: no v1"], "major", "3.0.0"),
        ("Refactor: fix", ["docs: explain feat: and !"], "patch", "2.19.10"),
    ],
)
def test_highest_change_wins(title, commits, level, expected):
    assert classify({"labels": [], "title": title}, commits) == level
    assert bump("2.19.9", level) == expected


def test_label_override_and_conflict():
    pr = {"title": "New interface", "labels": [], "body": "BREAKING CHANGE: upgrade"}
    assert classify(pr, []) == "major"
    pr["labels"] = [{"name": "semver:minor"}, {"name": "documentation"}]
    assert classify(pr, []) == "minor"
    pr["labels"].append({"name": "semver:major"})
    with pytest.raises(ValueError, match="only one"):
        classify(pr, [])


@pytest.mark.parametrize("value", ["v2.0.1", "01.0.0", "1.٢.3", "2.0", "1.0.0-rc.1", "2.0.0\n"])
def test_only_canonical_stable_versions(value):
    with pytest.raises(ValueError):
        components(value)


def test_generated_files_move_together_without_touching_dependency_or_seed_versions():
    state = json.loads((ROOT / STATE).read_text())
    old = state["version"]
    new = bump(old, "minor")
    changes = changed_files(ROOT, {"version": new, "previous": old}, "Release notes\n")
    assert len(changes) == 9
    assert changes[f"docs/releases/{new}.md"] == "Release notes\n"
    assert "backend/app/repositories/seed.py" not in changes
    assert json.loads(changes[STATE])["version"] == new
    assert f'VERSION: str = "{new}"' in changes["backend/app/core/config.py"]
    assert new in changes["PREVIEW.html"]
    assert f"  version: {new}\n" in changes["contracts/openapi.yaml"]
    assert json.loads(changes["contracts/openapi.json"])["info"]["version"] == new
    assert json.loads(changes["frontend/package.json"])["version"] == new
    lock = json.loads(changes["frontend/package-lock.json"])
    assert lock["version"] == lock["packages"][""]["version"] == new
    original = json.loads((ROOT / "frontend/package-lock.json").read_text())
    for name, package in lock["packages"].items():
        if name:
            assert package == original["packages"][name]
    readme = changes["README.md"]
    for name in ASSETS:
        assert f"/releases/latest/download/{name}" in readme
        assert f"/releases/download/v{new}/{name}" in readme
    assert f"/archive/refs/tags/v{new}.zip" in readme
    assert f"/archive/refs/tags/v{new}.tar.gz" in readme
    assert f"docs/releases/{new}.md" in readme
    with pytest.raises(ValueError, match="drifted"):
        update_links(readme.replace(ASSETS[0], "elsewhere"), new, bump(new, "patch"))


def test_title_cannot_inject_release_markup_or_extra_lines():
    pr = {"title": "feat: search [here](bad)\n## <b>admin</b> @team", "number": 42}
    result = notes("3.1.0", "3.0.0", [pr], "https://github.com/owner/repo")
    assert "Search" in result and "([#42](https://github.com/owner/repo/pull/42))" in result
    assert "compare/v3.0.0...v3.1.0" in result
    for untrusted in ("[here](bad)", "<b>", "@team", "\n## <"):
        assert untrusted not in result
