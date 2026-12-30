"""Inspect pinned Sortformer ONNX graphs under the intended CPU memory cap."""

import argparse
import hashlib
import json
import resource
import shutil
import time
import wave
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import onnxruntime as ort
from scipy.optimize import linear_sum_assignment
from speaker_chunk_link import (
    check_nonoverlap_linking,
    chunk_linked_diarization,
    link_recording,
)
from speaker_fragment_alignment import (
    align_fragments,
    recover_novel_speakers,
    turn_mask,
)
from speaker_scores import Turn, check_scorer, score


def prepare_development_samples(samples):
    from itertools import islice

    from speaker_bench import RATE, scenes

    samples.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="sortformer-dev-") as tmp:
        for group in ("en", "id", "mix"):
            for case, _, _, _, pcm, references in islice(scenes(Path(tmp), group), 6):
                with wave.open(str(samples / f"{case}.wav"), "wb") as audio:
                    audio.setparams((1, 2, RATE, 0, "NONE", "PCM"))
                    audio.writeframes(pcm.tobytes())
                with (samples / f"{case}.rttm").open("w", encoding="utf8") as receipt:
                    for t in references:
                        print(
                            f"SPEAKER {case} 1 {t.start / 1000:.3f} {(t.end - t.start) / 1000:.3f} "
                            f"<NA> <NA> {t.speaker} <NA> <NA>",
                            file=receipt,
                        )


def prepare_annotated_indonesian(samples, cohort):
    from speaker_bench import download, read_audio
    from speaker_maleo import SOURCE, development_cases

    samples.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="sortformer-maleo-") as tmp:
        root = Path(tmp)
        if cohort == "maleo-talkshow":
            selected = development_cases(root, 20, category="TSH")
        elif cohort == "maleo-validation":
            selected = development_cases(root, 45)
            selected = selected[28:]
        else:
            selected = development_cases(root, 28)
        for name, _ in selected:
            audio = download(root, f"{name}.wav", f"{SOURCE}/AUDIO/{name}.wav")
            reference = download(root, f"{name}.rttm", f"{SOURCE}/RTTM_REF/{name}.rttm")
            pcm = read_audio(audio, 90)[:, 0]
            with wave.open(str(samples / f"{name}.wav"), "wb") as out:
                out.setparams((1, 2, 16000, 0, "NONE", "PCM"))
                out.writeframes(pcm.tobytes())
            shutil.copyfile(reference, samples / reference.name)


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


def refresh_cache(history, scores, retained):
    """Keep representative clean frames per slot and a silence profile."""
    if len(history) <= 188:
        return history, scores
    present = np.log(np.maximum(scores, 0.25))
    absent = np.log(np.maximum(1 - scores, 0.25))
    affinity = present - absent + absent.sum(axis=1, keepdims=True)
    affinity[retained:] += 0.05
    quiet = history[scores.sum(axis=1) < 0.2]
    silence = quiet.mean(axis=0) if len(quiet) else None
    parts, labels = [], []
    single_speaker = (scores >= 0.5).sum(axis=1) == 1
    for speaker in range(4):
        indices = np.flatnonzero((scores[:, speaker] >= 0.5) & single_speaker)
        best = np.sort(
            indices[np.argsort(-affinity[indices, speaker], kind="stable")[:44]]
        )
        parts.append(history[best])
        labels.append(scores[best])
        if silence is not None:
            parts.append(np.tile(silence, (3, 1)))
            labels.append(np.zeros((3, 4), dtype=np.float32))
    if not any(len(part) for part in parts):
        return history[-188:], scores[-188:]
    return np.concatenate(parts), np.concatenate(labels)


def streaming_predictions(mel, step, pcm):
    features, lengths = mel.run(None, {"audio": pcm[None, :]})
    frames = int(lengths[0])
    frame_features = np.ascontiguousarray(features.transpose(0, 2, 1))
    total = (frames + 7) // 8
    cache = fifo = np.zeros((0, 512), dtype=np.float32)
    cache_scores = np.zeros((0, 4), dtype=np.float32)
    output = []
    # NeMo predicts [cache + FIFO + chunk]. Discard the context on
    # both sides of each core. Cache selection here is an approximation
    # for testing the exported graph, not a claim of parity with NeMo.
    for offset in range(0, total, 340):
        left = 1 if offset else 0
        core = min(340, total - offset)
        right = min(40, total - offset - core)
        chunk = frame_features[:, (offset - left) * 8 : (offset + core + right) * 8, :]
        predictions, embeddings, valid = step.run(
            None,
            {
                "chunk": np.ascontiguousarray(chunk),
                "chunk_lengths": np.array([chunk.shape[1]], dtype=np.int64),
                "spkcache": cache[None, :, :],
                "fifo": fifo[None, :, :],
            },
        )
        if (
            predictions.ndim != 3
            or predictions.shape[2] != 4
            or abs(int(valid[0]) - (left + core + right)) > 1
        ):
            raise ValueError("Unexpected Sortformer frame axis")
        prefix = len(cache) + len(fifo)
        usable = min(core, int(valid[0]) - left)
        speech = predictions[0, prefix + left : prefix + left + usable]
        required = core if offset + core < total else max(1, core - 1)
        if len(speech) != usable or usable < required:
            raise ValueError("Sortformer output does not align to the core chunk")
        output.append(speech)
        fifo_scores = predictions[0, len(cache) : prefix]
        fifo = np.concatenate([fifo, embeddings[0, left : left + usable]])
        fifo_scores = np.concatenate([fifo_scores, speech])
        if len(fifo) > 40:
            removed = min(len(fifo), max(300, len(fifo) - 40))
            combined = np.concatenate([cache, fifo[:removed]])
            combined_scores = np.concatenate([cache_scores, fifo_scores[:removed]])
            cache, cache_scores = refresh_cache(combined, combined_scores, len(cache))
            fifo = fifo[removed:]

    return np.concatenate(output), len(output)


def sortformer_turns(probabilities, onset=0.5, min_turn_frames=1):
    if (
        not np.isfinite(probabilities).all()
        or probabilities.min() < 0
        or probabilities.max() > 1
    ):
        raise ValueError("Expected finite speaker probabilities")

    output = []
    for speaker, active in enumerate((probabilities >= onset).T):
        edges = np.flatnonzero(np.diff(np.r_[False, active, False]))
        for a, b in zip(edges[::2], edges[1::2], strict=True):
            if b - a >= min_turn_frames:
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


def speaker_runs(active, minimum=1):
    edges = np.flatnonzero(np.diff(np.r_[False, active, False]))
    for start, end in zip(edges[::2], edges[1::2], strict=True):
        if end - start >= minimum:
            yield int(start), int(end)


def acoustic_hybrid(standard, probabilities, *, correct_single_speaker=False):
    """Keep the Sherpa timeline as the anchor and admit only confident repairs."""
    labels, active = turn_mask(standard, len(probabilities))
    if not labels or len(labels) > 4:
        return standard

    neural = probabilities >= 0.5
    intersection = active.astype(np.int32).T @ neural.astype(np.int32)
    union = active.sum(axis=0)[:, None] + neural.sum(axis=0)[None, :] - intersection
    iou = intersection / np.maximum(1, union)
    ai, ni = linear_sum_assignment(iou, maximize=True)
    matched = {
        int(j): int(i)
        for i, j in zip(ai, ni, strict=True)
        if iou[i, j] >= 0.25 and intersection[i, j] >= 10
    }
    if not matched:
        return standard

    original_count = active.sum(axis=1)
    result = list(standard)
    replacements = []
    for channel in range(4):
        confidence = probabilities[:, channel]
        rivals = np.max(np.delete(probabilities, channel, axis=1), axis=1)
        strong = (confidence >= 0.82) & (confidence - rivals >= 0.25)
        target = matched.get(channel)
        label = labels[target] if target is not None else f"extra-{channel}"

        if target is None:
            support = list(speaker_runs(strong, minimum=7))
            if len(support) < 2 or sum(b - a for a, b in support) < 20:
                continue
        for a, b in speaker_runs(strong & (original_count == 0), minimum=7):
            result.append(Turn(a * 80, b * 80, label))
        if correct_single_speaker and target is None:
            # Only cut a matched anchor when its own neural score is low. A
            # short or ambiguous audio gap leaves the incumbent untouched.
            for incumbent_channel, incumbent in matched.items():
                contradicted = (
                    strong
                    & (confidence >= 0.92)
                    & (original_count == 1)
                    & active[:, incumbent]
                    & (probabilities[:, incumbent_channel] < 0.15)
                )
                for a, b in speaker_runs(contradicted, minimum=10):
                    replacements.append(
                        (labels[incumbent], Turn(a * 80, b * 80, label))
                    )

    for old_label, new in replacements:
        retained = []
        for turn in result:
            if (
                turn.speaker != old_label
                or turn.end <= new.start
                or turn.start >= new.end
            ):
                retained.append(turn)
                continue
            if turn.start < new.start:
                retained.append(Turn(turn.start, new.start, old_label))
            if turn.end > new.end:
                retained.append(Turn(new.end, turn.end, old_label))
        result = [*retained, new]
    return result


def prefer_additional_supported_speakers(baseline, candidate):
    known = {turn.speaker for turn in baseline}
    support = Counter()
    turns = Counter()
    for turn in candidate:
        support[turn.speaker] += turn.end - turn.start
        turns[turn.speaker] += 1
    if 1 <= len(known) < len(support) <= 4 and all(
        duration >= 1500 and turns[label] >= 2 for label, duration in support.items()
    ):
        return candidate
    return baseline


def fill_sortformer_speech_gaps(candidate, other_turns, probabilities, floor):
    """Supplement silent Sortformer frames when the two models agree on identity."""
    _, other = turn_mask(other_turns, len(probabilities))
    neural = probabilities >= 0.5
    intersections = other.astype(np.int32).T @ neural.astype(np.int32)
    union = other.sum(axis=0)[:, None] + neural.sum(axis=0)[None, :] - intersections
    agreement = intersections / np.maximum(union, 1)
    other_ids, slots = linear_sum_assignment(agreement, maximize=True)
    gap = ~neural.any(axis=1) & (other.sum(axis=1) == 1)
    strongest = np.argmax(probabilities, axis=1)
    extras = []
    for other_id, slot in zip(other_ids, slots, strict=True):
        if agreement[other_id, slot] < 0.25 or intersections[other_id, slot] < 15:
            continue
        supported = (
            gap
            & other[:, other_id]
            & (strongest == slot)
            & (probabilities[:, slot] >= floor)
        )
        extras.extend(
            Turn(start * 80, end * 80, str(slot))
            for start, end in speaker_runs(supported, minimum=4)
        )
    return sorted([*candidate, *extras], key=lambda t: (t.start, t.end, t.speaker))


def compare(mel, step, models, samples):
    import sherpa_onnx as so

    check_scorer()
    check_nonoverlap_linking()
    baseline = sherpa_engine(models)
    extractor = so.SpeakerEmbeddingExtractor(
        so.SpeakerEmbeddingExtractorConfig(
            model=str(models / "embedding.onnx"),
            num_threads=1,
        )
    )
    examples = []
    for annotation in sorted(samples.glob("*.rttm")):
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
        if not 1 <= count <= 8:
            examples.append({"id": path.stem, "excluded_reference_speakers": count})
            continue
        before = time.monotonic()
        standard = [
            Turn(round(turn.start * 1000), round(turn.end * 1000), str(turn.speaker))
            for turn in baseline.process(pcm).sort_by_start_time()
        ]
        baseline_time = time.monotonic() - before
        before = time.monotonic()
        probabilities, chunk_count = streaming_predictions(mel, step, pcm)
        candidate = sortformer_turns(probabilities)
        candidate_time = time.monotonic() - before
        preferred = prefer_additional_supported_speakers(standard, candidate)
        before = time.monotonic()
        linked, consolidated, voices, linked_windows = chunk_linked_diarization(
            pcm,
            extractor,
            lambda clip: streaming_predictions(mel, step, clip),
            sortformer_turns,
        )
        linked_time = time.monotonic() - before
        before = time.monotonic()
        global_links = link_recording(voices)
        global_time = linked_time + time.monotonic() - before
        before = time.monotonic()
        constrained_links = link_recording(voices, merge_nonoverlap=True)
        constrained_time = linked_time + time.monotonic() - before
        before = time.monotonic()
        calibrated_links = link_recording(voices, identity_threshold=0.60)
        calibrated_time = linked_time + time.monotonic() - before
        before = time.monotonic()
        calibrated_nonoverlap = link_recording(
            voices,
            identity_threshold=0.60,
            merge_nonoverlap=True,
            same_window_threshold=0.60,
        )
        calibrated_nonoverlap_time = linked_time + time.monotonic() - before
        before = time.monotonic()
        _, _, short_voices, _ = chunk_linked_diarization(
            pcm,
            extractor,
            lambda clip: streaming_predictions(mel, step, clip),
            sortformer_turns,
            core_frames=125,
        )
        short_links = link_recording(short_voices, core_frames=125)
        short_time = time.monotonic() - before
        before = time.monotonic()
        temporal_merge, acoustic_merge = align_fragments(
            pcm, extractor, candidate, global_links, len(probabilities)
        )
        aligned_time = candidate_time + global_time + time.monotonic() - before
        before = time.monotonic()
        novel_speakers = recover_novel_speakers(
            pcm, extractor, candidate, global_links, len(probabilities)
        )
        novel_time = candidate_time + global_time + time.monotonic() - before
        linked_count = len({t.speaker for t in global_links})
        baseline_count = len({t.speaker for t in standard})
        sortformer_count = len({t.speaker for t in candidate})
        use_linked = linked_count >= 5 and baseline_count >= sortformer_count
        selected_turns = global_links if use_linked else candidate
        examples.append(
            {
                "id": path.stem,
                "group": path.stem.split("-", 1)[0] if "-" in path.stem else "maleo",
                "over_sortformer_capacity": count > 4,
                "signal_sha256": hashlib.sha256(raw).hexdigest(),
                "duration_ms": stop,
                "sortformer_chunks": chunk_count,
                "linked_windows": linked_windows,
                "prediction_turns": {
                    name: [[t.start, t.end, t.speaker] for t in turns]
                    for name, turns in (
                        ("baseline", standard),
                        ("sortformer", candidate),
                        ("linked_global", global_links),
                    )
                },
                "embedding_diagnostics": embedding_diagnostics(voices, reference, stop),
                "baseline": {
                    **score(reference, standard, stop, speaker_details=True),
                    "time_s": baseline_time,
                },
                "sortformer": {
                    **score(reference, candidate, stop, speaker_details=True),
                    "time_s": candidate_time,
                },
                "additional_speakers": {
                    **score(reference, preferred, stop),
                    "selected_sortformer": preferred is candidate,
                    "time_s": baseline_time + candidate_time,
                },
                "sortformer_gap_fill": {
                    f"{floor:.2f}": score(
                        reference,
                        fill_sortformer_speech_gaps(
                            candidate, standard, probabilities, floor
                        ),
                        stop,
                    )
                    for floor in (0.20, 0.30, 0.40)
                },
                "linked": {**score(reference, linked, stop), "time_s": linked_time},
                "linked_consolidated": {
                    **score(reference, consolidated, stop),
                    "time_s": linked_time,
                },
                "linked_global": {
                    **score(reference, global_links, stop, speaker_details=True),
                    "time_s": global_time,
                },
                "linked_nonoverlap": {
                    **score(reference, constrained_links, stop, speaker_details=True),
                    "time_s": constrained_time,
                },
                "linked_calibrated": {
                    **score(reference, calibrated_links, stop, speaker_details=True),
                    "time_s": calibrated_time,
                },
                "linked_calibrated_nonoverlap": {
                    **score(
                        reference, calibrated_nonoverlap, stop, speaker_details=True
                    ),
                    "time_s": calibrated_nonoverlap_time,
                },
                "linked_ten_seconds": {
                    **score(reference, short_links, stop),
                    "time_s": short_time,
                },
                "fragments_temporal": {
                    **score(reference, temporal_merge, stop),
                    "time_s": aligned_time,
                },
                "fragments_temporal_acoustic": {
                    **score(reference, acoustic_merge, stop),
                    "time_s": aligned_time,
                },
                "novel_speakers": {
                    **score(reference, novel_speakers, stop),
                    "time_s": novel_time,
                    "changed": novel_speakers is not candidate,
                },
                "linked_supported_by_baseline": {
                    **score(reference, selected_turns, stop),
                    "selected_linked": use_linked,
                    "time_s": baseline_time + candidate_time + global_time,
                },
                "thresholds": {
                    f"{onset:.2f}/{frames}": score(
                        reference, sortformer_turns(probabilities, onset, frames), stop
                    )
                    for onset, frames in ((0.42, 1), (0.50, 2), (0.50, 3), (0.58, 2))
                },
                "hybrids": {
                    mode: score(
                        reference,
                        acoustic_hybrid(
                            standard, probabilities, correct_single_speaker=replace
                        ),
                        stop,
                    )
                    for mode, replace in (("fill", False), ("correct", True))
                },
            }
        )
    if sum("baseline" in row for row in examples) < 6:
        raise ValueError("Too few eligible source windows")
    return examples


def embedding_diagnostics(voices, reference, stop):
    """Measure embedding separation against solo reference activity for diagnosis."""
    frames = (stop + 79) // 80
    _, reference_mask = turn_mask(reference, frames)
    solo = reference_mask.sum(axis=1) == 1
    eligible = []
    for voice in voices:
        if voice.embedding is None:
            continue
        _, mask = turn_mask(voice.core_turns, frames)
        active = mask.any(axis=1) & solo
        if int(active.sum()) < 13:
            continue
        support = reference_mask[active].sum(axis=0)
        target = int(np.argmax(support))
        if support[target] >= 0.8 * active.sum():
            eligible.append((voice.embedding, target))
    bins = [-1.01, -0.5, 0, 0.2, 0.4, 0.5, 0.6, 0.69, 0.75, 0.8, 0.9, 1.01]
    similarities = {"same": [], "different": []}
    for i, (vector, label) in enumerate(eligible):
        for other, other_label in eligible[:i]:
            key = "same" if label == other_label else "different"
            similarities[key].append(float(vector @ other))
    return {
        "eligible_fragments": len(eligible),
        "bin_edges": bins,
        "histograms": {
            key: np.histogram(scores, bins=bins)[0].tolist()
            for key, scores in similarities.items()
        },
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("models", type=Path, nargs="?")
    parser.add_argument("--samples", type=Path)
    parser.add_argument("--prepare", type=Path)
    parser.add_argument(
        "--cohort",
        choices=("multilingual", "maleo", "maleo-validation", "maleo-talkshow"),
        default="multilingual",
    )
    args = parser.parse_args()
    if args.prepare:
        if args.cohort.startswith("maleo"):
            prepare_annotated_indonesian(args.prepare, args.cohort)
        else:
            prepare_development_samples(args.prepare)
        return
    if args.models is None:
        parser.error("model directory is required for scoring")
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
