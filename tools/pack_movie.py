#!/usr/bin/env python3
"""Pack a sequence of movie JPEG frames into a single PSP-fast LRMV v1 file.

LRMV v1 stores zlib-compressed RGB565LE frames (default 320x180) inside ONE file
so a 333 MHz PSP can decode frames with zlib uncompress() in ~3 ms (instead of
~150 ms software libjpeg IDCT) and skip FAT32 directory lookups completely.

Header (24 bytes, little-endian):
    4s  magic       "LRMV"
    I   version     1
    I   width       e.g. 320
    I   height      e.g. 180
    I   fps         e.g. 15
    I   frame_count N

Index table (N * 8 bytes, immediately following header):
    I   offset      byte offset of compressed frame from start of file
    I   comp_size   compressed byte size (zlib level 3)
"""

from __future__ import annotations

import argparse
import struct
import zlib
from pathlib import Path
from typing import Callable, Optional

from PIL import Image


def _rgb_bytes_to_rgb565le(rgb_bytes: bytes) -> bytes:
    """Fast pure-Python RGB888 -> RGB565LE conversion (no numpy required)."""
    out = bytearray((len(rgb_bytes) // 3) * 2)
    j = 0
    for i in range(0, len(rgb_bytes), 3):
        r = rgb_bytes[i]
        g = rgb_bytes[i + 1]
        b = rgb_bytes[i + 2]
        val = ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)
        out[j] = val & 0xFF
        out[j + 1] = (val >> 8) & 0xFF
        j += 2
    return bytes(out)


def pack_frames_to_lrmv(
    frames_dir: Path,
    out_path: Path,
    fps: int = 15,
    width: int = 320,
    height: int = 180,
    level: int = 3,
    progress: Optional[Callable[[float, str], None]] = None,
) -> int:
    frames = sorted(frames_dir.glob("*.jpg"))
    if not frames:
        raise FileNotFoundError(f"No .jpg frames found in {frames_dir}")

    n = len(frames)
    index_off = 24
    data_off = index_off + n * 8
    offsets: list[tuple[int, int]] = []

    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_suffix(".lrmv.tmp")
    with tmp_path.open("wb") as fp:
        fp.write(b"\x00" * data_off)
        cur = data_off
        for idx, fpath in enumerate(frames):
            with Image.open(fpath) as im:
                im = im.convert("RGB")
                if im.size != (width, height):
                    im = im.resize((width, height), Image.Resampling.BILINEAR)
                rgb = im.tobytes()
            raw565 = _rgb_bytes_to_rgb565le(rgb)
            comp = zlib.compress(raw565, level)
            fp.write(comp)
            offsets.append((cur, len(comp)))
            cur += len(comp)
            if progress and (idx % 30 == 0 or idx + 1 == n):
                progress((idx + 1) / n, f"Packing {out_path.name}: {idx + 1}/{n}")

        fp.seek(0)
        fp.write(struct.pack("<4sIIIII", b"LRMV", 1, width, height, fps, n))
        for off, csz in offsets:
            fp.write(struct.pack("<II", off, csz))

    tmp_path.replace(out_path)
    return n


def main() -> int:
    p = argparse.ArgumentParser(description="Pack JPEG frames into a fast PSP LRMV v1 file.")
    p.add_argument("--frames", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--fps", type=int, default=15)
    p.add_argument("--width", type=int, default=320)
    p.add_argument("--height", type=int, default=180)
    args = p.parse_args()
    n = pack_frames_to_lrmv(args.frames, args.out, fps=args.fps, width=args.width, height=args.height)
    mb = args.out.stat().st_size / (1024 * 1024)
    print(f"Packed {n} frames -> {args.out} ({args.width}x{args.height} @ {args.fps} fps, {mb:.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
