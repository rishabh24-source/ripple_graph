"""Multi-channel external notification service for Slack, Discord, Email, Webhooks, and GitHub PR comments."""

from __future__ import annotations

import email.mime.multipart
import email.mime.text
import ipaddress
import logging
import re
import smtplib
import time
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

_URL_RE = re.compile(r"https?://[^\s'\"]+")
_RETRYABLE_STATUS_CODES = frozenset({429, 500, 502, 503, 504})


def _mask_url(url: str) -> str:
    """Return scheme + host only so webhook paths/tokens are never logged."""
    try:
        parsed = urlsplit(url)
        if parsed.scheme and parsed.netloc:
            return f"{parsed.scheme}://{parsed.netloc}/***"
    except ValueError:
        pass
    return "<redacted-url>"


def _sanitize_error(exc: Exception) -> str:
    """Strip URLs and embedded credentials from exception messages before logging or returning."""
    raw = str(exc)
    cleaned = _URL_RE.sub(lambda m: _mask_url(m.group(0)), raw)
    return f"{type(exc).__name__}: {cleaned}" if cleaned else type(exc).__name__


def _validate_webhook_url(url: str) -> None:
    """Validate webhook URL format and block private/loopback/link-local IP literals (SSRF guard)."""
    cleaned = url.strip()
    if not cleaned or any(ch.isspace() or ord(ch) < 32 for ch in cleaned):
        raise ValueError("Invalid webhook URL")

    parsed = urlsplit(cleaned)
    allowed_schemes = {"https"} if settings.environment == "prod" else {"https", "http"}
    if parsed.scheme not in allowed_schemes:
        raise ValueError(f"Webhook URL scheme must be one of {sorted(allowed_schemes)}")

    if not parsed.hostname:
        raise ValueError("Webhook URL must include a hostname")

    if parsed.username is not None or parsed.password is not None:
        raise ValueError("Credentials must not be embedded in webhook URLs")

    hostname = parsed.hostname.lower()
    if hostname in {"localhost", "localhost.localdomain"}:
        raise ValueError("Webhook URL must not target localhost")

    try:
        addr = ipaddress.ip_address(hostname)
    except ValueError:
        addr = None

    if addr is not None:
        mapped = addr.ipv4_mapped if isinstance(addr, ipaddress.IPv6Address) else None
        effective = mapped or addr
        if not effective.is_global or effective.is_multicast:
            raise ValueError("Webhook URL must not target private or loopback IP addresses")


def _post_with_retry(
    channel: str,
    url: str,
    payload: dict[str, Any],
    headers: dict[str, str] | None = None,
) -> dict[str, Any]:
    """POST JSON payload with bounded retries, timeouts, and secret-safe logging."""
    try:
        _validate_webhook_url(url)
    except ValueError as exc:
        logger.warning("Notification %s rejected invalid target URL: %s", channel, exc)
        return {"status": "error", "channel": channel, "error": str(exc)}

    masked = _mask_url(url)
    max_attempts = 1 + settings.notification_max_retries
    timeout = settings.notification_timeout_seconds

    last_error = ""
    last_status: int | None = None

    for attempt in range(max_attempts):
        try:
            with httpx.Client(timeout=timeout) as client:
                resp = client.post(url, json=payload, headers=headers)
            last_status = resp.status_code

            if resp.is_success:
                return {"status": "sent", "channel": channel, "status_code": resp.status_code}

            if resp.status_code not in _RETRYABLE_STATUS_CODES or attempt == max_attempts - 1:
                logger.error(
                    "Notification %s to %s failed with HTTP %d",
                    channel,
                    masked,
                    resp.status_code,
                )
                return {
                    "status": "failed",
                    "channel": channel,
                    "status_code": resp.status_code,
                    "error": f"HTTP {resp.status_code}",
                }

            logger.warning(
                "Notification %s to %s returned HTTP %d (attempt %d/%d); retrying",
                channel,
                masked,
                resp.status_code,
                attempt + 1,
                max_attempts,
            )
        except httpx.TimeoutException as exc:
            last_error = _sanitize_error(exc)
            logger.warning(
                "Notification %s to %s timed out (attempt %d/%d): %s",
                channel,
                masked,
                attempt + 1,
                max_attempts,
                last_error,
            )
        except httpx.HTTPError as exc:
            last_error = _sanitize_error(exc)
            logger.warning(
                "Notification %s to %s transport error (attempt %d/%d): %s",
                channel,
                masked,
                attempt + 1,
                max_attempts,
                last_error,
            )

        if attempt < max_attempts - 1 and settings.notification_retry_backoff_seconds > 0:
            time.sleep(settings.notification_retry_backoff_seconds * (2**attempt))

    logger.error("Notification %s to %s exhausted retries: %s", channel, masked, last_error)
    result: dict[str, Any] = {
        "status": "error" if last_error else "failed",
        "channel": channel,
        "error": last_error or f"HTTP {last_status}",
    }
    if last_status is not None:
        result["status_code"] = last_status
    return result


def _format_risk_emoji(level: str) -> str:
    mapping = {
        "critical": "🚨 [CRITICAL RISK]",
        "high": "🛑 [HIGH RISK]",
        "medium": "⚠️ [MEDIUM RISK]",
        "low": "✅ [LOW RISK]",
        "none": "✅ [NO IMPACT]",
    }
    return mapping.get(level.lower(), "ℹ️ [IMPACT REPORT]")


def _discord_color_for_level(level: str) -> int:
    mapping = {
        "critical": 0xDC2626,
        "high": 0xEF4444,
        "medium": 0xF59E0B,
        "low": 0x10B981,
        "none": 0x22C55E,
    }
    return mapping.get(level.lower(), 0x3B82F6)


def send_slack(webhook_url: str, alert_data: dict[str, Any]) -> dict[str, Any]:
    """Send formatted Slack message with Block Kit."""
    if not webhook_url or not webhook_url.strip():
        return {"status": "skipped", "channel": "slack", "reason": "No webhook URL provided"}

    project_name = alert_data.get("project_name", "RippleGraph Project")
    risk = alert_data.get("risk", {})
    score = risk.get("score", 0)
    level = risk.get("level", "low")
    decision = risk.get("merge_decision", "review").upper()
    summary = alert_data.get("impact_summary", {})
    affected_tests = risk.get("affected_tests", [])

    tests_text = ", ".join(f"`{t}`" for t in affected_tests) if affected_tests else "_None detected_"

    payload = {
        "text": f"{_format_risk_emoji(level)} RippleGraph Impact Alert for *{project_name}*",
        "blocks": [
            {
                "type": "header",
                "text": {
                    "type": "plain_text",
                    "text": f"{_format_risk_emoji(level)} Pre-Merge Impact Analysis",
                    "emoji": True,
                },
            },
            {
                "type": "section",
                "fields": [
                    {"type": "mrkdwn", "text": f"*Repository:*\n{project_name}"},
                    {"type": "mrkdwn", "text": f"*Risk Score:*\n*{score}/100* ({level.upper()})"},
                    {"type": "mrkdwn", "text": f"*Decision Gate:*\n*{decision}*"},
                    {
                        "type": "mrkdwn",
                        "text": f"*Blast Radius:*\n{summary.get('affected_entities', 0)} callers in {summary.get('affected_files', 0)} files",
                    },
                ],
            },
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*Recommended Tests to Run:*\n{tests_text}",
                },
            },
            {
                "type": "context",
                "elements": [
                    {
                        "type": "mrkdwn",
                        "text": f"Generated by RippleGraph at {datetime.now(UTC).strftime('%Y-%m-%d %H:%M:%S UTC')}",
                    }
                ],
            },
        ],
    }

    return _post_with_retry("slack", webhook_url.strip(), payload)


def send_discord(webhook_url: str, alert_data: dict[str, Any]) -> dict[str, Any]:
    """Send Discord rich embed webhook."""
    if not webhook_url or not webhook_url.strip():
        return {"status": "skipped", "channel": "discord", "reason": "No webhook URL provided"}

    project_name = alert_data.get("project_name", "RippleGraph Project")
    risk = alert_data.get("risk", {})
    score = risk.get("score", 0)
    level = risk.get("level", "low")
    decision = risk.get("merge_decision", "review").upper()
    summary = alert_data.get("impact_summary", {})
    affected_tests = risk.get("affected_tests", [])

    tests_text = "\n".join(f"• `{t}`" for t in affected_tests) if affected_tests else "None"

    embed = {
        "title": f"RippleGraph Impact: {project_name}",
        "description": f"**Decision Gate: {decision}**\nPre-merge change analysis report.",
        "color": _discord_color_for_level(level),
        "fields": [
            {"name": "Risk Score", "value": f"**{score} / 100** ({level.upper()})", "inline": True},
            {
                "name": "Blast Radius",
                "value": f"{summary.get('affected_entities', 0)} callers ({summary.get('affected_files', 0)} files)",
                "inline": True,
            },
            {"name": "Recommended Tests", "value": tests_text, "inline": False},
        ],
        "footer": {"text": "RippleGraph Code Change Impact Prediction"},
        "timestamp": datetime.now(UTC).isoformat(),
    }

    payload = {"username": "RippleGraph Bot", "embeds": [embed]}
    return _post_with_retry("discord", webhook_url.strip(), payload)


def _validate_email_address(address: str) -> str:
    """Reject malformed addresses and CRLF header-injection attempts."""
    cleaned = address.strip()
    if not cleaned or "\r" in cleaned or "\n" in cleaned or "@" not in cleaned:
        raise ValueError("Invalid recipient email address")
    return cleaned


def send_email(
    recipients: list[str],
    alert_data: dict[str, Any],
    smtp_host: str | None = None,
    smtp_port: int | None = None,
    smtp_user: str | None = None,
    smtp_password: str | None = None,
    from_email: str | None = None,
    use_tls: bool | None = None,
) -> dict[str, Any]:
    """Send formatted HTML email alert with bounded retries and secret-safe logging."""
    if not recipients:
        return {"status": "skipped", "channel": "email", "reason": "No recipient email addresses"}

    host = (smtp_host if smtp_host is not None else settings.smtp_host) or ""
    host = host.strip()
    if not host:
        return {
            "status": "skipped",
            "channel": "email",
            "reason": "SMTP host not configured",
            "recipients": recipients,
        }

    try:
        validated_recipients = [_validate_email_address(r) for r in recipients]
        sender = _validate_email_address(from_email or settings.smtp_from_email)
    except ValueError as exc:
        logger.warning("Email notification rejected invalid address: %s", exc)
        return {"status": "error", "channel": "email", "error": str(exc)}

    port = smtp_port or settings.smtp_port
    user = smtp_user if smtp_user is not None else settings.smtp_user
    pwd = smtp_password if smtp_password is not None else (
        settings.smtp_password.get_secret_value() if settings.smtp_password else None
    )
    tls_enabled = settings.smtp_use_tls if use_tls is None else use_tls

    project_name = str(alert_data.get("project_name", "RippleGraph Project")).replace("\r", "").replace("\n", "")
    risk = alert_data.get("risk", {})
    score = risk.get("score", 0)
    level = str(risk.get("level", "low")).upper()
    decision = str(risk.get("merge_decision", "review")).upper()
    summary = alert_data.get("impact_summary", {})
    affected_tests = risk.get("affected_tests", [])

    tests_html = (
        "".join(f"<li style='margin-bottom:4px;'><code>{t}</code></li>" for t in affected_tests)
        if affected_tests
        else "<li>None</li>"
    )

    subject = f"[RippleGraph Alert] {level} Risk ({score}/100) on {project_name}"
    badge_bg = "#1c0000" if level in ("HIGH", "CRITICAL") else "#1c1300" if level == "MEDIUM" else "#052e16"
    badge_fg = "#ef4444" if level in ("HIGH", "CRITICAL") else "#f59e0b" if level == "MEDIUM" else "#10b981"

    html_content = f"""
    <!DOCTYPE html>
    <html>
    <head><meta charset="utf-8"></head>
    <body style="font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;background:#090d16;color:#e2e8f0;padding:24px;">
      <div style="max-width:580px;margin:0 auto;background:#0d1421;border:1px solid #1f2f45;border-radius:12px;padding:28px;">
        <h2 style="color:#60a5fa;margin-top:0;">RippleGraph Change Impact Alert</h2>
        <div style="padding:14px;border-radius:8px;background:{badge_bg};border:1px solid {badge_fg};margin-bottom:20px;">
          <h3 style="margin:0;color:{badge_fg};">{decision}: {level} Risk ({score}/100)</h3>
          <p style="margin:6px 0 0 0;font-size:13px;color:#94a3b8;">Repository: <strong>{project_name}</strong></p>
        </div>
        <table style="width:100%;border-collapse:collapse;margin-bottom:20px;font-size:14px;">
          <tr>
            <td style="padding:8px 0;color:#94a3b8;">Affected Callers:</td>
            <td style="padding:8px 0;font-weight:600;">{summary.get('affected_entities', 0)}</td>
          </tr>
          <tr>
            <td style="padding:8px 0;color:#94a3b8;">Affected Files:</td>
            <td style="padding:8px 0;font-weight:600;">{summary.get('affected_files', 0)}</td>
          </tr>
        </table>
        <h4 style="margin-bottom:8px;color:#cbd5e1;">Recommended Tests to Run:</h4>
        <ul style="color:#a5b4fc;padding-left:20px;">
          {tests_html}
        </ul>
        <hr style="border:none;border-top:1px solid #1e293b;margin:24px 0;">
        <p style="font-size:11px;color:#64748b;margin:0;">Generated automatically by RippleGraph Pre-Merge Change Impact Analysis.</p>
      </div>
    </body>
    </html>
    """

    msg = email.mime.multipart.MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = ", ".join(validated_recipients)
    msg.attach(email.mime.text.MIMEText(html_content, "html"))

    max_attempts = 1 + settings.notification_max_retries
    timeout = settings.notification_timeout_seconds
    last_error = ""

    for attempt in range(max_attempts):
        try:
            with smtplib.SMTP(host, port, timeout=timeout) as server:
                if tls_enabled:
                    server.starttls()
                if user and pwd:
                    server.login(user, pwd)
                server.sendmail(sender, validated_recipients, msg.as_string())
            return {"status": "sent", "channel": "email", "recipients": validated_recipients}
        except smtplib.SMTPAuthenticationError as exc:
            # Never retry or log raw auth payload/passwords
            logger.error("SMTP authentication failed for host %s:%d (%s)", host, port, type(exc).__name__)
            return {
                "status": "error",
                "channel": "email",
                "error": "SMTPAuthenticationError",
                "recipients": validated_recipients,
            }
        except (smtplib.SMTPException, TimeoutError, OSError) as exc:
            last_error = type(exc).__name__
            logger.warning(
                "SMTP delivery to %s:%d failed (attempt %d/%d): %s",
                host,
                port,
                attempt + 1,
                max_attempts,
                last_error,
            )
            if attempt < max_attempts - 1 and settings.notification_retry_backoff_seconds > 0:
                time.sleep(settings.notification_retry_backoff_seconds * (2**attempt))

    logger.error("SMTP delivery to %s:%d exhausted retries: %s", host, port, last_error)
    return {
        "status": "error",
        "channel": "email",
        "error": last_error,
        "recipients": validated_recipients,
    }


def send_webhook(webhook_url: str, alert_data: dict[str, Any]) -> dict[str, Any]:
    """Send generic webhook event."""
    if not webhook_url or not webhook_url.strip():
        return {"status": "skipped", "channel": "webhook", "reason": "No webhook URL provided"}

    payload = {
        "event": "change_impact_analyzed",
        "timestamp": datetime.now(UTC).isoformat(),
        "data": alert_data,
    }
    return _post_with_retry("webhook", webhook_url.strip(), payload)


def format_github_pr_comment(
    project_name: str,
    analysis_result: dict[str, Any],
    dashboard_url: str | None = None,
) -> str:
    """Format a deterministic GitHub PR markdown comment from an impact analysis result."""
    risk = analysis_result.get("risk", {})
    score = risk.get("score", 0)
    level = str(risk.get("level", "low")).upper()
    decision = str(risk.get("merge_decision", "review")).upper()
    summary = analysis_result.get("impact_summary", {})
    affected_entities = summary.get("affected_entities", 0)
    affected_files = summary.get("affected_files", 0)
    affected_tests = risk.get("affected_tests", [])

    gate_icon = "🛑" if level in ("HIGH", "CRITICAL") else "⚠️" if level == "MEDIUM" else "✅"
    tests_inline = ", ".join(affected_tests) if affected_tests else "None detected"
    tests_list = "\n".join(f"- `{t}`" for t in affected_tests) if affected_tests else "_None detected_"
    dash_link = (dashboard_url or settings.dashboard_url or "").strip()
    dash_line = (
        f"(View full visual tree on [RippleGraph Dashboard]({dash_link}))"
        if dash_link
        else "(View full visual tree on RippleGraph Dashboard)"
    )

    return f"""<!-- ripplegraph-pr-comment -->
{gate_icon} **RippleGraph Pre-Merge Gate: {level} RISK ({score}/100)**
Blast Radius: {affected_entities} symbols across {affected_files} files.
Recommended Tests: {tests_inline}
{dash_line}

<details>
<summary>Impact Breakdown for <code>{project_name}</code></summary>

| Metric | Result |
|---|---|
| **Decision Gate** | **{decision}** |
| **Risk Score** | **{score} / 100** ({level}) |
| **Affected Entities** | **{affected_entities}** symbols |
| **Files Impacted** | **{affected_files}** files |

#### 🧪 Recommended Tests to Run:
{tests_list}

> _Note: Risk score reflects static blast radius and test coverage, not a confirmed bug._
</details>
"""


def send_github_pr_comment(
    repo_full_name: str,
    pr_number: int,
    alert_data: dict[str, Any],
    github_token: str | None = None,
) -> dict[str, Any]:
    """Post an automated markdown impact table comment directly on a GitHub Pull Request."""
    token = github_token or (settings.github_token.get_secret_value() if settings.github_token else None)
    if not token or not token.strip():
        return {"status": "skipped", "channel": "github", "reason": "No GITHUB_TOKEN configured"}

    project_name = alert_data.get("project_name", repo_full_name)
    comment_body = format_github_pr_comment(project_name, alert_data)

    url = f"https://api.github.com/repos/{repo_full_name}/issues/{pr_number}/comments"
    headers = {
        "Authorization": f"Bearer {token.strip()}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }

    try:
        with httpx.Client(timeout=settings.notification_timeout_seconds) as client:
            resp = client.post(url, headers=headers, json={"body": comment_body})
            if resp.is_success:
                return {"status": "sent", "channel": "github", "comment_url": resp.json().get("html_url")}
            logger.error("GitHub PR comment failed for %s#%d with HTTP %d", repo_full_name, pr_number, resp.status_code)
            return {"status": "failed", "channel": "github", "status_code": resp.status_code, "error": f"HTTP {resp.status_code}"}
    except httpx.HTTPError as exc:
        err = _sanitize_error(exc)
        logger.error("GitHub PR comment error for %s#%d: %s", repo_full_name, pr_number, err)
        return {"status": "error", "channel": "github", "error": err}


def dispatch_all(
    project_name: str,
    analysis_result: dict[str, Any],
    overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Broadcast alert across all configured channels; missing credentials skip only that provider."""
    overrides = overrides or {}
    alert_data = {
        "project_name": project_name,
        "risk": analysis_result.get("risk", {}),
        "impact_summary": analysis_result.get("impact_summary", {}),
        "change_summary": analysis_result.get("change_summary", {}),
        "changed_files": analysis_result.get("changed_files", []),
        "affected_files": analysis_result.get("affected_files", []),
    }

    results: dict[str, Any] = {}

    slack_url = overrides.get("slack_webhook_url") or (
        settings.slack_webhook_url.get_secret_value() if settings.slack_webhook_url else None
    )
    if slack_url:
        results["slack"] = send_slack(slack_url, alert_data)

    discord_url = overrides.get("discord_webhook_url") or (
        settings.discord_webhook_url.get_secret_value() if settings.discord_webhook_url else None
    )
    if discord_url:
        results["discord"] = send_discord(discord_url, alert_data)

    recipients = overrides.get("email_recipients") or settings.notification_recipients
    if recipients:
        results["email"] = send_email(recipients, alert_data)

    webhook_url = overrides.get("generic_webhook_url") or settings.generic_webhook_url
    if webhook_url:
        results["webhook"] = send_webhook(webhook_url, alert_data)

    github_repo = overrides.get("github_repo")
    github_pr = overrides.get("github_pr")
    if github_repo and github_pr:
        results["github"] = send_github_pr_comment(github_repo, int(github_pr), alert_data)

    return results
