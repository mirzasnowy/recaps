#!/usr/bin/env python3
"""Klien uji WebSocket live (Spike S2, brief teknis 10.4).

Membaca file wav (16 kHz mono s16le), mengirim frame PCM 100 ms sesuai
kecepatan nyata ke /ws/live, dan mengukur jeda dari akhir pengiriman
audio sampai pesan final terakhir tiba, plus jumlah partial/final.

Pakai:
    pip install websockets
    python3 eval/load/live_client.py \
        --base http://localhost:8000 --token <token-extension> \
        --wav rapat.wav [--clients 5]

Untuk 1/3/5/8 klien bersamaan jalankan --clients N; tiap klien membuat
rapat + tiketnya sendiri. Ukur juga CPU/memori server selama berjalan,
lalu tentukan MAX_LIVE_SESSIONS (p95 jeda final < ~4 detik).
Hasil ditulis ke docs/engineering-notes.md — jangan mengarang angka.
"""
import argparse
import asyncio
import json
import statistics
import sys
import time
import urllib.request
import wave
from pathlib import Path

try:
    import websockets
except ImportError:
    sys.exit("paket websockets belum terpasang: pip install websockets")

FRAME_MS = 100
SAMPLE_RATE = 16000
FRAME_BYTES = SAMPLE_RATE * 2 * FRAME_MS // 1000  # s16le mono: 3200 byte


def api_post(base: str, token: str, path: str, body: dict) -> dict:
    req = urllib.request.Request(
        f"{base.rstrip('/')}{path}",
        data=json.dumps(body).encode(),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as res:
        return json.loads(res.read())


def read_wav_pcm(path: str) -> bytes:
    with wave.open(path, "rb") as w:
        if w.getframerate() != SAMPLE_RATE or w.getnchannels() != 1 or w.getsampwidth() != 2:
            sys.exit(
                f"{path} harus wav 16 kHz mono 16-bit "
                f"(dapat {w.getframerate()} Hz, {w.getnchannels()} kanal, "
                f"{w.getsampwidth() * 8}-bit). Konversi: "
                "ffmpeg -i in -ac 1 -ar 16000 -c:a pcm_s16le out.wav"
            )
        return w.readframes(w.getnframes())


async def run_client(idx: int, base: str, token: str, pcm: bytes) -> dict:
    meeting = api_post(base, token, "/api/v1/meetings",
                       {"title": f"Spike S2 klien {idx}", "source": "live",
                        "language": "auto", "use_kb": True})
    api_post(base, token, "/api/v1/consents",
             {"meeting_id": meeting["id"], "kind": "recording_notice", "version": "1"})
    ticket = api_post(base, token, "/api/v1/live/ws-ticket",
                      {"meeting_id": meeting["id"]})
    ws_url = ticket["ws_url"]
    if "ticket=" not in ws_url:
        sep = "&" if "?" in ws_url else "?"
        ws_url = f"{ws_url}{sep}ticket={ticket['ticket']}"

    finals: list[dict] = []
    partials = 0
    warnings: list[dict] = []
    last_final_at: float | None = None
    audio_sent_done_at: float | None = None

    async with websockets.connect(ws_url, max_size=1 << 20) as ws:
        await ws.send(json.dumps({
            "type": "start", "meeting_id": meeting["id"], "language": "auto",
            "sample_rate": SAMPLE_RATE, "encoding": "pcm_s16le", "channels": 1,
        }))

        async def receiver() -> None:
            nonlocal partials, last_final_at
            async for raw in ws:
                msg = json.loads(raw)
                if msg.get("type") == "partial":
                    partials += 1
                elif msg.get("type") == "final":
                    finals.append(msg)
                    last_final_at = time.monotonic()
                elif msg.get("type") == "warning":
                    warnings.append(msg)
                elif msg.get("type") in ("error", "closed"):
                    print(f"[klien {idx}] {msg}")

        recv_task = asyncio.create_task(receiver())
        started = time.monotonic()
        for offset in range(0, len(pcm), FRAME_BYTES):
            await ws.send(pcm[offset:offset + FRAME_BYTES])
            # Kecepatan nyata: frame ke-n terkirim pada t = n * 100 ms.
            target = started + (offset // FRAME_BYTES + 1) * FRAME_MS / 1000
            await asyncio.sleep(max(0.0, target - time.monotonic()))
        audio_sent_done_at = time.monotonic()
        await ws.send(json.dumps({"type": "stop"}))
        try:
            await asyncio.wait_for(recv_task, timeout=30)
        except asyncio.TimeoutError:
            recv_task.cancel()

    lag = None
    if last_final_at is not None and audio_sent_done_at is not None:
        lag = max(0.0, last_final_at - audio_sent_done_at)
    return {"client": idx, "meeting_id": meeting["id"], "partials": partials,
            "finals": len(finals), "warnings": warnings,
            "last_final_lag_sec": lag}


async def main_async(args: argparse.Namespace) -> int:
    pcm = read_wav_pcm(args.wav)
    print(f"audio {len(pcm) / (SAMPLE_RATE * 2):.1f} detik, {args.clients} klien")
    results = await asyncio.gather(*(
        run_client(i, args.base, args.token, pcm) for i in range(args.clients)
    ))
    lags = [r["last_final_lag_sec"] for r in results if r["last_final_lag_sec"] is not None]
    for r in results:
        print(json.dumps(r, ensure_ascii=False))
    if lags:
        lags_sorted = sorted(lags)
        p95 = lags_sorted[min(len(lags_sorted) - 1, int(0.95 * len(lags_sorted)))]
        print(f"jeda final terakhir: p50={statistics.median(lags):.2f}s "
              f"p95={p95:.2f}s maks={max(lags):.2f}s (n={len(lags)})")
    if args.json:
        Path(args.json).write_text(json.dumps(results, indent=2), encoding="utf-8")
        print(f"hasil ditulis ke {args.json}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://localhost:8000")
    parser.add_argument("--token", required=True, help="token extension (Bearer)")
    parser.add_argument("--wav", required=True, help="wav 16 kHz mono s16le")
    parser.add_argument("--clients", type=int, default=1)
    parser.add_argument("--json", help="tulis hasil per klien ke file JSON")
    return asyncio.run(main_async(parser.parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())
