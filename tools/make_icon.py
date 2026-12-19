"""Mahzen simgesini (kasa çarkı) saf Python ile üretir: mahzen/assets/mahzen.png ve mahzen.ico.

Kullanım:  python tools/make_icon.py
Ek paket gerekmez (yalnızca standart kütüphane). Üretilen dosyalar depoya eklidir;
simgeyi değiştirmek istersen bu dosyadaki renkleri/ölçüleri düzenleyip yeniden çalıştır.

ICO düzeni: 16-64 px girişler klasik BMP (DIB) biçimindedir (Tk'nin iconbitmap'i bunu
sorunsuz okur); 256 px giriş PNG'dir (Gezgin ve PyInstaller için).
"""

from __future__ import annotations

import math
import struct
import sys
import zlib
from pathlib import Path

ASSETS = Path(__file__).resolve().parent.parent / "mahzen" / "assets"
ICO_SIZES = (16, 24, 32, 48, 64, 256)
SUPERSAMPLE = 3

BG_TOP = (0x2B, 0x4A, 0x86)
BG_BOTTOM = (0x17, 0x25, 0x45)
DISC = (0x1D, 0x32, 0x5C)
LIGHT = (0xCF, 0xE0, 0xFF)

CORNER = 0.22
RING_OUTER, RING_INNER = 0.33, 0.27
HUB_R = 0.075
SPOKE_HALF_WIDTH = 0.02
KNOB_R = 0.045
SPOKE_LEN = 0.20
SPOKE_ANGLES = (90, 210, 330)  # derece; 90 = yukarı


def _tips() -> list[tuple[float, float]]:
    return [
        (0.5 + SPOKE_LEN * math.cos(math.radians(a)), 0.5 - SPOKE_LEN * math.sin(math.radians(a)))
        for a in SPOKE_ANGLES
    ]


_TIPS = _tips()


def _dist_to_segment(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    dx, dy = bx - ax, by - ay
    t = ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)
    t = max(0.0, min(1.0, t))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def shade(x: float, y: float):
    """Birim karede (x, y) noktasının rengi; şeklin dışındaysa None."""
    cx = min(max(x, CORNER), 1 - CORNER)
    cy = min(max(y, CORNER), 1 - CORNER)
    if math.hypot(x - cx, y - cy) > CORNER:
        return None
    color = tuple(BG_TOP[i] + (BG_BOTTOM[i] - BG_TOP[i]) * y for i in range(3))
    r = math.hypot(x - 0.5, y - 0.5)
    if r <= RING_OUTER:
        color = LIGHT if r >= RING_INNER else DISC
    if r <= HUB_R:
        color = LIGHT
    for tx, ty in _TIPS:
        if _dist_to_segment(x, y, 0.5, 0.5, tx, ty) <= SPOKE_HALF_WIDTH or math.hypot(x - tx, y - ty) <= KNOB_R:
            color = LIGHT
    return color


def render(size: int, ss: int = SUPERSAMPLE) -> list[list[tuple[int, int, int, int]]]:
    """size x size RGBA piksel (düz alfa) üretir; ss x ss alt örnekle yumuşatılır."""
    rows = []
    n = ss * ss
    for py in range(size):
        row = []
        for px in range(size):
            acc_a = 0.0
            acc = [0.0, 0.0, 0.0]
            for sy in range(ss):
                for sx in range(ss):
                    c = shade((px + (sx + 0.5) / ss) / size, (py + (sy + 0.5) / ss) / size)
                    if c is not None:
                        acc_a += 1.0
                        for i in range(3):
                            acc[i] += c[i]
            if acc_a == 0:
                row.append((0, 0, 0, 0))
            else:
                row.append(
                    (
                        round(acc[0] / acc_a),
                        round(acc[1] / acc_a),
                        round(acc[2] / acc_a),
                        round(255 * acc_a / n),
                    )
                )
        rows.append(row)
    return rows


def encode_png(rows) -> bytes:
    height, width = len(rows), len(rows[0])
    raw = b"".join(b"\x00" + b"".join(bytes(p) for p in row) for row in rows)

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )


def encode_dib(rows) -> bytes:
    """ICO içindeki klasik BMP girişi: başlık + alttan üste BGRA + (boş) AND maskesi."""
    size = len(rows)
    header = struct.pack("<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0, 0, 0, 0, 0, 0)
    pixels = b"".join(
        b"".join(bytes((b, g, r, a)) for (r, g, b, a) in row) for row in reversed(rows)
    )
    mask = b"\x00" * (((size + 31) // 32) * 4 * size)
    return header + pixels + mask


def encode_ico(images: list[tuple[int, bytes]]) -> bytes:
    """images: [(boyut, ham giriş baytları)]"""
    count = len(images)
    offset = 6 + 16 * count
    directory, blobs = b"", b""
    for size, data in images:
        directory += struct.pack(
            "<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(data), offset + len(blobs)
        )
        blobs += data
    return struct.pack("<HHH", 0, 1, count) + directory + blobs


def build(out_dir: Path = ASSETS) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    entries = []
    png_256 = b""
    for size in ICO_SIZES:
        rows = render(size)
        if size == 256:
            png_256 = encode_png(rows)
            entries.append((size, png_256))
        else:
            entries.append((size, encode_dib(rows)))
    png_path = out_dir / "mahzen.png"
    ico_path = out_dir / "mahzen.ico"
    png_path.write_bytes(png_256)
    ico_path.write_bytes(encode_ico(entries))
    return png_path, ico_path


if __name__ == "__main__":
    png, ico = build()
    print("yazıldı:", png, ico)
    sys.exit(0)
