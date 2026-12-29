"""Compute stable versions and the exact files for a LARA release commit. No write access."""

import html
import json
import re
from pathlib import Path

STATE = ".github/release.json"
VERSION = re.compile(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", re.ASCII)
LEVELS = ("major", "minor", "patch")
HEADER = re.compile(r"^([a-zA-Z][\w-]*)(?:\([^()\n]+\))?(!)?:\s+")
BREAKING = re.compile(r"^BREAKING[ -]CHANGE:\s+\S", re.MULTILINE)
ASSETS = ("LARA-portable.zip", "LARA-linux-amd64.tar.gz", "LARA-SHA256SUMS.txt")


def components(version: str) -> tuple[int, ...]:
    match = VERSION.fullmatch(version)
    if not match:
        raise ValueError(f"Expected a stable X.Y.Z version, got {version!r}")
    return tuple(map(int, match.groups()))


def bump(version: str, level: str) -> str:
    parts = list(components(version))
    position = LEVELS.index(level)
    parts[position] += 1
    parts[position + 1 :] = [0] * (2 - position)
    return ".".join(map(str, parts))


def classify(pr: dict, commits: list[str]) -> str:
    """An explicit maintainer label wins. Otherwise use the highest conventional change."""
    labels = {label["name"].lower() for label in pr["labels"]}
    overrides = [level for level in LEVELS if f"semver:{level}" in labels]
    if len(overrides) > 1:
        raise ValueError("Use only one semver label on the merged PR")
    if overrides:
        return overrides[0]
    messages = [pr["title"], *commits]
    headers = [matched for message in messages if (matched := HEADER.match(message))]
    if any(h[2] for h in headers) or any(
        BREAKING.search(m) for m in messages + [pr.get("body") or ""]
    ):
        return "major"
    if any(h[1].lower() == "feat" for h in headers):
        return "minor"
    return "patch"


def notes(version: str, previous: str, prs: list[dict], url: str) -> str:
    """Only link to repository URLs. PR titles are untrusted Markdown and HTML."""
    changes = []
    for pr in prs:
        title = " ".join(pr["title"].split())
        title = HEADER.sub("", title)
        title = re.sub(r"([\\\[\]*_\x60~|])", r"\\\1", html.escape(title, quote=False))
        title = title.replace("@", "&#64;")
        number = int(pr["number"])
        changes.append(f"- {title[:1].upper()}{title[1:]} ([#{number}]({url}/pull/{number}))")
    return "\n".join(
        [
            f"## Changes since LARA {previous}",
            "",
            *changes,
            "",
            f"[Full comparison]({url}/compare/v{previous}...v{version})",
            "",
            "## Install or upgrade",
            "",
            "- **Windows, macOS and Linux** — Extract `LARA-portable.zip` into a new folder. "
            "From `LARA/`, run `py -3 run.py --rules` on Windows or "
            "`python3 run.py --rules` on macOS and Linux. Use Python 3.12+ or Python 3 with uv.",
            "- **Docker on Linux AMD64** — Load the image with "
            "`docker image load --input LARA-linux-amd64.tar.gz` and follow the setup guide.",
            "- **Verification** — Compare the downloaded package with its SHA-256 in "
            "`LARA-SHA256SUMS.txt`. Back up the database and attachments together before upgrading.",
            "",
        ]
    )


def update_links(readme: str, old: str, new: str) -> str:
    start, end = "<!-- release-links:start -->", "<!-- release-links:end -->"
    if readme.count(start) != 1 or readme.count(end) != 1:
        raise ValueError("Expected exactly one README download table")
    before, table = readme.split(start)
    table, after = table.split(end)
    required = [
        f"LARA {old}",
        f"/releases/tag/v{old}",
        f"docs/releases/{old}.md",
        *(f"/releases/download/v{old}/{name}" for name in ASSETS),
        f"/archive/refs/tags/v{old}.zip",
        f"/archive/refs/tags/v{old}.tar.gz",
    ]
    if not all(table.count(item) == 1 for item in required) or table.count(old) != len(required):
        raise ValueError("README version or download links have drifted")
    return before + start + table.replace(old, new) + end + after


def changed_files(root: Path, state: dict, release_notes: str) -> dict[str, str]:
    """Change release metadata only. In particular the demo seed revision is independent."""
    old, new = state["previous"], state["version"]
    if components(new) <= components(old):
        raise ValueError("The release version must increase")
    note_path = f"docs/releases/{new}.md"
    if (root / note_path).exists():
        raise ValueError("Release notes already exist")
    files = {note_path: release_notes, STATE: json.dumps(state, indent=2) + "\n"}

    def read(name: str) -> str:
        path = root / name
        if path.is_symlink():
            raise ValueError(f"Unexpected symlink at {name}")
        return path.read_text(encoding="utf-8")

    def replace(name: str, template: str) -> None:
        data = read(name)
        if data.count(template.format(old)) != 1:
            raise ValueError(f"Unexpected version in {name}")
        files[name] = data.replace(template.format(old), template.format(new))

    replace("backend/app/core/config.py", '    VERSION: str = "{}"\n')
    replace("contracts/openapi.yaml", "\n  version: {}\n")
    replace("PREVIEW.html", "<title>LARA {} · Workbench tour</title>")
    for name in ("frontend/package.json", "frontend/package-lock.json", "contracts/openapi.json"):
        data = json.loads(read(name))
        targets = [data["info"]] if name.startswith("contracts/") else [data]
        if name.endswith("package-lock.json"):
            targets.append(data["packages"][""])
        for obj in targets:
            if obj["version"] != old:
                raise ValueError(f"Unexpected version in {name}")
            obj["version"] = new
        files[name] = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    files["README.md"] = update_links(read("README.md"), old, new)
    return files
