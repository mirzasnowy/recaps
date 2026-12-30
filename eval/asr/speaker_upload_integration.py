"""Measure speaker attribution through the normal Recaps upload and export APIs."""

import argparse
import contextlib
import hashlib
import json
import os
import resource
import subprocess
import tempfile
import time
import wave
from pathlib import Path
from unittest.mock import patch

import numpy as np
from speaker_bench import RATE, read_audio
from speaker_long_quality import edit_distance, tokens
from speaker_nemotron import prepare_model
from speaker_nemotron_resource import prepare as prepare_long
from speaker_scores import Turn, score
from speaker_transfer import prepare as prepare_transfer
from speaker_transfer import references

ASR = "Systran/faster-whisper-small"
ASR_REV = "536b0662742c02347bc0e980a01041f333bce120"
SOURCE = {"indonesian": "POD_003", "english": "MTG_32005"}
LANGUAGE = {
    "indonesian": "id",
    "english": "en",
    "mixed": "mixed",
    "mixed-human": "mixed",
    "long": "en",
}


def wav(path, audio):
    with wave.open(str(path), "wb") as file:
        file.setparams((1, 2, RATE, 0, "NONE", "PCM"))
        file.writeframes(audio)


def prepare_mixed(root):
    """Assemble separately synthesized voices; never report as natural speech."""
    lines = [
        (0, "id+m3", "Hari ini kita mulai rapat untuk meninjau jadwal pengiriman."),
        (
            1,
            "en+f4",
            "The first delivery is planned for Thursday, and I will confirm the date.",
        ),
        (2, "id+f2", "Saya akan mengirimkan hasil pemeriksaan kepada tim sore ini."),
        (0, "id+m3", "Tolong catat dua keputusan sebelum kita menutup rapat."),
        (1, "en+f4", "I will prepare the release notes and check the export again."),
        (2, "id+f2", "Berikutnya kita akan memeriksa akun uji pada Jumat pagi."),
    ]
    source = root / "speech.wav"
    clock = 0
    pcm, turns = [], []
    for speaker, voice, text in lines:
        subprocess.run(
            ["espeak-ng", "-v", voice, "-s", "135", "-w", str(source), text],
            check=True,
            timeout=10,
        )
        # espeak inserts a trailing rest, which should not become reference activity.
        clip = read_audio(source, 30)[:, 0]
        activity = np.flatnonzero(np.abs(clip.astype(np.int32)) > 120)
        if not len(activity):
            raise ValueError("Missing synthetic utterance")
        clip = clip[activity[0] : activity[-1] + 1]
        pcm.append(clip)
        until = clock + len(clip)
        turns.append([clock // 16, until // 16, str(speaker)])
        pcm.append(np.zeros(9600, dtype="<i2"))
        clock = until + 9600
    wav(root / "meeting.wav", np.concatenate(pcm).astype("<i2").tobytes())
    (root / "synthetic.json").write_text(json.dumps(turns), encoding="utf8")
    (root / "synthetic-reference.txt").write_text(
        "\n".join(text for _, _, text in lines), encoding="utf8"
    )
    source.unlink()


def prepare(root, case):
    from huggingface_hub import snapshot_download

    if case == "long":
        prepare_long(root)
    elif case == "mixed":
        prepare_model(root)
        prepare_mixed(root)
    elif case == "mixed-human":
        prepare_mixed_human(root)
    else:
        input_case = SOURCE[case]
        prepare_transfer(root, [input_case])
        path = root / (input_case + ".pcm")
        wav(root / "meeting.wav", path.read_bytes())
        path.unlink()
    snapshot_download(
        ASR,
        revision=ASR_REV,
        local_dir=root / "whisper",
        allow_patterns=["*.json", "*.txt", "model.bin"],
    )


def prepare_mixed_human(root):
    """Alternate fixed windows of independently recorded human conversations."""
    cases = SOURCE["indonesian"], SOURCE["english"]
    prepare_transfer(root, cases)
    corpus = {}
    for case in cases:
        path = root / (case + ".pcm")
        audio = path.read_bytes()
        stop = len(audio) * 1000 // (RATE * 2)
        turns, source_sha = references(root, case, stop)
        corpus[case] = audio, stop, turns, source_sha
        path.unlink()

    # The order and 20-second English windows are fixed before any inference.
    left, right = cases
    midpoint = corpus[left][1] // 2
    spans = [
        (left, 0, midpoint),
        (right, 40000, 60000),
        (left, midpoint, corpus[left][1]),
        (right, 60000, 80000),
    ]
    pcm, labels = bytearray(), []
    stride = RATE * 2 // 1000
    for case, start, end in spans:
        audio, stop, turns, _ = corpus[case]
        if end > stop:
            raise ValueError("Assembly window exceeds source")
        offset = len(pcm) // stride
        pcm.extend(audio[start * stride : end * stride])
        for turn in turns:
            first, last = max(start, turn.start), min(end, turn.end)
            if first < last:
                labels.append(
                    [
                        offset + first - start,
                        offset + last - start,
                        f"{case}:{turn.speaker}",
                    ]
                )
        pcm.extend(bytes(500 * stride))
    wav(root / "meeting.wav", pcm)
    (root / "assembly-reference.json").write_text(
        json.dumps(
            {
                "sources": {case: corpus[case][3] for case in cases},
                "windows_ms": spans,
                "turns": labels,
            }
        ),
        encoding="utf8",
    )


def authenticate(client, suffix):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"fixture-{suffix}@example.org",
            "password": "local-fixture-pass-21",
            "accept_terms": True,
        },
    )
    if response.status_code != 201:
        raise ValueError(f"Fixture signup returned {response.status_code}")


def upload(client, root, case):
    api = "/api/v1/meetings"
    audio = root / "meeting.wav"
    response = client.post(
        api,
        json={
            "title": "Diarization fixture",
            "source": "upload",
            "language": LANGUAGE[case],
            "use_kb": False,
        },
    )
    if response.status_code != 201:
        raise ValueError(f"Meeting creation returned {response.status_code}")
    path = f"{api}/{response.json()['id']}"
    reservation = client.post(
        path + "/upload-url",
        json={
            "filename": "meeting.wav",
            "content_type": "audio/wav",
            "size_bytes": audio.stat().st_size,
        },
    )
    if reservation.status_code != 200:
        raise ValueError(f"Upload reservation returned {reservation.status_code}")
    if (
        client.put(
            reservation.json()["url"],
            content=audio.read_bytes(),
            headers={"Content-Type": "audio/wav"},
        ).status_code
        != 200
    ):
        raise ValueError("Upload did not reach local storage")
    if client.post(path + "/complete-upload", json={}).status_code != 202:
        raise ValueError("Upload did not reach the worker")
    return path


def annotate(rows):
    return [
        Turn(r["start_ms"], r["end_ms"], r["speaker"]) for r in rows if r["speaker"]
    ]


def duration_ms(path):
    with wave.open(str(path), "rb") as audio:
        if audio.getparams()[:3] != (1, 2, RATE):
            raise ValueError("Expected mono 16 kHz PCM")
        return audio.getnframes() // 16


def run_case(root, case, runtime, work, *, retry_short_gap=False):
    from fastapi.testclient import TestClient

    os.environ.update(
        APP_ENV="test",
        DATABASE_URL=f"sqlite:///{work / 'recaps.db'}",
        REDIS_URL="",
        S3_ENDPOINT="local",
        LOCAL_STORAGE_DIR=str(work / "storage"),
        QUEUE_MODE="inline",
        ASR_ENGINE="faster_whisper",
        ASR_MODEL=str(root / "whisper"),
        ASR_CPU_THREADS="1",
        ASR_BLOCKED_FEATURES="true",
        EMBED_MODEL_DIR="",
        LLM_API_KEY="",
        LLM_PROVIDER="",
        SMTP_HOST="",
        SENTRY_DSN="",
        PUBLIC_API_ORIGIN="http://testserver",
        DIARIZATION_NEMOTRON_MODEL_DIR=str(root / "model"),
        DIARIZATION_NEMOTRON_PYTHON=runtime,
        DIARIZATION_NEMOTRON_ROTATE_ENGLISH=str(case == "english"),
        DIARIZATION_SPEECH_RECOVERY=str(retry_short_gap),
    )
    from app.db import get_engine
    from app.main import app
    from app.models import Base
    from app.services.asr import nemotron_upload, recovery

    Base.metadata.create_all(get_engine())
    if case in SOURCE:
        reference, reference_hash = references(
            root, SOURCE[case], duration_ms(root / "meeting.wav")
        )
    elif case in {"mixed", "mixed-human"}:
        file = "synthetic.json" if case == "mixed" else "assembly-reference.json"
        raw = (root / file).read_bytes()
        data = json.loads(raw)
        reference = [Turn(*row) for row in (data if case == "mixed" else data["turns"])]
        reference_hash = hashlib.sha256(raw).hexdigest()
    else:
        reference, reference_hash = [], None

    client, other = TestClient(app), TestClient(app)
    authenticate(client, "owner")
    authenticate(other, "other")
    from ctranslate2 import set_random_seed

    set_random_seed(42)
    acoustic = []
    predict = nemotron_upload.predict_upload

    def observe_prediction(*args, **kwargs):
        turns = predict(*args, **kwargs)
        acoustic.extend(Turn(t.start, t.end, str(t.speaker)) for t in turns)
        return turns

    recovery_observation = []
    original_spans = recovery.missing_speech_spans

    def short_gaps(turns, recognized, duration_ms):
        spans = original_spans(turns, recognized, duration_ms, minimum_gap_ms=650)
        recovery_observation.extend(end - start for start, end in spans)
        return spans

    started = time.monotonic()
    retry = (
        patch.object(recovery, "missing_speech_spans", short_gaps)
        if retry_short_gap
        else contextlib.nullcontext()
    )
    with patch.object(nemotron_upload, "predict_upload", observe_prediction), retry:
        path = upload(client, root, case)
    elapsed = time.monotonic() - started
    before = client.get(path + "/transcript").json()
    if before["status"] != "done":
        raise ValueError("The normal worker failed to save a finished transcript")
    rows = before["segments"]
    labels = {r["speaker"] for r in rows if r["speaker"]}
    times = duration_ms(root / "meeting.wav")
    keys = ("start_ms", "end_ms", "text", "language")
    checks = {
        "finished": bool(rows),
        "clock": all(0 <= r["start_ms"] < r["end_ms"] <= times + 20 for r in rows),
        "distinct_speakers": len(labels) >= 2,
        "acoustic_stage_used": bool(acoustic),
        "transcript_other_account_404": other.get(path + "/transcript").status_code
        == 404,
        "rtf": elapsed * 1000 / times <= 1,
    }
    if labels:
        label = min(labels)
        update = {"previous": label, "name": "Fixture voice"}
        checks["rename_other_account_404"] = (
            other.patch(path + "/speaker", json=update).status_code == 404
        )
        checks["rename"] = (
            client.patch(path + "/speaker", json=update).status_code == 200
        )
        renamed = client.get(path + "/transcript").json()["segments"]
        checks["rename_preserves_text_and_clock"] = [
            tuple(r[k] for k in keys) for r in rows
        ] == [tuple(r[k] for k in keys) for r in renamed]
        export = client.get("/api/v1/me/export")
        files = export.json()["meetings"]
        checks["export_label"] = export.status_code == 200 and any(
            any(r["speaker"] == "Fixture voice" for r in item["segments"])
            for item in files
        )
    if case in {"mixed", "mixed-human"}:
        checks["both_languages"] = {"id", "en"} <= {r["language"] for r in rows}
        checks["all_fixture_speakers"] = len(labels) == len(
            {t.speaker for t in reference}
        )

    result = {
        "case": case,
        "fixture": SOURCE.get(case, case),
        "duration_ms": times,
        "reference_sha256": reference_hash,
        "labels": len(labels),
        "segments": len(rows),
        "labeled_words": sum(len(tokens(r["text"])) for r in rows if r["speaker"]),
        "total_words": sum(len(tokens(r["text"])) for r in rows),
        "runtime_seconds": elapsed,
        "rtf": elapsed * 1000 / times,
        "checks": checks,
        "language_counts": {
            code: sum(row["language"] == code for row in rows) for code in ("id", "en")
        },
    }
    if case == "mixed":
        expected = tokens((root / "synthetic-reference.txt").read_text(encoding="utf8"))
        observed = tokens(" ".join(row["text"] for row in rows))
        result["synthetic_word_errors"] = {
            "errors": edit_distance(expected, observed),
            "reference_words": len(expected),
        }
    if case == "mixed-human":
        result["assembled_human_sources"] = data["sources"]
        result["assembly_windows_ms"] = data["windows_ms"]
    if retry_short_gap:
        result["short_gap_diagnostic"] = {
            "min_ms": 650,
            "selected_ms": recovery_observation,
        }
    with (root / "meeting.wav").open("rb") as pcm:
        result["wav_sha256"] = hashlib.file_digest(pcm, "sha256").hexdigest()
    with wave.open(str(root / "meeting.wav"), "rb") as pcm:
        signal = hashlib.sha256()
        while block := pcm.readframes(RATE * 5):
            signal.update(block)
        result["pcm_sha256"] = signal.hexdigest()
    if reference:
        result["acoustic_diarization_score"] = score(reference, acoustic, times)
        # This is transcript interval DER; includes ASR coverage and timestamps.
        result["transcript_interval_score"] = score(reference, annotate(rows), times)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("case", choices=LANGUAGE)
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--runtime", default="/diar/bin/python")
    parser.add_argument("--result", type=Path)
    parser.add_argument("--retry-short-gap", action="store_true")
    args = parser.parse_args()
    if args.prepare:
        prepare(args.root, args.case)
        return
    with tempfile.TemporaryDirectory() as tmp:
        result = run_case(
            args.root,
            args.case,
            args.runtime,
            Path(tmp),
            retry_short_gap=args.retry_short_gap,
        )
    cgroup = Path("/sys/fs/cgroup")
    events = dict(
        line.split() for line in (cgroup / "memory.events").read_text().splitlines()
    )
    result.update(
        cpu_max=(cgroup / "cpu.max").read_text().split(),
        memory_limit=int((cgroup / "memory.max").read_text()),
        peak_bytes=int((cgroup / "memory.peak").read_text()),
        memory_events=events,
        rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        child_rss_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
    )
    result["checks"]["resource_guard"] = (
        result["cpu_max"][0] == result["cpu_max"][1]
        and result["memory_limit"] == 2300 * 1024**2
        and not any(int(events[key]) for key in ("oom", "oom_kill"))
    )
    receipt = json.dumps(result)
    if args.result is not None:
        args.result.write_text(receipt, encoding="utf8")
    print(receipt, flush=True)
    if not all(result["checks"].values()):
        raise SystemExit("Upload integration checks failed")


if __name__ == "__main__":
    main()
