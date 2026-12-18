#!/usr/bin/env python3
"""Hasilkan ikon PNG Recaps (16/48/128) hanya dengan stdlib Python.

Gambar: lingkaran aksen biru dengan huruf "N" putih di tengah,
latar transparan. Ditulis ke apps/extension/public/icons/.

Pakai: python3 scripts/make-icons.py [direktori-output]
"""
import struct
import sys
import zlib
from pathlib import Path

ACCENT = (37, 99, 235, 255)      # biru aksen
WHITE = (255, 255, 255, 255)
TRANSPARENT = (0, 0, 0, 0)


def png_bytes(width: int, height: int, pixels: list[list[tuple[int, int, int, int]]]) -> bytes:
    raw = b""
    for row in pixels:
        raw += b"\x00" + b"".join(struct.pack("BBBB", *px) for px in row)

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)  # 8-bit RGBA
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )


def draw_icon(size: int) -> bytes:
    cx = cy = (size - 1) / 2
    radius = size / 2 - max(1, size // 32)
    # Huruf N dalam kotak tengah: dua tiang vertikal + diagonal.
    nx0, nx1 = size * 0.32, size * 0.68
    ny0, ny1 = size * 0.28, size * 0.72
    stroke = max(1.5, size * 0.11)
    pixels: list[list[tuple[int, int, int, int]]] = []
    for y in range(size):
        row = []
        for x in range(size):
            if (x - cx) ** 2 + (y - cy) ** 2 > radius**2:
                row.append(TRANSPARENT)
                continue
            in_n = False
            if ny0 <= y <= ny1:
                if abs(x - nx0) <= stroke / 2 or abs(x - nx1) <= stroke / 2:
                    in_n = True
                # Diagonal dari kiri-atas ke kanan-bawah.
                t = (y - ny0) / max(1.0, (ny1 - ny0))
                diag_x = nx0 + t * (nx1 - nx0)
                if abs(x - diag_x) <= stroke / 2:
                    in_n = True
            row.append(WHITE if in_n else ACCENT)
        pixels.append(row)
    return png_bytes(size, size, pixels)


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else (
        repo_root / "apps" / "extension" / "public" / "icons"
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    for size in (16, 48, 128):
        path = out_dir / f"icon{size}.png"
        path.write_bytes(draw_icon(size))
        print(f"ditulis {path} ({path.stat().st_size} byte)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
