# Kontribusi ke Recaps

Recaps dibangun mengikuti dua brief: Brief Produk (apa & kenapa) dan
Brief Teknis (bagaimana). Baca keduanya sebelum mengubah arsitektur.

## Alur kerja Git

- **Branch `main` dilindungi** (branch protection diatur di GitHub
  Settings → Branches, tidak bisa dari file repo):
  - PR wajib untuk masuk ke `main` (tidak ada push langsung).
  - Status check CI wajib hijau: `API (lint, migrasi, tes)`,
    `Web (typecheck, build)`, `Extension (typecheck, build)`,
    `Docker (build image, validasi compose)`.
  - Minimal 1 review (untuk repo solo: review sendiri setelah CI hijau,
    atau matikan syarat review tapi tetap lewat PR).
  - **Squash merge** sebagai satu-satunya cara merge; branch dihapus
    otomatis setelah merge.
  - Force-push dan penghapusan `main` dilarang.
- Nama branch per tugas: `feat/<singkat>`, `fix/<singkat>`,
  `chore/<singkat>`, `docs/<singkat>`, `refactor/<singkat>`,
  `test/<singkat>`, `ci/<singkat>`.
- Satu PR mengerjakan satu hal kecil yang bisa dijelaskan dalam dua
  kalimat. Pesan commit jelas, mis. `fix(api): tolak upload melebihi kuota`.
- Merge hanya setelah CI hijau. Tag rilis `vX.Y.Z` memicu CD (image
  GHCR bertag versi) + GitHub Release.

## CI/CD

- `.github/workflows/ci.yml` — push `main` + semua PR: API (ruff,
  migrasi naik-turun, pytest dengan Postgres pgvector + Redis asli),
  web, extension, build Docker + validasi compose.
- `.github/workflows/cd.yml` — push `main` / tag `v*`: build + push
  image ke GHCR (`ghcr.io/mirzasnowy/recaps-api`, `recaps-web`, tag
  `sha-<pendek>` + `latest` dari main), lalu deploy SSH ke VPS hanya
  bila secrets `DEPLOY_*` terisi (lihat `docs/deployment.md`).
- `.github/workflows/codeql.yml` — analisis Python + JS/TS.
- Dependabot mingguan: pip, npm (web + extension), GitHub Actions, Docker.

## Aturan kerja (ringkas dari brief)

1. Secret tidak masuk git, log, atau chat. Pakai environment variable.
2. Setiap query data pengguna memfilter `user_id`; data milik orang
   lain dijawab 404, bukan 403.
3. Isi transkrip, audio, dokumen, pertanyaan/jawaban tidak ditulis ke log.
4. Tes wajib untuk isolasi data, kuota, penghapusan data, autentikasi.
5. Angka yang diklaim (WER, latency, biaya) harus hasil ukur tertulis
   di `docs/engineering-notes.md` — jangan mengarang.
6. Keputusan arsitektur dicatat sebagai ADR di `docs/adr/`
   (format: Konteks, Keputusan, Alasan, Konsekuensi, Alternatif ditolak).
7. Migrasi yang sudah jalan di environment lain tidak diedit; buat baru.

## Menjalankan lokal

Lihat README.md (target: jalan dalam < 15 menit) dan
`scripts/dev-up.sh`.
