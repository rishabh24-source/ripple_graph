import logging
import smtplib
from unittest.mock import MagicMock, patch

import httpx

from app.api import notifications as notifications_api
from app.config import Settings
from app.services.notification_service import (
    dispatch_all,
    send_discord,
    send_email,
    send_github_pr_comment,
    send_slack,
    send_webhook,
)


def sample_alert_data():
    return {
        "project_name": "TestRepo",
        "risk": {
            "score": 65.5,
            "level": "high",
            "merge_decision": "no-go",
            "affected_tests": ["test_api", "test_worker"],
        },
        "impact_summary": {
            "affected_entities": 5,
            "affected_files": 2,
            "direct_dependencies": 2,
            "transitive_dependencies": 3,
        },
    }


def test_notification_settings_load_from_env(monkeypatch):
    monkeypatch.setenv("SLACK_WEBHOOK_URL", "https://hooks.slack.com/services/T1/B1/SECRET_SLACK_TOKEN")
    monkeypatch.setenv("DISCORD_WEBHOOK_URL", "https://discord.com/api/webhooks/123/SECRET_DISCORD_TOKEN")
    monkeypatch.setenv("GENERIC_WEBHOOK_URL", "https://example.com/hook")
    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USER", "alerts@example.com")
    monkeypatch.setenv("SMTP_PASSWORD", "SUPER_SECRET_SMTP_PASS")
    monkeypatch.setenv("NOTIFICATION_RECIPIENTS", '["dev@example.com"]')
    monkeypatch.setenv("NOTIFICATION_TIMEOUT_SECONDS", "5.0")
    monkeypatch.setenv("NOTIFICATION_MAX_RETRIES", "2")

    loaded = Settings(_env_file=None)
    assert loaded.slack_webhook_url is not None
    assert loaded.slack_webhook_url.get_secret_value().endswith("SECRET_SLACK_TOKEN")
    assert loaded.discord_webhook_url is not None
    assert loaded.smtp_password is not None
    assert loaded.smtp_password.get_secret_value() == "SUPER_SECRET_SMTP_PASS"
    assert loaded.notification_recipients == ["dev@example.com"]
    assert loaded.notification_timeout_seconds == 5.0
    assert loaded.notification_max_retries == 2


def test_send_slack_skips_when_empty():
    res = send_slack("", sample_alert_data())
    assert res["status"] == "skipped"


def test_send_slack_success():
    with patch("httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client.__enter__.return_value = mock_client
        mock_resp = MagicMock(is_success=True, status_code=200)
        mock_client.post.return_value = mock_resp
        mock_client_cls.return_value = mock_client

        res = send_slack("https://hooks.slack.com/services/T/B/SECRET_SLACK_TOKEN", sample_alert_data())
        assert res["status"] == "sent"
        assert res["channel"] == "slack"
        assert mock_client.post.call_count == 1


def test_send_discord_success():
    with patch("httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client.__enter__.return_value = mock_client
        mock_resp = MagicMock(is_success=True, status_code=204)
        mock_client.post.return_value = mock_resp
        mock_client_cls.return_value = mock_client

        res = send_discord("https://discord.com/api/webhooks/123/SECRET_DISCORD_TOKEN", sample_alert_data())
        assert res["status"] == "sent"
        assert res["channel"] == "discord"


def test_send_webhook_success():
    with patch("httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client.__enter__.return_value = mock_client
        mock_resp = MagicMock(is_success=True, status_code=200)
        mock_client.post.return_value = mock_resp
        mock_client_cls.return_value = mock_client

        res = send_webhook("https://webhook.site/SECRET_WEBHOOK_TOKEN", sample_alert_data())
        assert res["status"] == "sent"


def test_send_email_disabled_when_no_smtp_host():
    res = send_email(["dev@company.com"], sample_alert_data(), smtp_host="")
    assert res["status"] == "skipped"
    assert res["reason"] == "SMTP host not configured"


def test_send_email_smtp_success():
    with patch("smtplib.SMTP") as mock_smtp_cls:
        server = MagicMock()
        mock_smtp_cls.return_value.__enter__.return_value = server

        res = send_email(
            ["dev@company.com"],
            sample_alert_data(),
            smtp_host="smtp.example.com",
            smtp_port=587,
            smtp_user="mailer@example.com",
            smtp_password="SUPER_SECRET_SMTP_PASS",
            from_email="alerts@example.com",
            use_tls=True,
        )
        assert res["status"] == "sent"
        server.starttls.assert_called_once()
        server.login.assert_called_once_with("mailer@example.com", "SUPER_SECRET_SMTP_PASS")
        server.sendmail.assert_called_once()


def test_send_email_auth_failure_does_not_retry_or_log_password(caplog):
    caplog.set_level(logging.WARNING)
    with patch("smtplib.SMTP") as mock_smtp_cls, patch("time.sleep") as mock_sleep:
        server = MagicMock()
        server.login.side_effect = smtplib.SMTPAuthenticationError(535, b"Invalid SUPER_SECRET_SMTP_PASS")
        mock_smtp_cls.return_value.__enter__.return_value = server

        res = send_email(
            ["dev@company.com"],
            sample_alert_data(),
            smtp_host="smtp.example.com",
            smtp_user="mailer@example.com",
            smtp_password="SUPER_SECRET_SMTP_PASS",
        )
        assert res["status"] == "error"
        assert res["error"] == "SMTPAuthenticationError"
        mock_sleep.assert_not_called()
        assert "SUPER_SECRET_SMTP_PASS" not in caplog.text


def test_webhook_retries_on_503_then_succeeds():
    with patch("httpx.Client") as mock_client_cls, patch("time.sleep") as mock_sleep:
        mock_client = MagicMock()
        mock_client.__enter__.return_value = mock_client
        mock_client.post.side_effect = [
            MagicMock(is_success=False, status_code=503),
            MagicMock(is_success=True, status_code=200),
        ]
        mock_client_cls.return_value = mock_client

        res = send_slack("https://hooks.slack.com/services/T/B/SECRET_SLACK_TOKEN", sample_alert_data())
        assert res["status"] == "sent"
        assert mock_client.post.call_count == 2
        assert mock_sleep.call_count == 1


def test_webhook_does_not_retry_on_400_and_never_logs_token(caplog):
    caplog.set_level(logging.WARNING)
    with patch("httpx.Client") as mock_client_cls, patch("time.sleep") as mock_sleep:
        mock_client = MagicMock()
        mock_client.__enter__.return_value = mock_client
        mock_client.post.return_value = MagicMock(is_success=False, status_code=400)
        mock_client_cls.return_value = mock_client

        res = send_discord("https://discord.com/api/webhooks/123/SECRET_DISCORD_TOKEN", sample_alert_data())
        assert res["status"] == "failed"
        assert res["status_code"] == 400
        assert mock_client.post.call_count == 1
        mock_sleep.assert_not_called()
        assert "SECRET_DISCORD_TOKEN" not in caplog.text


def test_webhook_timeout_retries_and_masks_token_in_logs(caplog):
    caplog.set_level(logging.WARNING)
    secret_url = "https://hooks.slack.com/services/T00/B00/SECRET_SLACK_TOKEN"
    with patch("httpx.Client") as mock_client_cls, patch("time.sleep") as mock_sleep:
        mock_client = MagicMock()
        mock_client.__enter__.return_value = mock_client
        mock_client.post.side_effect = httpx.ReadTimeout(f"Timed out posting to {secret_url}")
        mock_client_cls.return_value = mock_client

        res = send_slack(secret_url, sample_alert_data())
        assert res["status"] == "error"
        assert mock_client.post.call_count == 3  # 1 initial + 2 retries
        assert mock_sleep.call_count == 2
        assert "SECRET_SLACK_TOKEN" not in caplog.text
        assert "SECRET_SLACK_TOKEN" not in res["error"]


def test_ssrf_blocks_loopback_and_private_urls():
    for bad_url in (
        "http://127.0.0.1:8000/hook",
        "http://169.254.169.254/latest/meta-data",
        "http://localhost:9000/hook",
        "ftp://hooks.slack.com/services/T/B/X",
    ):
        res = send_webhook(bad_url, sample_alert_data())
        assert res["status"] == "error"


def test_missing_credentials_disable_only_missing_provider(monkeypatch):
    from app.services import notification_service

    monkeypatch.setattr(notification_service.settings, "slack_webhook_url", None)
    monkeypatch.setattr(notification_service.settings, "discord_webhook_url", None)
    monkeypatch.setattr(notification_service.settings, "generic_webhook_url", None)
    monkeypatch.setattr(notification_service.settings, "smtp_host", None)

    with patch("app.services.notification_service.httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client.__enter__.return_value = mock_client
        mock_client.post.return_value = MagicMock(is_success=True, status_code=204)
        mock_client_cls.return_value = mock_client

        res = dispatch_all(
            "TestProject",
            sample_alert_data(),
            overrides={
                "discord_webhook_url": "https://discord.com/api/webhooks/123/SECRET_DISCORD_TOKEN",
                "email_recipients": ["team@example.com"],
            },
        )
        assert res["discord"]["status"] == "sent"
        assert res["email"]["status"] == "skipped"
        assert "slack" not in res


def test_api_test_notification_endpoints_mask_tokens_and_succeed():
    channels = notifications_api.get_configured_channels()
    assert "slack_configured" in channels
    assert "discord_configured" in channels
    assert "email_configured" in channels
    assert "webhook_configured" in channels

    with patch(
        "app.services.notification_service._post_with_retry",
        return_value={"status": "sent", "channel": "slack", "status_code": 200},
    ) as mock_post:
        body = notifications_api.test_notification_channel(
            notifications_api.TestNotificationRequest(
                channel="slack",
                target="https://hooks.slack.com/services/T1/B1/SECRET_SLACK_TOKEN",
                project_name="Demo",
            )
        )
        assert body["result"]["status"] == "sent"
        assert "SECRET_SLACK_TOKEN" not in body["target"]
        assert mock_post.call_count == 1

    with (
        patch("app.api.notifications.get_project", return_value={"id": "p1", "name": "Demo"}),
        patch(
            "app.services.notification_service._post_with_retry",
            return_value={"status": "sent", "channel": "discord", "status_code": 204},
        ),
    ):
        dispatched = notifications_api.dispatch_project_alert(
            "p1",
            notifications_api.AlertDispatchRequest(
                analysis_result=sample_alert_data(),
                discord_webhook_url="https://discord.com/api/webhooks/1/SECRET_DISCORD_TOKEN",
            ),
        )
        assert dispatched["project_id"] == "p1"
        assert dispatched["dispatched_channels"]["discord"]["status"] == "sent"


def test_send_github_pr_comment_success():
    with patch("httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client.__enter__.return_value = mock_client
        mock_resp = MagicMock(is_success=True, status_code=201)
        mock_resp.json.return_value = {"html_url": "https://github.com/org/repo/pull/1#comment-1"}
        mock_client.post.return_value = mock_resp
        mock_client_cls.return_value = mock_client

        res = send_github_pr_comment("org/repo", 1, sample_alert_data(), github_token="ghp_FAKE_TOKEN")
        assert res["status"] == "sent"
        assert "comment_url" in res
