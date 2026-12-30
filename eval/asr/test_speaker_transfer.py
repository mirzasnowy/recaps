"""Regression checks for data leakage and paired transfer reports."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from speaker_holdout import reject_icsi
from speaker_transfer_report import compare, load


class TransferChecks(unittest.TestCase):
    def test_pretraining_source_and_renamed_recordings(self):
        manifest = Path(__file__).with_name("speaker-icsi-candidates.json")
        fields = ("audio_sha256", "rttm_sha256", "stm_sha256")
        clean = dict.fromkeys(fields, "a" * 64)
        clean["source_uri"] = "https://example.org/independent"
        reject_icsi(clean)
        with self.assertRaisesRegex(ValueError, "ICSI"):
            reject_icsi(
                {
                    **clean,
                    "source_uri": "https://groups.inf.ed.ac.uk/ami/icsi/download/",
                }
            )
        for case in json.loads(manifest.read_text())["cases"]:
            for key in fields:
                with (
                    self.subTest(case=case["id"], field=key),
                    self.assertRaisesRegex(ValueError, "ICSI"),
                ):
                    reject_icsi({**clean, key: case[key]})

    def test_empty_or_partial_experiment_cannot_report(self):
        with (
            TemporaryDirectory() as directory,
            self.assertRaisesRegex(ValueError, "Incomplete"),
        ):
            load(Path(directory), "frozen")

    def test_paired_interval_preserves_recording_pairs(self):
        # Exact five-point relative-to-duration improvement for both cases.
        # Re-pairing independent draws would change the interval.
        rows = []
        for duration, missing in [(1000, 100), (10000, 4000)]:
            metrics = {
                "speaker_ms": duration,
                "miss_ms": missing,
                "fa_ms": 0,
                "conf_ms": 0,
                "ref": 2,
                "hyp": 2,
                "der": missing / duration,
                "jer": 0.3,
                "overlap_error_ms": 0,
                "overlap_speaker_ms": 0,
                "short_reference": 0,
                "short_found": 0,
                "seconds": 0.1,
            }
            candidate = {
                **metrics,
                "miss_ms": missing - duration // 20,
                "der": missing / duration - 0.05,
            }
            rows.append(
                {"duration_ms": duration, "control": metrics, "candidate": candidate}
            )
        result = compare(rows)
        self.assertEqual(result["paired_der_delta_ci95_pp"], [-5.0, -5.0])
        self.assertEqual(result["improved"], 2)
        self.assertAlmostEqual(result["control"]["der"], 37.273, places=3)


if __name__ == "__main__":
    unittest.main()
