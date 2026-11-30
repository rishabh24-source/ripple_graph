# P20 - Notifications

**Depends on:** P09, P02. **Goal:** reliable alerts when analyses/test runs complete or risk is high.

## Requirements
1. Domain events: `analysis.completed`, `analysis.high_risk`, `analysis.no_go`, `tests.completed`,
   `suggestions.ready`, `job.failed`. Written to an `events` outbox table in the SAME transaction as
   the originating result.
2. Dispatcher (a job type run by the worker): reads pending events, evaluates `notification_rules`
   (per project/user: conditions on gate, breaks count, risk score, event type; channels), fans out
   to channel adapters behind one interface with per-(event, channel) idempotency keys, retry with
   exponential backoff, dead-letter status, delivery log.
3. Channels: in-app (`notifications` table + SSE `GET /notifications/stream` + unread count +
   mark read), signed webhooks (HMAC-SHA256 header with timestamp, replay window; per-endpoint
   secret; SSRF-guarded URL validation reusing `validate_git_url` logic; allow-list option),
   Slack incoming webhook, SMTP email (templated HTML+text), GitHub PR comment (reusing P19 logic).
4. Management API: CRUD for webhook endpoints (secrets shown once), rules, test-send; delivery
   history endpoint.
5. Frontend: bell icon with unread badge, notifications page, rule editor, webhook manager with a
   "send test" button and delivery log.
6. Templates avoid leaking source code; include links back to the analysis.

## Tests
One high-risk analysis -> exactly one in-app notification and one signed webhook even when the job
is retried; signature verifies / fails with wrong secret / fails outside replay window; failing
endpoint retries N times then dead-letters; rule `breaks>0` does not fire on a clean analysis;
SSRF guard blocks private IPs and redirects to private IPs; Slack/SMTP adapters against local mock
servers (aiosmtpd for SMTP); Playwright: bell badge increments after an analysis.

## Acceptance
Full suites and e2e green; `docs/NOTIFICATIONS.md` documents events, payload schemas, signature
verification snippet.
