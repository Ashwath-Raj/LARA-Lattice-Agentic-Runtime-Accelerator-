import json
from hashlib import sha256
from zipfile import ZipFile

import pytest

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
