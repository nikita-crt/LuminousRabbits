#!/usr/bin/env python3
"""Read-only KiriKiri 2 XP3 v2 archive inspector and extractor for Luminous Rabbit.

Reads the user's local PC copy of Yosuga no Sora without modifying it, applies
the game's own xp3filter.tjs extraction rule (XOR with the low byte of the
entry's adler32 hash), and writes output to an external work directory outside
the git repository.

Usage:
    python3 tools/xp3_extract.py --game-dir <pc_dir> --out <work_dir> [--list]
    python3 tools/xp3_extract.py --game-dir <pc_dir> --out <work_dir> --archives data.xp3 patch.xp3
"""

from __future__ import annotations

import argparse
import os
import struct
import sys
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import List, Tuple

XP3_MAGIC = b"XP3\r\n \n\x1a\x8bg\x01"
DEFAULT_ORDER = [
    "data.xp3",
    "patch.xp3",
    "char.xp3",
    "event.xp3",
    "parts.xp3",
    "voice.xp3",
    "win11fix_yns.xp3",
]


@dataclass
class Segment:
    compressed: bool
    offset: int
    orig_size: int
    packed_size: int


@dataclass
class Entry:
    name: str
    adlr: int
    orig_size: int
    packed_size: int
    encrypted: bool
    segments: List[Segment]


def parse_index(raw: bytes) -> List[Entry]:
    entries: List[Entry] = []
    pos = 0
    while pos + 12 <= len(raw):
        ctag = raw[pos : pos + 4]
        clen = struct.unpack_from("<Q", raw, pos + 4)[0]
        body = raw[pos + 12 : pos + 12 + clen]
        pos += 12 + clen
        if ctag != b"File":
            continue

        adlr = 0
        orig_size = 0
        packed_size = 0
        encrypted = False
        name = ""
        segments: List[Segment] = []

        sp = 0
        while sp + 12 <= len(body):
            stag = body[sp : sp + 4]
            slen = struct.unpack_from("<Q", body, sp + 4)[0]
            sbody = body[sp + 12 : sp + 12 + slen]
            sp += 12 + slen
            if stag == b"info" and len(sbody) >= 22:
                flags, orig_size, packed_size, name_len = struct.unpack_from("<IQQH", sbody, 0)
                encrypted = (flags & 0x80000000) != 0
                raw_name = sbody[22 : 22 + name_len * 2]
                name = raw_name.decode("utf-16le", errors="replace").replace("\\", "/")
            elif stag == b"segm":
                for off in range(0, len(sbody) - 27, 28):
                    sflags, soff, sorig, spack = struct.unpack_from("<IQQQ", sbody, off)
                    segments.append(Segment((sflags & 7) != 0, soff, sorig, spack))
            elif stag == b"adlr" and len(sbody) >= 4:
                adlr = struct.unpack_from("<I", sbody, 0)[0]

        if name and segments:
            entries.append(Entry(name, adlr, orig_size, packed_size, encrypted, segments))
    return entries


def open_xp3(path: Path) -> List[Entry]:
    with path.open("rb") as f:
        magic = f.read(11)
        if magic != XP3_MAGIC:
            raise ValueError(f"{path.name}: not an XP3 archive")
        idx_off = struct.unpack("<Q", f.read(8))[0]
        if idx_off == 0x17:
            _ver, _flag, _tbl_size, idx_off = struct.unpack("<IBQQ", f.read(21))
        f.seek(idx_off)
        fv = f.read(1)[0]
        if fv == 1:
            cz, _uz = struct.unpack("<QQ", f.read(16))
            raw = zlib.decompress(f.read(cz))
        elif fv == 0:
            uz = struct.unpack("<Q", f.read(8))[0]
            raw = f.read(uz)
        else:
            raise ValueError(f"{path.name}: unsupported index flag {fv}")
    return parse_index(raw)


def read_entry(fp, entry: Entry) -> bytes:
    chunks: List[bytes] = []
    for seg in entry.segments:
        fp.seek(seg.offset)
        blob = fp.read(seg.packed_size)
        if seg.compressed:
            blob = zlib.decompress(blob)
        chunks.append(blob)
    data = b"".join(chunks)
    if entry.encrypted:
        key = entry.adlr & 0xFF
        if key != 0:
            buf = bytearray(data)
            for i in range(len(buf)):
                buf[i] ^= key
            data = bytes(buf)
    return data


def safe_rel(name: str) -> Path:
    parts = [p for p in name.split("/") if p and p not in (".", "..")]
    return Path(*parts) if parts else Path("_unnamed")


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect/extract local KiriKiri 2 XP3 archives.")
    parser.add_argument("--game-dir", type=Path, required=True, help="Folder containing the PC .xp3 files")
    parser.add_argument("--out", type=Path, required=True, help="Output work directory (keep outside git)")
    parser.add_argument("--archives", nargs="*", default=None, help="Specific .xp3 files to process")
    parser.add_argument("--list", action="store_true", help="List counts only without extracting")
    args = parser.parse_args()

    archives = args.archives or [name for name in DEFAULT_ORDER if (args.game_dir / name).is_file()]
    if not archives:
        print(f"No .xp3 files found in {args.game_dir}", file=sys.stderr)
        return 1

    total_files = 0
    for name in archives:
        path = args.game_dir / name
        entries = open_xp3(path)
        total_files += len(entries)
        print(f"{name:18s}  entries={len(entries):5d}  encrypted={sum(e.encrypted for e in entries)}")
        if args.list:
            continue

        out_dir = args.out / path.stem
        out_dir.mkdir(parents=True, exist_ok=True)
        with path.open("rb") as fp:
            for i, entry in enumerate(entries, 1):
                data = read_entry(fp, entry)
                target = out_dir / safe_rel(entry.name)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
                if i % 1000 == 0 or i == len(entries):
                    print(f"  {path.stem}: {i}/{len(entries)}")

    print(f"Done ({total_files} entries across {len(archives)} archive(s)).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
