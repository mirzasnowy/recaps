# Observability

**Saat snapshot** API memiliki log JSON/Prometheus, API dan stream memiliki health check, readiness produksi memeriksa DB, Redis, storage dan embedding, serta hanya mengembalikan status. Rincian tersedia di dev. B12 menunggu uji end-to-end. Sentry API/stream opsional. Pengirim kategori error browser tanpa body/detail ada, di luar Mode Privat/Pengaturan. Belum ada bukti pengiriman alert/SDK ke layanan aktif. [Metrik dan Sentry](../../apps/api/app/observability.py) · [API](../../apps/api/app/main.py) · [Browser](../../apps/web/src/lib/report-failure.ts). Draft timer dan laporan antrean belum diaktifkan pada deployment publik.

**Target** Prometheus dan Grafana di Oracle setelah baseline sumber daya. Usulan awal Prometheus scrape 30–60 detik, retensi 48 jam / 512 MB, cap RAM 256 MB. Grafana cap 256 MB, viewer diakses privat, tanpa registrasi publik. Pertahankan metrik internal, label hanya service/route template/class/status. Dengan beberapa proses/wadah, scrape masing-masing atau pakai agregasi yang benar; jangan menganggap scrape API mencakup worker/stream. Loki opsional setelah struktur log tervalidasi. Retensi awal 48 jam, bounded disk dan label service/level, tanpa user ID/URL/token atau tinggi kardinalitas. Tencent hanya cek HTTPS/TLS dari luar + alert. Hindari memasang Grafana/Prometheus/Loki di Tencent.

| Alert awal | Respons |
|---|---|
| Origin/public down 2 kali berturut-turut atau TLS kurang dari 14 hari | Cek DNS, Caddy dan dependensi. Cek dari Tencent. |
| Disk tersedia <5 GB atau RAM tersedia <200 MB | Hentikan eksperimen, periksa volume/temp/queue, ukur headroom; jangan hapus DB. |
| Backup lebih tua dari 27 jam atau restore drill gagal | Perbaiki timer/storage/kunci dan lakukan drill. |
| Worker tanpa heartbeat atau backlog >5; gagal ≥3 pekerjaan per jam | Periksa CPU/ASR/Redis/limit lalu batasi admission dan retry idempotent. |
| Anggaran reservasi LLM ≥80% | Bandingkan dashboard provider, kurangi beban atau hentikan jalur berbayar. |
| 5xx atau error frontend melonjak | Bandingkan rilis, latensi, route dan sumber, inspeksi request ID, rollback bila perlu. |

Usulan ambang ditinjau sesudah data staging. Uji alert buatan dan recovery ke penerima yang disetujui. Monitor Tencent jangan mengirim body health, log error atau identitas pengguna. Lihat [runbook](runbook.md).
