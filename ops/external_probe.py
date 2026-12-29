"""External Recaps probe. Store only codes and transitions in a private inbox."""

import argparse
import datetime
import hmac
import http.client
import json
import os
import re
import socket
import ssl
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

HOST = "staging.recaps.id"
PRODUCTION_HOSTS = ("recaps.id", "www.recaps.id")
ISSUES = {
    "origin",
    "dns",
    "tls",
    "disk",
    "ram",
    "backup_failed",
    "backup_stale",
    "worker",
    "backlog",
    "http_5xx",
    "ai_budget",
    "telemetry_stale",
}


def probe(address, host=HOST):
    try:
        if address not in socket.gethostbyname_ex(host)[2]:
            return {"dns"}
    except OSError:
        return {"dns"}
    context = ssl.create_default_context()
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    return _probe_https(address, 443, host, context)


def probe_origin(address, primary_host):
    if primary_host == HOST:
        return probe(address, HOST)
    if primary_host != PRODUCTION_HOSTS[0]:
        raise ValueError("Choose an approved Recaps origin")
    findings = set()
    for host in PRODUCTION_HOSTS:
        findings.update(probe(address, host))
    return findings


def probe_private(port: int, host: str, ca_file: Path) -> set[str]:
    """Probe a private origin through a loopback-only SSH forwarding endpoint."""
    if not 1024 <= port <= 65535 or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}\.test", host):
        raise ValueError("Use a non-privileged forwarding port and a .test hostname")
    context = ssl.create_default_context(cafile=str(ca_file))
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    return _probe_https("127.0.0.1", port, host, context)


def _probe_https(address: str, port: int, host: str, context: ssl.SSLContext) -> set[str]:
    issues = set()
    try:
        with socket.create_connection((address, port), timeout=6) as conn:
            with context.wrap_socket(conn, server_hostname=host) as tls:
                expiry = ssl.cert_time_to_seconds(tls.getpeercert()["notAfter"])
                if expiry - time.time() < 14 * 86400:
                    issues.add("tls")
                tls.sendall(
                    f"GET /readyz HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n".encode()
                )
                reply = http.client.HTTPResponse(tls)
                reply.begin()
                if (
                    reply.status != 200
                    or json.loads(reply.read(1024)).get("status") != "ok"
                ):
                    issues.add("origin")
    except ssl.SSLError:
        issues.add("tls")
    except (OSError, ValueError, AttributeError, http.client.HTTPException):
        issues.add("origin")
    return issues


def thresholds(stats):
    checks = {
        "disk": stats["disk_free_gb"] < 5,
        "ram": stats["memory_free_mb"] < 200,
        "backup_failed": not stats["backup_ok"],
        "backup_stale": stats["backup_age_h"] > 27,
        "worker": not stats["worker_ok"],
        "backlog": stats["queue"] > 5,
        "http_5xx": stats["server_errors_5m"] >= 5,
        "ai_budget": stats["budget_pct"] >= 80,
    }
    return {k for k, v in checks.items() if v}


def update(root, issues, enabled, test=False):
    if not issues <= ISSUES:
        raise ValueError("Unexpected code")
    state = root / "state.json"
    last = json.loads(state.read_text()) if state.exists() else {}
    previous = set(last.get("issues", []))
    now = datetime.datetime.now(datetime.UTC).isoformat()
    with (root / "inbox.jsonl").open("a", encoding="utf8") as inbox:
        for code in sorted(issues ^ previous):
            record = {
                "time": now,
                "code": code,
                "test": test,
                "status": "alarm" if code in issues else "recovered",
            }
            inbox.write(json.dumps(record) + "\n")
            print(json.dumps(record))
    for name, data in (
        ("state", {"issues": sorted(issues)}),
        (
            "status",
            {
                "checked": now,
                "status": "maintenance"
                if not enabled
                else "degraded"
                if issues
                else "operational",
            },
        ),
    ):
        temp = root / (name + ".tmp")
        temp.write_text(json.dumps(data))
        temp.replace(root / (name + ".json"))


def serve(root):
    # Bind only to loopback behind a dedicated encrypted tunnel, never to the WAN.
    token = os.environ["RECAPS_INBOX_TOKEN"]
    if len(token) < 32:
        raise ValueError("Missing bearer credential")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def setup(self):
            super().setup()
            self.connection.settimeout(4)

        def do_POST(self):
            auth = self.headers.get("Authorization", "").encode()
            if self.path != "/grafana" or not hmac.compare_digest(
                auth, ("Bearer " + token).encode()
            ):
                return self.send_error(403)
            try:
                n = int(self.headers.get("Content-Length", 0))
                if not 0 < n <= 32768 or "Transfer-Encoding" in self.headers:
                    return self.send_error(413)
                alerts = json.loads(self.rfile.read(n))["alerts"]
                if not isinstance(alerts, list) or not 1 <= len(alerts) <= 32:
                    raise ValueError
                rows = []
                for event in alerts:
                    code = event["labels"]["recaps_code"]
                    if code not in ISSUES:
                        raise ValueError
                    status = {"firing": "alarm", "resolved": "recovered"}[
                        event["status"]
                    ]
                    rows.append(
                        json.dumps(
                            {
                                "code": code,
                                "status": status,
                                "test": event["labels"].get("drill") == "true",
                                "time": datetime.datetime.now(datetime.UTC).isoformat(),
                            }
                        )
                    )
            except (ValueError, KeyError, TypeError, RecursionError):
                return self.send_error(400)
            with (root / "grafana.jsonl").open("a", encoding="utf8") as f:
                f.write("\n".join(rows) + "\n")
            self.send_response(204)
            self.end_headers()

    HTTPServer(("127.0.0.1", 18765), Handler).serve_forever()


def drill(root):
    good = {
        "disk_free_gb": 10,
        "memory_free_mb": 900,
        "backup_ok": True,
        "backup_age_h": 10,
        "worker_ok": True,
        "queue": 0,
        "server_errors_5m": 0,
        "budget_pct": 0,
    }
    bad = {
        "disk_free_gb": 1,
        "memory_free_mb": 50,
        "backup_ok": False,
        "backup_age_h": 28,
        "worker_ok": False,
        "queue": 7,
        "server_errors_5m": 6,
        "budget_pct": 85,
    }
    update(
        root, thresholds(bad) | {"dns", "tls", "origin", "telemetry_stale"}, True, True
    )
    update(root, thresholds(good), True, True)
    rows = [
        json.loads(line) for line in (root / "inbox.jsonl").read_text().splitlines()
    ]
    for status in ("alarm", "recovered"):
        if {r["code"] for r in rows if r["status"] == status} != ISSUES:
            raise RuntimeError("Incomplete alert drill")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--serve", action="store_true")
    parser.add_argument("--drill", action="store_true")
    parser.add_argument("--root", type=Path, default=Path("/var/lib/recaps-probe"))
    args = parser.parse_args()
    os.umask(0o077)
    if args.serve:
        serve(args.root)
    elif args.drill:
        target = args.root / "drills"
        target.mkdir(parents=True, exist_ok=True)
        drill(target)
    else:
        address = os.getenv("RECAPS_ORIGIN_IP")
        primary_host = os.getenv("RECAPS_ORIGIN_HOST", HOST)
        findings = probe_origin(address, primary_host) if address else set()
        stats_path = args.root / "origin.json"
        if address:
            try:
                if time.time() - stats_path.stat().st_mtime > 600:
                    findings.add("telemetry_stale")
                else:
                    findings |= thresholds(json.loads(stats_path.read_text()))
            except (OSError, ValueError, KeyError, TypeError):
                findings.add("telemetry_stale")
        update(args.root, findings, bool(address))
