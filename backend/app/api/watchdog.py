"""Watchdog monitoring endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.services.watchdog import run_watchdog_check

router = APIRouter(prefix="/api/v1/watchdog", tags=["Watchdog"])


class WatchdogCheckItem(BaseModel):
    name: str
    status: str
    detail: str
    counts: dict[str, int] | None = None


class WatchdogStatusResponse(BaseModel):
    service: str
    status: str = Field(examples=["healthy"])
    checked_at: str
    checks: list[WatchdogCheckItem]
    alerts: list[str]
    telemetry: dict[str, Any]


@router.get("/status", response_model=WatchdogStatusResponse)
def watchdog_status():
    """Return live Watchdog health, worker queue, storage, and telemetry SLO status."""
    return run_watchdog_check()


@router.post("/check", response_model=WatchdogStatusResponse)
def trigger_watchdog_check():
    """Run an on-demand Watchdog sweep across backend subsystems."""
    return run_watchdog_check()
