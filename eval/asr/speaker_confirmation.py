"""Independent follow-up for the unchanged v1 rotation on longer meetings."""

import argparse
import json
from pathlib import Path

from speaker_calibration import FROZEN_TEST
from speaker_transfer import SPEC, measure, prepare

CONFIRMATION = [
    "MTG_32005",
    "MTG_32020",
    "MTG_32026",
    "MTG_32045",
    "MTG_32051",
    "MTG_32062",
    "MTG_32068",
    "MTG_32080",
    "MTG_32086",
    "MTG_32095",
    "MTG_32103",
    "MTG_32108",
    "MTG_32183",
    "MTG_32188",
    "MTG_32256",
    "MTG_32263",
    "MTG_32315",
    "MTG_32321",
    "MTG_32335",
    "MTG_32341",
]


def cases(shard):
    previous = json.loads(SPEC.read_bytes())["notsofar_test"]
    if (
        len(set(previous + FROZEN_TEST + CONFIRMATION)) != 100
        or len(CONFIRMATION) != 20
    ):
        raise ValueError("Session reuse across the three English cohorts")
    return CONFIRMATION[shard::5]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("part", choices=[f"check{i}" for i in range(5)])
    parser.add_argument("--prepare", action="store_true")
    args = parser.parse_args()
    selection = cases(int(args.part[-1]))
    if args.prepare:
        prepare(args.root, selection)
    else:
        # The follow-up claim is deliberately limited to longer meetings.
        # Fail the entire cohort if duration coverage was incorrectly assumed.
        if any(
            (args.root / (case + ".pcm")).stat().st_size <= 90 * 32000
            for case in selection
        ):
            raise ValueError("Unexpected recording at or below 90 seconds")
        measure(args.root, args.part, selection)
