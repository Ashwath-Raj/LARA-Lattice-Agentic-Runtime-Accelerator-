"""Compare downloaded release assets and both GitHub source archives with one Git commit."""

import argparse
import io
import json
import re
import stat
import subprocess
import tarfile
from hashlib import file_digest
from pathlib import Path
from zipfile import ZipFile, ZipInfo

from scripts.verify_release import verify

ZIP = "LARA-portable.zip"
IMAGE = "LARA-linux-amd64.tar.gz"
CHECKSUMS = "LARA-SHA256SUMS.txt"


def check_assets(directory: Path, release: dict, revision: str) -> None:
    assets = release["assets"]
    names = {ZIP, IMAGE, CHECKSUMS}
    if len(assets) != len(names) or {a["name"] for a in assets} != names:
        raise ValueError("Expected exactly the ZIP, Linux image and checksum file")
    digests = {}
    for asset in assets:
        path = directory / asset["name"]
        with path.open("rb") as f:
            digest = file_digest(f, "sha256").hexdigest()
        if (
            asset["state"] != "uploaded"
            or path.stat().st_size != asset["size"]
            or asset["digest"] != "sha256:" + digest
        ):
            raise ValueError(f"Release metadata mismatch for {path.name}")
        digests[path.name] = digest
    expected = "".join(f"{digests[name]}  {name}\n" for name in [ZIP, IMAGE])
    if (directory / CHECKSUMS).read_bytes() != expected.encode("ascii"):
        raise ValueError("Published checksum file does not match both downloads")
    result = verify(directory / ZIP, revision=revision, sha256=digests[ZIP])
    if "v" + str(result["version"]) != release["tag_name"]:
        raise ValueError("Application version does not match the release tag")
    print(f"Verified all three uploaded assets and {result['files']} ZIP entries")


def check_image(path: Path, revision: str) -> None:
    with tarfile.open(path, "r:gz") as archive:
        (image,) = json.load(archive.extractfile("manifest.json"))
        data = json.load(archive.extractfile(image["Config"]))
        if (
            image["RepoTags"] != ["lara:" + revision]
            or data["os"] != "linux"
            or data["architecture"] != "amd64"
            or data["config"]["Labels"]["org.opencontainers.image.revision"] != revision
            or data["config"]["User"] != "10001:10001"
        ):
            raise ValueError("Unexpected image revision, platform or runtime user")
        if not image["Layers"] or any(not archive.getmember(p).isfile() for p in image["Layers"]):
            raise ValueError("Missing container layers")
    print("Verified Linux AMD64 image metadata and layer presence")


def compare_files(archive: ZipFile | tarfile.TarFile, expected: dict[str, bytes]) -> None:
    """Ignore a hosting provider's top-level directory and archive compression details."""
    seen = set()
    prefix = None
    if isinstance(archive, ZipFile):
        files = ((m.filename, m) for m in archive.infolist() if not m.is_dir())
        reader = archive.open
    else:
        files = ((m.name, m) for m in archive if not m.isdir())
        reader = archive.extractfile
    for name, entry in files:
        folder, _, name = name.partition("/")
        prefix = prefix or folder
        if not folder or prefix != folder:
            raise ValueError("Expected a single archive root")
        if name in seen or name not in expected:
            raise ValueError(f"Unexpected source entry {name}")
        if (isinstance(entry, tarfile.TarInfo) and not entry.isfile()) or (
            isinstance(entry, ZipInfo) and stat.S_ISLNK(entry.external_attr >> 16)
        ):
            raise ValueError(f"Unexpected source file type for {name}")
        with reader(entry) as stream:
            if file_digest(stream, "sha256").digest() != expected[name]:
                raise ValueError(f"Source content changed for {name}")
        seen.add(name)
    if seen != expected.keys():
        raise ValueError(f"Missing {len(expected) - len(seen)} source files")


def check_sources(directory: Path, tag: str, revision: str) -> None:
    snapshot = subprocess.check_output(["git", "archive", "--format=tar", revision])
    with tarfile.open(fileobj=io.BytesIO(snapshot)) as archive:
        expected = {
            item.name: file_digest(archive.extractfile(item), "sha256").digest()
            for item in archive
            if item.isfile()
        }
    with ZipFile(directory / f"{tag}.zip") as package:
        compare_files(package, expected)
    with tarfile.open(directory / f"{tag}.tar.gz", "r:gz") as tar:
        compare_files(tar, expected)
    print(f"Both source archives match {len(expected)} files at {revision}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--revision", required=True)
    args = parser.parse_args()
    release = json.loads((args.directory / "release.json").read_bytes())
    tag = release["tag_name"]
    if (
        release["draft"]
        or release["prerelease"]
        or not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag)
        or not re.fullmatch(r"[0-9a-f]{40}", args.revision)
        or release["target_commitish"] != args.revision
    ):
        parser.error("Expected a stable release targeting the tag commit")
    check_assets(args.directory, release, args.revision)
    check_image(args.directory / IMAGE, args.revision)
    check_sources(args.directory, tag, args.revision)


if __name__ == "__main__":
    main()
