"""Standalone Watchdog monitoring daemon for Docker / Kubernetes deployments."""

from __future__ import annotations

import logging
import os
import signal
import sys
import time

import httpx

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [WATCHDOG] %(levelname)s %(message)s",
)
logger = logging.getLogger("ripplegraph.watchdog")

_STOP = False


def _handle_signal(_signum: int, _frame: object) -> None:
    global _STOP
    _STOP = True


def main() -> int:
    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    target_url = os.environ.get("WATCHDOG_TARGET_URL", "http://backend:8000/api/v1/watchdog/status")
    interval = float(os.environ.get("WATCHDOG_INTERVAL_SECONDS", "15"))
    logger.info("Watchdog started: polling %s every %.1fs", target_url, interval)

    while not _STOP:
        try:
            with httpx.Client(timeout=5.0) as client:
                resp = client.get(target_url)
            if resp.is_success:
                data = resp.json()
                status = data.get("status", "unknown")
                alerts = data.get("alerts", [])
                if status == "healthy":
                    logger.info("Status=healthy checks=%d", len(data.get("checks", [])))
                else:
                    logger.warning("Status=%s alerts=%s", status, alerts)
            else:
                logger.error("Watchdog probe HTTP %d", resp.status_code)
        except Exception as exc:
            logger.error("Watchdog probe failed: %s", exc)

        for _ in range(max(1, int(interval))):
            if _STOP:
                break
            time.sleep(1)

    logger.info("Watchdog stopped cleanly")
    return 0


if __name__ == "__main__":
    sys.exit(main())
