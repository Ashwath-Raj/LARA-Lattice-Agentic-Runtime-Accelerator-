"""Check a portable LARA ZIP without extracting it or importing the application."""

import argparse
import json
import re
import stat
from hashlib import file_digest
from pathlib import Path, PurePosixPath
from zipfile import BadZipFile, ZipFile

from scripts.package_release import verify_member

REQUIRED = {
    "REVISION",
    "run.py",
    "requirements.txt",
    "backend/app/static/index.html",
    "backend/app/static/.source-sha256",
    "contracts/openapi.json",
    "frontend/package.json",
}


def verify(
    path: Path, *, revision: str | None = None, sha256: str | None = None
) -> dict[str, str | int]:
    with path.open("rb") as source:
        digest = file_digest(source, "sha256").hexdigest()
        if sha256 is not None and digest != sha256.lower():
            raise ValueError("ZIP checksum does not match the expected SHA-256")
        source.seek(0)
        with ZipFile(source) as archive:
            members = {}
            for entry in archive.infolist():
                name = entry.filename.removeprefix("LARA/")
                if (
                    not name
                    or entry.filename != "LARA/" + PurePosixPath(name).as_posix()
                    or entry.is_dir()
                    or stat.S_ISLNK(entry.external_attr >> 16)
                    or name in members
                ):
                    raise ValueError(f"Unexpected or duplicate archive member: {entry.filename}")
                verify_member(name)
                members[name] = entry
            if not REQUIRED.union({"MANIFEST.json"}).issubset(members):
                raise ValueError("Missing required portable release files")

            manifest = json.loads(archive.read(members.pop("MANIFEST.json")))
            recorded = archive.read(members["REVISION"]).decode("ascii").strip()
            if (
                manifest["edition"] != "portable"
                or not re.fullmatch(r"[a-f0-9]{40}(?:[a-f0-9]{24})?", recorded)
                or manifest["revision"] != recorded
                or (revision is not None and recorded != revision)
            ):
                raise ValueError("Release edition or revision mismatch")

            files = manifest["files"]
            for item in files:
                name = item["path"]
                member = members.pop(name, None)
                if member is None or member.file_size != item["bytes"]:
                    raise ValueError(f"Unexpected entry or size mismatch: {name}")
                with archive.open(member) as stream:
                    if file_digest(stream, "sha256").hexdigest() != item["sha256"]:
                        raise ValueError(f"Checksum mismatch: {name}")
            if members:
                raise ValueError("Archive contains files missing from the manifest")

            version = json.loads(archive.read("LARA/frontend/package.json"))["version"]
            api = json.loads(archive.read("LARA/contracts/openapi.json"))["info"]["version"]
            if version != api or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
                raise ValueError("Expected matching numeric application and API versions")
    return {"revision": recorded, "version": version, "files": len(files), "sha256": digest}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--revision", help="Expected full Git commit ID")
    parser.add_argument("--sha256", help="Expected ZIP digest from the original build")
    args = parser.parse_args()
    try:
        result = verify(args.archive, revision=args.revision, sha256=args.sha256)
    except (OSError, BadZipFile, KeyError, ValueError, TypeError, RuntimeError) as exc:
        parser.error(str(exc))
    print(json.dumps(result))


if __name__ == "__main__":
    main()
