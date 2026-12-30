#!/usr/bin/env python3
"""Compile Yosuga no Sora KAG (.ks) scripts into compact binary LRVN files for PSP.

Merges patch/ overrides over data/scenario/ (matching KiriKiri 2 precedence) and
emits a compact instruction stream plus a scenario index into an external work
directory outside the git repository.

Binary format (LRVN v1, little-endian):
  Header: b"LRVN" + u32 version(1) + u32 op_count + u32 string_table_bytes
  Ops:    repeated { u8 opcode, u8 argc, u16 reserved, argc * u32 string_id }
  StrTab: u32 count + repeated { u16 byte_len, utf-8 bytes }

Usage:
    python3 tools/kag_compile.py --work /mnt/BIG_GAMES/YosugaNoSoraPSP-work
"""

from __future__ import annotations

import argparse
import re
import struct
from pathlib import Path
from typing import Dict, List, Tuple

OP_TEXT = 1          # args: [speaker, voice, line]
OP_HITRET = 2        # args: [id]
OP_CG = 3            # args: [file]
OP_CHAR = 4          # args: [file, x, y, order]
OP_CLEAR_CHAR = 5    # args: [id]
OP_UPDATE = 6        # args: [time, rule]
OP_BGM = 7           # args: [file, fade]
OP_STOP_BGM = 8      # args: [fade]
OP_SE = 9            # args: [file, fade]
OP_STOP_SE = 10      # args: []
OP_BLACKOUT = 11     # args: [time]
OP_CHANGE = 12       # args: [target]
OP_WAIT = 13         # args: [time]
OP_EYECATCH = 14     # args: [type]
OP_HIDE = 15         # args: []
OP_ADD_SELECT = 16   # args: [text, hint]
OP_START_SELECT = 17 # args: []
OP_ON_FLAG = 18      # args: [id]
OP_ON_GLOBAL_FLAG = 19 # args: [id]
OP_IF = 20           # args: [expr, false_target_pc]
OP_JUMP = 21         # args: [target_pc]
OP_FLASH = 22        # args: [color, time]
OP_ENV_SE = 23       # args: [file, fade]
OP_STOP_ENV_SE = 24  # args: [id]
OP_MOVE = 25         # args: [id, mx, my, time]
OP_LEAVE = 26        # args: [id, mx, my, time]
OP_CAMERA = 27       # args: [x, y, time]
OP_TONE = 28         # args: [type]
OP_SHAKE = 32        # args: [amp, time]
OP_ZOOM = 33         # args: [from_pct, to_pct, time]

ATTR_RE = re.compile(r'([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(?:"([^"]*)"|\'([^\']*)\'|([^\x20\t\r\n]+))')


def _parse_int(val: str, default: int = 0) -> int:
    s = val.strip().rstrip(",").strip()
    try:
        return int(s)
    except ValueError:
        return default


def read_text(path: Path) -> str:
    raw = path.read_bytes()
    if raw.startswith(b"\xff\xfe"):
        return raw.decode("utf-16le", errors="replace").lstrip("\ufeff")
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig", errors="replace")
    return raw.decode("cp932", errors="replace")


def parse_attrs(rest: str) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for m in ATTR_RE.finditer(rest):
        key = m.group(1).lower()
        val = m.group(2) if m.group(2) is not None else (m.group(3) if m.group(3) is not None else m.group(4))
        out[key] = val
    return out


class StringTable:
    def __init__(self) -> None:
        self._ids: Dict[str, int] = {}
        self.items: List[str] = []

    def add(self, s: str) -> int:
        idx = self._ids.get(s)
        if idx is None:
            idx = len(self.items)
            self._ids[s] = idx
            self.items.append(s)
        return idx


def compile_script(text: str) -> Tuple[List[Tuple[int, List[int]]], StringTable]:
    strings = StringTable()
    ops: List[Tuple[int, List[int]]] = []
    cur_speaker = ""
    cur_voice = ""
    buf: List[str] = []
    # Stack of open @if blocks: each entry is [pending_if_pc, [end_jump_pcs...]]
    if_stack: List[List] = []

    def flush_text() -> None:
        nonlocal cur_speaker, cur_voice, buf
        if not buf:
            return
        line = " ".join(s.strip() for s in buf if s.strip())
        if line:
            ops.append((OP_TEXT, [strings.add(cur_speaker), strings.add(cur_voice), strings.add(line)]))
        buf.clear()

    def patch_arg(op_idx: int, arg_idx: int, target_pc: int) -> None:
        opcode, args = ops[op_idx]
        args[arg_idx] = strings.add(str(target_pc))
        ops[op_idx] = (opcode, args)

    for raw_line in text.splitlines():
        s = raw_line.strip()
        if not s or s.startswith(";") or s.startswith("*"):
            continue
        if s.startswith("@"):
            parts = s[1:].split(None, 1)
            tag = parts[0]
            attrs = parse_attrs(parts[1] if len(parts) > 1 else "")
            low = tag.lower()
            if low == "talk":
                flush_text()
                cur_speaker = attrs.get("name", "")
                cur_voice = attrs.get("voice", "")
            elif low == "hitret":
                flush_text()
                ops.append((OP_HITRET, [strings.add(attrs.get("id", ""))]))
                cur_speaker = ""
                cur_voice = ""
            elif low == "cg":
                ops.append((OP_CG, [strings.add(attrs.get("file", ""))]))
            elif low == "char":
                ops.append((OP_CHAR, [
                    strings.add(attrs.get("file", "")),
                    strings.add(attrs.get("x", "0")),
                    strings.add(attrs.get("y", "0")),
                    strings.add(attrs.get("order", "0")),
                ]))
            elif low == "clearchar":
                ops.append((OP_CLEAR_CHAR, [strings.add(attrs.get("id", ""))]))
            elif low == "update":
                ops.append((OP_UPDATE, [strings.add(attrs.get("time", "0")), strings.add(attrs.get("rule", ""))]))
            elif low == "playbgm":
                ops.append((OP_BGM, [strings.add(attrs.get("file", "")), strings.add(attrs.get("fade", "0"))]))
            elif low == "stopbgm":
                ops.append((OP_STOP_BGM, [strings.add(attrs.get("fade", "0"))]))
            elif low == "playse":
                ops.append((OP_SE, [strings.add(attrs.get("file", "")), strings.add(attrs.get("fade", "0"))]))
            elif low == "stopse":
                ops.append((OP_STOP_SE, []))
            elif low == "blackout":
                ops.append((OP_BLACKOUT, [strings.add(attrs.get("time", "0"))]))
            elif low == "change":
                ops.append((OP_CHANGE, [strings.add(attrs.get("target", "").lower())]))
            elif low == "wait":
                ops.append((OP_WAIT, [strings.add(attrs.get("time", "0"))]))
            elif low == "eyecatch":
                ops.append((OP_EYECATCH, [strings.add(attrs.get("type", ""))]))
            elif low == "hide":
                ops.append((OP_HIDE, []))
            elif low == "flash":
                ops.append((OP_FLASH, [strings.add(attrs.get("color", "white")), strings.add(attrs.get("time", "300"))]))
            elif low == "playenvse":
                ops.append((OP_ENV_SE, [strings.add(attrs.get("file", "")), strings.add(attrs.get("fade", "0"))]))
            elif low == "stopenvse":
                ops.append((OP_STOP_ENV_SE, [strings.add(attrs.get("id", ""))]))
            elif low == "move":
                ops.append((OP_MOVE, [
                    strings.add(attrs.get("id", "")),
                    strings.add(attrs.get("mx", "0")),
                    strings.add(attrs.get("my", "0")),
                    strings.add(attrs.get("time", attrs.get("cycle", "500"))),
                ]))
            elif low == "leave":
                ops.append((OP_LEAVE, [
                    strings.add(attrs.get("id", "")),
                    strings.add(attrs.get("mx", "0")),
                    strings.add(attrs.get("my", "0")),
                    strings.add(attrs.get("time", "800")),
                ]))
            elif low == "movecamera":
                ops.append((OP_CAMERA, [
                    strings.add(attrs.get("x", "0")),
                    strings.add(attrs.get("y", "0")),
                    strings.add(attrs.get("time", "800")),
                ]))
            elif low == "action":
                act = attrs.get("action", "").strip().rstrip(",").lower()
                aid = attrs.get("id", "").strip().rstrip(",")
                if act == "actionwave" and aid in ("カメラ", "camera", "bg"):
                    w = abs(_parse_int(attrs.get("width", "0"), 0))
                    h = abs(_parse_int(attrs.get("height", "0"), 0))
                    count = max(1, _parse_int(attrs.get("count", "1"), 1))
                    cycle = max(60, _parse_int(attrs.get("cycle", "150"), 150))
                    amp = max(3, min(14, max(w, h) // 4))
                    dur_ms = max(140, min(1500, cycle * count))
                    ops.append((OP_SHAKE, [strings.add(str(amp)), strings.add(str(dur_ms))]))
            elif low == "tone":
                ops.append((OP_TONE, [strings.add(attrs.get("type", "").upper())]))
            elif low == "addselect":
                flush_text()
                choice_text = attrs.get("text", "").replace("\u3000", " ").strip()
                choice_hint = attrs.get("hint", "").strip()
                ops.append((OP_ADD_SELECT, [strings.add(choice_text), strings.add(choice_hint)]))
            elif low == "startselect":
                flush_text()
                ops.append((OP_START_SELECT, []))
            elif low == "onflag":
                ops.append((OP_ON_FLAG, [strings.add(attrs.get("id", "0"))]))
            elif low == "onglobalflag":
                ops.append((OP_ON_GLOBAL_FLAG, [strings.add(attrs.get("id", "0"))]))
            elif low == "if":
                flush_text()
                idx = len(ops)
                ops.append((OP_IF, [strings.add(attrs.get("exp", "")), strings.add("0")]))
                if_stack.append([idx, []])
            elif low == "elsif":
                flush_text()
                if if_stack:
                    end_jmp = len(ops)
                    ops.append((OP_JUMP, [strings.add("0")]))
                    frame = if_stack[-1]
                    frame[1].append(end_jmp)
                    if frame[0] is not None:
                        patch_arg(frame[0], 1, len(ops))
                    new_if = len(ops)
                    ops.append((OP_IF, [strings.add(attrs.get("exp", "")), strings.add("0")]))
                    frame[0] = new_if
            elif low == "else":
                flush_text()
                if if_stack:
                    end_jmp = len(ops)
                    ops.append((OP_JUMP, [strings.add("0")]))
                    frame = if_stack[-1]
                    frame[1].append(end_jmp)
                    if frame[0] is not None:
                        patch_arg(frame[0], 1, len(ops))
                        frame[0] = None
            elif low == "endif":
                flush_text()
                if if_stack:
                    frame = if_stack.pop()
                    if frame[0] is not None:
                        patch_arg(frame[0], 1, len(ops))
                    for jmp_pc in frame[1]:
                        patch_arg(jmp_pc, 0, len(ops))
        else:
            # Strip inline KAG bracket commands like [r] or [np] for clean text lines.
            cleaned = re.sub(r"\[[^\]]*\]", "", s).strip()
            if cleaned:
                buf.append(cleaned)

    flush_text()
    while if_stack:
        frame = if_stack.pop()
        if frame[0] is not None:
            patch_arg(frame[0], 1, len(ops))
        for jmp_pc in frame[1]:
            patch_arg(jmp_pc, 0, len(ops))
    return ops, strings


def encode_lrvn(ops: List[Tuple[int, List[int]]], strings: StringTable) -> bytes:
    stab = bytearray()
    stab += struct.pack("<I", len(strings.items))
    for item in strings.items:
        b = item.encode("utf-8", errors="replace")
        if len(b) > 65535:
            b = b[:65535]
        stab += struct.pack("<H", len(b)) + b

    out = bytearray()
    out += struct.pack("<4sIII", b"LRVN", 1, len(ops), len(stab))
    for opcode, args in ops:
        out += struct.pack("<BBH", opcode, len(args), 0)
        for a in args:
            out += struct.pack("<I", a)
    out += stab
    return bytes(out)


def main() -> int:
    parser = argparse.ArgumentParser(description="Compile local KAG .ks scripts into LRVN bytecode.")
    parser.add_argument("--work", type=Path, required=True, help="Work folder containing data/ and patch/")
    args = parser.parse_args()

    sources: Dict[str, Path] = {}
    data_scen = args.work / "data" / "scenario"
    if data_scen.is_dir():
        for p in sorted(data_scen.glob("*.ks")):
            sources[p.name.lower()] = p
    patch_dir = args.work / "patch"
    if patch_dir.is_dir():
        for p in sorted(patch_dir.glob("*.ks")):
            sources[p.name.lower()] = p  # patch overrides data/scenario

    if not sources:
        raise SystemExit(f"No .ks scripts found under {args.work}")

    out_dir = args.work / "compiled" / "scripts"
    out_dir.mkdir(parents=True, exist_ok=True)

    total_ops = 0
    total_text = 0
    total_bytes = 0
    index_lines = ["name\tops\ttext_lines\tbytes\tsource"]
    for name in sorted(sources):
        src = sources[name]
        ops, strings = compile_script(read_text(src))
        blob = encode_lrvn(ops, strings)
        stem = src.stem
        (out_dir / f"{stem}.lrvn").write_bytes(blob)
        text_count = sum(1 for op, _ in ops if op == OP_TEXT)
        total_ops += len(ops)
        total_text += text_count
        total_bytes += len(blob)
        origin = "patch" if patch_dir in src.parents else "data"
        index_lines.append(f"{stem}\t{len(ops)}\t{text_count}\t{len(blob)}\t{origin}")

    (out_dir / "index.tsv").write_text("\n".join(index_lines) + "\n", encoding="utf-8")
    print(f"Compiled {len(sources)} scripts -> {out_dir}")
    print(f"  total ops={total_ops}, text_lines={total_text}, size={total_bytes / 1048576:.2f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
