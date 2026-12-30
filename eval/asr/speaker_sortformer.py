"""Inspect pinned Sortformer ONNX graphs under the intended CPU memory cap."""

import argparse
import hashlib
import json
import resource
import time
import wave
from pathlib import Path

import numpy as np
import onnxruntime as ort
from speaker_scores import Turn, score


def signature(session):
    def values(nodes):
        return [
            {"name": node.name, "type": node.type, "shape": node.shape}
            for node in nodes
        ]

    return {
        "inputs": values(session.get_inputs()),
        "outputs": values(session.get_outputs()),
    }


def load(path):
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    options.inter_op_num_threads = 1
    options.enable_cpu_mem_arena = False
    options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
    return ort.InferenceSession(
        str(path), sess_options=options, providers=["CPUExecutionProvider"]
    )


def sortformer_turns(mel, step, pcm):
    features, lengths = mel.run(None, {"audio": pcm[None, :]})
    if lengths[0] > 340 * 8:
        raise ValueError(
            "Single-window probe accepts at most one 340-frame encoder chunk"
        )
    empty = np.zeros((1, 0, 512), dtype=np.float32)
    probabilities, _, valid = step.run(
        None,
        {
            "chunk": np.ascontiguousarray(features.transpose(0, 2, 1)),
            "chunk_lengths": lengths,
            "spkcache": empty,
            "fifo": empty,
        },
    )
    expected = (len(pcm) + 1279) // 1280
    if (
        probabilities.ndim != 3
        or probabilities.shape[2] != 4
        or abs(int(valid[0]) - expected) > 2
    ):
        raise ValueError("Unexpected prediction clock or speaker count")
    probabilities = probabilities[0, : int(valid[0]), :]
    if (
        not np.isfinite(probabilities).all()
        or probabilities.min() < 0
        or probabilities.max() > 1
    ):
        raise ValueError("Expected finite speaker probabilities")

    output = []
    for speaker, active in enumerate((probabilities >= 0.5).T):
        edges = np.flatnonzero(np.diff(np.r_[False, active, False]))
        for a, b in zip(edges[::2], edges[1::2], strict=True):
            output.append(Turn(int(a) * 80, int(b) * 80, str(speaker)))
    return output


def sherpa_engine(directory):
    import sherpa_onnx as so

    return so.OfflineSpeakerDiarization(
        so.OfflineSpeakerDiarizationConfig(
            segmentation=so.OfflineSpeakerSegmentationModelConfig(
                pyannote=so.OfflineSpeakerSegmentationPyannoteModelConfig(
                    model=str(directory / "segmentation.onnx"), window_shift_ratio=0.25
                ),
                num_threads=1,
            ),
            embedding=so.SpeakerEmbeddingExtractorConfig(
                model=str(directory / "embedding.onnx"), num_threads=1
            ),
            clustering=so.FastClusteringConfig(num_clusters=-1, threshold=0.76),
            min_duration_on=0.3,
            min_duration_off=0.3,
        )
    )


def compare(mel, step, models, samples):
    baseline = sherpa_engine(models)
    examples = []
    for annotation in sorted(samples.glob("POD_*.rttm")):
        path = annotation.with_suffix(".wav")
        with wave.open(str(path), "rb") as file:
            assert file.getparams()[:3] == (1, 2, 16000)
            raw = file.readframes(file.getnframes())
        pcm = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768
        stop = len(pcm) // 16
        reference = []
        for line in annotation.read_text(encoding="utf8").splitlines():
            fields = line.split()
            if fields and fields[0] == "SPEAKER":
                start, duration = map(float, fields[3:5])
                reference.append(
                    Turn(
                        round(start * 1000), round((start + duration) * 1000), fields[7]
                    )
                )
        count = len({turn.speaker for turn in reference if turn.start < stop})
        if not 2 <= count <= 4:
            examples.append({"id": path.stem, "excluded_reference_speakers": count})
            continue
        before = time.monotonic()
        standard = [
            Turn(round(turn.start * 1000), round(turn.end * 1000), str(turn.speaker))
            for turn in baseline.process(pcm).sort_by_start_time()
        ]
        baseline_time = time.monotonic() - before
        before = time.monotonic()
        candidate = sortformer_turns(mel, step, pcm)
        candidate_time = time.monotonic() - before
        examples.append(
            {
                "id": path.stem,
                "signal_sha256": hashlib.sha256(raw).hexdigest(),
                "duration_ms": stop,
                "baseline": {
                    **score(reference, standard, stop),
                    "time_s": baseline_time,
                },
                "sortformer": {
                    **score(reference, candidate, stop),
                    "time_s": candidate_time,
                },
            }
        )
    if sum("baseline" in row for row in examples) < 6:
        raise ValueError("Too few eligible source windows")
    return examples


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("models", type=Path)
    parser.add_argument("--samples", type=Path)
    args = parser.parse_args()
    started = time.monotonic()
    mel = load(args.models / "mel.onnx")
    mel_sig = signature(mel)
    feeds = {}
    for node in mel.get_inputs():
        if node.type == "tensor(float)" and len(node.shape) == 2:
            feeds[node.name] = np.zeros((1, 16000), dtype=np.float32)
        elif node.type == "tensor(int64)" and len(node.shape) == 1:
            feeds[node.name] = np.array([16000], dtype=np.int64)
    if len(feeds) != len(mel_sig["inputs"]):
        raise ValueError(f"Unexpected frontend signature {mel_sig}")
    frontend = mel.run(None, feeds)
    step = load(args.models / "step.onnx")
    examples = compare(mel, step, args.models, args.samples) if args.samples else []
    receipt = {
        "model_revision": "a274d1d4033c58f9ba508a4189ecc79995a8d55d",
        "onnxruntime_version": ort.__version__,
        "mel": mel_sig,
        "mel_output_shapes_for_1s_silence": [arr.shape for arr in frontend],
        "step": signature(step),
        "examples": examples,
        "peak_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "elapsed_s": time.monotonic() - started,
    }
    print(json.dumps(receipt, indent=2), flush=True)


if __name__ == "__main__":
    main()
