"""Validate a private JSON snapshot and install it in the configured repository."""

import argparse
from pathlib import Path

from pydantic import ValidationError

from backend.app.core.errors import LARAError
from backend.app.repositories.base import get_repository
from backend.app.schemas.workspace import Workspace
from backend.app.services.importer import install, prepare


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="Check references and build the source index without opening the database",
    )
    parser.add_argument(
        "--expected-version",
        type=int,
        default=0,
        help="Current graph version for an update. The default only creates new workspaces.",
    )
    args = parser.parse_args()
    if args.expected_version < 0:
        parser.error("Version cannot be negative")
    try:
        workspace = Workspace.model_validate_json(args.input.read_bytes())
        if args.validate_only:
            records = prepare(workspace)
            print(
                f"{workspace.tenant_id} · {len(workspace.assets)} assets · {len(records)} storage records validated"
            )
            return
        result = install(get_repository(), workspace, args.expected_version)
    except ValidationError as exc:
        for error in exc.errors(include_input=False, include_url=False)[:12]:
            path = ".".join(map(str, error["loc"])) or "workspace"
            print(path, error["msg"])
        parser.error("Invalid workspace. No source data was installed.")
    except (OSError, LARAError) as exc:
        parser.error(str(exc))
    print(
        f"Installed {workspace.tenant_id} · graph v{result['version']} · {result['manifest_hash']}"
    )


if __name__ == "__main__":
    main()
