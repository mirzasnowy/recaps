"""Linux only, offline. No OCI credentials required."""

import datetime
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from ons_alerts import dispatch, record


class TestPublisher(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.send = Mock(return_value=(202, "test"))
        self.clock = patch("ons_alerts.time.time", return_value=100000).start()
        self.addCleanup(patch.stopall)

    def enqueue(self, status="alarm", code="origin", queue="inbox"):
        record(
            self.root / (queue + ".jsonl"),
            time=datetime.datetime.now(datetime.UTC).isoformat(),
            status=status,
            code=code,
            extra="sensitive",
        )

    def tick(self, advance=0):
        self.clock.return_value += advance
        dispatch(self.root, None, None, {"origin"}, self.send)

    def test_cooldown_dedupe_and_audit(self):
        self.enqueue()
        self.enqueue("recovered")
        self.enqueue()
        self.tick()
        self.tick(29)
        self.assertEqual(self.send.call_count, 1)
        self.tick(1)
        self.tick(269)
        self.assertEqual(self.send.call_count, 2)
        self.tick(1)
        self.tick(600)
        self.assertEqual(self.send.call_count, 3)
        self.assertNotIn("sensitive", str(self.send.call_args_list))
        rows = (self.root / "publish.jsonl").read_text().splitlines()
        self.assertEqual(
            [json.loads(r)["event"] for r in rows], ["attempt", "accepted"] * 3
        )

    def test_retry_and_limits(self):
        self.enqueue()
        self.send.side_effect = OSError("sensitive")
        with self.assertRaises(SystemExit):
            self.tick()
        self.send.side_effect = None
        self.tick(299)
        self.assertEqual(self.send.call_count, 1)
        self.tick(1)
        self.assertEqual(self.send.call_count, 2)
        for _ in range(30):
            self.enqueue()
            self.tick(300)
        self.assertEqual(self.send.call_count, 18)
        for _ in range(12):
            self.tick(600)
        self.assertEqual(self.send.call_count, 24)
        self.assertNotIn("sensitive", (self.root / "publish.jsonl").read_text())

    def test_grafana_audit_only_and_unknown_rejected(self):
        self.enqueue(queue="grafana")
        self.tick()
        self.enqueue(code="invalid")
        with self.assertRaises(ValueError):
            self.tick()
        self.send.assert_not_called()


if __name__ == "__main__":
    unittest.main()
