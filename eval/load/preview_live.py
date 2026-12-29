"""Local spoken fixture only. Never accepts a production URL or session."""

import asyncio
import json
import math
import os
import statistics
import subprocess
import time
from pathlib import Path

import httpx
import websockets

ORIGIN = "http://127.0.0.1:3210"
API = "http://127.0.0.1:8000"
wav = Path(os.environ["RECAPS_SAMPLE_WAV"])
pcm = subprocess.check_output(
    [
        "ffmpeg",
        "-loglevel",
        "error",
        "-i",
        str(wav),
        "-ar",
        "16000",
        "-ac",
        "1",
        "-f",
        "s16le",
        "-",
    ]
)
# Verified with ffmpeg silencedetect at -34 dB for this 7.263 s, three-phrase fixture.
assert abs(len(pcm) / 32000 - 7.263) < 0.005
ends = [1.253333, 4.119819, 6.457324]


def client():
    return httpx.AsyncClient(
        base_url=API, headers={"origin": ORIGIN}, timeout=90, trust_env=False
    )


async def post(c, path, **data):
    r = await c.post("/api/v1/" + path, json=data)
    if not r.is_success:
        raise ValueError((r.status_code, r.json().get("error", {}).get("code")))
    return r.json()


async def create(c, source):
    await post(c, "preview/session")
    return (
        await post(c, "meetings", title="Synthetic load", source=source, language="en")
    )["id"]


async def batch(ready):
    async with client() as c:
        mid = await create(c, "upload")
        url = (
            await post(
                c,
                f"meetings/{mid}/upload-url",
                filename="speech.wav",
                content_type="audio/wav",
                size_bytes=wav.stat().st_size,
            )
        )["url"]
        assert str(httpx.URL(API).join(url)).startswith(API + "/")
        r = await c.put(
            url, content=wav.read_bytes(), headers={"content-type": "audio/wav"}
        )
        assert r.is_success, r.status_code
        await ready.wait()
        await asyncio.sleep(0.9)
        start = time.perf_counter()
        await post(c, f"meetings/{mid}/complete-upload")
        for _ in range(160):
            status = (await c.get("/api/v1/meetings/" + mid)).json()["status"]
            if status in ("done", "failed"):
                print(
                    "batch", status, round(time.perf_counter() - start, 3), flush=True
                )
                return
            await asyncio.sleep(0.25)
        raise TimeoutError


async def live(ready, n):
    async with client() as c:
        mid = await create(c, "live")
        await post(c, "consents", meeting_id=mid, kind="recording_notice", version="1")
        ticket = (await post(c, "live/ws-ticket", meeting_id=mid))["ticket"]
        async with websockets.connect(
            "ws://127.0.0.1:8000/ws/live?ticket=" + ticket, origin=ORIGIN, proxy=None
        ) as ws:
            await ws.send(
                json.dumps(
                    {
                        "type": "start",
                        "meeting_id": mid,
                        "language": "en",
                        "sample_rate": 16000,
                        "channels": 1,
                        "encoding": "pcm_s16le",
                    }
                )
            )
            assert json.loads(await ws.recv())["type"] == "ready"
            ready.set()
            start = time.perf_counter()
            samples = []

            async def collect():
                async for raw in ws:
                    data = json.loads(raw)
                    if data["type"] == "final":
                        samples.append(
                            (round(time.perf_counter() - start, 4), data["end_ms"])
                        )
                    if data["type"] == "closed":
                        break

            receiver = asyncio.create_task(collect())
            data = pcm * n + b"\0" * 32000
            for offset in range(0, len(data), 1600):
                await asyncio.sleep(
                    max(
                        0,
                        start
                        + min(offset + 1600, len(data)) / 32000
                        - time.perf_counter(),
                    )
                )
                await ws.send(data[offset : offset + 1600])
            await ws.send('{"type":"stop"}')
            await asyncio.wait_for(receiver, 45)
            expected = [i * len(pcm) / 32000 + t for i in range(n) for t in ends]
            if len(samples) != len(expected):
                print(
                    "final mismatch", len(samples), len(expected), samples, flush=True
                )
                return []
            return [
                round(1000 * (s[0] - t)) for s, t in zip(samples, expected, strict=True)
            ]


async def main():
    for count in (1, 2):
        ready = asyncio.Event()
        _, *runs = await asyncio.gather(
            batch(ready), *(live(ready, 3) for _ in range(count))
        )
        times = sorted(v for run in runs for v in run)
        print(count, [len(r) for r in runs], times, flush=True)
        if times:
            print(
                "p50",
                statistics.median(times),
                "p95",
                times[math.ceil(0.95 * len(times)) - 1],
                flush=True,
            )


try:
    asyncio.run(main())
except (AssertionError, ValueError, OSError, httpx.HTTPError, websockets.WebSocketException) as exc:
    print(
        type(exc).__name__,
        str(exc)[:100] if isinstance(exc, (AssertionError, ValueError)) else "failed",
    )
    raise SystemExit(1)
