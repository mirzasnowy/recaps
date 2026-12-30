"""Frozen 50-case speaker audit. Keep source audio and model weights off Git."""

import argparse
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path
from unittest.mock import patch

import numpy as np
from speaker_scores import Turn, check_scorer, score

RATE = 16000
AMI_IDS = (
    "ES2004b",
    "ES2004c",
    "IS1009b",
    "IS1009c",
    "TS3003a",
    "TS3003b",
    "EN2002a",
    "EN2002d",
)
ID_IDS = (1, 2, 3, 4, 5, 7, 8, 9)
DATAHIVE = "https://huggingface.co/datasets/datahiveai/indonesian-conversations-sample/resolve/6f3f30374c487b558436a9ba72597f102a1b277a/preview"
AMI_ED = "https://groups.inf.ed.ac.uk/ami/AMICorpusMirror/amicorpus"
AMI_MIRROR = "https://huggingface.co/datasets/FluidInference/ami-corpus-mirror/resolve/722d8891643e1e4dc62cfd0d198fa05a1646c3cc"
AMI_LABELS = "https://raw.githubusercontent.com/BUTSpeechFIT/AMI-diarization-setup/2509d8933721023fab4def2618aabd5c28eb82e9/only_words/rttms/test"
GROUPS = ("en", "id", "mix", "synth")


def download(root, name, *urls):
    path = root / name
    if path.is_file() and path.stat().st_size:
        return path
    partial = path.with_suffix(path.suffix + ".partial")
    for url in urls:
        result = subprocess.run(
            [
                "curl",
                "-fsSL",
                "--retry",
                "1",
                "--connect-timeout",
                "12",
                "--max-time",
                "140",
                "-o",
                str(partial),
                url,
            ],
            check=False,
        )
        if not result.returncode and partial.stat().st_size:
            partial.replace(path)
            return path
    raise RuntimeError(f"No download succeeded for {name}")


def read_audio(source, seconds, channels=1):
    pcm = subprocess.check_output(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-threads",
            "1",
            "-i",
            str(source),
            "-t",
            str(seconds),
            "-ar",
            str(RATE),
            "-ac",
            str(channels),
            "-f",
            "s16le",
            "pipe:1",
        ]
    )
    return np.frombuffer(pcm, dtype="<i2").reshape((-1, channels))


def read_rttm(path):
    turns = []
    for line in path.read_text(encoding="utf8").splitlines():
        cells = line.split()
        if cells and cells[0] == "SPEAKER":
            start, duration = map(float, cells[3:5])
            turns.append(
                Turn(round(start * 1000), round((start + duration) * 1000), cells[7])
            )
    return turns


def read_ami(root, name):
    # Both distributions use the Mix-Headset recording on the annotation clock.
    audio = download(
        root,
        name + ".wav",
        f"{AMI_MIRROR}/sdm/{name}.Mix-Headset.wav",
        f"{AMI_ED}/{name}/audio/{name}.Mix-Headset.wav",
    )
    labels = download(root, name + ".rttm", f"{AMI_LABELS}/{name}.rttm")
    return read_audio(audio, 320)[:, 0], read_rttm(labels)


def read_dialogue(root, idx):
    name = f"id_{idx:06d}.mp3"
    stereo = read_audio(download(root, name, f"{DATAHIVE}/{name}"), 320, channels=2)
    # Tracks isolate the two speakers. Energy speech activity is an approximate
    # reference; the speech boundaries are not human labels.
    frames = stereo[: len(stereo) // 320 * 320].reshape(-1, 320, 2).astype(np.float32)
    power = np.sqrt(np.mean(frames**2, axis=1))
    ref = []
    for channel in range(2):
        track = power[:, channel]
        active = np.flatnonzero(track > max(120, np.percentile(track, 95) * 0.055))
        for span in np.split(active, np.flatnonzero(np.diff(active) > 10) + 1):
            if len(span) >= 5:
                ref.append(
                    Turn(int(span[0]) * 20, (int(span[-1]) + 1) * 20, str(channel))
                )
    return np.rint(stereo.astype(np.int32).mean(axis=1)).astype("<i2"), ref


def excerpt(source, at, seconds, prefix="", offset_ms=0):
    pcm, ref = source
    if len(pcm) < (at + seconds) * RATE:
        raise ValueError(f"Source too short for fixed excerpt {at}+{seconds}")
    a, b = at * 1000, (at + seconds) * 1000
    turns = [
        Turn(
            max(a, t.start) - a + offset_ms,
            min(b, t.end) - a + offset_ms,
            prefix + t.speaker,
        )
        for t in ref
        if t.start < b and t.end > a
    ]
    return pcm[at * RATE : (at + seconds) * RATE], turns


def scenes(root, group):
    # Fixed offsets are selected without looking at model output. No scored
    # audio intervals are repeated between the conversational and mixed strata.
    if group == "en":
        for ident in AMI_IDS:
            recording = read_ami(root, ident)
            for i, at in enumerate((42, 130), 1):
                yield (
                    f"ami-{ident}-{i}",
                    "en",
                    "AMI RTTM",
                    [ident],
                    *excerpt(recording, at, 58),
                )
    elif group == "id":
        for idx in ID_IDS:
            recording = read_dialogue(root, idx)
            for i, at in enumerate((42, 130), 1):
                yield (
                    f"datahive-{idx:02d}-{i}",
                    "id",
                    "channel energy",
                    [f"ID{idx}"],
                    *excerpt(recording, at, 58),
                )
    elif group == "mix":
        for i in range(10):
            n = i % len(AMI_IDS)
            ident, idx = AMI_IDS[n], ID_IDS[n]
            at = 215 if i < len(AMI_IDS) else 255
            am, am_ref = excerpt(read_ami(root, ident), at, 28, prefix="en-")
            ind, ind_ref = excerpt(
                read_dialogue(root, idx), at, 28, prefix="id-", offset_ms=27500
            )
            a, b = 27500 * 16, 28000 * 16
            output = np.concatenate(
                (
                    am[:a],
                    np.clip(
                        am[a:b].astype(np.int32) // 2
                        + ind[: b - a].astype(np.int32) // 2,
                        -32768,
                        32767,
                    ).astype("<i2"),
                    ind[b - a :],
                )
            )
            yield (
                f"mixed-{i + 1:02d}",
                "mixed",
                "AMI RTTM + channel energy",
                [ident, f"ID{idx}"],
                output,
                am_ref + ind_ref,
            )
    else:
        from speaker_fixtures import TEXT, assemble, synthesize

        speech = synthesize()
        for i, lang in enumerate(
            ("id", "en", "mixed", "id", "en", "mixed", "id", "mixed")
        ):
            name = f"synthetic-{i + 1:02d}"
            order = (0, 1, 0, 2, 1, 2, 0, 1) if i % 2 == 0 else (0, 3, 1, 2, 1, 0, 2, 3)
            voices = [(person + i) % 4 for person in order]
            languages = [
                ("id" if (k + i) % 3 else "en") if lang == "mixed" else lang
                for k in range(8)
            ]
            assemble(
                root,
                name,
                [
                    speech((k + 2 * i) % len(TEXT[code]), person, code)
                    for k, (person, code) in enumerate(
                        zip(voices, languages, strict=True)
                    )
                ],
                overlap=(i % 2 == 1),
            )
            pcm = read_audio(root / f"{name}.mp3", 90)[:, 0]
            if i in (3, 5, 6, 7):
                # Repeatable room echo plus additive noise at 18 dB input SNR.
                values = pcm.astype(np.float64)
                rms = np.sqrt(np.mean(values**2))
                rng = np.random.default_rng(19981 + i)
                echo = 1056
                values[echo:] += pcm[:-echo] * 0.27
                values += rng.standard_normal(len(values)) * rms * 10 ** (-18 / 20)
                pcm = np.clip(values, -32768, 32767).astype("<i2")
            yield (
                name,
                lang,
                "assembly timeline",
                [name],
                pcm,
                read_rttm(root / f"{name}.rttm"),
            )


def model_directory(root):
    target = root / "models"
    target.mkdir(exist_ok=True)
    releases = "https://github.com/k2-fsa/sherpa-onnx/releases/download"
    seg = target / "segmentation.onnx"
    if not seg.exists():
        arch = download(
            target,
            "segmentation.tar.bz2",
            f"{releases}/speaker-segmentation-models/sherpa-onnx-pyannote-segmentation-3-0.tar.bz2",
        )
        import tarfile

        with tarfile.open(arch) as tar:
            (member,) = [
                m for m in tar.getmembers() if Path(m.name).name == "model.onnx"
            ]
            seg.write_bytes(tar.extractfile(member).read())
    emb = download(
        target,
        "embedding.onnx",
        f"{releases}/speaker-recongition-models/wespeaker_en_voxceleb_resnet34.onnx",
    )
    for file, digest in (
        (seg, "220ad67ca923bef2fa91f2390c786097bf305bceb5e261d4af67b38e938e1079"),
        (emb, "6928c40c3b5c695352998c261cb6f2250c4e52a991e324c0f63c2e10fe7c31f8"),
    ):
        assert hashlib.sha256(file.read_bytes()).hexdigest() == digest
    return target


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("group", choices=GROUPS)
    parser.add_argument("results", type=Path)
    parser.add_argument("--models", type=Path)
    parser.add_argument(
        "--prior", type=Path, help="Previous refinement for paired comparison"
    )
    parser.add_argument("--asr", action="store_true")
    parser.add_argument("--mixed-window-study", action="store_true")
    parser.add_argument(
        "--sweep", action="store_true", help="Compare clustering on development data"
    )
    parser.add_argument("--limit", type=int, help="Local diagnostic runs only")
    args = parser.parse_args()
    check_scorer()

    from app.services.asr import diarization

    prior = None
    if args.prior:
        spec = importlib.util.spec_from_file_location(
            "recaps_prior_diarization", args.prior
        )
        prior = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = prior
        spec.loader.exec_module(prior)

    identity = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    asr_engine = None
    if args.asr:
        from app.services.asr.engines import FasterWhisperEngine, transcribe_upload

        asr_engine = FasterWhisperEngine()

    with (
        tempfile.TemporaryDirectory(prefix="recaps-bench50-") as folder,
        args.results.open("w", encoding="utf8") as result,
    ):
        root = Path(folder)
        models = args.models or model_directory(root)
        tested = 0
        for i, (name, lang, ref_kind, parents, pcm, ref) in enumerate(
            scenes(root, args.group)
        ):
            ref_labels = {x.speaker for x in ref}
            if len(ref_labels) < 2:
                raise ValueError(f"{name} has fewer than two reference speakers")
            before = time.monotonic()
            samples = pcm.astype(np.float32) / 32768
            raw = diarization.detect(samples, models, refine_labels=False)
            raw_s = time.monotonic() - before
            current = diarization.refine(samples, models, raw)
            total_s = time.monotonic() - before
            stop = len(pcm) // 16
            receipt = {
                "sha": identity,
                "id": name,
                "group": args.group,
                "lang": lang,
                "duration_ms": stop,
                "parents": parents,
                "reference": ref_kind,
                "signal_sha256": hashlib.sha256(pcm.tobytes()).hexdigest(),
                "base": {**score(ref, raw, stop), "time_s": raw_s},
                "current": {**score(ref, current, stop), "time_s": total_s},
            }
            if prior:
                now = time.monotonic()
                previous = prior.refine(samples, models, raw)
                receipt["prior"] = {
                    **score(ref, previous, stop),
                    "time_s": raw_s + time.monotonic() - now,
                }
            if args.sweep:
                sweep = {}
                for threshold in (0.56, 0.66, 0.86, 0.96):
                    started = time.monotonic()
                    turns = diarization.detect(
                        samples, models, threshold, refine_labels=False
                    )
                    sweep[str(threshold)] = {
                        **score(ref, turns, stop),
                        "time_s": time.monotonic() - started,
                    }
                receipt["clustering_sweep"] = sweep
            if asr_engine and i in (0, 2, 4):
                path = root / "probe.wav"
                with wave.open(str(path), "wb") as file:
                    file.setparams((1, 2, 16000, 0, "NONE", "PCM"))
                    file.writeframes(pcm.tobytes())
                started = time.monotonic()
                words = transcribe_upload(
                    str(path), lang, asr_engine, speakers=str(models)
                )
                receipt["asr"] = score_asr(ref, words, stop, time.monotonic() - started)
                if args.mixed_window_study and lang == "mixed":
                    from app.services.asr.engines import get_settings

                    before = time.monotonic()
                    with patch.object(
                        get_settings(), "diarization_group_mixed_windows", True
                    ):
                        grouped = transcribe_upload(
                            str(path), lang, asr_engine, speakers=str(models)
                        )
                    receipt["asr_grouped"] = score_asr(
                        ref, grouped, stop, time.monotonic() - before
                    )
                if prior:
                    started = time.monotonic()
                    with patch.multiple(
                        diarization,
                        detect=prior.detect,
                        label_upload=prior.label_upload,
                    ):
                        previous_words = transcribe_upload(
                            str(path), lang, asr_engine, speakers=str(models)
                        )
                    receipt["prior_asr"] = score_asr(
                        ref, previous_words, stop, time.monotonic() - started
                    )
            print(json.dumps(receipt), file=result, flush=True)
            print(f"{name} DER {receipt['current']['der']:.1%}", flush=True)
            tested += 1
            if args.limit == tested:
                break
        expected = {"en": 16, "id": 16, "mix": 10, "synth": 8}
        assert tested == (args.limit or expected[args.group])


def score_asr(ref, rows, stop, elapsed):
    labeled = [
        Turn(row.start_ms, row.end_ms, row.speaker) for row in rows if row.speaker
    ]
    speech_reference = [Turn(turn.start, turn.end, "speech") for turn in ref]
    speech_hypothesis = [Turn(row.start_ms, row.end_ms, "speech") for row in rows]
    speech = score(speech_reference, speech_hypothesis, stop)
    return {
        **score(ref, labeled, stop),
        "segments": len(rows),
        "labeled": len(labeled),
        "tokens": sum(len(row.text.split()) for row in rows),
        "labeled_tokens": sum(len(row.text.split()) for row in rows if row.speaker),
        "speech_reference_ms": speech["speaker_ms"],
        "speech_miss_ms": speech["miss_ms"],
        "speech_false_alarm_ms": speech["fa_ms"],
        "languages": sorted({row.language for row in rows if row.language}),
        "time_s": elapsed,
    }


if __name__ == "__main__":
    assert os.environ.get("OMP_NUM_THREADS") == "1", "Set single-thread inference"
    main()
