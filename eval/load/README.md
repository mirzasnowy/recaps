# Load test & Spike S2

Dua alat (brief teknis 10.4 & 16.4). **Belum ada angka terukur** —
hasilnya nanti ditulis ke `docs/engineering-notes.md` beserta tanggal,
commit, dan spesifikasi server.

## HTTP (k6)

```bash
# Server uji memakai FakeLlmClient agar tidak membakar biaya.
BASE=https://recaps.example TOKEN=<token> k6 run eval/load/k6.js
```

Naikkan beban bertahap 1 → 5 → 10 → 20 pengguna virtual (ubah
`stages` di `k6.js`), catat p95 + error rate, cari bottleneck lewat
metrik (CPU, antrean, koneksi DB), perbaiki **satu hal**, ulangi.

## Sesi live (Spike S2)

```bash
pip install websockets
python3 eval/load/live_client.py --base http://localhost:8000 \
    --token <token-extension> --wav rapat-16k-mono.wav --clients 1
# ulangi --clients 3, 5, 8 pada VPS target
```

Klien mengirim PCM 100 ms sesuai kecepatan nyata dan melaporkan jeda
final terakhir (p50/p95). Tentukan N tertinggi yang p95 jedanya masih
di bawah ~4 detik, setel `MAX_LIVE_SESSIONS` sedikit di bawah N.
Pantau CPU/memori server selama pengujian (mis. `docker stats`).
