# Recaps production checks

Track [beta release evidence](legacy/checklist.md) and use the [current runbook](legacy/runbook.md). The original single-host deployment guide is historical.

## Before migration

- Set `RECAPS_DOMAIN`, `PUBLIC_WEB_ORIGIN=https://<domain>`, and `PUBLIC_API_ORIGIN=https://<domain>`. Keep the web image on the same origin. Leave `PUBLIC_WS_URL` empty for the same host or use a secure `wss://` endpoint.
- Production Compose sets `APP_ENV=prod` and `QUEUE_MODE=rq`. Supply the PostgreSQL URL with the actual database credentials and the same Redis URL for API, stream and worker. Set a private S3-compatible bucket with HTTPS, configure access from the workload, and allow the web origin for signed uploads. Confirm the storage readiness check and a round trip with a disposable recording.
- Set `SMTP_HOST` and `SMTP_FROM` with a real sender and enable STARTTLS. Verify both the activation and password reset links. Set `EXPOSE_DEV_TOKENS=false` and use a real ASR engine. Validate CPU, model availability, memory and latency on the deployment host.
- If enabled, verify the configured LLM, OAuth callback, Stripe price, webhook delivery, subscription cancellation and payment confirmation in staging before enabling paid access. Only use production keys in production.
- Back up the database and verify a restore before migration. Confirm object storage retention independently. Never commit secrets or real recordings.

## Release boundary

The PR runs CI. On main or a version tag, publishing multi-platform images requires successful verification and an explicit RECAPS_PUBLISH_IMAGES repository variable set to true. Keep it disabled until approval. The release workflow does not access an origin over SSH. Never use the old small-host overlay for the Oracle origin.

Before enabling deployment, verify the same SHA for configuration and images, lock the deployment, validate an encrypted off-host backup before migration, and exercise recovery in staging. Test readiness, TLS, web, API, stream and a real worker job. See [B07 and B13](legacy/blockers.md).

## Acceptance

Test guest capture, reopening a local file without a connection, BYOK consent and key removal on reload. Test account verification, recording, cloud upload, transfers between two browser profiles, conflicts, export, deletion and logout with disposable data. Check mobile keyboard navigation and desktop screen reader announcements. Check a denied microphone, an unavailable provider and a full storage quota. Never infer successful delivery of live mail, billing or a production deployment from mocks.
