# Observability

**Saat snapshot** API memiliki log JSON/Prometheus, API dan stream memiliki health check, readiness produksi memeriksa DB, Redis, storage dan embedding, serta hanya mengembalikan status. Rincian tersedia di dev. B12 menunggu uji end-to-end. Sentry API/stream opsional. Pengirim kategori error browser tanpa body/detail ada, di luar Mode Privat/Pengaturan. Belum ada bukti SDK Sentry aktif. Jalur alarm Tencent dibuktikan terpisah di bawah. [Metrik dan Sentry](../../apps/api/app/observability.py) · [API](../../apps/api/app/main.py) · [Browser](../../apps/web/src/lib/report-failure.ts). Draft timer dan laporan antrean belum diaktifkan pada deployment publik.

**Target** Prometheus dan Grafana di Oracle setelah baseline sumber daya. Usulan awal Prometheus scrape 30–60 detik, retensi 48 jam / 512 MB, cap RAM 256 MB. Grafana cap 256 MB, viewer diakses privat, tanpa registrasi publik. Pertahankan metrik internal, label hanya service/route template/class/status. Dengan beberapa proses/wadah, scrape masing-masing atau pakai agregasi yang benar; jangan menganggap scrape API mencakup worker/stream. Loki opsional setelah struktur log tervalidasi. Retensi awal 48 jam, bounded disk dan label service/level, tanpa user ID/URL/token atau tinggi kardinalitas. Tencent memantau ketersediaan dari luar Oracle. Hindari memasang Grafana/Prometheus/Loki di Tencent.

## Pembagian pemantauan

| Lokasi | Tugas untuk Recaps | Cara membuktikan |
|---|---|---|
| Oracle | Origin, log aplikasi per request ID, metrik RAM, disk, worker, antrean, kegagalan HTTP, biaya dan hasil backup. Dashboard privat setelah staging stabil. | Picu kegagalan sintetis dan catat alarm serta pemulihan tanpa isi rapat atau token. |
| Tencent Jakarta | Monitor independen untuk DNS, HTTPS, TLS dan status minimal `/readyz`. Kirim alarm dan pemulihan meski origin mati. Setelah staging stabil, layani halaman status/maintenance terpisah. Simpan juga backup kedua terenkripsi dan jalankan tugas ringan. | Uji putus dan pulihnya origin di staging. Verifikasi waktu terima alarm dan pemulihan. Halaman status harus tetap tersedia tanpa Oracle dan cukup menunjukkan dampak layanan. |

### Implementasi Tencent, 26 Desember 2026 WIB

SSH operator terverifikasi sebelum perubahan. Caddy dan NATS tetap aktif pada 80/443 dan konfigurasinya tidak diubah. Tencent bukan proxy trafik aplikasi. Hanya Luna mengatur DNS. Status publik menunggu routing terpisah. [Probe](../../ops/external_probe.py) dan timer `ae3a4db` berjalan dengan status maintenance selama IP origin belum tersedia. Sesi drill menghasilkan 12 alarm dan 12 recovery di file privat, tanpa memakai data pelanggan. DNS, TLS, /readyz dan umpan telemetri origin belum diuji end-to-end.

- [Publisher](../../ops/ons_alerts.py) `c42203e` memproses transisi alarm/pulih yang diizinkan. Timer 45 detik, maksimal 6 upaya per jam dan 24 per 24 jam, jeda 30 detik global dan 300 detik untuk kode dan status sama. Kegagalan ikut dihitung. Antrean bergerak setelah tanda terima. Gangguan antara publish dan penyimpanan tanda terima dapat menghasilkan duplikat. Batas ini di aplikasi, bukan batas IAM atau tenancy. [Kuota Notifications](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm) berlaku bersama. Tiga tes Linux tanpa jaringan lulus.
- SMTP aplikasi tetap terpisah dan belum aktif. Dua pesan manual `RC-1225-231223` dari laptop diterima. Timer systemd di Tencent kemudian menerbitkan sepasang TEST `TCN-1225-232354` setelah SSH penjadwalan ditutup, dua HTTP 202 dan konfirmasi kedua email dari pemilik. Ini simulasi antrean, belum pemadaman staging. Jika layanan regional Notifications ikut mati, audit lokal tetap ada dan pengiriman tertunda. Pemilik mengonfirmasi kedua email TEST berikutnya pada 26 Desember. Izin uji sudah terpakai.
- Grafana Oracle kelak mengirim email langsung dan memakai [webhook contact point](https://grafana.com/docs/grafana/latest/alerting/configure-notifications/manage-contact-points/integrations/webhook-notifier/) melalui tunnel privat menuju Tencent, loopback port 18765, POST /grafana dengan bearer. Uji bentuk payload saja menghasilkan 403 tanpa token, 400 kode tak dikenal dan 204 untuk alarm/pulih. Hanya waktu, kode, status dan penanda uji disimpan. Email Grafana tidak dikirim ulang oleh publisher. Grafana, tunnel dan contact point aktual belum terpasang.

### Batas identitas pengirim

Gunakan identitas mesin terpisah. IAM mewajibkan email primer saat pembuatan user di domain ini. Pembuatan generik sempat mengaktifkan kapabilitas password. Jangan aktivasi password. Administrator menonaktifkan enam jenis kredensial termasuk password console sebelum memberikan policy. Pemeriksaan IAM dan Identity Domains setelah tautan dibuka menunjukkan console password false, hanya API key true dan tidak ada waktu login berhasil yang tercatat. Satu key, satu anggota, satu grup. Root memiliki satu policy Administrators dan satu-satunya compartment aktif adalah beta, dengan satu policy khusus. [Hak operasi](https://docs.oracle.com/en-us/iaas/Content/Identity/policyreference/notificationpolicyreference.htm) dan [kondisi operasi](https://docs.oracle.com/en-us/iaas/Content/Identity/policyreference/policyreference_topic-General_Variables_for_All_Requests.htm).

```text
Allow group id <publisher-group> to {ONS_TOPIC_PUBLISH} in compartment id <recaps-beta> where request.operation = 'PublishMessage'
```

Awalnya tanpa kondisi operasi, GetTopic mengembalikan 200 dengan metadata cocok. Sesudah diperketat, dua publish timer otomatis `TCN-1225-233435` diterima OCI dengan 202 pada 06.35.16 dan 06.36.02 WIB. Pemilik mengonfirmasi ALARM dan RECOVERED keduanya masuk. Audit hanya memuat waktu, kode, status, antrean, offset, hasil dan hash pendek tanda terima. Hasil uji negatif menggunakan signer yang sama dari Tencent sebagai berikut.

| Permintaan | Hasil |
|---|---|
| GetTopic, ListTopics, GetSubscription, ListSubscriptions | 404 NotAuthorizedOrNotFound |
| UpdateTopic dan DeleteTopic bersyarat | 404 NotAuthorizedOrNotFound. If-Match sengaja berbeda dari ETag aktual. Operator mengonfirmasi ETag tidak berubah, topik dan langganan tetap ACTIVE. |
| ListInstances, ListPolicies, ListBootVolumes dan ListVCNs di root dan beta | 404 NotAuthorizedOrNotFound |
| ListBuckets di root dan beta | 404 NamespaceNotFound |
| GetCompartment beta | 404 NotAuthorizedOrNotFound |
| ListCompartments dari root | HTTP 200. Default, ACCESSIBLE dan ANY masing-masing menampilkan satu entri beta tanpa halaman lanjutan. Metadata nama compartment terlihat. |
| GetBucket dan ListObjects untuk state root dan backup beta yang sudah diverifikasi ada | 404 BucketNotFound |

Audit kredensial dari laptop dan Tencent mencocokkan identitas dan fingerprint khusus. Operator termasuk anggota Administrators dan publisher tidak. Pada 20 file yang diperiksa, tidak ada penanda admin, satu kunci cocok dan nol kunci tak dikenal. Cakupan meliputi unit Recaps, direktori monitor, signer, state probe, konfigurasi probe dan lokasi OCI standar root, ubuntu dan sistem. Tidak ditemukan profil default OCI. Ini bukan pemeriksaan seluruh layanan lain atau cadangan lama VPS.

Jangan memperluas ke use ons-topics. IAM membatasi operasi dan compartment. Ia tidak membatasi isi atau frekuensi pesan dan izin ini mencakup topik lain bila kelak ditambahkan dalam compartment yang sama. Belum ada compartment saudara atau VM aktual untuk menguji akses item per ID. Tidak ada izin baru untuk resource itu dalam policy yang terlihat.

| Alert awal | Respons |
|---|---|
| Origin gagal satu pemeriksaan aktif atau TLS kurang dari 14 hari | Cek DNS, Caddy dan dependensi. Cek dari Tencent. |
| Disk tersedia <5 GB atau RAM tersedia <200 MB | Hentikan eksperimen, periksa volume/temp/queue, ukur headroom; jangan hapus DB. |
| Backup gagal atau lebih tua dari 27 jam | Perbaiki timer/storage/kunci dan lakukan drill. |
| Worker tanpa heartbeat atau backlog >5 | Periksa CPU/ASR/Redis/limit lalu batasi admission dan retry idempotent. |
| Anggaran reservasi LLM ≥80% | Bandingkan dashboard provider, kurangi beban atau hentikan jalur berbayar. |
| Sedikitnya 5 respons 5xx dalam 5 menit | Bandingkan rilis, latensi, route dan sumber, inspeksi request ID, rollback bila perlu. |

Usulan ambang ditinjau sesudah data staging. Uji alert buatan dan recovery ke penerima yang disetujui. Monitor Tencent jangan mengirim body health, log error atau identitas pengguna. Lihat [runbook](runbook.md).
