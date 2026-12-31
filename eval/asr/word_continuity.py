"""Paired capture of pre-merge labels on one actual worker decode per meeting."""

import argparse
import json
import os
import tempfile
from copy import copy
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from speaker_transfer import cohort, references
from speaker_upload_integration import SOURCE, duration_ms, prepare, run_case


def audit(root, case, language):
    from types import SimpleNamespace

    from app.services.asr import diarization
    from app.services.asr.nemotron_upload import predict_upload
    from speaker_asr_probe import normalize
    from speaker_upload_integration import Turn, score
    from speaker_upload_word_audit import gold_words, matches, speaker_error

    apply = diarization.attribute
    align = diarization._aligned_words
    timed = set()
    pairs = []
    acoustic = []
    stop = duration_ms(root / "meeting.wav")
    # Compute the counterfactual outside the measured upload. The API itself
    # still runs its normal isolated acoustic pass and real Whisper only once.
    base_turns = predict_upload(
        str(root / "meeting.wav"),
        stop,
        SimpleNamespace(
            diarization_nemotron_python="/diar/bin/python",
            diarization_nemotron_model_dir=str(root / "model"),
            diarization_nemotron_rotate_english=True,
            diarization_nemotron_recover_english=False,
        ),
        language="en" if language == "english" else "id",
    )

    def track(segment, row, offset):
        words = align(segment, row, offset)
        timed.update(map(id, words))
        return words

    def paired(words, turns, *, aligned_groups):
        acoustic.extend(turns)
        control = [copy(w) for w in words]
        groups = []
        offset = 0
        for group in aligned_groups:
            groups.append(control[offset : offset + len(group)])
            offset += len(group)
        apply(control, base_turns, aligned_groups=groups)
        apply(words, turns, aligned_groups=aligned_groups)
        for a, b in zip(control, words, strict=True):
            if (a.start_ms, a.end_ms, a.text, a.language) != (
                b.start_ms,
                b.end_ms,
                b.text,
                b.language,
            ):
                raise ValueError("Unexpected change to ASR")
            normalized = normalize(a.text)
            if normalized:
                pairs.append((a, copy(b), normalized, id(b) in timed))

    with (
        tempfile.TemporaryDirectory() as tmp,
        patch.object(diarization, "_aligned_words", track),
        patch.object(diarization, "attribute", paired),
    ):
        receipt = run_case(root, language, "/diar/bin/python", Path(tmp))
    if not pairs:
        raise ValueError("No paired ASR output captured")
    turns, _ = references(root, case, stop)
    if language == "indonesian" and base_turns != acoustic:
        raise ValueError("The Indonesian control changed")

    def raw_score(sequence):
        return score(
            turns, [Turn(t.start, t.end, str(t.speaker)) for t in sequence], stop
        )

    out = {
        "base_activity": raw_score(base_turns),
        "supported_activity": raw_score(acoustic),
        "commit": os.environ["SOURCE_SHA"],
        "upload": receipt,
        "changed_tokens": sum(a.speaker != b.speaker for a, b, _, _ in pairs),
        "observations": len(pairs),
        "untimed_or_multiword": sum(
            not valid or len(text.split()) != 1 for _, _, text, valid in pairs
        ),
    }
    if language == "english":
        gold = gold_words(root / (case + ".json"), case, stop)
        for i, name in enumerate(("control", "supported")):
            rows = []
            aligned = []
            for pair in pairs:
                word = pair[i]
                row = {
                    "session_id": case,
                    "speaker": word.speaker or "unassigned",
                    "words": pair[2],
                    "start_time": Decimal(word.start_ms) / 1000,
                    "end_time": Decimal(word.end_ms) / 1000,
                }
                rows.append(row)
                if pair[3] and len(pair[2].split()) == 1:
                    aligned.append(row)
            out[name] = {
                "counts": matches(gold, aligned, turns),
                "tcpwer": speaker_error(case, gold, rows),
            }
    cg = Path("/sys/fs/cgroup")
    out["peak_bytes"] = int((cg / "memory.peak").read_text())
    out["oom"] = {
        k: int(v)
        for k, v in (s.split() for s in (cg / "memory.events").read_text().splitlines())
        if k in ("oom", "oom_kill")
    }
    cpu = (cg / "cpu.max").read_text().split()
    out["cpu_max"] = cpu
    out["memory_limit_bytes"] = int((cg / "memory.max").read_text())
    if cpu[0] != cpu[1] or out["memory_limit_bytes"] != 2300 * 1024**2:
        raise ValueError("Unbounded run")
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument(
        "case",
        choices=["POD_003", "MTG_32005", *(cohort("en" + str(i))[0] for i in range(5))],
    )
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    language = "indonesian" if args.case.startswith("POD_") else "english"
    SOURCE[language] = args.case
    if args.prepare:
        prepare(args.root, language)
    else:
        measured = audit(args.root, args.case, language)
        args.output.write_text(json.dumps(measured))
        if not all(measured["upload"]["checks"].values()) or any(
            measured["oom"].values()
        ):
            raise SystemExit("Upload or resource failure")
