"""Cross-check the Recaps DER and JER scorer against pinned dscore fixtures."""

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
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
    # dscore computes DER on exact RTTM intervals and JER on a frame grid.
    # The RTTM parser reconstructs offsets by adding onset and duration.
    # This can move a floating-point frame boundary by 1 ms.
    grid = 0.001 * np.arange(3000)

    def quantize(turns):
        return [
            Turn(
                int(np.searchsorted(grid, turn.start / 1000)),
                int(
                    np.searchsorted(
                        grid, turn.start / 1000 + (turn.end - turn.start) / 1000
                    )
                ),
                turn.speaker,
            )
            for turn in turns
        ]

    report = {}
    for line in external.stdout.splitlines():
        fields = line.split()
        if not fields or fields[0] not in alternatives:
            continue
        case, der, jer = fields[:3]
        measured = score(reference[case], predicted[case], 3000)
        rounded_ref, rounded_hyp = (
            quantize(rows[case]) for rows in (reference, predicted)
        )
        rounded = score(rounded_ref, rounded_hyp, 3000)
        shift = max(
            max(abs(raw.start - q.start), abs(raw.end - q.end))
            for raw, q in zip(
                reference[case] + predicted[case],
                rounded_ref + rounded_hyp,
                strict=True,
            )
        )
        report[case] = {
            "ours_der_pct": 100 * measured["der"],
            "ours_jer_pct": 100 * measured["jer"],
            "official_der_pct": float(der),
            "official_jer_pct": float(jer),
            "ours_grid_jer_pct": 100 * rounded["jer"],
            "boundary_shift_ms": shift,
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
        row["boundary_shift_ms"] > 1
        or not math.isfinite(row["official_der_pct"])
        or not math.isfinite(row["official_jer_pct"])
        or abs(row["ours_der_pct"] - row["official_der_pct"]) > 0.01
        or abs(row["ours_grid_jer_pct"] - row["official_jer_pct"]) > 0.01
        for row in report.values()
    ):
        raise SystemExit(
            "DER or JER differs from dscore by more than 0.01 percentage points"
        )


if __name__ == "__main__":
    main()
