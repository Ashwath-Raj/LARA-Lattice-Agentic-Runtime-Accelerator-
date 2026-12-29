"""Disable a provisioned workspace account and invalidate its outstanding sessions."""

import argparse

from backend.app.core.errors import LARAError
from backend.app.services.identity import IdentityService


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tenant", required=True)
    parser.add_argument("--principal-id", required=True)
    parser.add_argument(
        "--reason", required=True, help="Brief non-sensitive reason for the audit history"
    )
    args = parser.parse_args()
    try:
        status = IdentityService().disable_principal(args.tenant, args.principal_id, args.reason)
    except (ValueError, LARAError) as exc:
        parser.error(str(exc))
    print(args.principal_id, status)


if __name__ == "__main__":
    main()
