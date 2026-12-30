"""Verify the read-only audit rejects missing or shared infrastructure."""

import runpy
import unittest
from pathlib import Path

AUDIT = runpy.run_path(
    str(Path(__file__).parents[1] / "check-environment-isolation.py")
)
compare = AUDIT["compare"]


def stack(name):
    def service(label, extra=None):
        values = {
            "DATABASE_URL": f"postgresql://test:db-{name}@postgres/test",
            "REDIS_URL": f"redis://:queue-{name}@redis/0",
            "S3_ENDPOINT": "https://fixtures.example.org",
            "S3_BUCKET": f"fixture-{name}",
            "S3_ACCESS_KEY": f"storage-access-{name}",
            "S3_SECRET_KEY": f"storage-secret-{name}",
            "STORAGE_SIGNING_SECRET": f"fixture-only-material-long-enough-{name}",
        }
        values.update(extra or {})
        return {
            "Config": {
                "Env": [f"{key}={value}" for key, value in values.items()],
                "Labels": {
                    "com.docker.compose.project.working_dir": f"/fixtures/{name}"
                },
            },
            "NetworkSettings": {
                "Networks": {"default": {"NetworkID": f"network-{name}"}}
            },
            "Mounts": [
                {"Destination": destination, "Source": f"fixture-{name}-{label}"}
                for destination in ("/var/lib/postgresql/data", "/data")
            ],
        }

    return {label: service(label) for label in AUDIT["SERVICES"]}


class IsolationTests(unittest.TestCase):
    def test_missing_stack_cannot_pass(self):
        self.assertEqual(compare(stack("a"), {})["result"], "not_tested")

    def test_separate_fixture_passes_configuration_only(self):
        report = compare(stack("a"), stack("b"))
        self.assertEqual(report["result"], "pass")
        self.assertEqual(report["live_session_and_bucket_access"], "not_tested")

    def test_shared_volume_or_credentials_fail_without_disclosing_values(self):
        prod, stage = stack("a"), stack("b")
        stage["postgres"]["Mounts"] = prod["postgres"]["Mounts"]
        stage["api"]["Config"]["Env"].append(
            "SMTP_PASSWORD=fixture-only-material-long-enough-a"
        )
        report = compare(prod, stage)
        self.assertEqual(report["result"], "fail")
        self.assertFalse(report["checks"]["postgres_volumes_separate"])
        self.assertFalse(report["checks"]["no_reused_configured_credentials"])
        self.assertNotIn("fixture-only", str(report))


if __name__ == "__main__":
    unittest.main()
