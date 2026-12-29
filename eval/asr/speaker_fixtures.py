"""Build local, time-annotated fixtures. No network or interaction with the app."""

import argparse
import csv
import ctypes as c
import hashlib
import json
import subprocess
import tarfile
from array import array
from pathlib import Path

RATE = 16000
TEXT = {
    "id": [
        "Selamat pagi, hari ini kita membahas jadwal peluncuran dan biaya server.",
        "Saya sudah memeriksa laporan biaya bulan lalu. Semua sesuai anggaran.",
        "Tolong pastikan pendaftaran masih ditutup sampai pengujian selesai.",
        "Baik, saya akan kirim laporan pengujian pada hari Jumat.",
        "Keputusan kedua, tim desain akan menguji tampilan di perangkat seluler.",
        "Ada masalah dengan unggahan besar. Bisakah kita ulangi besok pagi?",
        "Bisa, saya siapkan tiga berkas dan catatan waktu untuk pemeriksaan.",
        "Terima kasih, kita bertemu lagi hari Senin pukul sembilan.",
    ],
    "en": [
        "Good morning, today we will review the launch schedule and the server budget.",
        "I checked the invoice last month. The total is within our budget.",
        "Please keep registration closed until the final checks are complete.",
        "All right, I will send the report to the team on Friday.",
        "The second decision is to test the mobile interface with three people.",
        "We have an issue with larger uploads. Can we try again tomorrow?",
        "Yes, I will prepare the files and check the timestamps.",
        "Thank you everyone, we will meet again at nine on Monday.",
    ],
}

# Voice variants remain fixed across language switches. No reference speaker
# count or boundaries are given to the recognizer.
VOICES = [("m3", 134), ("f3", 165), ("croak", 155), ("whisperf", 150)]


def convert(raw, *options):
    data = subprocess.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-threads",
            "1",
            *options,
            "-i",
            "pipe:0",
            "-ar",
            str(RATE),
            "-ac",
            "1",
            "-f",
            "s16le",
            "pipe:1",
        ],
        input=raw,
    )
    return array("h", data)


def synthesize():
    import espeakng_loader as es

    lib = es.load_library()
    rate = lib.espeak_Initialize(
        2, 0, str(Path(es.get_data_path()).parent).encode(), 0x8000
    )
    if rate <= 0:
        raise RuntimeError("eSpeak initialization failed")
    chunks = []

    @c.CFUNCTYPE(c.c_int, c.c_void_p, c.c_int, c.c_void_p)
    def callback(data, n, events):
        if data and n:
            chunks.append(c.string_at(data, n * 2))
        return 0

    lib.espeak_SetSynthCallback(callback)

    def speech(i, person, language):
        _keep_alive = callback
        variant, speed = VOICES[person]
        voice = ("en-us" if language == "en" else "id") + "+" + variant
        if lib.espeak_SetVoiceByName(voice.encode()) != 0:
            raise RuntimeError(voice)
        lib.espeak_SetParameter(1, speed, 0)
        chunks.clear()
        data = TEXT[language][i].encode()
        if lib.espeak_Synth(data, len(data) + 1, 0, 1, 0, 1, None, None):
            raise RuntimeError("eSpeak synthesis failed")
        pcm = convert(b"".join(chunks), "-f", "s16le", "-ar", str(rate), "-ac", "1")
        return person, voice, language, pcm

    return speech


def trim(pcm):
    # 10 ms energy boundaries for assembled fixtures, not hand-corrected VAD.
    active = [
        i for i in range(0, len(pcm), 160) if max(map(abs, pcm[i : i + 160])) > 250
    ]
    return pcm[active[0] : active[-1] + 160] if active else pcm[:0]


def assemble(folder, name, utterances, overlap=False):
    result = array("h", [0]) * 4000
    manifest, rttm = [], []
    for i, (person, voice, language, samples) in enumerate(utterances):
        chunk = trim(samples)
        start = len(result) - (9600 if overlap and i in (2, 5) else 0)
        result.extend([0] * (start + len(chunk) - len(result)))
        for pos, value in enumerate(chunk, start):
            result[pos] = max(-32768, min(32767, result[pos] + value // 2))
        result.extend([0] * 3200)
        rttm.append(
            f"SPEAKER {name} 1 {start / RATE:.5f} {len(chunk) / RATE:.5f} <NA> <NA> p{person} <NA> <NA>"
        )
        manifest.append(
            {
                "person": person,
                "voice": voice,
                "language": language,
                "start": start,
                "end": start + len(chunk),
            }
        )
        if name.endswith(("-3", "-4")):
            manifest[-1]["text"] = TEXT[language][i]
    assert len({m["person"] for m in manifest}) >= 2
    path = folder / (name + ".mp3")
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-threads",
            "1",
            "-y",
            "-f",
            "s16le",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-i",
            "pipe:0",
            "-b:a",
            "40k",
            str(path),
        ],
        input=result.tobytes(),
        check=True,
    )
    path.with_suffix(".rttm").write_text("\n".join(rttm) + "\n", encoding="ascii")
    path.with_suffix(".json").write_text(
        json.dumps(
            {
                "rate": RATE,
                "cues": manifest,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            },
            indent=2,
        ),
        encoding="utf8",
    )
    print(
        name,
        len(manifest),
        len({m["person"] for m in manifest}),
        round(len(result) / RATE, 2),
    )


def human(folder, lang):
    # One source file per speaker. Only pair opposite annotated genders within a
    # language. Do not infer identity across arbitrary files in FLEURS.
    with (folder / (lang + ".tsv")).open(encoding="utf8") as f:
        meta = {
            r[1]: r[-1] for r in csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE)
        }
    sources = {}
    with tarfile.open(folder / (lang + ".tar.gz"), "r|gz") as tar:
        for entry in tar:
            key = Path(entry.name).name
            gender = meta.get(key)
            if lang == "id_id" and gender != "MALE":
                continue
            if gender not in ("MALE", "FEMALE") or gender in sources:
                continue
            raw = convert(tar.extractfile(entry).read())
            peak = max(map(abs, raw), default=0)
            if not peak:
                continue
            audio = trim(array("h", (round(x * 24000 / peak) for x in raw)))
            if len(audio) >= 6 * RATE:
                split = min(
                    range(len(audio) // 3, 2 * len(audio) // 3, 160),
                    key=lambda i: max(map(abs, audio[i - 320 : i + 320])),
                )
                pieces = [trim(audio[:split]), trim(audio[split:])]
                if any(
                    len(piece) < 2 * RATE or sum(abs(x) > 250 for x in piece) < 3200
                    for piece in pieces
                ):
                    continue
                sources[gender] = (key, pieces)
            if len(sources) == (1 if lang == "id_id" else 2):
                return [sources[k] for k in ("MALE", "FEMALE") if k in sources]
    raise ValueError("A distinct pair is required")


def dialogue(out, path):
    """DataHive ID preview 6, first 120 s. Channel activity is a proxy, not manual RTTM."""
    import numpy as np

    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != "7bda258078a8115324bc14b6ee70d30635ba3e3ebaa9fd0c64b3e7f0f5b501c3":
        raise ValueError("Unexpected sample")
    pcm = subprocess.check_output(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-threads",
            "1",
            "-i",
            str(path),
            "-t",
            "120",
            "-ar",
            "16000",
            "-f",
            "s16le",
            "pipe:1",
        ]
    )
    frames = np.frombuffer(pcm, dtype="<i2").reshape(-1, 320, 2).astype(np.float32)
    rms = np.sqrt(np.mean(frames**2, axis=1))
    if abs(np.corrcoef(rms.T)[0, 1]) > 0.8:
        raise ValueError("Activity is not independent across channels")
    lines = []
    for k in range(2):
        track = rms[:, k]
        indices = np.flatnonzero(track > max(120, np.percentile(track, 95) * 0.055))
        for span in np.split(indices, np.flatnonzero(np.diff(indices) > 10) + 1):
            if len(span) < 5:
                continue
            a, b = int(span[0]), int(span[-1]) + 1
            lines.append(
                f"SPEAKER id-dialogue 1 {a * 0.02:.2f} {(b - a) * 0.02:.2f} <NA> <NA> p{k} <NA> <NA>"
            )
    (out / "id-dialogue.rttm").write_text("\n".join(lines) + "\n", encoding="ascii")
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-threads",
            "1",
            "-y",
            "-i",
            str(path),
            "-t",
            "120",
            "-ar",
            "16000",
            "-ac",
            "1",
            "-b:a",
            "40k",
            str(out / "id-dialogue.mp3"),
        ],
        check=True,
    )


def stitch(out, ami):
    """Reuse the two-channel ID dialogue and AMI for a scene-change stress case."""
    import wave

    raw = subprocess.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(out / "id-dialogue.mp3"),
            "-f",
            "s16le",
            "pipe:1",
        ]
    )
    if len(raw) != RATE * 2 * 120:
        raise ValueError("Expected exactly 120 seconds of mono Indonesian")
    with wave.open(str(out / "mixed-room.wav"), "wb") as result:
        result.setparams((1, 2, RATE, 0, "NONE", "PCM"))
        result.writeframes(raw)
        with wave.open(str(ami / "EN2002c.wav")) as source:
            assert source.getparams()[:3] == (1, 2, RATE)
            result.writeframes(source.readframes(180 * RATE))
    lines = (out / "id-dialogue.rttm").read_text(encoding="ascii").splitlines()
    for line in (ami / "EN2002c.rttm").read_text(encoding="utf8").splitlines():
        if not line.startswith("SPEAKER "):
            continue
        fields = line.split()
        start = float(fields[3])
        if start >= 180:
            continue
        fields[3] = str(start + 120)
        fields[4] = str(min(180 - start, float(fields[4])))
        fields[7] = "en_" + fields[7]
        lines.append(" ".join(fields))
    (out / "mixed-room.rttm").write_text(
        "\n".join(
            " ".join(["SPEAKER", "mixed-room", *line.split()[2:]]) for line in lines
        )
        + "\n",
        encoding="ascii",
    )


def build(out, fleurs):
    out.mkdir(parents=True, exist_ok=True)
    synth = synthesize()
    for lang in ("id", "en", "mix"):
        for order in ([0, 1, 2, 0, 2, 1], [3, 1, 0, 2, 1, 3, 2, 0]):
            count = len(set(order))
            turns = []
            for i, person in enumerate(order):
                code = ("id" if i % 2 == 0 else "en") if lang == "mix" else lang
                turns.append(synth(i, person, code))
            assemble(out, f"{lang}-{count}", turns, overlap=count == 4)
    if fleurs:
        pairs = {
            code: human(fleurs, corpus)
            for code, corpus in (("id", "id_id"), ("en", "en_us"))
        }
        # The Indonesian test split available here has only male labels.
        # Use one ID clip and one female EN clip for cross-language evaluation.
        assert len(pairs["id"]) == 1
        for lang, people in [("en", [2, 3]), ("mix", [0, 3])]:
            turns = []
            for half in (0, 1):
                for person in people:
                    code = "id" if person < 2 else "en"
                    name, parts = pairs[code][person % 2]
                    turns.append((person, name, code, parts[half]))
            assemble(out, f"{lang}-human", turns)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--fleurs", type=Path)
    parser.add_argument("--dialogue", type=Path)
    parser.add_argument("--ami", type=Path)
    args = parser.parse_args()
    build(args.output, args.fleurs)
    if args.dialogue:
        dialogue(args.output, args.dialogue)
        if args.ami:
            stitch(args.output, args.ami)
