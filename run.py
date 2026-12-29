"""Build and launch the private LARA workbench on this computer."""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
UI = ROOT / "frontend"
STATIC = ROOT / "backend" / "app" / "static"
ENV = ROOT / ".venv"
WINDOWS = os.name == "nt"
PYTHON = ENV / ("Scripts/python.exe" if WINDOWS else "bin/python")


def fingerprint(files: list[Path]) -> str:
    digest = hashlib.sha256()
    for file in sorted(files, key=lambda f: f.relative_to(ROOT).as_posix()):
        if file.is_file():
            digest.update(file.relative_to(ROOT).as_posix().encode())
            digest.update(b"\0")
            digest.update(hashlib.sha256(file.read_bytes()).digest())
    return digest.hexdigest()


def matches(path: Path, value: str) -> bool:
    return path.is_file() and path.read_text(encoding="ascii").strip() == value


def run(*command, cwd=ROOT) -> None:
    subprocess.run(command, cwd=cwd, check=True)


def install_backend(adapters: str, refresh: bool) -> None:
    uv = shutil.which("uv")
    if not PYTHON.exists():
        if uv:
            run(uv, "venv", "--python", "3.12", ENV)
        elif sys.version_info >= (3, 12):
            run(sys.executable, "-m", "venv", ENV)
        else:
            raise SystemExit("Install Python 3.12+ or uv to create LARA's isolated environment.")
    version = subprocess.check_output(
        [PYTHON, "-c", "import sys; print(sys.version_info.major * 100 + sys.version_info.minor)"],
        text=True,
    ).strip()
    if int(version) < 312:
        raise SystemExit("The existing .venv needs Python 3.12+. Select a compatible environment.")
    profiles = ["requirements.txt"]
    if adapters in {"portable", "all"}:
        profiles.append("requirements-portable.txt")
    if adapters in {"google", "all"}:
        profiles.append("requirements-google.txt")
    stamp = ENV / ".lara-install"
    signature = version + ":" + fingerprint([ROOT / name for name in profiles])
    if not refresh and matches(stamp, signature):
        return
    installer = (
        [uv, "pip", "install", "--python", PYTHON] if uv else [PYTHON, "-m", "pip", "install"]
    )
    print(f"Preparing Python packages ({adapters})…", flush=True)
    run(*installer, *(item for name in profiles for item in ("-r", name)))
    stamp.write_text(signature, encoding="ascii")


def build_workbench(refresh: bool) -> None:
    packages = [UI / "package.json", UI / "package-lock.json"]
    sources = [
        *packages,
        UI / "index.html",
        UI / "vite.config.ts",
        *UI.glob("tsconfig*.json"),
        *(UI / "src").rglob("*"),
        *(UI / "public").rglob("*"),
    ]
    signature = fingerprint(sources)
    stamp = STATIC / ".source-sha256"
    if not refresh and (STATIC / "index.html").is_file() and matches(stamp, signature):
        return
    npm = shutil.which("npm.cmd" if WINDOWS else "npm")
    if not npm:
        raise SystemExit("Install Node.js 24 with npm to build the workbench from source.")
    lock = fingerprint(packages)
    lock_stamp = UI / "node_modules" / ".lara-install"
    if refresh or not matches(lock_stamp, lock):
        run(npm, "ci", "--no-fund", "--no-audit", cwd=UI)
        lock_stamp.write_text(lock, encoding="ascii")
    run(npm, "run", "build", cwd=UI)
    stamp.write_text(signature, encoding="ascii")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--build-only", action="store_true", help="Prepare the application and exit"
    )
    parser.add_argument(
        "--refresh", action="store_true", help="Reinstall locked packages and rebuild"
    )
    parser.add_argument(
        "--rules", action="store_true", help="Use deterministic evidence rules without AI"
    )
    parser.add_argument("--port", type=int, default=os.getenv("PORT", "8080"))
    parser.add_argument(
        "--adapters",
        choices=["base", "portable", "google", "all"],
        default=os.getenv("LARA_ADAPTERS", "base"),
        help="Optional Python drivers to install",
    )
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("The port must be between 1 and 65535")
    os.chdir(ROOT)
    install_backend(args.adapters, args.refresh)
    build_workbench(args.refresh)
    if args.build_only:
        print("LARA is built. Run python run.py to open the local service.")
        return
    if args.rules:
        os.environ["LARA_MODEL_PROVIDER"] = "rules"
    print(f"Opening LARA on http://127.0.0.1:{args.port}  (Ctrl+C to stop)", flush=True)
    command = [
        str(PYTHON),
        "-m",
        "uvicorn",
        "backend.app.main:app",
        "--host",
        "127.0.0.1",
        "--port",
        str(args.port),
        "--no-access-log",
    ]
    if WINDOWS:
        raise SystemExit(subprocess.call(command))
    os.execv(command[0], command)


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        raise SystemExit(error.returncode) from None
    except KeyboardInterrupt:
        raise SystemExit(130) from None
