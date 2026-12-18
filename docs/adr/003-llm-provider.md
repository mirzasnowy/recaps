# ADR 003: Penyedia LLM

- Status: diterima (penyedia konkret dipilih operator)
- Tanggal: 2026-12-19

## Konteks

Ringkasan, action items, dan tanya jawab butuh LLM berkualitas;
menjalankan LLM besar sendiri di VPS CPU tidak realistis untuk skala
awal. Potongan transkrip/konteks pengguna akan dikirim ke penyedia,
jadi ini keputusan privasi sekaligus biaya.

## Keputusan

LLM lewat API HTTPS di balik antarmuka `LlmClient`
(`complete`/`stream`), model murah untuk ringkasan dan model lebih
kuat hanya untuk Q&A bila perlu. Penyedia, model, dan harga dipilih
operator lewat env (`LLM_PROVIDER`, `LLM_API_KEY`, `LLM_BASE_URL`,
`LLM_MODEL_SUMMARY`, `LLM_MODEL_QA`) dan tabel harga `prices.yaml`.
Timeout + retry terbatas; kegagalan total = event SSE `error`
`llm_unavailable`, bukan koneksi menggantung. Setiap panggilan
mencatat usage + estimasi biaya.

## Alasan

Abstraksi membuat ganti penyedia murah; biaya terkendali lewat cap
per pengguna, cache, dan pemotongan konteks.

## Konsekuensi

Nama penyedia + kebijakan retensi/training-nya WAJIB ditulis di
Kebijakan Privasi sebelum dibuka ke publik. Data pengguna tidak
dipakai melatih model kecuali opt-in eksplisit terpisah. Tanpa
kredensial LLM, fitur ringkasan/tanya nonaktif atau memakai fallback
tes (ADR 004) — tidak boleh berpura-pura menjawab.

## Alternatif yang ditolak

- LLM lokal besar di server: perangkat keras tidak cukup.
- Satu penyedia dikunci keras di kode: sulit ganti saat harga/kualitas berubah.
