"""Run from the repository root with python -m scripts.seed_demo."""

from backend.app.core.config import settings
from backend.app.repositories.base import get_repository
from backend.app.repositories.seed import SEED_VERSION


def main():
    if settings.production or not settings.LARA_DEMO:
        raise SystemExit("Demo seeding requires an explicit non-production demo profile")
    get_repository()
    print(f"Synthetic workspace {SEED_VERSION} ready on {settings.LARA_REPOSITORY}.")


if __name__ == "__main__":
    main()
