"""Bounded Tencent → OCI Notifications publisher. No payload or credential logging."""

import base64
import datetime
import email.utils
import fcntl
import hashlib
import http.client
import json
import os
import re
import time
from pathlib import Path


def publish(config, key, subject, body):
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding

    host = config["host"]
    topic = config["topic"]
    if not re.fullmatch(r"[a-z0-9.-]+\.ap-singapore-1\.oci\.oraclecloud\.com", host):
        raise ValueError("Invalid endpoint")
    path = "/20181201/topics/" + topic + "/messages"
    data = json.dumps({"title": subject, "body": body}).encode()
    headers = {
        "host": host,
        "date": email.utils.formatdate(usegmt=True),
        "content-type": "application/json",
        "content-length": str(len(data)),
        "x-content-sha256": base64.b64encode(hashlib.sha256(data).digest()).decode(),
    }
    names = "(request-target) " + " ".join(headers)
    signed = "\n".join(
        [f"(request-target): post {path}", *(f"{k}: {v}" for k, v in headers.items())]
    )
    private = serialization.load_pem_private_key(key.read_bytes(), password=None)
    sig = private.sign(signed.encode(), padding.PKCS1v15(), hashes.SHA256())
    headers["authorization"] = (
        f'Signature version="1",keyId="{config["key_id"]}",algorithm="rsa-sha256",'
        f'headers="{names}",signature="{base64.b64encode(sig).decode()}"'
    )
    conn = http.client.HTTPSConnection(host, timeout=8)
    try:
        conn.request("POST", path, body=data, headers=headers)
        response = conn.getresponse()
        if not 200 <= response.status < 300:
            return response.status, None
        result = json.loads(response.read(4096))
        return response.status, hashlib.sha256(
            result["messageId"].encode()
        ).hexdigest()[:12]
    finally:
        conn.close()


def record(path, **entry):
    with path.open("a") as f:
        f.write(json.dumps(entry) + "\n")
        f.flush()
        os.fsync(f.fileno())


def dispatch(root, config, key, codes, send=publish):
    # Only local observations can send email. Grafana delivers its own email.
    audit = root / "publish.jsonl"
    with (root / "publisher.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        rows = (
            [json.loads(line) for line in audit.read_text().splitlines()]
            if audit.exists()
            else []
        )
        for queue in ("inbox", "selftest"):
            path = root / (queue + ".jsonl")
            if not path.exists():
                continue
            offset = max(
                (
                    r["end"]
                    for r in rows
                    if r["queue"] == queue and r["event"] == "accepted"
                ),
                default=0,
            )
            with path.open("rb") as f:
                f.seek(offset)
                line = f.readline(1024)
                if not line.endswith(b"\n"):
                    continue
                end = f.tell()
            item = json.loads(line)
            code, status = item["code"], item["status"]
            if code not in codes or status not in ("alarm", "recovered"):
                raise ValueError("Unexpected alert")
            when = datetime.datetime.fromisoformat(item["time"]).astimezone(
                datetime.UTC
            )
            now = int(time.time())
            attempts = [
                r for r in rows if r["event"] == "attempt" and now - r["at"] < 86400
            ]
            if (
                len(attempts) >= 24
                or sum(now - r["at"] < 3600 for r in attempts) >= 6
                or any(
                    now - r["at"] < 30
                    or (
                        r["code"] == code
                        and r["status"] == status
                        and now - r["at"] < 300
                    )
                    for r in attempts
                )
            ):
                return
            tag = (
                "TEST TCN-" + when.strftime("%m%d-%H%M%S")
                if queue == "selftest"
                else "staging"
            )
            subject = f"Recaps {tag} {status.upper()} {code}"
            body = f"Tencent Jakarta / {tag} / {code} / {status} / {when.isoformat()}"
            entry = {
                "at": now,
                "code": code,
                "status": status,
                "queue": queue,
                "end": end,
            }
            record(audit, **entry, event="attempt")
            try:
                http_status, receipt = send(config, key, subject, body)
            except (
                OSError,
                KeyError,
                ValueError,
                TypeError,
                http.client.HTTPException,
            ):
                record(audit, **entry, event="error")
                raise SystemExit("ONS unavailable, retry queued") from None
            record(
                audit,
                **entry,
                event="accepted" if receipt else "error",
                http_status=http_status,
                receipt=receipt,
            )
            if not receipt:
                raise SystemExit("ONS rejected, retry queued")
            return


if __name__ == "__main__":
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from external_probe import ISSUES

    os.umask(0o077)
    root = Path("/var/lib/recaps-probe")
    if sys.argv[1:] == ["--selftest"]:
        now = datetime.datetime.now(datetime.UTC).isoformat()
        for status in ("alarm", "recovered"):
            record(
                root / "selftest.jsonl",
                time=now,
                code="origin",
                status=status,
                test=True,
            )
    else:
        creds = Path(os.environ["CREDENTIALS_DIRECTORY"])
        dispatch(
            root, json.loads((creds / "config").read_text()), creds / "signer", ISSUES
        )
