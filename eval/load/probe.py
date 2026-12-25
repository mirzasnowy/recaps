"""Bounded read workload on the private QA container. No external target option."""
import json
import math
import secrets
import time
from concurrent.futures import ThreadPoolExecutor

import httpx

BASE = "http://127.0.0.1:8000/api/v1"
PATHS = ("/me", "/meetings", "/usage", "/device/notes")


def session():
    client = httpx.Client(base_url=BASE, timeout=6, trust_env=False)
    response = client.post("/auth/register", json={
        "email": secrets.token_hex(6) + "@example.org",
        "password": secrets.token_urlsafe(25),
        "accept_terms": True,
    })
    response.raise_for_status()
    return client


def read(client):
    samples = []
    for _ in range(6):
        for path in PATHS:
            start = time.perf_counter()
            reply = client.get(path)
            reply.raise_for_status()
            reply.json()
            samples.append(1000 * (time.perf_counter() - start))
            time.sleep(0.08)
    return samples


if __name__ == "__main__":
    clients = [session() for _ in range(4)]
    for count in (1, 2, 4):
        start = time.perf_counter()
        with ThreadPoolExecutor(count) as pool:
            samples = sorted(x for run in pool.map(read, clients[:count]) for x in run)
        print(json.dumps({
            "users": count, "http_2xx": len(samples),
            "rps": round(len(samples) / (time.perf_counter() - start), 1),
            "p95_ms": round(samples[math.ceil(0.95 * len(samples)) - 1], 1),
            "max_ms": round(max(samples), 1),
        }), flush=True)
    for client in clients:
        client.close()
