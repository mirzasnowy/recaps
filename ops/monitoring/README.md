# Private Recaps monitoring

Prometheus stores operational signals for up to 48 hours and targets a
512 MB retention budget. Loki retains allowlisted HTTP audit events for
48 hours. Grafana provides an operations dashboard and delivers firing and
resolved alerts through the authenticated operator SMTP relay.

## Operator wiring

1. Choose a dedicated private Compose project for monitoring. Create a
   0755 host signal directory, normally `/var/lib/recaps-monitoring`.
   Keep the monitor configuration and secrets outside Git. Set the
   variables required by `docker-compose.monitoring.yml` using a private
   env file. Give container UID 472 read access to the secret files via
   ACL. Generate a unique Grafana password and encryption key.
2. Start the monitoring project through Compose. Only ports 13000 and
   13100 bind on host loopback. Keep those ports out of DNS, Caddy and
   provider ingress rules. Verify host ingress or use Docker Engine 28+
   to prevent access to loopback-published ports from the same L2 network.
   Use an operator SSH tunnel to Grafana. Dashboard and local alert
   evaluation work with the base file. When the approved relay and inbox
   are available, add `-f docker-compose.monitoring.email.yml` after
   `-f docker-compose.monitoring.yml` and set the private SMTP variables.
   Use a relay that supports authenticated STARTTLS and a trusted CA.
3. Install the timer and service from this directory on the origin.
   Update its working directory, Compose arguments, Docker data path and
   receipt paths to reflect the actual deployment. The unit invokes Docker
   from the host and should be managed by the infrastructure operator.
   Use service state and Grafana alert state to verify that collection
   runs after the SSH session closes and after a reboot.
4. Supply a verified backup receipt from the dual-target readback.
   The collector accepts the `last-success` format from
   `scripts/backup-offsite.sh`. Upload-only writes `last-upload`; that
   receipt is insufficient for a healthy backup signal. Point the cost
   argument at a private, atomically refreshed provider cost receipt with
   numeric `spent_sgd`, `cap_sgd`, and `timestamp` in epoch seconds.
   Use the current billing period and the operator-approved SGD cap.
   Missing and stale receipts alert. They never report zero cost.
5. In Grafana, open **Recaps operations**. Get the server-generated
   `X-Request-ID` from an API response, set **Request ID**, and verify
   that the matching record shows only method, status and latency.
   Investigate `recaps_audit_push_ok` and the service state on missing
   entries. The reader checks the most recent ten minutes and caps a
   collection at 2,000 API log lines. This is short-term operational
   correlation with bounded coverage.
6. Check alert and recovery delivery for disk, RQ, verified backup,
   provider cost and origin. Keep the independent Tencent DNS/TLS
   readiness probe active after the domain routes to the release. Set
   `RECAPS_ORIGIN_HOST=recaps.id` in its private service environment to
   check DNS, TLS and readiness for both public names. A
   single-host Grafana stack cannot report a full origin outage by itself.

Before marking the monitoring gate complete, record the release SHA,
image digests, active systemd timer, SMTP inbox evidence, and a Grafana
request ID lookup.
