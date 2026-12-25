"""Run from apps/api with the local preview model, ffmpeg and espeakng-loader 0.2.4."""

import ctypes as c
import json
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

if not (local_preview.MODEL / "model.bin").is_file():
    raise SystemExit("Preview model not available")
local_preview.configure()
import jiwer
from app.services.asr.engines import get_asr_engine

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
with tempfile.TemporaryDirectory() as tmp:
    for lang, lines in texts.items():
        errors = words = dur = elapsed = 0
        rt = []
        for i, line in enumerate(lines):
            buf.clear()
            for j, s in enumerate(line.split("|")):
                voice = "en-us" if lang == "en" or j else "id"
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
            started = time.perf_counter()
            hyp = " ".join(
                x.text
                for x in get_asr_engine().transcribe(
                    str(wav), "en" if lang == "en" else "id"
                )
            )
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
        print(
            json.dumps(
                {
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
