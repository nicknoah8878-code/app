"""Generate high-resolution anti-aliased tray PNGs and Windows app.ico using pure Python stdlib."""

from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path


def _clamp(val: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if val < lo else (hi if val > hi else val)


def _smoothstep(edge0: float, edge1: float, x: float) -> float:
    t = _clamp((x - edge0) / (edge1 - edge0))
    return t * t * (3.0 - 2.0 * t)


def _sd_rounded_box(px: float, py: float, bx: float, by: float, r: float) -> float:
    qx = abs(px) - bx + r
    qy = abs(py) - by + r
    return math.hypot(max(qx, 0.0), max(qy, 0.0)) + min(max(qx, qy), 0.0) - r


def _sd_segment(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    pax, pay = px - ax, py - ay
    bax, bay = bx - ax, by - ay
    den = bax * bax + bay * bay
    h = _clamp((pax * bax + pay * bay) / den) if den > 1e-9 else 0.0
    return math.hypot(pax - bax * h, pay - bay * h)


def _sd_lower_arc(px: float, py: float, cy: float, radius: float, half_thick: float) -> float:
    if py >= cy:
        return abs(math.hypot(px, py - cy) - radius) - half_thick
    # Endpoints at (-radius, cy) and (+radius, cy)
    d1 = math.hypot(px + radius, py - cy)
    d2 = math.hypot(px - radius, py - cy)
    return min(d1, d2) - half_thick


def _render_rgba(size: int, listening: bool = False, squircle: bool = False) -> bytes:
    """Render a glossy gradient icon with smooth SDF microphone & soundwave arcs."""
    cx = (size - 1) / 2.0
    cy = (size - 1) / 2.0
    half = size * 0.5
    aa = max(0.015, 2.2 / size)

    if listening:
        top_rgb = (248.0, 113.0, 113.0)
        bot_rgb = (185.0, 28.0, 28.0)
    else:
        top_rgb = (56.0, 189.0, 248.0)
        bot_rgb = (10.0, 88.0, 226.0)

    pixels = bytearray()
    for y in range(size):
        ny = (y - cy) / half
        for x in range(size):
            nx = (x - cx) / half

            if squircle:
                d_bg = _sd_rounded_box(nx, ny, 0.88, 0.88, 0.34)
            else:
                d_bg = math.hypot(nx, ny) - 0.90

            bg_cov = _clamp(0.5 - d_bg / aa)
            if bg_cov <= 0.001:
                pixels.extend((0, 0, 0, 0))
                continue

            # Diagonal vibrant gradient + subtle top radial gloss
            t = _clamp((nx + ny + 1.4) / 2.8)
            r = top_rgb[0] * (1.0 - t) + bot_rgb[0] * t
            g = top_rgb[1] * (1.0 - t) + bot_rgb[1] * t
            b = top_rgb[2] * (1.0 - t) + bot_rgb[2] * t

            gloss = max(0.0, 1.0 - math.hypot(nx + 0.15, ny + 0.45) / 1.1)
            gloss_amt = (gloss ** 2.2) * 0.30
            r = r + (255.0 - r) * gloss_amt
            g = g + (255.0 - g) * gloss_amt
            b = b + (255.0 - b) * gloss_amt

            # Subtle inner rim light
            rim = _smoothstep(-0.08, 0.0, d_bg) * (1.0 - _smoothstep(0.0, 0.03, d_bg))
            r = min(255.0, r + rim * 28.0)
            g = min(255.0, g + rim * 32.0)
            b = min(255.0, b + rim * 38.0)

            # White microphone SDF geometry
            d_capsule = _sd_rounded_box(nx, ny + 0.17, 0.165, 0.275, 0.165)
            d_arc = _sd_lower_arc(nx, ny, -0.04, 0.285, 0.044)
            d_stem = _sd_segment(nx, ny, 0.0, 0.245, 0.0, 0.435) - 0.044
            d_base = _sd_segment(nx, ny, -0.175, 0.445, 0.175, 0.445) - 0.044

            d_mic = min(d_capsule, d_arc, d_stem, d_base)
            mic_cov = _clamp(0.5 - d_mic / aa)

            # Subtle twin soundwave arcs on left & right in app icon
            wave_cov = 0.0
            if squircle:
                for side in (-1.0, 1.0):
                    wx = (nx - side * 0.42)
                    if side * wx >= -0.02 and abs(ny + 0.10) <= 0.26:
                        d_w = abs(math.hypot(nx, ny + 0.10) - 0.50) - 0.028
                        wave_cov = max(wave_cov, _clamp(0.5 - d_w / aa) * 0.58)

            fg_cov = max(mic_cov, wave_cov)
            r_out = r * (1.0 - fg_cov) + 255.0 * fg_cov
            g_out = g * (1.0 - fg_cov) + 255.0 * fg_cov
            b_out = b * (1.0 - fg_cov) + 255.0 * fg_cov

            pixels.extend((
                int(_clamp(r_out, 0.0, 255.0)),
                int(_clamp(g_out, 0.0, 255.0)),
                int(_clamp(b_out, 0.0, 255.0)),
                int(_clamp(bg_cov * 255.0, 0.0, 255.0)),
            ))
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

    idle_png = _encode_png(64, 64, _render_rgba(64, listening=False, squircle=False))
    listening_png = _encode_png(64, 64, _render_rgba(64, listening=True, squircle=False))

    (icons_dir / "tray_idle.png").write_bytes(idle_png)
    (icons_dir / "tray_listening.png").write_bytes(listening_png)

    ico_blobs = [
        (s, _encode_png(s, s, _render_rgba(s, listening=False, squircle=True)))
        for s in (16, 24, 32, 48, 64, 128, 256)
    ]
    (icons_dir / "app.ico").write_bytes(_encode_ico(ico_blobs))
    print(f"Generated icons in {icons_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
