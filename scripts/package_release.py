"""Build a portable ZIP from a committed revision, without using the live workspace."""

import argparse
import json
import os
import stat
import subprocess
import sys
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
STATIC = Path("backend/app/static")
PRIVATE_DIRS = {".git", ".lara", ".venv", "__pycache__", "node_modules", ".pytest_cache"}
PRIVATE_FILES = {".session-key", ".npmrc", ".netrc", "id_rsa", "credentials.json"}


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def verify_member(name: str) -> None:
    path = PurePosixPath(name)
    if (
        path.is_absolute()
        or ".." in path.parts
        or "\\" in name
        or PRIVATE_DIRS.intersection(part.lower() for part in path.parts)
        or path.name.lower() in PRIVATE_FILES
        or (path.name.lower().startswith(".env") and path.name != ".env.example")
        or path.suffix.lower() in {".pem", ".key", ".p12", ".pfx", ".db", ".bundle", ".zip"}
        or ".sqlite" in path.name.lower()
        or name.startswith("data/uploads/")
    ):
        raise ValueError(f"Refusing to include a private or unsafe path: {name}")


def package(destination: Path) -> None:
    revision = git("rev-parse", "--verify", "HEAD")
    timestamp = datetime.fromtimestamp(int(git("show", "-s", "--format=%ct", revision)), UTC)
    if destination.suffix.lower() != ".zip":
        raise ValueError("The output filename must end in .zip")
    if destination.exists():
        raise FileExistsError(f"Choose a new output path. {destination} already exists.")
    print(f"Building committed revision {revision[:12]} in a clean directory.", flush=True)
    with TemporaryDirectory(prefix="lara-release-") as directory:
        source = Path(directory) / "source.zip"
        checkout = Path(directory) / "source"
        git("archive", "--format=zip", f"--output={source}", revision)
        files = {}
        with ZipFile(source) as snapshot:
            for entry in snapshot.infolist():
                name = entry.filename
                verify_member(name)
                if entry.is_dir():
                    continue
                mode = entry.external_attr >> 16
                if stat.S_ISLNK(mode) or name.startswith(STATIC.as_posix() + "/"):
                    raise ValueError(f"Unexpected tracked symlink or generated output: {name}")
                files[name] = 0o755 if mode & 0o111 else 0o644
            snapshot.extractall(checkout)

        environment = {
            key: value
            for key, value in os.environ.items()
            if not key.upper().startswith(("VITE_", "LARA_", "GOBOXD_", "PYTHONPATH"))
        }
        # Only the checked-in build and the npm lock are used. Never copy a previous
        # static directory, local environment file, model cache or operational database.
        subprocess.run(
            [sys.executable, "-c", "from run import build_workbench; build_workbench(True)"],
            cwd=checkout,
            check=True,
            env=environment,
        )
        for path in (checkout / STATIC).rglob("*"):
            if path.is_symlink():
                raise ValueError("Generated files must be regular files")
            if path.is_file():
                name = path.relative_to(checkout).as_posix()
                verify_member(name)
                files[name] = 0o644
        if not all((checkout / STATIC / f).is_file() for f in ("index.html", ".source-sha256")):
            raise ValueError("The workbench build is incomplete")
        (checkout / "REVISION").write_text(revision + "\n", encoding="ascii")
        files["REVISION"] = 0o644
        manifest = {
            "product": "LARA — Lattice Agentic Runtime Accelerator",
            "edition": "portable",
            "revision": revision,
            "files": [
                {
                    "path": name,
                    "bytes": (checkout / name).stat().st_size,
                    "sha256": sha256((checkout / name).read_bytes()).hexdigest(),
                }
                for name in sorted(files)
                if name != "MANIFEST.json"
            ],
        }
        (checkout / "MANIFEST.json").write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        files["MANIFEST.json"] = 0o644

        destination.parent.mkdir(parents=True, exist_ok=True)
        staged = Path(directory) / "release.zip"
        with ZipFile(staged, "x", compression=ZIP_DEFLATED) as archive:
            for name, mode in sorted(files.items()):
                item = ZipInfo("LARA/" + name, timestamp.timetuple()[:6])
                item.create_system = 3
                item.external_attr = (stat.S_IFREG | mode) << 16
                archive.writestr(item, (checkout / name).read_bytes(), compress_type=ZIP_DEFLATED)
        payload = staged.read_bytes()
        with destination.open("xb") as handle:
            handle.write(payload)
        print(f"Created {destination} ({len(files)} files, {len(payload):,} bytes)")
        print(f"SHA-256  {sha256(payload).hexdigest()}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    try:
        package(args.destination.expanduser().absolute())
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
