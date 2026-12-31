"""Audit actual word attribution after a real upload against public timed words."""

import argparse
import json
import tempfile
from decimal import Decimal
from pathlib import Path

import numpy as np
from meeteval.io import SegLST
from meeteval.wer import tcorcwer, tcpwer
from scipy.optimize import linear_sum_assignment
from speaker_asr_probe import capture_word_attribution, normalize
from speaker_transfer import references
from speaker_upload_integration import SOURCE, duration_ms, run_case
from speaker_word_metrics import match_word_timings

COLLAR = Decimal("0.5")


def gold_words(path, case, stop):
    rows = []
    for entry in json.loads(path.read_bytes()):
        for text, start, end in entry["word_timing"]:
            left = max(Decimal(0), Decimal(str(start)))
            right = min(Decimal(stop) / 1000, Decimal(str(end)))
            words = normalize(text).split()
            if not words or left >= right:
                continue
            step = (right - left) / len(words)
            for index, word in enumerate(words):
                rows.append(
                    {
                        "session_id": case,
                        "speaker": str(entry["speaker_id"]),
                        "words": word,
                        "start_time": left + index * step,
                        "end_time": left + (index + 1) * step,
                    }
                )
    return sorted(rows, key=lambda row: (row["start_time"], row["end_time"]))


def timed(rows):
    return [
        (
            row["words"],
            round(500 * (row["start_time"] + row["end_time"])),
            row["speaker"],
        )
        for row in rows
    ]


def speaker_mapping(gold, observed, links):
    owners = sorted({word[2] for word in gold})
    labels = sorted({word[2] for word in observed} - {"unassigned"})
    left = {speaker: index for index, speaker in enumerate(owners)}
    right = {speaker: index for index, speaker in enumerate(labels)}
    votes = np.zeros((len(owners), len(labels)), dtype=np.int64)
    for gold_index, obs_index in links:
        actual, predicted = gold[gold_index][2], observed[obs_index][2]
        if predicted in right:
            votes[left[actual], right[predicted]] += 1
    refs, hypotheses = linear_sum_assignment(votes, maximize=True)
    return {
        labels[h]: owners[g]
        for g, h in zip(refs, hypotheses, strict=True)
        if votes[g, h]
    }


def matches(reference, hypothesis, turns):
    gold, observed = timed(reference), timed(hypothesis)
    links = match_word_timings(gold, observed)
    mapping = speaker_mapping(gold, observed, links)

    # Apply the same recording-wide permutation to solo speech and overlap.
    categories = {}
    totals = {
        name: {"eligible": 0, "matched": 0, "labeled": 0, "correct": 0}
        for name in ("single", "overlap")
    }
    for index, (_, at, owner) in enumerate(gold):
        active = {turn.speaker for turn in turns if turn.start <= at < turn.end}
        if owner in active:
            label = "overlap" if len(active) > 1 else "single"
            categories[index] = label
            totals[label]["eligible"] += 1
    for gold_index, obs_index in links:
        if gold_index not in categories:
            continue
        score = totals[categories[gold_index]]
        score["matched"] += 1
        actual, predicted = gold[gold_index][2], observed[obs_index][2]
        score["labeled"] += predicted != "unassigned"
        score["correct"] += mapping.get(predicted) == actual
    return totals


def metrics(score):
    return {
        "errors": int(score.errors),
        "words": int(score.length),
        "error_rate": float(score.error_rate),
    }


def fill_enclosed_words(rows):
    """Test one short unassigned word enclosed by the same labeled turn."""
    filled = list(rows)
    for index in range(1, len(rows) - 1):
        before, word, after = rows[index - 1 : index + 2]
        speaker = before["speaker"]
        if speaker == "unassigned" or speaker != after["speaker"]:
            continue
        if word["speaker"] != "unassigned":
            continue
        duration = word["end_time"] - word["start_time"]
        left_gap = word["start_time"] - before["end_time"]
        right_gap = after["start_time"] - word["end_time"]
        if (
            duration <= Decimal("0.35")
            and 0 <= left_gap <= Decimal("0.12")
            and 0 <= right_gap <= Decimal("0.12")
        ):
            filled[index] = {**word, "speaker": speaker}
    return filled


def speaker_error(case, reference, hypothesis):
    return metrics(tcpwer(SegLST(reference), SegLST(hypothesis), collar=COLLAR)[case])


def label_replay(case, reference, predicted, turns):
    filled = fill_enclosed_words(predicted)
    # Reference IDs are used only in scoring. Correct speakers for exact text
    # matches to estimate the part of the error attributable to those labels.
    # Use the same acoustic-to-reference permutation for the remaining words.
    gold, hypothesis = timed(reference), timed(predicted)
    links = match_word_timings(gold, hypothesis)
    linked = {observed: gold[expected][2] for expected, observed in links}
    mapping = speaker_mapping(gold, hypothesis, links)
    corrected = [
        {
            **word,
            "speaker": linked.get(index, mapping.get(word["speaker"], word["speaker"])),
        }
        for index, word in enumerate(predicted)
    ]
    return {
        "short_enclosed_word": {
            "counts": matches(reference, filled, turns),
            "speaker_error": speaker_error(case, reference, filled),
            "changed_words": sum(
                a["speaker"] != b["speaker"]
                for a, b in zip(predicted, filled, strict=True)
            ),
        },
        "exact_match_reference_labels": {
            "words_labeled_from_reference": len(linked),
            "speaker_error": speaker_error(case, reference, corrected),
        },
    }


def main():
    from app.services.asr import diarization

    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    case = SOURCE["english"]
    # Observe the normal aligner without changing any segment or model decision.
    observations, observe = capture_word_attribution(diarization, case)
    with tempfile.TemporaryDirectory() as tmp, observe:
        receipt = run_case(args.root, "english", "/diar/bin/python", Path(tmp))
    stop = duration_ms(args.root / "meeting.wav")
    reference = gold_words(args.root / (case + ".json"), case, stop)
    turns, _ = references(args.root, case, stop)
    predicted = [
        row
        for exact_timing, row in observations
        if exact_timing and len(row["words"].split()) == 1
    ]
    if not predicted or not reference:
        raise ValueError("Word attribution observation was incomplete")
    stats = matches(reference, predicted, turns)
    measured = {
        "upload": receipt,
        "word_attribution": stats,
        "unaligned_or_multiword_observations": len(observations) - len(predicted),
        "speaker_error": speaker_error(case, reference, predicted),
        "text_error": metrics(
            tcorcwer(
                SegLST(reference),
                SegLST([{**row, "speaker": "stream"} for row in predicted]),
                collar=COLLAR,
            )[case]
        ),
        "diagnostic_label_replay": label_replay(case, reference, predicted, turns),
    }
    single = stats["single"]
    measured["word_gate"] = (
        single["matched"] > 0
        and 100 * single["labeled"] >= 95 * single["matched"]
        and 100 * single["correct"] >= 95 * single["labeled"]
    )
    measured["oom"] = {
        k: int(v)
        for k, v in (
            line.split()
            for line in Path("/sys/fs/cgroup/memory.events").read_text().splitlines()
        )
        if k in ("oom", "oom_kill")
    }
    args.output.write_text(json.dumps(measured), encoding="utf8")
    print(json.dumps(measured), flush=True)
    if not all(receipt["checks"].values()) or any(measured["oom"].values()):
        raise SystemExit("Upload integrity or resource failure")


if __name__ == "__main__":
    main()
