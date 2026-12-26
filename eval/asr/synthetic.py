"""Run from apps/api with the local preview model, ffmpeg and espeakng-loader 0.2.4."""

import argparse
import ctypes as c
import json
import os
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
if Path("../../.taste-skill/voices").exists():
    sys.path.append("../../.taste-skill/voices")
import espeakng_loader as es
import local_preview

local_preview.configure()
import jiwer
from app.services.asr.engines import get_asr_engine

parser = argparse.ArgumentParser()
parser.add_argument(
    "--variant",
    choices=("baseline", "greedy", "language_hint", "no_vad", "windowed"),
    default="baseline",
)
suite = parser.add_mutually_exclusive_group()
suite.add_argument("--extended", action="store_true")
suite.add_argument("--holdout", action="store_true")
parser.add_argument("--model-dir", type=Path, default=local_preview.MODEL)
args = parser.parse_args()
if not all((args.model_dir / file).is_file() for file in ("model.bin", "config.json", "tokenizer.json")):
    raise SystemExit("Complete local model required")
os.environ["ASR_MODEL"] = str(args.model_dir.resolve())
os.environ["ASR_ENGINE"] = "faster_whisper"
os.environ["ASR_CPU_THREADS"] = "2"
os.environ["HF_HUB_OFFLINE"] = "1"
from app.config import get_settings

get_settings.cache_clear()
assert get_settings().asr_model == os.environ["ASR_MODEL"]
variant = args.variant


def transcribe(path, lang):
    from app.services.asr.base import language_for

    language = language_for("mixed" if lang == "mix" else lang)
    if variant == "baseline":
        return get_asr_engine().transcribe(path, language)
    from app.services.asr.engines import _get_fw_model, _read_samples

    # Fixed style instruction only. No examples or vocabulary from references.
    prompt = (
        "Transkripsi percakapan dalam bahasa Indonesia."
        if (variant == "language_hint" and language == "id")
        else None
    )
    if variant == "windowed":
        # No reference alignment. Cut at a quiet 200 ms window between 10 and 18 s.

        model = _get_fw_model()
        audio = _read_samples(path)
        result = []
        while len(audio):
            stop = len(audio)
            if stop > 19 * 16000:
                energy = (audio[160000:288000].reshape(-1, 3200) ** 2).mean(axis=1)
                stop = 160000 + 3200 * int(energy.argmin()) + 1600
            piece, audio = audio[:stop], audio[stop:]
            chunks, _ = model.transcribe(
                piece,
                language=None if lang == "mix" else language,
                vad_filter=True,
                beam_size=5,
                condition_on_previous_text=False,
            )
            result.extend(chunks)
        return result

    segments, _ = _get_fw_model().transcribe(
        _read_samples(path),
        language=language,
        initial_prompt=prompt,
        beam_size=1 if variant == "greedy" else 5,
        vad_filter=variant != "no_vad",
    )
    return segments


lib = es.load_library()
rate = lib.espeak_Initialize(
    2, 0, str(Path(es.get_data_path()).parent).encode(), 0x8000
)
assert rate > 0, rate
buf = []


@c.CFUNCTYPE(c.c_int, c.c_void_p, c.c_int, c.c_void_p)
def callback(data, n, events):
    if data and n:
        buf.append(c.string_at(data, n * 2))
    return 0


lib.espeak_SetSynthCallback(callback)
lib.espeak_SetParameter(1, 145, 0)
norm = jiwer.Compose(
    [
        jiwer.ToLowerCase(),
        jiwer.RemovePunctuation(),
        jiwer.RemoveMultipleSpaces(),
        jiwer.Strip(),
        jiwer.ReduceToListOfListOfWords(),
    ]
)
texts = {
    "id": [
        "Rapat hari ini dimulai pukul sembilan pagi. Tim sepakat menunda peluncuran sampai hari Jumat.",
        "Rina akan mengirim laporan keuangan kepada Budi sebelum hari Senin. Anggaran proyek adalah lima juta rupiah.",
        "Kita belum sepakat mengenai tanggal peluncuran. Tolong periksa kembali persediaan barang di gudang.",
        "Batas diskon adalah lima belas persen. Penawaran lebih tinggi memerlukan persetujuan direktur.",
    ],
    "en": [
        "The meeting starts at nine in the morning. We decided to delay the launch until Friday.",
        "Anna will send the financial report on Monday. The approved budget is five million dollars.",
        "We have not agreed on a launch date. Please check the warehouse inventory again.",
        "The maximum discount is fifteen percent. A higher discount requires approval from the director.",
    ],
    "mix": [
        "Kita akan menunda peluncuran. | The new deadline is Friday morning.",
        "Rina akan mengirim laporan. | Please review the budget before Monday.",
        "Tim belum menyetujui perubahan. | We still need a signed document.",
        "Diskon maksimal lima belas persen. | The client wants a better deal.",
    ],
}
if args.extended:
    from synthetic_meetings import corpus

    texts = corpus()
elif args.holdout:
    from synthetic_meetings import holdout

    texts = holdout()
with tempfile.TemporaryDirectory() as tmp:
    for lang, lines in texts.items():
        errors = words = dur = elapsed = 0
        rt = []
        for i, line in enumerate(lines):
            if args.extended:
                lib.espeak_SetParameter(1, [125, 140, 150, 135][i], 0)
            buf.clear()
            for j, s in enumerate(line.split("|")):
                english = lang == "en" or (lang == "mix" and j % 2 == 1)
                voice = "en-us" if english else "id"
                assert lib.espeak_SetVoiceByName(voice.encode()) == 0, voice
                data = s.strip().encode()
                assert (
                    lib.espeak_Synth(data, len(data) + 1, 0, 1, 0, 1, None, None) == 0
                )
            raw = Path(tmp) / "raw.wav"
            wav = Path(tmp) / "mono.wav"
            with wave.open(str(raw), "wb") as f:
                f.setparams((1, 2, rate, 0, "NONE", "NONE"))
                f.writeframes(b"".join(buf))
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-loglevel",
                    "error",
                    "-i",
                    str(raw),
                    "-ar",
                    "16000",
                    str(wav),
                ],
                check=True,
            )
            with wave.open(str(wav)) as f:
                seconds = f.getnframes() / 16000
            if args.extended and not 60 <= seconds <= 180:
                raise ValueError(
                    f"Fixture {lang}/{i} outside target duration: {seconds}"
                )
            started = time.perf_counter()
            hyp = " ".join(x.text for x in transcribe(str(wav), lang))
            run = time.perf_counter() - started
            out = jiwer.process_words(
                line.replace("|", ""),
                hyp,
                reference_transform=norm,
                hypothesis_transform=norm,
            )
            errors += out.substitutions + out.insertions + out.deletions
            words += out.substitutions + out.deletions + out.hits
            elapsed += run
            dur += seconds
            rt.append(round(run / seconds, 3))
            if args.extended:
                print(lang, i, round(seconds, 2), round(out.wer, 4), rt[-1], flush=True)
        print(
            json.dumps(
                {
                    "variant": variant,
                    "lang": lang,
                    "n": len(lines),
                    "duration": round(dur, 3),
                    "words": words,
                    "errors": errors,
                    "wer": round(errors / words, 4),
                    "rtf": round(elapsed / dur, 3),
                    "individual": rt,
                }
            ),
            flush=True,
        )
