"""Bounded waveform separation study on fully overlapping synthetic speech."""

import argparse
import hashlib
import json
import statistics
import subprocess
import tempfile
import time
import wave
from pathlib import Path

import torch
from torchaudio.functional import resample
from torchaudio.models import conv_tasnet_base

RATE = 8000  # TorchAudio's published Libri2Mix checkpoint expects 8 kHz.
VOICES = {
    "id": (
        ("id+m3", "Kami akan memeriksa seluruh daftar sebelum jadwal disetujui."),
        ("id+f2", "Pemeriksaan cadangan memerlukan catatan yang lengkap dan jelas."),
        ("id+m5", "Tim kami akan menyiapkan laporan untuk rapat pada Jumat pagi."),
        (
            "id+f4",
            "Tolong kirimkan catatan revisi setelah pertemuan siang ini selesai.",
        ),
    ),
    "en": (
        ("en+m2", "The next delivery is ready for review on Thursday morning."),
        (
            "en+f3",
            "Please bring the written feedback and the revised budget to our meeting.",
        ),
        (
            "en+m5",
            "We should verify the report before sending it to the rest of the team.",
        ),
        ("en+f4", "Everyone agreed to test the export alongside the new upload."),
    ),
}


def synthesize(voice, sentence, path):
    subprocess.run(
        ["espeak-ng", "-v", voice, "-s", "135", "-w", str(path), sentence],
        check=True,
        timeout=10,
    )
    with wave.open(str(path), "rb") as source:
        if (source.getnchannels(), source.getsampwidth()) != (1, 2):
            raise ValueError("Expected mono PCM16 from the fixture generator")
        samples = torch.frombuffer(
            bytearray(source.readframes(source.getnframes())), dtype=torch.int16
        )
        signal = resample(samples.float() / 32768, source.getframerate(), RATE)
    active = torch.where(signal.abs() > 0.012)[0]
    if not len(active):
        raise ValueError("Empty fixture voice")
    return signal[active[0] : active[-1] + 1]


def si_sdr(reference, estimate):
    target = reference - reference.mean()
    output = estimate - estimate.mean()
    projection = target * torch.dot(output, target) / torch.dot(target, target)
    residual = output - projection
    ratio = projection.square().sum().clamp_min(
        1e-8
    ) / residual.square().sum().clamp_min(1e-8)
    return float(10 * torch.log10(ratio))


def evaluate(model, first, second, balance):
    samples = min(len(first), len(second), 6 * RATE)
    if samples < 2 * RATE:
        raise ValueError(
            "Fixture must have at least two seconds of overlapping sources"
        )
    reference = torch.stack((first[:samples], second[:samples]))
    reference /= reference.square().mean(dim=1, keepdim=True).sqrt()
    reference[0] *= 10 ** (balance / 20)
    reference *= 0.9 / reference.sum(dim=0).abs().max()
    mixture = reference.sum(dim=0)
    start = time.monotonic()
    with torch.inference_mode():
        output = model(mixture[None, None])[0]
    elapsed = time.monotonic() - start
    if output.shape != reference.shape or not torch.isfinite(output).all():
        raise ValueError("Invalid separated output")
    before = statistics.mean(si_sdr(source, mixture) for source in reference)
    after = max(
        statistics.mean(
            si_sdr(source, estimate)
            for source, estimate in zip(reference, streams, strict=True)
        )
        for streams in (output, output.flip((0,)))
    )
    return {
        "relative_level_db": balance,
        "duration_seconds": samples / RATE,
        "mixture_sha256": hashlib.sha256(bytes(mixture.untyped_storage())).hexdigest(),
        "input_si_sdr_db": before,
        "separated_si_sdr_db": after,
        "improvement_db": after - before,
        "rtf": elapsed * RATE / samples,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("receipt", type=Path)
    args = parser.parse_args()
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    model = conv_tasnet_base(num_sources=2)
    model.load_state_dict(
        torch.load(args.checkpoint, map_location="cpu", weights_only=True)
    )
    model.eval()
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "voice.wav"
        speech = {
            language: [synthesize(voice, sentence, path) for voice, sentence in voices]
            for language, voices in VOICES.items()
        }
    cases = []
    for group, languages in (("id", "id id"), ("en", "en en"), ("mixed", "id en")):
        left, right = languages.split()
        for index, (a, b, level) in enumerate(
            ((0, 1, 0), (2, 3, -6), (1, 2, 6), (3, 0, 0))
        ):
            row = evaluate(model, speech[left][a], speech[right][b], level)
            cases.append({"case": f"{group}-{index + 1}", "group": group, **row})
    medians = {
        group: statistics.median(
            row["improvement_db"] for row in cases if row["group"] == group
        )
        for group in ("id", "en", "mixed")
    }
    with args.checkpoint.open("rb") as file:
        checkpoint_sha = hashlib.file_digest(file, "sha256").hexdigest()
    cgroup = Path("/sys/fs/cgroup")
    events = dict(
        line.split() for line in (cgroup / "memory.events").read_text().splitlines()
    )
    memory_limit = int((cgroup / "memory.max").read_text())
    cpu = (cgroup / "cpu.max").read_text().split()
    passed = (
        min(medians.values()) >= 3
        and min(row["improvement_db"] for row in cases) >= 0
        and max(row["rtf"] for row in cases) <= 0.40
        and events["oom"] == events["oom_kill"] == "0"
        and memory_limit == 2300 * 1024**2
        and cpu[0] == cpu[1]
    )
    summary = {
        "model_sha256": checkpoint_sha,
        "cases": cases,
        "group_median_improvement_db": medians,
        "peak_bytes": int((cgroup / "memory.peak").read_text()),
        "memory_limit": memory_limit,
        "cpu_max": cpu,
        "oom": int(events["oom"]),
        "oom_kill": int(events["oom_kill"]),
        "audio_screen_passed": passed,
    }
    args.receipt.write_text(json.dumps(summary), encoding="utf8")
    print(json.dumps({key: value for key, value in summary.items() if key != "cases"}))


if __name__ == "__main__":
    main()
