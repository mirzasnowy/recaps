"""Cross-check the Recaps DER and JER scorer against pinned dscore fixtures."""

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from speaker_scores import Turn, score


def write_rttm(path, cases):
    with path.open("w", encoding="ascii") as output:
        for case, turns in cases.items():
            for t in turns:
                print(
                    f"SPEAKER {case} 1 {t.start / 1000:.3f} "
                    f"{(t.end - t.start) / 1000:.3f} <NA> <NA> {t.speaker} <NA> <NA>",
                    file=output,
                )


def fixture(case, rows):
    # dscore requires unrelated recordings to use separate label spaces.
    return [Turn(start, end, f"{case}_{label}") for start, end, label in rows]


def compare(dscore):
    template = [(0, 1000, "a"), (700, 1700, "b"), (1950, 2500, "a")]
    alternatives = {
        "match": [(0, 1000, "q"), (700, 1700, "z"), (1950, 2500, "q")],
        "missing": [],
        "undercount": [(0, 1700, "q"), (1950, 2500, "q")],
        "fragment": [
            (0, 850, "q"),
            (850, 1000, "x"),
            (700, 1700, "z"),
            (1950, 2500, "x"),
        ],
        "early": [(0, 1030, "q"), (650, 1700, "z"), (1900, 2500, "q")],
        "false_alarm": [
            (0, 1000, "q"),
            (700, 1700, "z"),
            (1950, 2500, "q"),
            (2600, 2850, "x"),
        ],
        "spurious_overlap": [
            (0, 1000, "q"),
            (700, 1700, "z"),
            (1950, 2500, "q"),
            (900, 950, "x"),
        ],
        "interleave": [(0, 700, "q"), (700, 1500, "z"), (1500, 2300, "q")],
    }
    reference = {case: fixture(case, template) for case in alternatives}
    predicted = {case: fixture(case, rows) for case, rows in alternatives.items()}
    with TemporaryDirectory(prefix="recaps-dscore-") as tmp:
        root = Path(tmp)
        ref, hyp, uem = (root / name for name in ("ref.rttm", "hyp.rttm", "full.uem"))
        write_rttm(ref, reference)
        write_rttm(hyp, predicted)
        uem.write_text(
            "".join(f"{case} 1 0.000 3.000\n" for case in alternatives),
            encoding="ascii",
        )
        external = subprocess.run(
            [
                sys.executable,
                str(dscore),
                "-r",
                str(ref),
                "-s",
                str(hyp),
                "-u",
                str(uem),
                "--collar",
                "0",
                "--step",
                "0.001",
                "--n_digits",
                "6",
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        if external.returncode:
            raise RuntimeError(external.stderr)
    report = {}
    for line in external.stdout.splitlines():
        fields = line.split()
        if not fields or fields[0] not in alternatives:
            continue
        case, der, jer = fields[:3]
        measured = score(reference[case], predicted[case], 3000)
        report[case] = {
            "ours_der_pct": 100 * measured["der"],
            "ours_jer_pct": 100 * measured["jer"],
            "official_der_pct": float(der),
            "official_jer_pct": float(jer),
        }
    if set(report) != alternatives.keys():
        raise ValueError("dscore did not report all fixture cases")
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("dscore", type=Path)
    args = parser.parse_args()
    report = compare(args.dscore)
    print(json.dumps(report, indent=2))
    if any(
        not math.isfinite(row[f"official_{metric}_pct"])
        or abs(row[f"ours_{metric}_pct"] - row[f"official_{metric}_pct"]) > 0.01
        for row in report.values()
        for metric in ("der", "jer")
    ):
        raise SystemExit(
            "DER or JER differs from dscore by more than 0.01 percentage points"
        )


if __name__ == "__main__":
    main()
