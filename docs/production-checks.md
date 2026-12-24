# Recaps production checks

Use these checks with [the deployment guide](deployment.md). The Compose file on the VPS must match the release. The deployment workflow pulls images and uses the files already on the host.

## Before migration

- Set `RECAPS_DOMAIN`, `PUBLIC_WEB_ORIGIN=https://<domain>`, and `PUBLIC_API_ORIGIN=https://<domain>`. Keep the web image on the same origin. Leave `PUBLIC_WS_URL` empty for the same host or use a secure `wss://` endpoint.
- Production Compose sets `APP_ENV=prod` and `QUEUE_MODE=rq`. Supply the PostgreSQL URL with the actual database credentials and the same Redis URL for API, stream and worker. Set a private S3-compatible bucket with HTTPS, configure access from the workload, and allow the web origin for signed uploads. Confirm the storage readiness check and a round trip with a disposable recording.
- Set `SMTP_HOST` and `SMTP_FROM` with a real sender and enable STARTTLS. Verify both the activation and password reset links. Set `EXPOSE_DEV_TOKENS=false` and use a real ASR engine. Validate CPU, model availability, memory and latency on the deployment host.
- If enabled, verify the configured LLM, OAuth callback, Stripe price, webhook delivery, subscription cancellation and payment confirmation in staging before enabling paid access. Only use production keys in production.
- Back up the database and verify a restore before migration. Confirm object storage retention independently. Never commit secrets or real recordings.

## Automated deployment

Configure `DEPLOY_HOST`, `DEPLOY_USER`, and `DEPLOY_SSH_KEY` in GitHub Actions. Set **`DEPLOY_KNOWN_HOSTS`** to the OpenSSH known_hosts entry matching the deploy host, verified against the VPS provider console. An optional `DEPLOY_PATH` must be an absolute Unix path without spaces. Missing SSH connection settings skip deployment. A missing or mismatched host key stops deployment.

CI must pass before images are published. The production migration checks settings before upgrading. After Compose starts, CD checks certificate validity, `/readyz`, `/app`, `/login`, stream health and the running worker. Inspect the deployment job separately from the PR checks.

## Acceptance

Test guest capture, reopening a local file without a connection, BYOK consent and key removal on reload. Test account verification, recording, cloud upload, transfers between two browser profiles, conflicts, export, deletion and logout with disposable data. Check mobile keyboard navigation and desktop screen reader announcements. Check a denied microphone, an unavailable provider and a full storage quota. Never infer successful delivery of live mail, billing or a production deployment from mocks.

