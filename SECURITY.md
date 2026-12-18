# Kebijakan Keamanan

## Melaporkan kerentanan

Jangan membuka issue publik untuk kerentanan. Laporkan secara privat
lewat GitHub Security Advisories repo ini
(**Security → Report a vulnerability**), atau hubungi pengelola lewat
kanal kontak di halaman web Recaps.

Sertakan: langkah reproduksi, dampak yang kamu lihat, dan versi/commit
yang diuji. Jangan mengakses, mengubah, atau mengunduh data pengguna
lain saat pengujian; gunakan akunmu sendiri.

Kami berusaha membalas laporan dalam 7 hari. Perbaikan dirilis lewat
PR + deploy biasa; kredit diberikan bila kamu berkenan.

## Ruang lingkup

- Aplikasi web, API, stream service, dan Chrome extension di repo ini.
- Di luar ruang lingkup: penyedia pihak ketiga (LLM, object storage,
  pembayaran sandbox), serangan rekayasa sosial, dan temuan yang
  membutuhkan akses fisik ke perangkat pengguna.

## Praktik keamanan proyek

Ringkasan ada di brief teknis Bagian 17 dan `docs/architecture.md`:
HTTPS + HSTS, cookie HttpOnly/Secure/SameSite=Lax, hash password
argon2id, token sesi/API disimpan sebagai hash, rate limit, validasi
upload, bucket privat dengan presigned URL berumur pendek, query
berparameter dengan filter `user_id`, secret hanya di environment
variable / GitHub Secrets, Dependabot + CodeQL, backup terenkripsi.
