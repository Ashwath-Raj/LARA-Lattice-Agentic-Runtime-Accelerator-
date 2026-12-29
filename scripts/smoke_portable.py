"""Install and exercise a trusted CI ZIP on loopback in a disposable workspace."""

import argparse
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from http.cookiejar import CookieJar
from pathlib import Path
from urllib.error import URLError
from urllib.request import HTTPCookieProcessor, ProxyHandler, Request, build_opener
from zipfile import ZipFile

from scripts.verify_release import verify

ROOT = Path(__file__).resolve().parents[1]
OPERATOR = "usr_operator_01"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


@contextmanager
def server(directory, env):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    origin = f"http://127.0.0.1:{port}"
    process = subprocess.Popen(
        [sys.executable, "run.py", "--rules", "--port", str(port)], cwd=directory, env=env
    )
    try:
        client = build_opener(ProxyHandler({}))
        deadline = time.monotonic() + 60
        while True:
            require(process.poll() is None, "Launcher exited before readiness")
            try:
                with client.open(origin + "/health/ready", timeout=2) as response:
                    if json.load(response)["status"] == "ready":
                        break
            except (URLError, TimeoutError):
                pass
            require(time.monotonic() < deadline, "Timed out waiting for readiness")
            time.sleep(0.25)
        yield origin
    finally:
        if process.poll() is None:
            if os.name == "nt":
                # On Windows the launcher waits for a child instead of using exec.
                subprocess.run(
                    ["taskkill", "/PID", str(process.pid), "/T", "/F"], check=True, timeout=15
                )
            else:
                process.terminate()
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
                raise


def exercise(directory: Path, version: str, browser: bool):
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.upper().startswith(("LARA_", "GOBOXD_", "SECRET_KEY", "COOKIE_", "PYTHONPATH"))
    }
    env.update(ENVIRONMENT="development", GOBOXD_KILL_SWITCH="true", PYTHONUTF8="1")
    subprocess.run(
        [sys.executable, "run.py", "--build-only"], cwd=directory, env=env, timeout=240, check=True
    )
    require(not (directory / "frontend/node_modules").exists(), "The ZIP rebuilt the browser app")
    client = build_opener(ProxyHandler({}), HTTPCookieProcessor(CookieJar()))

    def api(path, body=None):
        request = Request(
            origin + "/api/v1" + path,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Content-Type": "application/json"},
        )
        with client.open(request, timeout=10) as response:
            return json.load(response)

    with server(directory, env) as origin:
        with client.open(origin + "/health/live", timeout=5) as response:
            require(json.load(response)["status"] == "alive", "Liveness failed")
        with client.open(origin + "/app/workbench", timeout=5) as response:
            require(b'<div id="root">' in response.read(), "Missing workbench")
        api("/auth/demo-login", {"principal_id": OPERATOR})
        runtime = api("/health/runtime")
        require(
            runtime["status"] == "ready"
            and runtime["version"] == version
            and runtime["demo"]
            and runtime["repository"] == "sqlite"
            and runtime["storage"] == "local"
            and runtime["model"]["status"] == "rules_only"
            and runtime["sandbox"] == "disabled"
            and runtime["maintenance"] == "simulated",
            "Unexpected runtime version or profile",
        )
        if browser:
            subprocess.run(
                ["node", "e2e/portable.mjs", origin],
                cwd=ROOT / "frontend",
                timeout=150,
                check=True,
            )
        incident = api(
            "/tasks",
            {
                "purpose": "incident_investigation",
                "asset_id": "P-204",
                "incident_id": "INC-204",
                "prompt": "Investigate INC-204 on P-204 against the current procedure.",
                "request_maintenance": True,
            },
        )
        path = "/tasks/" + incident["task_id"]
        deadline = time.monotonic() + 30
        while True:
            task = api(path)
            if task["status"] == "AWAITING_APPROVAL":
                break
            require(time.monotonic() < deadline, f"Expected a pending draft, got {task['status']}")
            time.sleep(0.25)
        require(bool(task["route"]["selected_paths"]), "Missing recorded paths")
        require(len(task["approvals"]) == 1, "Expected one draft for independent review")

    with server(directory, env) as origin:
        require(api("/auth/me")["principal_id"] == OPERATOR, "Session lost on restart")
        saved = api(path)
        require(
            saved["status"] == task["status"]
            and saved["approvals"] == task["approvals"]
            and saved["route"] == task["route"],
            "Draft or route changed on restart",
        )
    print(f"Verified {version} on {sys.platform} including session, route and draft persistence")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--browser", action="store_true", help="Run the Chrome workbench journey")
    args = parser.parse_args()
    info = verify(args.archive, revision=args.revision, sha256=args.sha256.removeprefix("sha256:"))
    with tempfile.TemporaryDirectory(prefix="LARA installer ") as target:
        with ZipFile(args.archive) as archive:
            archive.extractall(target)
        exercise(Path(target) / "LARA", str(info["version"]), args.browser)


if __name__ == "__main__":
    main()
