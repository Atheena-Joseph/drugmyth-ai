"""CLI to purge expired ephemeral verification runs."""

from app.models.database import get_session_factory
from app.services.persistence import purge_expired_runs


def main() -> None:
    factory = get_session_factory()
    with factory() as db:
        count = purge_expired_runs(db)
    print(f"Purged {count} expired ephemeral verification runs.")


if __name__ == "__main__":
    main()
