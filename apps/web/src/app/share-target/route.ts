import { NextResponse } from 'next/server';

/**
 * Fallback share target bila service worker belum mengendalikan halaman
 * (mis. PWA baru terinstall). Jalur normal ditangani service worker:
 * file disimpan ke Cache Storage lalu halaman Upload mengambilnya.
 * Di server file tidak disimpan — pengguna diarahkan memilih file manual.
 */
export async function POST(request: Request) {
  return NextResponse.redirect(new URL('/app/new?share=manual', request.url), 303);
}
