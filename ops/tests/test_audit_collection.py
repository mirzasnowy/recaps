import datetime
import json
import unittest

from ops.monitoring.collect import audit_entry, recent_throttles


class AuditCollectionTest(unittest.TestCase):
    def test_compose_control_codes_and_sensitive_fields_are_removed(self):
        entry = {
            "event": "http_request",
            "timestamp": "2026-12-27T01:00:00.000001Z",
            "request_id": "ab" * 16,
            "method": "POST",
            "status": 200,
            "latency_ms": 5,
            "route": "/account/private-value",
            "message": "private-value",
        }
        stamp = int(datetime.datetime(2026, 12, 27, 1, tzinfo=datetime.timezone.utc)
                    .timestamp()) * 10**9 + 1000
        line = "\x1b[0K" + json.dumps(entry) + "\x1b[m"
        result = audit_entry(line, stamp - 1, stamp)
        self.assertEqual(result[0], stamp)
        self.assertEqual(json.loads(result[1]), {
            key: entry[key] for key in ("request_id", "method", "status", "latency_ms")
        })
        self.assertIsNone(audit_entry(line, stamp, stamp))
        entry["request_id"] = "untrusted"
        self.assertIsNone(audit_entry(json.dumps(entry), stamp - 1, stamp))



def test_recent_throttling_counts_only_429():
    records = [(i, json.dumps({"status": code})) for i, code in enumerate([200, 429, 413, 429])]
    assert recent_throttles(records) == 2
    assert recent_throttles([]) == 0
