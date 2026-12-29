"""Export the portable API and import formats without opening any customer data."""

import json
import os
import sys
from contextlib import chdir
from pathlib import Path
from tempfile import TemporaryDirectory

import yaml

ROOT = Path(__file__).resolve().parents[1]


def as_json(document):
    return json.dumps(document, ensure_ascii=False, indent=2) + "\n"


def main():
    # Build the default docs from a clean process and working directory. Settings
    # must be imported after switching away from the deployment's .env file.
    if "backend.app.core.config" in sys.modules:
        raise RuntimeError("Run the exporter as python -m scripts.export_contracts")
    environment = os.environ.copy()
    try:
        for key in environment:
            if key.startswith(("LARA_", "GOBOXD_", "SANDBOX_")) or key in {
                "SECRET_KEY",
                "APP_ENV",
                "ENVIRONMENT",
                "SESSION_COOKIE_NAME",
                "PROJECT_NAME",
                "VERSION",
                "CORS_ALLOWED_ORIGINS",
                "ALLOWED_UPLOAD_MIME_TYPES",
                "DATABASE_URL",
            }:
                del os.environ[key]
        os.environ.update(
            ENVIRONMENT="test",
            LARA_REPOSITORY="memory",
            LARA_STORAGE="local",
            LARA_DEMO="false",
            LARA_MODEL_PROVIDER="rules",
        )
        with TemporaryDirectory() as isolated, chdir(isolated):
            from backend.app.main import app
            from backend.app.schemas.workspace import Workspace

            api = app.openapi()
            workspace = Workspace.model_json_schema()
    finally:
        os.environ.clear()
        os.environ.update(environment)
    contracts = ROOT / "contracts"
    contracts.mkdir(exist_ok=True)
    (contracts / "openapi.json").write_text(as_json(api), encoding="utf-8")
    (contracts / "openapi.yaml").write_text(
        yaml.safe_dump(api, allow_unicode=True, sort_keys=False, width=100), encoding="utf-8"
    )
    (contracts / "workspace.schema.json").write_text(as_json(workspace), encoding="utf-8")
    operations = sum(len(methods) for methods in api["paths"].values())
    print(
        f"Exported {operations} operations across {len(api['paths'])} paths and the workspace schema."
    )


if __name__ == "__main__":
    main()
