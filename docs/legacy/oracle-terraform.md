# Oracle dan Terraform

**Apply terbatas berjalan sebagian pada 26 Desember 2026 WIB.** Target Always Free `ap-singapore-1` A1 Flex 2 OCPU, 12 GB, boot 100 GB Ubuntu 24.04 ARM, 10 VPU/GB. Tidak ada PAYG atau eksperimen kredit. Kredit hanya dengan izin, tanggal hapus dan scope sendiri. Periksa [alokasi resmi](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm) setiap retry. Jangan menganggap kuota membuktikan kapasitas.

## Pemeriksaan tanpa mutasi

Di PowerShell isi nama profil yang sudah tersedia. Jangan membaca private key atau mencetak file config secara utuh.

```powershell
$profile = 'DEFAULT'
$region = 'ap-singapore-1'
oci --version
oci os ns get --profile $profile --region $region
oci iam region-subscription list --profile $profile --region $region --query 'data[].{region:"region-name",home:"is-home-region",status:status}'
oci iam availability-domain list --profile $profile --region $region --compartment-id $tenancy
oci limits value list --profile $profile --region $region --service-name compute --compartment-id $tenancy --all
oci compute instance list --profile $profile --region $region --compartment-id $compartment --all
oci os bucket list --profile $profile --region $region --compartment-id $compartment --all
```

Ambil `$tenancy` dan `$compartment` secara privat dari konfigurasi/Console. Inventaris semua compartment termasuk root dan boot/block volumes per AD. Verifikasi `resource-availability get` dengan nama limit aktual dan AD sesuai scope; kuota positif tidak membuktikan kapasitas hardware. Gunakan OCI CLI/API key yang telah ada. Jangan meminta atau membuat API key baru.

## Rencana Terraform

[Bootstrap](../../infra/terraform/bootstrap/main.tf) terpisah dari [workload](../../infra/terraform/main.tf). Terraform 1.14.5 dan provider oracle/oci 7.32.0. Singapore adalah home region dengan satu AD. CLI 3.99.1 menjalankan `oci osub-subscription subscription subscription list --compartment-id $tenant --region ap-singapore-1 --all`, lalu region `us-ashburn-1`. Keduanya memanggil `list_subscriptions`, GET `https://csaap-e.oracle.com/oalapp/service/onesubs/proxy/20210501/subscriptions`, HTTP 401, code `401`, pesan `HTTP 401 Unauthorized`. Respons tidak menjelaskan penyebab lebih jauh. Alternatif resmi `oci organizations subscription list --compartment-id $tenant --region ap-singapore-1 --all` berhasil. CLOUDCM ACTIVE FREE_TRIAL sejak 25 Desember UTC, akhir `2027-01-23T23:59:59.999000+00:00`, 24 Januari 2027 pukul 06.59.59,999 WIB.

**Bukti operasional.** fmt dan validate lulus. Bootstrap +1 berhasil, lalu plan +13 dengan kunci publik khusus, /32 operator dan penerima asli. Apply awal membuat 10 resource. Nama budget dan alert sempat ditolak HTTP 400, diperbaiki di `bda6a26`. Plan +3 berikutnya membuat dua resource budget. Plan terakhir +1, nol perubahan, nol penghapusan. State list memuat 12 resource workload dan tiga data source. Enam percobaan A1 mengembalikan `500-InternalError, Out of host capacity.` pada Core Instance, main.tf:115. Tidak ada VM, boot atau IP untuk Luna. NSG hanya mengizinkan ingress TCP 22 dari operator /32. Port 80 dan 443 belum dibuka, layanan SSH dan firewall host belum diuji.

Kedua bucket Standard menunjukkan NoPublicAccess, Enabled versioning dan kunci pengelolaan Oracle sesuai [enkripsi Object Storage](https://docs.oracle.com/en-us/iaas/Content/Object/Tasks/encryption.htm). State sekitar 98.549 byte pada pemeriksaan awal. Inisialisasi backend dan siklus lock terjadi saat plan/apply, dua versi objek lock teramati. Belum ada uji bentrok atau pemulihan versi. `LifecyclePolicyNotFound` untuk state, tanpa kebijakan hapus otomatis. Periksa [seluruh versi](https://docs.oracle.com/en-us/iaas/Content/Object/Tasks/usingversioning.htm) dan akses IAM sebelum memperluas operator. Usage API COST DAILY sejak 25 Desember belum menghasilkan baris saat diperiksa. Ini bukan bukti biaya akhir nol. Topic Notifications, subscription dan identitas monitor dikelola terpisah dari state workload. Jangan duplikasi saat retry.

Selama 31 hari nonstop, 2 OCPU dan 12 GB menggunakan 1.488 OCPU-jam dan 8.928 GB-jam dari [alokasi bulanan](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm) 1.500 dan 9.000. Hitung juga penggunaan lain dan pemakaian sebelumnya. Periksa harga image Ubuntu 24.04 ARM, VPU, egress dan semua versi objek. Alarm aktif untuk pengeluaran aktual 1% dari USD 1 per bulan di compartment workload. Periksa biaya bucket state di root secara terpisah. Jangan menganggap alarm sebagai izin belanja.

**Instalasi baru saja.** Jangan inisialisasi ulang bootstrap yang sudah aktif. Untuk prosedur pemulihan gunakan salinan state bootstrap privat di luar repo dan `-state` eksplisit. Dari root repo dengan profil DEFAULT lokal, isi `TF_VAR_tenancy_id` secara privat. Bootstrap memakai state lokal yang wajib dijaga di media terenkripsi dan tidak dicommit.

```bash
terraform -chdir=infra/terraform/bootstrap init
terraform -chdir=infra/terraform/bootstrap validate
terraform -chdir=infra/terraform/bootstrap plan -out=bootstrap.plan
```

**Pada tenancy baru minta izin bootstrap.** Hanya setelah persetujuan jalankan `terraform -chdir=infra/terraform/bootstrap apply bootstrap.plan`. Periksa versioning, IAM privat dan akses lock. Untuk workload buat `backend.local.hcl` privat di direktori Terraform, dengan bucket `recaps-beta-state`, namespace aktual, key unik, region Singapore dan profil DEFAULT. [Backend OCI dan locking](https://developer.hashicorp.com/terraform/language/backend/oci). Gunakan `recaps.local.tfvars` untuk `operator_cidr` IPv4 tunggal /32, `ssh_public_key` tanpa komentar dan `budget_recipient`. Biarkan `open_web=false`. Jangan gunakan input simulasi untuk rencana operasional.

```bash
terraform -chdir=infra/terraform fmt -check -recursive
terraform -chdir=infra/terraform init -backend=false
terraform -chdir=infra/terraform validate
terraform -chdir=infra/terraform init -backend-config=backend.local.hcl
terraform -chdir=infra/terraform plan -var-file=recaps.local.tfvars -out=recaps.plan
terraform -chdir=infra/terraform show -no-color recaps.plan
```

Plan harus menunjukkan compartment, VCN, internet gateway, route table, public subnet tanpa port ingress tak perlu, NSG TCP 22 hanya CIDR operator, TCP 80/443 tertutup sampai perubahan terpisah disetujui, VM A1 Flex Ubuntu ARM LTS non-Marketplace dan boot 100 GB, IP publik, bucket backup privat dan budget/alert bila didukung. Tidak ada LB, NAT berbayar, kapasitas Storage/Compute melebihi kuota, subscription/Marketplace berbayar, aturan publik DB/Redis, aturan default subnet yang memperlebar NSG, atau delete resource yang ada. Terraform plan dan budget bukan jaminan gratis; bandingkan total tenancy, harga dan Billing. Budget adalah alert, bukan proteksi hard stop.

**Periksa scope sebelum apply.** Izin saat ini hanya mencakup retry A1 gratis yang identik. Bila ada perubahan lain, minta keputusan. Setelah verifikasi, `terraform -chdir=infra/terraform apply recaps.plan`. Destroy hanya dengan izin eksplisit setelah snapshot, periksa `terraform plan -destroy -out=destroy.plan` dan konfirmasi resource/namespace, lalu apply plan destroy tersebut. VM dan bucket memakai prevent_destroy sehingga rencana destroy akan ditolak selama perlindungan aktif. Jangan melonggarkannya tanpa tinjauan khusus. Bucket state di luar scope destroy workload. Jangan commit state/vars/plan. Kapasitas A1 penuh: retry terjadwal dengan jeda wajar di home region dan pertimbangkan AD lain di region yang sama jika tersedia. Jangan upgrade PAYG atau mengganti shape tanpa keputusan pemilik. Eksperimen trial diberi tag, compartment/state terpisah dan tanggal hapus. Hapus compute+boot/disk, IP, bucket/versioned objects dan dependensi eksperimen sebelum trial habis dengan izin. Cek ulang Billing dan inventaris setelah selesai.

## Setelah peluncuran

Verifikasi fingerprint via console, SSH key-only tanpa root/password, batasi IP operator di NSG dan firewall, cek `uname -m` = aarch64, `nproc` = 2, `free -h`, `lsblk`, `df -h`, IP dan koneksi outbound, serta log Billing. Docker Compose dari paket resmi, log rotation, DB/Redis internal, registry digest dan backup luar VM. Staging dan smoke ARM dulu. DNS `recaps.id` serta www setelah persetujuan eksplisit.
