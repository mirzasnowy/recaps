"""Confirm one frozen setting on all remaining NOTSOFAR1 Eval recording IDs."""

import argparse
import json
from pathlib import Path

import speaker_transfer
from speaker_calibration import FROZEN_TEST
from speaker_confirmation import CONFIRMATION
from word_coverage import check, run

HELD = [
    32008,
    32023,
    32029,
    32041,
    32048,
    32053,
    32060,
    32065,
    32070,
    32073,
    32082,
    32088,
    32091,
    32100,
    32105,
    32178,
    32179,
    32184,
    32250,
    32251,
    32261,
    32310,
    32311,
    32319,
    32325,
    32331,
    32338,
    32345,
    32346,
]


def select(i):
    first = json.loads(speaker_transfer.SPEC.read_bytes())["notsofar_test"]
    previous = first + FROZEN_TEST + CONFIRMATION
    eligible = [f"MTG_{n}" for n in HELD]
    if (
        len(previous) != 100
        or len(eligible) != 29
        or len(set(previous + eligible)) != 129
    ):
        raise ValueError("Incomplete or overlapping session list")
    return eligible[i::10]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("part", choices=[f"reserve{i}" for i in range(10)])
    parser.add_argument("--prepare", action="store_true")
    args = parser.parse_args()
    check()
    selected = select(int(args.part[-1]))
    if args.prepare:
        speaker_transfer.prepare(args.root, selected)
    else:
        run(args.root, selected)
