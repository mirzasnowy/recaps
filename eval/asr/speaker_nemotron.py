"""CPU feasibility probe of the official eight-speaker checkpoint on public Maleo."""

import argparse
import hashlib
import json
import resource
import wave
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from scipy.optimize import linear_sum_assignment
from speaker_bench import download, read_audio
from speaker_maleo import SOURCE, development_cases
from speaker_polyvoice import evaluate
from speaker_scores import check_scorer

MODEL = "nvidia/Nemotron-3-Diarization"
REVISION = "52a432672732425e4c19765b9fec9b5810e6f4ba"
WEIGHT_SHA = "c074d86335b3b794f8fa5edc25594558f128bdb3914d27806a3a5a2e44963cb6"
CASES = ("POD_001", "POD_003", "POD_007", "POD_004", "POD_030", "TSH_006")


def prepare_model(root):
    from huggingface_hub import snapshot_download

    snapshot_download(
        MODEL,
        revision=REVISION,
        local_dir=root / "model",
        allow_patterns=["config.json", "processor_config.json", "model.safetensors"],
    )


def prepare(root, cohort, *, model_cache=True):
    if model_cache:
        prepare_model(root)
    samples = root / "samples"
    samples.mkdir(exist_ok=True)
    with TemporaryDirectory() as tmp:
        if cohort == "six":
            cases = CASES
        elif cohort == "maleo-talkshow":
            cases = [
                case for case, _ in development_cases(Path(tmp), 20, category="TSH")
            ]
        else:
            selected = development_cases(Path(tmp), 28 if cohort == "maleo" else 45)
            cases = [
                case
                for case, _ in (
                    selected[28:] if cohort == "maleo-validation" else selected
                )
            ]
        for case in cases:
            original = download(Path(tmp), case + ".wav", f"{SOURCE}/AUDIO/{case}.wav")
            reference = download(
                samples, case + ".rttm", f"{SOURCE}/RTTM_REF/{case}.rttm"
            )
            assert reference.is_file()
            with wave.open(str(samples / (case + ".wav")), "wb") as audio:
                audio.setparams((1, 2, 16000, 0, "NONE", "PCM"))
                audio.writeframes(read_audio(original, 90)[:, 0].tobytes())


def decode(scores, threshold):
    turns = []
    for speaker, active in enumerate((scores >= threshold).T):
        edges = np.flatnonzero(np.diff(np.r_[False, active, False]))
        turns.extend(
            {"start": a / 100, "end": b / 100, "speaker": str(speaker)}
            for a, b in zip(edges[::2], edges[1::2], strict=True)
        )
    return turns


def align_predictions(first, other):
    assert first.shape == other.shape
    affinity = np.maximum(first - 0.25, 0).T @ np.maximum(other - 0.25, 0)
    left, right = linear_sum_assignment(affinity, maximize=True)
    aligned = np.empty_like(other)
    aligned[:, left] = other[:, right]
    return aligned


class Nemotron:
    def __init__(self, directory, context):
        import torch
        from transformers import AutoModelForAudioFrameClassification, AutoProcessor

        torch.set_num_threads(1)
        torch.set_num_interop_threads(1)
        with (directory / "model.safetensors").open("rb") as weights:
            assert hashlib.file_digest(weights, "sha256").hexdigest() == WEIGHT_SHA
        self.processor = AutoProcessor.from_pretrained(directory, local_files_only=True)
        self.model = AutoModelForAudioFrameClassification.from_pretrained(
            directory,
            local_files_only=True,
            dtype=torch.float32,
            attn_implementation="eager",
        ).eval()
        self.context = context
        self.ensemble = context in ("ensemble_90", "long_ensemble")
        self.whole_context = context in ("whole_90", "ensemble_90")
        if context == "whole_90":
            self.model.config.chunk_length = 1200
            self.model.config.chunk_right_context = 0

    def run(self, samples, sample_rate):
        import torch

        if self.whole_context and len(samples) > sample_rate * 90:
            raise ValueError(
                "The whole-context feasibility probe accepts at most 90 seconds"
            )
        inputs = self.processor(samples, sampling_rate=sample_rate, return_tensors="pt")

        def predict():
            with torch.inference_mode():
                return self.model(**inputs).logits.sigmoid()[0].cpu().numpy()

        scores = predict()
        assert scores.ndim == 2 and scores.shape[1] == 8 and np.isfinite(scores).all()
        assert abs(scores.shape[0] * 160 - len(samples)) <= 1600
        if self.ensemble:
            chunk_length = self.model.config.chunk_length
            right_context = self.model.config.chunk_right_context
            try:
                self.model.config.chunk_length = 1200
                self.model.config.chunk_right_context = 0
                whole = predict()
            finally:
                self.model.config.chunk_length = chunk_length
                self.model.config.chunk_right_context = right_context
            assert np.isfinite(whole).all()
            whole = align_predictions(scores, whole)
            return {
                "turns": decode((scores + whole) / 2, 0.45),
                "alternatives": {
                    "standard_040": decode(scores, 0.40),
                    "standard_045": decode(scores, 0.45),
                    "whole_040": decode(whole, 0.40),
                    "whole_045": decode(whole, 0.45),
                    "union_045": decode(np.maximum(scores, whole), 0.45),
                },
            }
        return {
            "turns": decode(scores, 0.5),
            "alternatives": {str(t): decode(scores, t) for t in (0.40, 0.45)},
        }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--samples-only", action="store_true")
    parser.add_argument("--retain-turns", action="store_true")
    parser.add_argument(
        "--context",
        choices=("standard", "whole_90", "ensemble_90", "long_ensemble"),
        default="standard",
    )
    parser.add_argument(
        "--cohort",
        choices=("six", "maleo", "maleo-validation", "maleo-talkshow"),
        default="six",
    )
    args = parser.parse_args()
    if args.prepare:
        prepare(args.root, args.cohort, model_cache=not args.samples_only)
        return
    check_scorer()
    fixture = np.array([[0.6, 0.41], [0.6, 0.2]])
    assert len(decode(fixture, 0.5)) == 1
    assert decode(fixture, 0.4)[1] == {"start": 0.0, "end": 0.01, "speaker": "1"}
    np.testing.assert_allclose(align_predictions(fixture, fixture[:, ::-1]), fixture)
    rows = evaluate(
        Nemotron(args.root / "model", args.context),
        args.root / "samples",
        "nemotron",
        retain_turns=args.retain_turns,
    )
    expected = {"six": 6, "maleo": 28, "maleo-validation": 17, "maleo-talkshow": 20}[
        args.cohort
    ]
    assert len(rows) == len({r["signal_sha256"] for r in rows}) == expected
    if args.cohort == "six":
        assert {r["id"] for r in rows} == set(CASES)
    cgroup = Path("/sys/fs/cgroup")
    events = dict(
        line.split() for line in (cgroup / "memory.events").read_text().splitlines()
    )
    print(
        json.dumps(
            {
                "model": MODEL,
                "revision": REVISION,
                "weight_sha256": WEIGHT_SHA,
                "context_profile": args.context,
                "primary_threshold": 0.45
                if args.context in ("ensemble_90", "long_ensemble")
                else 0.50,
                "peak_bytes": int((cgroup / "memory.peak").read_text()),
                "process_peak_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                "memory_limit_bytes": int((cgroup / "memory.max").read_text()),
                "cpu_max": (cgroup / "cpu.max").read_text().split(),
                "memory_events": events,
                "examples": rows,
            },
            indent=2,
        )
    )
    assert not int(events["oom"]) and not int(events["oom_kill"])


if __name__ == "__main__":
    main()
