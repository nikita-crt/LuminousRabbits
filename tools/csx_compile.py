#!/usr/bin/env python3
"""Compile Haruka na Sora (Entis GLS / Cotopha) Haruka.csx into Luminous Rabbit LRVN v1 files.

Parses the unencrypted `image` and `function` sections of `system/Haruka.csx`,
walks every scenario function (`sc00_A*`, `sc00_G*`, `sc00_H*`, `scCOUNTDOWN`,
`scKARAOKE`, `scWEB*`), and emits compact LRVN v1 binaries matching
`tools/kag_compile.py` so the existing Luminous Rabbit PSP/SDL2 engine runs
Haruka na Sora natively.

Usage:
    python3 tools/csx_compile.py \
        --csx "/mnt/BIG_GAMES/YosugaNoSoraPSP-work/Haruka na Sora/system/Haruka.csx" \
        --out "/mnt/BIG_GAMES/YosugaNoSoraPSP-work/haruka/scenario"
"""

from __future__ import annotations

import argparse
import struct
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from kag_compile import (
    OP_BLACKOUT,
    OP_BGM,
    OP_CAMERA,
    OP_CHANGE,
    OP_CHAR,
    OP_CLEAR_CHAR,
    OP_CG,
    OP_ENV_SE,
    OP_EYECATCH,
    OP_FLASH,
    OP_HIDE,
    OP_HITRET,
    OP_LEAVE,
    OP_SE,
    OP_SHAKE,
    OP_STOP_BGM,
    OP_STOP_ENV_SE,
    OP_STOP_SE,
    OP_TEXT,
    OP_TONE,
    OP_UPDATE,
    OP_WAIT,
    StringTable,
    encode_lrvn,
)


def parse_csx_sections(data: bytes) -> Dict[str, bytes]:
    if not data.startswith(b"Entis\x1a\x00\x00"):
        raise ValueError("Not an Entis Cotopha CSX file")
    sections: Dict[str, bytes] = {}
    pos = 0x40
    while pos + 16 <= len(data):
        sid = data[pos : pos + 8].decode("ascii", "replace").strip()
        size = struct.unpack_from("<Q", data, pos + 8)[0]
        pos += 16
        if pos + size > len(data):
            break
        sections[sid] = data[pos : pos + size]
        pos += size
    return sections


def parse_functions(func_sec: bytes) -> List[Tuple[int, str]]:
    pos = 0
    oc = struct.unpack_from("<I", func_sec, pos)[0]
    pos += 4 + 4 * oc
    _zero = struct.unpack_from("<I", func_sec, pos)[0]
    pos += 4
    fcount = struct.unpack_from("<I", func_sec, pos)[0]
    pos += 4
    funcs: List[Tuple[int, str]] = []
    for _ in range(fcount):
        off, nlen = struct.unpack_from("<II", func_sec, pos)
        pos += 8
        name = func_sec[pos : pos + nlen * 2].decode("utf-16le", "replace")
        pos += nlen * 2
        funcs.append((off, name))
    funcs.sort()
    return funcs


def is_scenario_func(name: str) -> bool:
    return name.startswith(("sc00_", "scCOUNTDOWN", "scKARAOKE", "scWEB"))


def extract_calls_in_range(img: bytes, start: int, end: int) -> List[Tuple[str, List[object]]]:
    """Scan a Cotopha bytecode slice for push-const + call-global sequences."""
    calls: List[Tuple[str, List[object]]] = []
    stack: List[object] = []
    i = start
    while i < end:
        op = img[i]
        # 02 00 04 <i32> : push int32 constant
        if op == 0x02 and i + 7 <= end and img[i + 1] == 0x00 and img[i + 2] == 0x04:
            val = struct.unpack_from("<i", img, i + 3)[0]
            stack.append(val)
            i += 7
            continue
        # 02 00 06 <u32 len> <utf16le> : push string constant
        if op == 0x02 and i + 7 <= end and img[i + 1] == 0x00 and img[i + 2] == 0x06:
            slen = struct.unpack_from("<I", img, i + 3)[0]
            byte_end = i + 7 + slen * 2
            if slen <= 4096 and byte_end <= end:
                s = img[i + 7 : byte_end].decode("utf-16le", "replace")
                stack.append(s)
                i = byte_end
                continue
        # 08 05 <u32 argc> <u32 nlen> <utf16le> : call global function
        if op == 0x08 and i + 10 <= end and img[i + 1] == 0x05:
            argc, nlen = struct.unpack_from("<II", img, i + 2)
            byte_end = i + 10 + nlen * 2
            if argc <= 16 and 1 <= nlen <= 64 and byte_end <= end:
                raw = img[i + 10 : byte_end]
                try:
                    name = raw.decode("utf-16le")
                except UnicodeDecodeError:
                    name = ""
                if name and name.isascii() and all(c.isalnum() or c in "_:." for c in name):
                    args = stack[-argc:] if argc > 0 and len(stack) >= argc else []
                    # Pad missing args gracefully if a non-const expression sat on the stack.
                    if len(args) < argc:
                        args = [""] * (argc - len(args)) + args
                    calls.append((name, args))
                    stack.clear()
                    i = byte_end
                    continue
        # 09 00 : statement/pop separator (2 bytes — do NOT eat the following push!)
        if op == 0x09 and i + 2 <= end and img[i + 1] == 0x00:
            stack.clear()
            i += 2
            continue
        # 04 <u32 nlen> <utf16le> : function header / label (skip cleanly)
        if op == 0x04 and i + 5 <= end:
            nlen = struct.unpack_from("<I", img, i + 1)[0]
            if 1 <= nlen <= 64 and i + 5 + nlen * 2 <= end:
                raw = img[i + 5 : i + 5 + nlen * 2]
                if all(raw[k + 1] == 0 and 32 <= raw[k] < 127 for k in range(0, len(raw), 2)):
                    i += 5 + nlen * 2
                    continue
        i += 1
    return calls


def norm_asset(v: object) -> str:
    s = str(v).strip()
    if s.lower().endswith((".eri", ".mio", ".ogg", ".png")):
        s = s.rsplit(".", 1)[0]
    return s


def norm_scene_id(name: str) -> str:
    return name.lower()


SPEAKER_MAP = {
    "心の声": "",
    "モノローグ": "",
    "委員長": "Class Rep",
    "梢": "Kozue",
    "やひろ": "Yahiro",
    "悠": "Haruka",
    "穹": "Sora",
    "奈緒": "Nao",
    "瑛": "Akira",
    "一葉": "Kazuha",
    "初佳": "Motoka",
    "亮平": "Ryouhei",
    "隆之": "Takayuki",
    "繁治": "Shigeharu",
    "配達員": "Deliveryman",
}


def normalize_speaker(raw: str) -> str:
    s = raw.strip()
    if not s:
        return ""
    if s.startswith(("心の声", "モノローグ")):
        return ""
    # Strip internal JP voice annotations like 《...》 (and one unclosed《 in the patch)
    if "《" in s:
        s = s.split("《", 1)[0].strip()
    # Replace fullwidth ampersand and map any remaining JP names
    s = s.replace("＆", " & ")
    if s in SPEAKER_MAP:
        return SPEAKER_MAP[s]
    parts = [p.strip() for p in s.split(" & ")]
    if len(parts) > 1:
        return " & ".join(SPEAKER_MAP.get(p, p) for p in parts)
    return s


def compile_scenario(name: str, calls: List[Tuple[str, List[object]]], known_scenes: Dict[str, str], next_scene: str) -> Tuple[List[Tuple[int, List[int]]], StringTable, dict]:
    st = StringTable()
    ops: List[Tuple[int, List[int]]] = []
    stats = {"lines": 0, "voices": 0, "cgs": 0, "chars": 0, "bgms": 0, "ses": 0, "jumps": 0, "fx": 0}
    cur_speaker = ""
    cur_voice = ""
    jumped = False

    def arg_str(args: List[object], idx: int, default: str = "") -> str:
        return str(args[idx]) if idx < len(args) and args[idx] is not None else default

    def arg_int(args: List[object], idx: int, default: int = 0) -> int:
        if idx >= len(args):
            return default
        v = args[idx]
        if isinstance(v, int):
            return v
        try:
            return int(str(v))
        except ValueError:
            return default

    for fn, args in calls:
        if fn == "Talk":
            cur_speaker = normalize_speaker(arg_str(args, 0))
            cur_voice = norm_asset(arg_str(args, 1))
            if cur_voice:
                stats["voices"] += 1
        elif fn == "Mess":
            line = arg_str(args, 0).replace("／", " ").strip()
            if line:
                ops.append((OP_TEXT, [st.add(cur_speaker), st.add(cur_voice), st.add(line)]))
                stats["lines"] += 1
        elif fn == "Hitret":
            hid = arg_str(args, 0)
            ops.append((OP_HITRET, [st.add(hid)]))
            cur_speaker = ""
            cur_voice = ""
        elif fn == "SetCg":
            cg = norm_asset(arg_str(args, 0))
            if cg:
                ops.append((OP_CG, [st.add(cg)]))
                stats["cgs"] += 1
        elif fn == "SetBustup":
            spr = norm_asset(arg_str(args, 0))
            x = str(arg_int(args, 1, 0))
            y = str(arg_int(args, 2, 0))
            if spr:
                ops.append((OP_CHAR, [st.add(spr), st.add(x), st.add(y), st.add("0")]))
                stats["chars"] += 1
        elif fn == "BustupClear":
            cid = arg_str(args, 0, "-1")
            ops.append((OP_CLEAR_CHAR, [st.add(cid)]))
        elif fn == "BustupLeave":
            cid = arg_str(args, 0, "-1")
            ops.append((OP_LEAVE, [st.add(cid), st.add(str(arg_int(args, 1, 0))), st.add(str(arg_int(args, 2, 0))), st.add("300")]))
        elif fn == "Update":
            ops.append((OP_UPDATE, [st.add(str(arg_int(args, 0, 0))), st.add("")]))
        elif fn == "Transition":
            # Cotopha Transition(rule_str, ms_int): e.g. Transition("WIP_MOZRL", 500)
            if args and isinstance(args[0], str):
                rule = arg_str(args, 0).strip().lower()
                ms = arg_int(args, 1, 500)
            else:
                ms = arg_int(args, 0, 500)
                rule = arg_str(args, 1).strip().lower()
            ops.append((OP_UPDATE, [st.add(str(ms)), st.add(rule)]))
            stats["fx"] += 1
        elif fn == "Flush":
            col = arg_str(args, 0, "white").strip().lower() or "white"
            ms = max(120, arg_int(args, 1, 200))
            ops.append((OP_FLASH, [st.add(col), st.add(str(ms))]))
            stats["fx"] += 1
        elif fn == "Shake":
            amp = max(2, min(14, abs(arg_int(args, 0, 3)) * 2))
            cnt = max(1, arg_int(args, 1, 5))
            ms = max(200, min(1200, cnt * 65))
            ops.append((OP_SHAKE, [st.add(str(amp)), st.add(str(ms))]))
            stats["fx"] += 1
        elif fn == "Quake":
            dx = abs(arg_int(args, 0, 0))
            dy = abs(arg_int(args, 1, 0))
            cnt = max(1, arg_int(args, 3, 2))
            raw_amp = max(dx, dy, abs(arg_int(args, 4, 10)))
            amp = max(3, min(14, (raw_amp * 480) // 800))
            ms = max(220, min(1200, cnt * 140))
            ops.append((OP_SHAKE, [st.add(str(amp)), st.add(str(ms))]))
            stats["fx"] += 1
        elif fn == "Scroll":
            sx = arg_int(args, 0, 0)
            sy = arg_int(args, 1, 0)
            ms = max(200, min(8000, arg_int(args, 2, 1000)))
            ops.append((OP_CAMERA, [st.add(str(sx // 3)), st.add(str(sy // 3)), st.add(str(ms))]))
            stats["fx"] += 1
        elif fn == "ScPlayBgm":
            bgm = norm_asset(arg_str(args, 0))
            fade = str(arg_int(args, 1, 0))
            if bgm:
                ops.append((OP_BGM, [st.add(bgm), st.add(fade)]))
                stats["bgms"] += 1
        elif fn == "ScStopBgm":
            ops.append((OP_STOP_BGM, [st.add(str(arg_int(args, 0, 0)))]))
        elif fn == "ScPlaySe":
            se = norm_asset(arg_str(args, 0))
            if se:
                ops.append((OP_SE, [st.add(se), st.add(str(arg_int(args, 1, 0)))]))
                stats["ses"] += 1
        elif fn == "ScStopSe":
            ops.append((OP_STOP_SE, []))
        elif fn == "ScPlayEnvSe":
            se = norm_asset(arg_str(args, 0))
            if se:
                ops.append((OP_ENV_SE, [st.add(se), st.add(str(arg_int(args, 1, 0)))]))
        elif fn == "ScStopEnvSe":
            ops.append((OP_STOP_ENV_SE, [st.add(arg_str(args, 0))]))
        elif fn == "BlackOut":
            ops.append((OP_BLACKOUT, [st.add(str(arg_int(args, 0, 500)))]))
        elif fn == "WhiteOut":
            ops.append((OP_FLASH, [st.add("white"), st.add(str(arg_int(args, 0, 500)))]))
        elif fn == "ScWait":
            ops.append((OP_WAIT, [st.add(str(arg_int(args, 0, 0)))]))
        elif fn == "EyeCatchEnter":
            ops.append((OP_EYECATCH, [st.add(arg_str(args, 0))]))
        elif fn == "Hide":
            ops.append((OP_HIDE, []))
        elif fn == "Tone":
            ops.append((OP_TONE, [st.add(arg_str(args, 0))]))
        elif fn == "Change":
            target = arg_str(args, 0).strip()
            low = target.lower()
            if low in known_scenes:
                ops.append((OP_CHANGE, [st.add(low)]))
                stats["jumps"] += 1
                jumped = True
        elif fn == "Jump":
            target = arg_str(args, 0).strip()
            low = target.lower()
            if low in known_scenes:
                ops.append((OP_CHANGE, [st.add(low)]))
                stats["jumps"] += 1
                jumped = True

    if not jumped and next_scene:
        ops.append((OP_CHANGE, [st.add(next_scene)]))
    return ops, st, stats


def main() -> None:
    ap = argparse.ArgumentParser(description="Compile Haruka.csx to LRVN v1 scenario binaries.")
    ap.add_argument("--csx", required=True, help="Path to system/Haruka.csx")
    ap.add_argument("--out", required=True, help="Output directory for .lrvn files + index.txt")
    args = ap.parse_args()

    data = Path(args.csx).read_bytes()
    sections = parse_csx_sections(data)
    img = sections["image"]
    funcs = parse_functions(sections["function"])

    sc_indices = [idx for idx, (_, name) in enumerate(funcs) if is_scenario_func(name)]
    known_scenes = {norm_scene_id(funcs[idx][1]): norm_scene_id(funcs[idx][1]) for idx in sc_indices}

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    totals = {"scenes": 0, "lines": 0, "voices": 0, "cgs": 0, "chars": 0, "bgms": 0, "ses": 0, "jumps": 0, "fx": 0}
    index_lines: List[str] = []

    for pos_i, fi in enumerate(sc_indices):
        start, name = funcs[fi]
        end = funcs[fi + 1][0] if fi + 1 < len(funcs) else len(img)
        sid = norm_scene_id(name)
        # Chain consecutive scenes within the same route prefix automatically if no explicit Jump exists.
        next_scene = ""
        if pos_i + 1 < len(sc_indices):
            nxt_name = funcs[sc_indices[pos_i + 1]][1]
            if nxt_name[:6] == name[:6]:
                next_scene = norm_scene_id(nxt_name)
        calls = extract_calls_in_range(img, start, end)
        ops, st, stats = compile_scenario(name, calls, known_scenes, next_scene)
        (out_dir / f"{sid}.lrvn").write_bytes(encode_lrvn(ops, st))
        index_lines.append(f"{sid}\t{len(ops)}\t{stats['lines']}\t{stats['voices']}")
        totals["scenes"] += 1
        for k, v in stats.items():
            totals[k] += v

    (out_dir / "index.txt").write_text("\n".join(index_lines) + "\n", encoding="utf-8")
    print(f"Compiled {totals['scenes']} scenarios -> {out_dir}")
    print(f"  lines={totals['lines']} voices={totals['voices']} cgs={totals['cgs']} "
          f"chars={totals['chars']} bgms={totals['bgms']} ses={totals['ses']} jumps={totals['jumps']}")


if __name__ == "__main__":
    main()
