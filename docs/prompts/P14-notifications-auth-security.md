# P14 — Notifications, authentication and multi-user isolation
**Sources:** original P20 + P21. **Depends on:** P02 and P07.

## Notifications
- Write domain events (analysis completed/high risk/NO_GO, tests completed, suggestions ready, job failed) to an outbox in the same transaction as the result.
- Worker dispatcher evaluates per-user/project rules and sends via idempotent channel adapters with retry/backoff, dead-letter state and delivery history.
- Support in-app notifications + SSE/unread/read; signed HMAC webhooks with replay protection and SSRF-safe URL validation; Slack, SMTP and GitHub comment adapters. Add endpoint/rule CRUD, test-send and delivery history APIs; frontend bell, page, rule editor and webhook manager.
- Notification templates must not expose source code.

## Authentication and isolation
- Add registration/login/logout, Argon2id passwords, short-lived JWTs, rotating refresh cookies, revocation and hashed scoped API tokens; user/admin roles.
- Add project ownership and enforce ownership on every project/job/analysis/suggestion/test-run/notification route (other user receives 404). Generate an OpenAPI-derived route ownership test so new routes are covered.
- Add shared DB-backed rate limits, per-user/IP limits, quotas for projects/storage/concurrent jobs, retention/deletion job with dry-run and audit log.
- Add security headers, strict CORS, body limits, generic auth errors, login throttling, password policy and secret-safe logs.
- Require per-user provider/privacy acknowledgement before remote LLM use; support admin local-only enforcement.

## Tests / acceptance
Test exactly-once event delivery under job retry, webhook signatures/replay/SSRF/redirect handling, retry/dead-letter, rules, mock Slack/SMTP and notification UI. Test expired/tampered/revoked tokens, refresh reuse, all-route ownership matrix, distributed rate limits, quotas, retention cleanup (DB/files/vectors), audit logs, privacy acknowledgement and no secret leakage. Full suites pass; document security configuration and notification payloads.
