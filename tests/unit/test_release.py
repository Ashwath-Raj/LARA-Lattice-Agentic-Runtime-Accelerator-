import json
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

import pytest

from scripts.verify_downloads import CHECKSUMS, IMAGE, ZIP, check_assets, compare_files
from scripts.verify_release import REQUIRED, verify

REVISION = "a" * 40


def make_zip(tmp_path, **changes):
    path = tmp_path / "release.zip"
    files = dict.fromkeys(REQUIRED, b"source")
    files["REVISION"] = REVISION.encode("ascii")
    files["frontend/package.json"] = b'{"version":"2.0.0"}'
    files["contracts/openapi.json"] = b'{"info":{"version":"2.0.0"}}'
    manifest = {
        "edition": "portable",
        "revision": REVISION,
        "files": [
            {"path": k, "bytes": len(v), "sha256": sha256(v).hexdigest()} for k, v in files.items()
        ],
    }
    with ZipFile(path, "w") as archive:
        archive.writestr("LARA/MANIFEST.json", json.dumps(manifest))
        for name, content in (files | changes).items():
            if content is not None:
                archive.writestr("LARA/" + name, content)
    return path


def test_release_is_bound_to_the_requested_commit_and_digest(tmp_path):
    path = make_zip(tmp_path)
    digest = sha256(path.read_bytes()).hexdigest()
    assert verify(path, revision=REVISION, sha256=digest) == {
        "files": len(REQUIRED),
        "revision": REVISION,
        "version": "2.0.0",
        "sha256": digest,
    }
    with pytest.raises(ValueError, match="revision mismatch"):
        verify(path, revision="b" * 40)
    with pytest.raises(ValueError, match="ZIP checksum"):
        verify(path, sha256="0" * 64)


@pytest.mark.parametrize(
    "changes",
    [
        {"run.py": b"edited"},
        {"run.py": None},
        {"unknown.py": b"extra"},
        {"../unknown.py": b"outside"},
        {".env": b"private"},
    ],
)
def test_release_rejects_changed_missing_or_unlisted_content(tmp_path, changes):
    with pytest.raises(ValueError):
        verify(make_zip(tmp_path, **changes))


def test_published_files_share_one_release_identity(tmp_path):
    make_zip(tmp_path).rename(tmp_path / ZIP)
    (tmp_path / IMAGE).write_bytes(b"image")
    checksums = "".join(
        f"{sha256((tmp_path / name).read_bytes()).hexdigest()}  {name}\n" for name in (ZIP, IMAGE)
    )
    (tmp_path / CHECKSUMS).write_text(checksums)

    def metadata():
        return {
            "tag_name": "v2.0.0",
            "assets": [
                {
                    "name": path.name,
                    "state": "uploaded",
                    "size": path.stat().st_size,
                    "digest": "sha256:" + sha256(path.read_bytes()).hexdigest(),
                }
                for path in tmp_path.iterdir()
            ],
        }

    release = metadata()
    check_assets(tmp_path, release, REVISION)
    with pytest.raises(ValueError, match="version"):
        check_assets(tmp_path, {**release, "tag_name": "v2.1.0"}, REVISION)
    with pytest.raises(ValueError, match="exactly"):
        check_assets(tmp_path, {**release, "assets": release["assets"][:-1]}, REVISION)
    (tmp_path / IMAGE).write_bytes(b"other")
    with pytest.raises(ValueError, match="metadata mismatch"):
        check_assets(tmp_path, release, REVISION)
    with pytest.raises(ValueError, match="checksum file"):
        check_assets(tmp_path, metadata(), REVISION)


@pytest.mark.parametrize(
    ("files", "error"),
    [
        ({"project/one": b"x", "project/two": b"y"}, None),
        ({"project/one": b"x"}, "Missing"),
        ({"project/one": b"X", "project/two": b"y"}, "content changed"),
        ({"project/one": b"x", "other/two": b"y"}, "single archive root"),
        ({"project/one": b"x", "project/../two": b"y"}, "Unexpected"),
    ],
)
def test_source_archive_matches_the_tree(tmp_path, files, error):
    expected = {"one": sha256(b"x").digest(), "two": sha256(b"y").digest()}
    path = tmp_path / "source.zip"
    with ZipFile(path, "w") as package:
        for name, payload in files.items():
            package.writestr(name, payload)
    with ZipFile(path) as package:
        if error is None:
            compare_files(package, expected)
        else:
            with pytest.raises(ValueError, match=error):
                compare_files(package, expected)


def test_install_guide_tracks_the_declared_version_and_all_downloads():
    root = Path(__file__).resolve().parents[2]
    version = json.loads((root / "frontend/package.json").read_bytes())["version"]
    readme = (root / "README.md").read_text(encoding="utf-8")
    for name in (ZIP, IMAGE, CHECKSUMS):
        assert f"/releases/download/v{version}/{name}" in readme
    for ext in ("zip", "tar.gz"):
        assert f"/archive/refs/tags/v{version}.{ext}" in readme
    assert f"/releases/tag/v{version}" in readme
    assert f"docs/releases/{version}.md" in readme
