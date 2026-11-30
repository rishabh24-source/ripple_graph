"""External worker entry point: ``python -m app.worker``."""

import signal
import threading

from app.config import settings
from app.database.database import initialise_database
from app.services import job_handlers  # noqa: F401
from app.services.jobs import run_once


def main() -> None:
    initialise_database()
    stopping = threading.Event()

    def stop(_signum, _frame) -> None:
        stopping.set()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    while not stopping.is_set():
        if not run_once():
            stopping.wait(settings.worker_poll_interval_seconds)


if __name__ == "__main__":
    main()
