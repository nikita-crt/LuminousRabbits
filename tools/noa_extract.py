#!/usr/bin/env python3
"""Minimal Entis ERISA-Archive (.noa) reader and extractor (unencrypted)."""

import argparse
import os
import struct
from dataclasses import dataclass
from typing import Iterator, List


@dataclass
class NoaEntry:
    name: str
    size: int
    attr: int
    encryption: int
    offset: int
    extra: int


def read_entries(path: str) -> List[NoaEntry]:
    with open(path, "rb") as f:
        header = f.read(64)
        if not header.startswith(b"Entis\x1a\x00\x00"):
            raise ValueError(f"{path}: not an Entis file")
        if b"ERISA-Archive file" not in header[16:48]:
            raise ValueError(f"{path}: not an ERISA-Archive (.noa)")
        rec_id = f.read(8)
        if rec_id != b"DirEntry":
            raise ValueError(f"{path}: expected DirEntry, got {rec_id!r}")
        _rec_size = struct.unpack("<Q", f.read(8))[0]
        count = struct.unpack("<I", f.read(4))[0]
        entries: List[NoaEntry] = []
        for _ in range(count):
            raw = f.read(40)
            if len(raw) < 40:
                raise EOFError(f"{path}: truncated DirEntry table")
            size, attr, enc, offset, _ts, extra, name_len = struct.unpack("<QIIQQII", raw)
            name = f.read(name_len).rstrip(b"\x00").decode("cp932", "replace")
            entries.append(NoaEntry(name=name, size=size, attr=attr, encryption=enc, offset=offset, extra=extra))
        return entries


def iter_files(path: str, prefix: str = "") -> Iterator[tuple[NoaEntry, bytes]]:
    entries = read_entries(path)
    with open(path, "rb") as f:
        for e in entries:
            if prefix and not e.name.lower().startswith(prefix.lower()):
                continue
            if e.encryption != 0:
                raise NotImplementedError(f"{path}:{e.name}: encrypted entry (type={e.encryption})")
            f.seek(0x40 + e.offset)
            rec_id = f.read(8)
            if rec_id == b"filedata":
                rec_size = struct.unpack("<Q", f.read(8))[0]
                yield e, f.read(rec_size)
            else:
                f.seek(e.offset)
                yield e, f.read(e.size)


def extract_archive(path: str, out_dir: str, prefix: str = "") -> int:
    os.makedirs(out_dir, exist_ok=True)
    count = 0
    for e, data in iter_files(path, prefix=prefix):
        # Prevent path traversal; normalize backslashes.
        rel = e.name.replace("\\", "/").lstrip("/")
        if ".." in rel.split("/"):
            continue
        dst = os.path.join(out_dir, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "wb") as out:
            out.write(data)
        count += 1
    return count


def main() -> None:
    ap = argparse.ArgumentParser(description="List or extract unencrypted Entis .noa archives.")
    ap.add_argument("archive", help="Path to .noa file")
    ap.add_argument("-o", "--out", help="Output directory (omit to list only)")
    ap.add_argument("--prefix", default="", help="Only entries starting with this prefix")
    args = ap.parse_args()
    if args.out:
        n = extract_archive(args.archive, args.out, prefix=args.prefix)
        print(f"Extracted {n} files -> {args.out}")
    else:
        for e in read_entries(args.archive):
            if not args.prefix or e.name.lower().startswith(args.prefix.lower()):
                print(f"{e.size:10d}  enc={e.encryption}  0x{e.offset:08x}  {e.name}")


if __name__ == "__main__":
    main()
