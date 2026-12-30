"""Score the public Community-1 pipeline with the same interval scorer."""

import argparse
import hashlib
import json
import wave
from pathlib import Path

from speaker_bench import read_rttm
from speaker_nemotron import CASES
from speaker_scores import Turn, check_scorer, score


def measure(reference, segments, stop, seconds):
    turns = [
        Turn(round(t["start"] * 1000), round(t["end"] * 1000), t["speaker"])
        for t in segments
    ]
    return {**score(reference, turns, stop, speaker_details=True), "time_s": seconds}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("result", type=Path)
    args = parser.parse_args()
    check_scorer()
    data = json.loads(args.result.read_text())
    assert {r["id"] for r in data["examples"]} == set(CASES)
    for row in data["examples"]:
        path = args.root / "samples" / (row["id"] + ".wav")
        with wave.open(str(path), "rb") as audio:
            assert audio.getparams()[:3] == (1, 2, 16000)
            raw = audio.readframes(audio.getnframes())
        assert hashlib.sha256(raw).hexdigest() == row["signal_sha256"]
        stop = len(raw) // 32
        reference = read_rttm(path.with_suffix(".rttm"))
        row["reference_sha256"] = hashlib.sha256(
            path.with_suffix(".rttm").read_bytes()
        ).hexdigest()
        row["duration_ms"] = stop
        row["community"] = measure(reference, row.pop("segments"), stop, row["time_s"])
        variants = row.pop("alternatives", {})
        for name, alternative in variants.items():
            row[f"community_{name}"] = measure(
                reference, alternative["segments"], stop, alternative["time_s"]
            )
        row["variant_metrics"] = {
            name: alternative["metrics"] for name, alternative in variants.items()
        }
    cgroup = Path("/sys/fs/cgroup")
    data["peak_bytes"] = int((cgroup / "memory.peak").read_text())
    data["memory_limit_bytes"] = int((cgroup / "memory.max").read_text())
    data["cpu_max"] = (cgroup / "cpu.max").read_text().split()
    data["memory_events"] = dict(
        line.split() for line in (cgroup / "memory.events").read_text().splitlines()
    )
    print(json.dumps(data, indent=2))
    assert not int(data["memory_events"]["oom"]) and not int(
        data["memory_events"]["oom_kill"]
    )


if __name__ == "__main__":
    main()
