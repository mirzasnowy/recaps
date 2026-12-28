/**
 * Satu-satunya tempat menerjemahkan kode error API ke pesan ramah.
 * Bentuk error seragam dari API: { error: { code, message, request_id } }
 */
export class ApiError extends Error {
  code: string;
  status: number;
  requestId?: string;
  constructor(status: number, code: string, message: string, requestId?: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.requestId = requestId;
  }
}

const MESSAGES: Record<string, string> = {
  not_authenticated: 'Sesi kamu sudah berakhir. Masuk lagi untuk melanjutkan.',
  invalid_credentials: 'Email atau kata sandi salah. Periksa lagi, ya.',
  email_taken: 'Email ini sudah terdaftar. Coba masuk, atau pakai email lain.',
  email_not_verified: 'Email kamu belum terverifikasi. Cek kotak masuk untuk tautan verifikasi.',
  invalid_token: 'Tautan ini tidak berlaku atau sudah kedaluwarsa. Minta tautan baru.',
  weak_password: 'Kata sandi minimal 10 karakter.',
  validation_error: 'Ada isian yang belum benar. Periksa lagi formulirnya.',
  rate_limited: 'Terlalu banyak percobaan. Tunggu sebentar, lalu coba lagi.',
  quota_exceeded: 'Kuota cloud habis, termasuk saat memakai penyedia sendiri. Kamu bisa lanjut di Mode Privat.',
  asks_quota_exceeded: 'Batas pertanyaan AI hari ini sudah habis. Coba lagi besok, atau lihat paket Plus.',
  file_too_large: 'File terlalu besar untuk paketmu. Coba file yang lebih kecil.',
  unsupported_format: 'Format file ini belum didukung. Pakai mp3, m4a, wav, mp4, atau webm.',
  unsupported_audio: 'Format audio ini belum didukung. Pakai mp3, m4a, wav, mp4, atau webm.',
  audio_too_long: 'Rekaman ini lebih panjang dari batas paketmu.',
  asr_failed: 'Transkripsi gagal. Coba unggah lagi; kalau tetap gagal, hubungi kami.',
  llm_failed: 'Pembuatan ringkasan atau jawaban gagal. Coba lagi sebentar lagi.',
  llm_unavailable: 'Layanan AI sedang tidak bisa dihubungi. Coba lagi sebentar lagi.',
  groq_unavailable: 'Groq gagal memproses permintaan. Tes koneksi Groq di Pengaturan lalu coba lagi.',
  internal_error: 'Ada yang salah di sisi kami. Sudah tercatat. Coba lagi sebentar lagi.',
  not_found: 'Data ini sudah dihapus atau tidak tersedia di akunmu. Cek akun dan tautannya.',
  forbidden: 'Akun ini belum punya akses. Coba masuk dengan akun pemilik.',
  conflict: 'Permintaan ini bertabrakan dengan keadaan data saat ini. Muat ulang halaman, lalu coba lagi.',
  server_busy: 'Server real-time sedang penuh. Coba lagi beberapa menit lagi.',
  server_overloaded: 'Server real-time sedang kelebihan beban. Sesi dihentikan dengan rapi; coba lagi nanti.',
  asr_lagging: 'Transkripsi live mulai tertinggal dari suara. Teks akan menyusul.',
  no_text_layer: 'PDF ini tidak punya lapisan teks (hasil pindai), jadi belum bisa diindeks.',
  upload_limit: 'Batas unggahan aktif tercapai. Selesaikan unggahan yang masih berjalan atau coba lagi nanti.',
  upload_expired: 'Tautan unggah sudah berakhir. Mulai unggahan baru.',
  private_mode: 'Rekaman Mode Privat tetap di perangkat.',
  document_limits: 'Dokumen melebihi batas pemrosesan. Pisahkan dokumen menjadi beberapa file, lalu unggah satu per satu.',
  document_too_large: 'Dokumen terlalu besar untuk paketmu.',
  kb_quota_exceeded: 'Knowledge base kamu sudah mencapai batas paket. Hapus dokumen lama atau lihat paket Plus.',
  billing_unavailable: 'Pembayaran sedang tidak tersedia. Coba lagi nanti.',
  network_error: 'Tidak bisa menghubungi server. Periksa koneksi internetmu, lalu coba lagi.',
};

export function friendlyMessage(code?: string | null, fallback?: string): string {
  if (code && MESSAGES[code]) return MESSAGES[code];
  if (fallback && fallback.trim()) return fallback;
  return 'Ada yang salah. Coba lagi sebentar lagi.';
}

/** Kode dan request_id tetap tersedia di ApiError untuk pelaporan. */
export function messageForError(err: unknown): string {
  if (err instanceof ApiError) {
    const base = friendlyMessage(err.code, err.message);
    return base;
  }
  if (err instanceof Error && err.message) return err.message;
  return 'Ada yang salah. Coba lagi sebentar lagi.';
}

export function errorCodeOf(err: unknown): string | undefined {
  return err instanceof ApiError ? err.code : undefined;
}

export function isUnauthorized(err: unknown): boolean {
  return err instanceof ApiError && err.status === 401;
}
