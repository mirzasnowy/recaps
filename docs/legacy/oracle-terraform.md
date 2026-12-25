# Oracle dan Terraform

**Target disetujui untuk perencanaan.** Home region `ap-singapore-1`. A1 Flex 2 OCPU/12 GB dan boot volume 100 GB. Verifikasi sisa 200 GB blok total termasuk boot/disk yang sudah ada, batas Object Storage 10 GB untuk anggaran awal dan egress sesuai akun. Kredit trial USD 300 untuk eksperimen yang disetujui terpisah. Tanggal sekitar 24 Januari 2027 adalah perkiraan pemilik, cek persis pada Console Billing/Free Trial. Tidak ada bukti kapasitas fisik A1 sampai provision sukses. [Oracle Free Tier](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier.htm) · [Limits](https://docs.oracle.com/en-us/iaas/Content/General/service-limits/view-tenancy.htm).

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

`infra/terraform/` belum dibuat pada snapshot dokumentasi. Target menggunakan `oracle/oci`, profil yang sama, provider terkunci. Backend OCI native menyimpan state dan lock di bucket privat versioned. Bootstrap bucket adalah operasi write terpisah yang perlu persetujuan. Pisahkan state dari bucket backup, biaya dan retensi dihitung bersama. Jangan meluncurkan init migration ke backend yang salah. [HashiCorp OCI backend](https://developer.hashicorp.com/terraform/language/backend/oci).

Setelah kode tersedia, dari direktori repo:

```bash
terraform -chdir=infra/terraform fmt -check -recursive
terraform -chdir=infra/terraform init -backend=false
terraform -chdir=infra/terraform validate
terraform -chdir=infra/terraform init -backend-config=backend.local.hcl
terraform -chdir=infra/terraform plan -var-file=recaps.local.tfvars -out=recaps.plan
terraform -chdir=infra/terraform show -no-color recaps.plan
```

Plan harus menunjukkan compartment, VCN, internet gateway, route table, public subnet tanpa port ingress tak perlu, NSG TCP 22 hanya CIDR operator, TCP 80/443 publik, VM A1 Flex Ubuntu ARM LTS non-Marketplace dan boot 100 GB, IP publik, bucket backup privat dan budget/alert bila didukung. Tidak ada LB, NAT berbayar, kapasitas Storage/Compute melebihi kuota, subscription/Marketplace berbayar, aturan publik DB/Redis, aturan default subnet yang memperlebar NSG, atau delete resource yang ada. Terraform plan dan budget bukan jaminan gratis; bandingkan total tenancy, harga dan Billing. Budget adalah alert, bukan proteksi hard stop.

**Tahan sebelum apply.** Setelah izin, `terraform -chdir=infra/terraform apply recaps.plan`. Destroy hanya dengan izin eksplisit setelah snapshot, periksa `terraform plan -destroy -out=destroy.plan` dan konfirmasi resource/namespace, lalu apply plan destroy tersebut. Bucket state di luar scope destroy workload. Jangan commit state/vars/plan. Kapasitas A1 penuh: retry terjadwal dengan jeda wajar di home region dan pertimbangkan AD lain di region yang sama jika tersedia. Jangan upgrade PAYG atau mengganti shape tanpa keputusan pemilik. Eksperimen trial diberi tag, compartment/state terpisah dan tanggal hapus. Hapus compute+boot/disk, IP, bucket/versioned objects dan dependensi eksperimen sebelum trial habis dengan izin. Cek ulang Billing dan inventaris setelah selesai.

## Setelah peluncuran

Verifikasi fingerprint via console, SSH key-only tanpa root/password, batasi IP operator di NSG dan firewall, cek `uname -m` = aarch64, `nproc` = 2, `free -h`, `lsblk`, `df -h`, IP dan koneksi outbound, serta log Billing. Docker Compose dari paket resmi, log rotation, DB/Redis internal, registry digest dan backup luar VM. Staging dan smoke ARM dulu. DNS `recaps.id` serta www setelah persetujuan eksplisit.
