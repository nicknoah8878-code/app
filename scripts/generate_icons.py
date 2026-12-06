"""Generate tray PNGs and Windows app.ico using pure Python standard library (zero extra deps)."""

from __future__ import annotations

import struct
import zlib
from pathlib import Path


def _render_rgba(size: int, bg_rgba: tuple[int, int, int, int]) -> bytes:
    """Render an anti-aliased circular badge with a white microphone glyph."""
    r0, g0, b0, a0 = bg_rgba
    cx = (size - 1) / 2.0
    cy = (size - 1) / 2.0
    outer_r = size * 0.45

    pixels = bytearray()
    for y in range(size):
        for x in range(size):
            dx = x - cx
            dy = y - cy
            dist = (dx * dx + dy * dy) ** 0.5

            nx = dx / (size * 0.5)
            ny = dy / (size * 0.5)

            in_mic_head = (-0.17 <= nx <= 0.17) and (-0.42 <= ny <= 0.05)
            in_stem = (-0.05 <= nx <= 0.05) and (0.05 <= ny <= 0.34)
            in_base = (-0.24 <= nx <= 0.24) and (0.30 <= ny <= 0.40)

            if dist <= outer_r - 0.8:
                if in_mic_head or in_stem or in_base:
                    pixels.extend((255, 255, 255, 255))
                else:
                    pixels.extend((r0, g0, b0, a0))
            elif dist <= outer_r + 0.5:
                alpha = int(max(0.0, min(1.0, outer_r + 0.5 - dist)) * a0)
                pixels.extend((r0, g0, b0, alpha))
            else:
                pixels.extend((0, 0, 0, 0))
    return bytes(pixels)


def _encode_png(width: int, height: int, rgba: bytes) -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    raw_rows = bytearray()
    stride = width * 4
    for y in range(height):
        raw_rows.append(0)
        raw_rows.extend(rgba[y * stride : (y + 1) * stride])

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(raw_rows), level=9)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def _encode_ico(png_blobs: list[tuple[int, bytes]]) -> bytes:
    header = struct.pack("<HHH", 0, 1, len(png_blobs))
    offset = 6 + 16 * len(png_blobs)
    entries = bytearray()
    data = bytearray()
    for size, blob in png_blobs:
        dim = 0 if size >= 256 else size
        entries.extend(struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(blob), offset))
        data.extend(blob)
        offset += len(blob)
    return header + bytes(entries) + bytes(data)


def main() -> int:
    repo_root = Path(__file__).resolve().parents[1]
    icons_dir = repo_root / "assets" / "icons"
    icons_dir.mkdir(parents=True, exist_ok=True)

    idle_png = _encode_png(64, 64, _render_rgba(64, (107, 114, 128, 255)))
    listening_png = _encode_png(64, 64, _render_rgba(64, (220, 38, 38, 255)))

    (icons_dir / "tray_idle.png").write_bytes(idle_png)
    (icons_dir / "tray_listening.png").write_bytes(listening_png)

    ico_blobs = [
        (s, _encode_png(s, s, _render_rgba(s, (16, 185, 129, 255))))
        for s in (16, 32, 48, 64, 128)
    ]
    (icons_dir / "app.ico").write_bytes(_encode_ico(ico_blobs))
    print(f"Generated icons in {icons_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
