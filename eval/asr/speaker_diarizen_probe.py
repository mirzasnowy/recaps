"""Score the public DiariZen model under the same CPU and memory limits."""

import argparse
import hashlib
import json
import time
import wave
from pathlib import Path

from speaker_scores import Turn, score


def read_reference(path):
    turns = []
    for line in path.read_text(encoding="utf8").splitlines():
        fields = line.split()
        if fields and fields[0] == "SPEAKER":
            start, length = map(float, fields[3:5])
            turns.append(
                Turn(round(start * 1000), round((start + length) * 1000), fields[7])
            )
    return turns


def cgroup(name):
    return (Path("/sys/fs/cgroup") / name).read_text(encoding="ascii").strip()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("weights", type=Path)
    parser.add_argument("samples", type=Path)
    parser.add_argument("results", type=Path)
    args = parser.parse_args()

    import toml
    import torch
    from diarizen.pipelines.inference import DiariZenPipeline

    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.manual_seed(42)
    model = args.weights / "model"
    config = toml.load(model / "config.toml")
    config["inference"]["args"]["batch_size"] = 1
    engine = DiariZenPipeline(
        diarizen_hub=model,
        embedding_model=str(args.weights / "embedding.bin"),
        config_parse=config,
    )
    audio_files = sorted(args.samples.glob("*.wav"))
    if len(audio_files) != 6:
        raise ValueError("Expected six fixed source clips")
    with args.results.open("w", encoding="utf8") as output:
        for path in audio_files:
            with wave.open(str(path), "rb") as audio:
                if audio.getparams()[:3] != (1, 2, 16000):
                    raise ValueError("Expected normalized mono PCM")
                size = audio.getnframes()
                signal = hashlib.sha256(audio.readframes(size)).hexdigest()
            started = time.monotonic()
            with torch.inference_mode():
                prediction = engine(str(path))
            elapsed = time.monotonic() - started
            turns = [
                Turn(round(t.start * 1000), round(t.end * 1000), str(label))
                for t, _, label in prediction.itertracks(yield_label=True)
            ]
            receipt = {
                "id": path.stem,
                "signal_sha256": signal,
                "score": score(
                    read_reference(path.with_suffix(".rttm")), turns, size // 16
                ),
                "seconds": elapsed,
                "audio_seconds": size / 16000,
                "peak_bytes": cgroup("memory.peak"),
                "limit_bytes": cgroup("memory.max"),
                "memory_events": cgroup("memory.events"),
                "cpu_quota": cgroup("cpu.max"),
            }
            output.write(json.dumps(receipt) + "\n")
            output.flush()
            print(json.dumps(receipt), flush=True)


if __name__ == "__main__":
    main()
