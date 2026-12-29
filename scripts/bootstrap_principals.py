"""Create or rotate a workspace login using the configured repository."""

import argparse
import os
from getpass import getpass

from backend.app.core.errors import LARAError
from backend.app.core.security import hash_password
from backend.app.domain.models import RoleEnum
from backend.app.services.identity import IdentityService


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tenant", required=True)
    parser.add_argument("--principal-id", required=True)
    parser.add_argument("--display-name", required=True)
    parser.add_argument("--role", required=True, choices=[r.value for r in RoleEnum])
    parser.add_argument("--department", default="operations")
    parser.add_argument("--project", required=True, help="Workspace access attribute")
    parser.add_argument(
        "--clearance", choices=["internal", "confidential", "restricted"], default="internal"
    )
    parser.add_argument(
        "--force-reset", action="store_true", help="Rotate credentials and revoke prior sessions"
    )
    args = parser.parse_args()
    password = os.environ.pop("LARA_BOOTSTRAP_PASSWORD", None) or getpass("Initial password: ")
    if not 16 <= len(password) <= 512:
        parser.error("Use a password with 16 to 512 characters")
    try:
        result = IdentityService().bootstrap_principal(
            args.principal_id,
            args.display_name,
            [args.role],
            {
                "department": args.department,
                "project": args.project,
                "clearance": args.clearance,
                "employment_status": "active",
            },
            hash_password(password),
            tenant_id=args.tenant,
            force_reset=args.force_reset,
        )
    except (ValueError, LARAError) as exc:
        parser.error(str(exc))
    print(args.principal_id, result["status"])


if __name__ == "__main__":
    main()
