## Apa & kenapa

<!-- Dua kalimat: perubahan ini apa, dan kenapa perlu. Satu PR = satu hal kecil. -->

## Cara menguji

<!-- Perintah / langkah manual yang kamu jalankan, beserta hasilnya. -->

## Checklist (Definition of Done, brief Bagian 20)

- [ ] CI hijau (api / web / extension / docker)
- [ ] Tes untuk hal yang kalau salah merugikan pengguna (isolasi data, kuota, penghapusan, auth) ditambah/diubah bila relevan
- [ ] Migrasi baru bila skema berubah (tidak mengedit migrasi lama)
- [ ] Tidak ada secret, token, isi transkrip/audio/dokumen pengguna di kode, log, atau PR ini
- [ ] Query data pengguna memfilter `user_id`; data milik orang lain dijawab 404
- [ ] Dokumentasi diperbarui bila perilaku/cara jalan berubah
- [ ] ADR ditambah bila ada keputusan arsitektur (`docs/adr/`)
- [ ] Angka yang diklaim (latency/WER/biaya) punya bukti ukur di `docs/engineering-notes.md`
