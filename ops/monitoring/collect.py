"""Collect bounded, non-identifying operational signals on an origin host."""

import argparse
import datetime as dt
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

METHODS = {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"}
LOKI = "http://127.0.0.1:13100/loki/api/v1/push"
AUDIT_WINDOW_SECONDS = 600
ANSI_CONTROL = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")


def run(compose, *args):
    return subprocess.run(
        ["docker", "compose", "--ansi", "never", *compose, *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        check=True,
        timeout=12,
        text=True,
        encoding="utf-8",
        errors="replace",
    ).stdout


def verified_backup(path, now):
    stamp, filename, digest = path.read_text(encoding="ascii").strip().split()
    if not filename.endswith(".age") or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("Invalid verified backup receipt")
    timestamp = dt.datetime.strptime(stamp, "%Y%m%dT%H%M%SZ").replace(
        tzinfo=dt.timezone.utc
    ).timestamp()
    if timestamp > now:
        raise ValueError("Backup timestamp is in the future")
    return timestamp


def cloud_cost(path, now):
    receipt = json.loads(path.read_text(encoding="ascii"))
    spent, cap, measured = (receipt[key] for key in ("spent_sgd", "cap_sgd", "timestamp"))
    if any(type(value) not in (float, int) or not math.isfinite(value)
           for value in (spent, cap, measured)):
        raise ValueError("Invalid cloud cost receipt")
    if spent < 0 or cap <= 0 or not 0 < measured <= now:
        raise ValueError("Invalid cloud cost bounds")
    return spent, cap, measured


def audit_entry(line, since, now):
    try:
        entry = json.loads(ANSI_CONTROL.sub("", line))
        if not isinstance(entry, dict) or entry.get("event") != "http_request":
            return None
        request_id = entry["request_id"]
        method = entry["method"]
        status = entry["status"]
        latency = entry["latency_ms"]
        if not isinstance(request_id, str) or not re.fullmatch(r"[0-9a-f]{32}", request_id):
            return None
        if not isinstance(method, str) or method not in METHODS:
            return None
        if type(status) is not int or not 100 <= status <= 599:
            return None
        if type(latency) is not int or not 0 <= latency <= 86_400_000:
            return None
        timestamp = dt.datetime.fromisoformat(entry["timestamp"])
        if timestamp.tzinfo is None:
            return None
        delta = timestamp - dt.datetime(1970, 1, 1, tzinfo=dt.timezone.utc)
        nanoseconds = (delta.days * 86400 + delta.seconds) * 10**9 + delta.microseconds * 1000
        if not since < nanoseconds <= now:
            return None
        return nanoseconds, json.dumps({
            "request_id": request_id,
            "method": method,
            "status": status,
            "latency_ms": latency,
        }, separators=(",", ":"))
    except (ValueError, TypeError, KeyError, OverflowError):
        return None


def recent_throttles(entries):
    return sum(json.loads(line)["status"] == 429 for _, line in entries)


def push_audit(compose, signals):
    now = time.time_ns()
    minimum = now - AUDIT_WINDOW_SECONDS * 10**9
    cursor = signals / ".audit-cursor"
    since = max(minimum, int(cursor.read_text(encoding="ascii"))) if cursor.exists() else minimum
    if since > now:
        raise ValueError("Audit cursor is ahead of the clock")
    logs = run(
        compose, "logs", "--no-color", "--no-log-prefix",
        "--since", f"{AUDIT_WINDOW_SECONDS}s", "--tail", "2000", "api",
    )
    recent = sorted(filter(None, (audit_entry(line, minimum, now) for line in logs.splitlines())))
    throttled = recent_throttles(recent)
    entries = [(stamp, line) for stamp, line in recent if stamp > since]
    if not entries:
        return throttled
    body = json.dumps({"streams": [{
        "stream": {"service": "recaps-api"},
        "values": [[str(stamp), line] for stamp, line in entries],
    }]}).encode()
    request = urllib.request.Request(LOKI, body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=5) as result:
        if result.status != 204:
            raise ValueError("Loki rejected audit entries")
    atomic_write(cursor, f"{entries[-1][0]}\n", 0o600)
    return throttled


def atomic_write(path, text, mode):
    fd, name = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="ascii", newline="\n") as writing:
            os.chmod(name, mode)
            writing.write(text)
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def collect(args):
    now = int(time.time())
    gauges = {
        "recaps_collector_timestamp_seconds": now,
        "recaps_disk_available_bytes": min(shutil.disk_usage(p).free for p in args.disk),
    }
    try:
        run(
            args.compose, "exec", "-T", "api", "python", "-c",
            "import json, urllib.request as u; "
            "raise SystemExit(json.load(u.urlopen("
            "'http://127.0.0.1:8000/readyz', timeout=6))['status'] != 'ok')",
        )
        gauges["recaps_origin_ready"] = 1
    except subprocess.SubprocessError:
        gauges["recaps_origin_ready"] = 0
    try:
        queue = json.loads(run(args.compose, "exec", "-T", "api", "python", "-m", "app.ops_queue"))
        gauges["recaps_rq_depth"] = queue["depth"]
        gauges["recaps_rq_workers"] = queue["workers"]
    except (subprocess.SubprocessError, KeyError, ValueError):
        pass  # Missing series is an alert condition.
    try:
        gauges["recaps_backup_verified_timestamp_seconds"] = verified_backup(args.backup, now)
    except (OSError, ValueError):
        pass
    try:
        spent, cap, measured = cloud_cost(args.cost, now)
        gauges.update(recaps_cloud_spent_sgd=spent, recaps_cloud_cap_sgd=cap,
                      recaps_cloud_timestamp_seconds=measured)
    except (OSError, KeyError, TypeError, ValueError):
        pass
    try:
        gauges["recaps_api_recent_429"] = push_audit(args.compose, args.signals)
        gauges["recaps_audit_push_ok"] = 1
    except (OSError, subprocess.SubprocessError, ValueError):
        gauges["recaps_audit_push_ok"] = 0
    atomic_write(args.signals / "recaps.prom",
                 "".join(f"{key} {value}\n" for key, value in gauges.items()), 0o644)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--signals", type=Path, required=True)
    parser.add_argument("--disk", action="append", required=True)
    parser.add_argument("--backup", type=Path, required=True)
    parser.add_argument("--cost", type=Path, required=True)
    parser.add_argument("compose", nargs=argparse.REMAINDER, help="Compose arguments after --")
    args = parser.parse_args()
    if args.compose[:1] == ["--"]:
        args.compose.pop(0)
    collect(args)


if __name__ == "__main__":
    main()
