"""Unified LLM client supporting Google Gemini REST API with secret redaction and safe fallbacks."""

from __future__ import annotations

import json
import re
from typing import Any

import httpx

from app.config import settings

DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"

# Patterns for basic credential redaction before sending code snippets to remote LLMs.
_SECRET_PATTERNS = (
    re.compile(r"(?i)(api[_-]?key|secret|token|password|passwd|pwd)\s*=\s*['\"][^'\"]+['\"]"),
    re.compile(r"AIza[0-9A-Za-z\-_]{30,}"),
    re.compile(r"sk-[0-9A-Za-z]{20,}"),
    re.compile(r"ghp_[0-9A-Za-z]{20,}"),
)


def redact_secrets(text: str) -> str:
    """Scrub common secret patterns so credentials never leave the local host."""
    cleaned = text
    for pattern in _SECRET_PATTERNS:
        cleaned = pattern.sub("[REDACTED]", cleaned)
    return cleaned


def is_llm_configured() -> bool:
    """Return True when an LLM API key is configured."""
    if settings.llm_api_key is None:
        return False
    return bool(settings.llm_api_key.get_secret_value().strip())


def get_llm_status() -> dict[str, Any]:
    """Return non-sensitive LLM configuration status."""
    model = settings.llm_model or DEFAULT_GEMINI_MODEL
    provider = settings.llm_provider or "gemini"
    return {
        "configured": is_llm_configured(),
        "provider": provider,
        "model": model,
    }


def _extract_json_block(raw: str) -> dict[str, Any]:
    """Parse JSON even if wrapped in markdown code fences."""
    text = raw.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    return json.loads(text)


def call_gemini_json(
    system_prompt: str,
    user_prompt: str,
    timeout_seconds: int | None = None,
) -> dict[str, Any] | None:
    """
    Call Google Gemini generateContent and parse a JSON response.
    Returns None if not configured or on any transient/API failure so callers can fall back cleanly.
    """
    if not is_llm_configured():
        return None

    api_key = settings.llm_api_key.get_secret_value().strip()  # type: ignore[union-attr]
    model = (settings.llm_model or DEFAULT_GEMINI_MODEL).strip()
    base = str(settings.llm_base_url or "https://generativelanguage.googleapis.com/v1beta").rstrip("/")
    url = f"{base}/models/{model}:generateContent"

    safe_user_prompt = redact_secrets(user_prompt)

    payload = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": safe_user_prompt}]}],
        "generationConfig": {
            "temperature": 0.2,
            "responseMimeType": "application/json",
        },
    }

    timeout = float(timeout_seconds or settings.llm_timeout_seconds)

    try:
        with httpx.Client(timeout=timeout) as client:
            response = client.post(
                url,
                params={"key": api_key},
                headers={"Content-Type": "application/json"},
                json=payload,
            )
            if not response.is_success:
                return None
            data = response.json()
            candidates = data.get("candidates") or []
            if not candidates:
                return None
            parts = (candidates[0].get("content") or {}).get("parts") or []
            if not parts:
                return None
            text = parts[0].get("text", "")
            if not text:
                return None
            parsed = _extract_json_block(text)
            if isinstance(parsed, dict):
                return parsed
            return None
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return None
