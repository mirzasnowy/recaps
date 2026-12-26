"""Original fictional meeting fixtures. No customer data or imported recordings."""

ID = [
    "Kita akan membahas jadwal perawatan mesin pompa dengan tim teknis di kantor cabang.",
    "Data terbaru memperlihatkan bahwa tiga wilayah belum mengirim laporan penerimaan barang.",
    "Tolong periksa lagi apakah alamat tujuan sudah sesuai dengan surat yang kami terima.",
    "Selisih biaya perjalanan masih berada di bawah nilai yang disetujui dua bulan lalu.",
    "Maya meminta agar semua peserta menyampaikan masalah yang belum bisa diselesaikan.",
    "Tim pemasaran belum boleh menjanjikan tanggal pengiriman kepada pelanggan baru.",
    "Hari ini kita menyetujui penggunaan ruang pertemuan untuk kegiatan pelatihan pegawai.",
    "Saya sudah meminta bantuan dari bagian umum untuk menyediakan meja dan kursi.",
    "Sejauh ini belum ada perubahan pada rencana pemindahan peralatan kantor.",
    "Keputusan akhir tentang biaya perbaikan akan dibahas bersama kepala bagian pekan depan.",
    "Arif perlu memeriksa catatan yang belum ditandatangani sebelum menyerahkan laporan.",
    "Bagaimana kalau pemeriksaan tahap kedua dilakukan pada hari Selasa setelah makan siang?",
    "Usulan itu sudah dicatat tetapi kita masih menunggu kepastian dari pihak pemasok.",
    "Kita juga perlu memperbarui daftar nomor telepon yang dapat dihubungi di luar jam kerja.",
    "Terima kasih atas masukan dari semua peserta yang hadir secara langsung maupun daring.",
    "Saya akan membagikan catatan ini kepada setiap anggota kelompok setelah pertemuan berakhir.",
]

EN = [
    "Please review the delivery schedule with the warehouse manager before contacting the driver.",
    "There are still three missing signatures on the original copy of the agreement.",
    "We cannot confirm the final price until the supplier sends the updated estimate.",
    "Our team has agreed to open a second registration desk near the south entrance.",
    "Could you send the list of training materials to the new staff members this afternoon?",
    "We need to explain why the previous shipment arrived two days later than expected.",
    "The customer asked for a written response before the end of the working week.",
    "No one has approved the change in the maintenance schedule for the northern region.",
    "Maya will contact the building manager and check the number of available chairs.",
    "A short test of the new equipment is planned for Wednesday morning at ten.",
    "The old machines will remain in service until we receive the replacement parts.",
    "There is enough money in the current budget to cover the cost of transport.",
    "Please remember that the final report must contain a copy of the original invoice.",
    "We decided to keep the morning session open to all members of the department.",
    "I will send a separate invitation once the meeting room has been confirmed.",
    "Thank you for taking the time to read the notes and review the remaining questions.",
]


def holdout():
    """Separate from the rotating long clips. Alternate voices at each pipe."""
    return {
        "id": [
            "Perpustakaan desa menerima kiriman buku baru kemarin sore. "
            "Petugas akan mencatat judul dan jumlah buku sebelum membuka layanan besok.",
            "Peserta lomba diminta membawa botol minum sendiri. "
            "Panitia menyediakan air bersih di dekat pintu masuk lapangan.",
        ],
        "en": [
            "The train leaves at noon. We should buy tickets online and meet outside the station.",
        ],
        "mix": [
            "Kita belum menerima hasil penelitian dari kampus. | "
            "The committee will discuss the findings next month. "
            "Please do not publish the figures until we hear from the researchers.",
            "Petani membutuhkan tambahan benih untuk musim hujan. | "
            "The seeds will arrive next week. | "
            "Sementara itu warga sedang menyiapkan lahan di sebelah sungai.",
        ],
    }


def corpus():
    def rotate(lines, n):
        return " ".join(lines[n:] + lines[:n])

    return {
        "id": [rotate(ID, n) for n in (0, 4, 8, 12)],
        "en": [rotate(EN, n) for n in (0, 5, 10)],
        "mix": [
            " ".join(ID[n : n + 8]) + " | " + " ".join(EN[n : n + 8]) for n in (0, 4, 8)
        ],
    }
