"""Minimal migration CLI suitable for local development and deployment entrypoints."""

import argparse

from alembic import command
from app.database.database import alembic_config


def main() -> None:
    parser = argparse.ArgumentParser(description="Manage RippleGraph database migrations")
    parser.add_argument("command", choices=("upgrade", "downgrade", "current"))
    args = parser.parse_args()
    config = alembic_config()
    if args.command == "upgrade":
        command.upgrade(config, "head")
    elif args.command == "downgrade":
        command.downgrade(config, "base")
    else:
        command.current(config, verbose=True)


if __name__ == "__main__":
    main()

