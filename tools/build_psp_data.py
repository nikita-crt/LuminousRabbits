#!/usr/bin/env python3
"""Build a compact PSP-ready data/ folder from local Yosuga no Sora XP3 archives.

Uses tlg2png (compiled from tools/tlg2png.c) to decode TLG6 images, resizes
backgrounds/CGs to 480x272 and character sprites to fit height 272 while
preserving transparency, copies Ogg Vorbis BGM/SFX, and copies compiled .lrvn
scripts. Always write output outside the git repository.

Usage:
    python3 tools/build_psp_data.py \
        --game-dir "/mnt/BIG_GAMES/ROMS/Yosuga no Sora/Yosuga no Sora" \
        --work /mnt/BIG_GAMES/YosugaNoSoraPSP-work \
        --scenarios 00_a001 00_a002
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
import io
import os
import shutil
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import xp3_extract

PSP_W, PSP_H = 480, 272
OP_CG, OP_CHAR, OP_BGM, OP_SE = 3, 4, 7, 9


def read_lrvn_refs(path: Path) -> Tuple[Set[str], Set[str], Set[str], Set[str]]:
    d = path.read_bytes()
    magic, ver, op_count, _st_bytes = struct.unpack_from("<4sIII", d, 0)
    if magic != b"LRVN" or ver != 1:
        raise ValueError(f"{path}: invalid LRVN header")
    pos = 16
    ops = []
    for _ in range(op_count):
        op, argc, _ = struct.unpack_from("<BBH", d, pos)
        pos += 4
        args = struct.unpack_from(f"<{argc}I", d, pos)
        pos += 4 * argc
        ops.append((op, args))
    scount = struct.unpack_from("<I", d, pos)[0]
    pos += 4
    stab: List[str] = []
    for _ in range(scount):
        ln = struct.unpack_from("<H", d, pos)[0]
        pos += 2
        stab.append(d[pos : pos + ln].decode("utf-8", errors="replace"))
        pos += ln
    cgs, chars, bgms, ses = set(), set(), set(), set()
    for op, args in ops:
        if not args or args[0] >= len(stab):
            continue
        val = stab[args[0]].strip()
        if not val:
            continue
        if op == OP_CG:
            cgs.add(val)
        elif op == OP_CHAR:
            chars.add(val)
        elif op == OP_BGM:
            bgms.add(val)
        elif op == OP_SE:
            ses.add(val)
    return cgs, chars, bgms, ses


def index_archive(path: Path) -> Dict[str, xp3_extract.Entry]:
    by_stem: Dict[str, xp3_extract.Entry] = {}
    for entry in xp3_extract.open_xp3(path):
        p = Path(entry.name)
        key = p.stem.lower()
        ext = p.suffix.lower()
        if ext in (".tlg", ".png", ".ogg", ".csv"):
            by_stem[f"{key}{ext}"] = entry
    return by_stem


def resize_bg(img: Image.Image) -> Image.Image:
    # Center-crop/cover to exact 480x272 without stretching.
    img = img.convert("RGB")
    src_w, src_h = img.size
    scale = max(PSP_W / src_w, PSP_H / src_h)
    nw, nh = max(PSP_W, round(src_w * scale)), max(PSP_H, round(src_h * scale))
    resized = img.resize((nw, nh), Image.Resampling.LANCZOS)
    left = (nw - PSP_W) // 2
    top = (nh - PSP_H) // 2
    return resized.crop((left, top, left + PSP_W, top + PSP_H))


def resize_char(img: Image.Image) -> Image.Image:
    img = img.convert("RGBA")
    src_w, src_h = img.size
    scale = PSP_H / src_h
    nw = max(1, round(src_w * scale))
    return img.resize((nw, PSP_H), Image.Resampling.LANCZOS)


def _hidden_subprocess_kwargs() -> dict:
    """Prevent flashing black CMD windows when invoked from a Windows --windowed GUI."""
    if os.name == "nt":
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 0  # SW_HIDE
        return {"creationflags": 0x08000000, "startupinfo": si}  # CREATE_NO_WINDOW
    return {}


def decode_raw_to_pil(
    tlg2png: Path,
    tmp_dir: Path,
    raw: bytes,
    entry_name: str,
    tag_hint: str,
) -> Optional[Image.Image]:
    """Decode a raw TLG/PNG entry into an RGBA Pillow Image (caller owns cleanup via return)."""
    ext = Path(entry_name).suffix.lower()
    if ext == ".tlg":
        tag = f"{tag_hint}_{os.getpid()}_{threading.get_ident()}"
        tmp_tlg = tmp_dir / f"{tag}.tlg"
        tmp_png = tmp_dir / f"{tag}.png"
        tmp_tlg.write_bytes(raw)
        res = subprocess.run(
            [str(tlg2png), str(tmp_tlg), str(tmp_png)],
            capture_output=True,
            **_hidden_subprocess_kwargs(),
        )
        tmp_tlg.unlink(missing_ok=True)
        if res.returncode != 0 or not tmp_png.is_file():
            tmp_png.unlink(missing_ok=True)
            print(f"  WARN: failed to decode {entry_name}", file=sys.stderr)
            return None
        try:
            with Image.open(tmp_png) as img:
                return img.convert("RGBA").copy()
        finally:
            tmp_png.unlink(missing_ok=True)
    if ext == ".png":
        with Image.open(io.BytesIO(raw)) as img:
            return img.convert("RGBA").copy()
    return None


def load_composite_tables(
    archive_path: Path,
    entries_by_key: Dict[str, xp3_extract.Entry],
) -> Dict[str, Tuple[str, str, int, int]]:
    """Read Yosuga no Sora CSV diff-patch tables: tag -> (base, diff, x, y)."""
    table: Dict[str, Tuple[str, str, int, int]] = {}
    if not archive_path.is_file():
        return table
    csv_entries = [e for k, e in entries_by_key.items() if k.endswith(".csv")]
    if not csv_entries:
        return table
    with archive_path.open("rb") as fp:
        for e in csv_entries:
            try:
                text = xp3_extract.read_entry(fp, e).decode("cp932", errors="replace")
                for row in csv.DictReader(io.StringIO(text)):
                    tag = (row.get("tag") or "").strip().lower()
                    base = (row.get("base") or "").strip().lower()
                    diff = (row.get("diff") or "").strip().lower()
                    if not tag or not diff or not base:
                        continue
                    x = int((row.get("x") or "0").strip() or 0)
                    y = int((row.get("y") or "0").strip() or 0)
                    table[tag] = (base, diff, x, y)
            except Exception:
                continue
    return table


def convert_image(
    tlg2png: Path,
    tmp_dir: Path,
    raw: bytes,
    entry_name: str,
    dest: Path,
    is_char: bool,
    optimize: bool = False,
    overwrite: bool = False,
    base_img: Optional[Image.Image] = None,
    diff_xy: Tuple[int, int] = (0, 0),
) -> bool:
    if dest.is_file() and not overwrite:
        return True
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp_out = dest.with_suffix(".tmp.png")
    img = decode_raw_to_pil(tlg2png, tmp_dir, raw, entry_name, f"{dest.parent.name}_{dest.stem}")
    if img is None:
        return False
    try:
        if base_img is not None:
            canvas = base_img.convert("RGBA").copy()
            canvas.alpha_composite(img, diff_xy)
            img = canvas
        out_img = resize_char(img) if is_char else resize_bg(img)
        out_img.save(tmp_out, format="PNG", optimize=optimize, compress_level=6 if optimize else 3)
        tmp_out.replace(dest)
    finally:
        tmp_out.unlink(missing_ok=True)
    return True


def recomposite_existing_data(
    game_dir: Path,
    tlg2png: Path,
    work_dir: Path,
    target_data_dir: Path,
    jobs: Optional[int] = None,
    progress_cb: Optional[Callable[[str, int, int], None]] = None,
    cancel_flag: Optional[threading.Event] = None,
) -> Tuple[int, int]:
    """Fast standalone updater: rebuild ONLY existing diff-patch sprites & Event CGs.

    Stages all converted PNGs on local PC disk first (fast parallel threads), then copies
    them sequentially into target_data_dir so PSP USB transfers never stall or thrash.
    Returns (fixed_char_count, fixed_bg_count).
    """
    if not tlg2png.is_file():
        raise RuntimeError(f"Missing tlg2png binary at {tlg2png}")
    stage_dir = work_dir / "stage"
    tmp_dir = work_dir / "tmp_conv"
    stage_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir.mkdir(parents=True, exist_ok=True)

    patch_p = game_dir / "patch.xp3"
    event_p = game_dir / "event.xp3"
    char_p = game_dir / "char.xp3"
    patch_idx = index_archive(patch_p) if patch_p.is_file() else {}
    event_idx = index_archive(event_p) if event_p.is_file() else {}
    char_idx = index_archive(char_p) if char_p.is_file() else {}

    char_comp = load_composite_tables(char_p, char_idx)
    event_comp = load_composite_tables(event_p, event_idx)

    # Determine which diff-patch PNGs are present in target_data_dir (no need to re-read scripts/).
    bg_targets = sorted(
        p.stem.lower()
        for p in (target_data_dir / "bg").glob("*.png")
        if p.stem.lower() in event_comp
    ) if (target_data_dir / "bg").is_dir() else []
    char_targets = sorted(
        p.stem.lower()
        for p in (target_data_dir / "char").glob("*.png")
        if p.stem.lower() in char_comp
    ) if (target_data_dir / "char").is_dir() else []

    total_work = max(1, len(bg_targets) + len(char_targets))
    archive_locks: Dict[Path, threading.Lock] = {
        patch_p: threading.Lock(),
        event_p: threading.Lock(),
        char_p: threading.Lock(),
    }
    archive_handles: Dict[Path, object] = {}

    def read_xp3(ap: Path, entry: xp3_extract.Entry) -> bytes:
        with archive_locks[ap]:
            fp = archive_handles.get(ap)
            if fp is None:
                fp = ap.open("rb", buffering=1024 * 1024)
                archive_handles[ap] = fp
            return xp3_extract.read_entry(fp, entry)

    def find_img(name: str, is_char: bool) -> Optional[Tuple[Path, xp3_extract.Entry]]:
        key = name.lower()
        order = [(patch_p, patch_idx), (char_p, char_idx)] if is_char else [(patch_p, patch_idx), (event_p, event_idx)]
        for ap, idx in order:
            for ext in (".tlg", ".png"):
                e = idx.get(f"{key}{ext}")
                if e is not None:
                    return ap, e
        return None

    n_jobs = jobs if jobs is not None else min(10, os.cpu_count() or 4)
    done_total = 0

    def run_stage(keys: List[str], subdir: str, is_char: bool, comp_table: Dict[str, Tuple[str, str, int, int]]) -> int:
        nonlocal done_total
        if not keys:
            return 0
        out_sub = stage_dir / subdir
        out_sub.mkdir(parents=True, exist_ok=True)
        base_cache: Dict[str, Optional[Image.Image]] = {}
        base_lock = threading.Lock()

        def get_base(bkey: str) -> Optional[Image.Image]:
            with base_lock:
                if bkey in base_cache:
                    return base_cache[bkey]
            bf = find_img(bkey, is_char)
            bimg = None
            if bf is not None:
                bimg = decode_raw_to_pil(tlg2png, tmp_dir, read_xp3(bf[0], bf[1]), bf[1].name, f"b_{subdir}_{bkey}")
            with base_lock:
                base_cache[bkey] = bimg
            return bimg

        def worker(key: str) -> bool:
            if cancel_flag is not None and cancel_flag.is_set():
                return False
            found = find_img(key, is_char)
            if found is None:
                return False
            bkey, _, dx, dy = comp_table[key]
            return convert_image(
                tlg2png,
                tmp_dir,
                read_xp3(found[0], found[1]),
                found[1].name,
                out_sub / f"{key}.png",
                is_char,
                optimize=False,
                overwrite=True,
                base_img=get_base(bkey),
                diff_xy=(dx, dy),
            )

        ok_cnt = 0
        with ThreadPoolExecutor(max_workers=max(1, n_jobs)) as pool:
            futs = [pool.submit(worker, k) for k in keys]
            for fut in as_completed(futs):
                if cancel_flag is not None and cancel_flag.is_set():
                    pool.shutdown(wait=False, cancel_futures=True)
                    raise RuntimeError("Cancelled by user.")
                if fut.result():
                    ok_cnt += 1
                done_total += 1
                if progress_cb is not None and (done_total % 5 == 0 or done_total == total_work):
                    progress_cb("build", done_total, total_work)
        base_cache.clear()
        return ok_cnt

    try:
        bg_ok = run_stage(bg_targets, "bg", False, event_comp)
        ch_ok = run_stage(char_targets, "char", True, char_comp)
    finally:
        for fp in archive_handles.values():
            try:
                fp.close()
            except Exception:
                pass

    # Sequential single-threaded copy onto PSP USB (dramatically faster & safer on FAT32!).
    staged_files = []
    for sub in ("bg", "char"):
        sdir = stage_dir / sub
        if sdir.is_dir():
            for p in sorted(sdir.glob("*.png")):
                staged_files.append((p, target_data_dir / sub / p.name))
    n_copy = max(1, len(staged_files))
    for i, (src_p, dst_p) in enumerate(staged_files):
        dst_p.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_p, dst_p)
        if progress_cb is not None and (i % 5 == 0 or i + 1 == n_copy):
            progress_cb("copy", i + 1, n_copy)

    (target_data_dir / ".sprites_composited_v1").write_text(
        f"char_comp={len(char_comp)}\nevent_comp={len(event_comp)}\n", encoding="utf-8"
    )
    return ch_ok, bg_ok


def run_build(
    game_dir: Path,
    work_dir: Path,
    out_dir: Optional[Path] = None,
    scenarios: Optional[List[str]] = None,
    jobs: Optional[int] = None,
    optimize_png: bool = False,
    include_voices: bool = False,
    recomposite: bool = False,
    progress_cb: Optional[Callable[[str, int, int], None]] = None,
    cancel_flag: Optional[threading.Event] = None,
) -> int:
    def check_cancel() -> None:
        if cancel_flag is not None and cancel_flag.is_set():
            raise RuntimeError("Cancelled by user.")

    t0 = time.monotonic()
    n_jobs = jobs if jobs is not None else min(12, os.cpu_count() or 4)
    out = out_dir or (work_dir / "psp_data")
    tlg2png = work_dir / "bin" / ("tlg2png.exe" if os.name == "nt" else "tlg2png")
    if not tlg2png.is_file():
        alt = work_dir / "bin" / "tlg2png"
        tlg2png = alt if alt.is_file() else work_dir / "bin" / "tlg2png.exe"
    if not tlg2png.is_file():
        raise SystemExit(f"Missing {tlg2png} — compile tools/tlg2png.c first.")

    scripts_src = work_dir / "compiled" / "scripts"
    scripts_out = out / "scripts"
    scripts_out.mkdir(parents=True, exist_ok=True)

    wanted = [s.removesuffix(".lrvn").removesuffix(".ks") for s in (scenarios or [])]
    if not wanted:
        wanted = sorted(p.stem for p in scripts_src.glob("*.lrvn"))

    cgs: Set[str] = set()
    chars: Set[str] = set()
    bgms: Set[str] = set()
    ses: Set[str] = set()
    copied_scripts: List[str] = []

    for stem in wanted:
        check_cancel()
        src = scripts_src / f"{stem}.lrvn"
        if not src.is_file():
            continue
        shutil.copy2(src, scripts_out / src.name)
        copied_scripts.append(stem)
        sc, ch, bg, se = read_lrvn_refs(src)
        cgs |= sc
        chars |= ch
        bgms |= bg
        ses |= se

    (scripts_out / "order.txt").write_text("\n".join(copied_scripts) + "\n", encoding="utf-8")
    print(f"Scanned {len(copied_scripts)} scripts: refs bg/cg={len(cgs)} char={len(chars)} bgm={len(bgms)} se={len(ses)}", flush=True)

    # Index archives in priority order (patch overrides parts/event/char).
    patch_p = game_dir / "patch.xp3"
    parts_p = game_dir / "parts.xp3"
    event_p = game_dir / "event.xp3"
    char_p = game_dir / "char.xp3"

    patch_idx = index_archive(patch_p)
    parts_idx = index_archive(parts_p)
    event_idx = index_archive(event_p)
    char_idx = index_archive(char_p)

    # Load Yosuga no Sora diff-patch CSV tables so expression faces & Event CG diffs
    # are composited onto their full base images instead of being stretched standalone!
    char_comp = load_composite_tables(char_p, char_idx)
    event_comp = load_composite_tables(event_p, event_idx)
    print(f"Loaded composite tables: char={len(char_comp)} event={len(event_comp)} diff patches", flush=True)

    tmp_dir = work_dir / "tmp_conv"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    archive_locks: Dict[Path, threading.Lock] = {
        patch_p: threading.Lock(),
        parts_p: threading.Lock(),
        event_p: threading.Lock(),
        char_p: threading.Lock(),
    }
    archive_handles: Dict[Path, object] = {}

    def read_xp3(ap: Path, entry: xp3_extract.Entry) -> bytes:
        with archive_locks[ap]:
            fp = archive_handles.get(ap)
            if fp is None:
                fp = ap.open("rb", buffering=1024 * 1024)
                archive_handles[ap] = fp
            return xp3_extract.read_entry(fp, entry)

    def find_img(name: str, is_char: bool) -> Optional[Tuple[Path, xp3_extract.Entry]]:
        key = name.lower()
        order = [(patch_p, patch_idx), (char_p, char_idx)] if is_char else [(patch_p, patch_idx), (event_p, event_idx), (parts_p, parts_idx)]
        for ap, idx in order:
            for ext in (".tlg", ".png"):
                e = idx.get(f"{key}{ext}")
                if e is not None:
                    return ap, e
        return None

    def process_batch(
        names: Set[str],
        subdir: str,
        is_char: bool,
        label: str,
        comp_table: Dict[str, Tuple[str, str, int, int]],
        force_comp: bool = False,
    ) -> Tuple[int, List[str]]:
        missing: List[str] = []
        todo: List[Tuple[str, Path, xp3_extract.Entry, Path, Optional[Tuple[str, int, int]]]] = []
        seen_dest: Set[Path] = set()
        done = 0
        for name in sorted(names):
            key = name.lower()
            dest = out / subdir / f"{key}.png"
            if dest in seen_dest:
                continue
            seen_dest.add(dest)
            comp_info = comp_table.get(key)
            if dest.is_file() and not (force_comp and comp_info is not None):
                done += 1
                continue
            found = find_img(name, is_char)
            if found is None:
                missing.append(name)
                continue
            patch_meta = (comp_info[0], comp_info[2], comp_info[3]) if comp_info is not None else None
            todo.append((name, found[0], found[1], dest, patch_meta))

        if not todo:
            return done, missing

        print(f"Converting {len(todo)} {label} images ({done} already cached, jobs={n_jobs})...", flush=True)
        failed: List[str] = []
        completed = 0

        # Cache decoded base images briefly during compositing (cleared after batch).
        base_cache: Dict[str, Optional[Image.Image]] = {}
        base_lock = threading.Lock()

        def get_base_image(base_key: str) -> Optional[Image.Image]:
            with base_lock:
                if base_key in base_cache:
                    return base_cache[base_key]
            bf = find_img(base_key, is_char)
            if bf is None:
                with base_lock:
                    base_cache[base_key] = None
                return None
            braw = read_xp3(bf[0], bf[1])
            bimg = decode_raw_to_pil(tlg2png, tmp_dir, braw, bf[1].name, f"base_{subdir}_{base_key}")
            with base_lock:
                base_cache[base_key] = bimg
            return bimg

        def worker(item: Tuple[str, Path, xp3_extract.Entry, Path, Optional[Tuple[str, int, int]]]) -> Tuple[str, bool]:
            if cancel_flag is not None and cancel_flag.is_set():
                return item[0], False
            name, ap, entry, dest, patch_meta = item
            raw = read_xp3(ap, entry)
            if cancel_flag is not None and cancel_flag.is_set():
                return name, False
            base_img = None
            diff_xy = (0, 0)
            if patch_meta is not None:
                base_key, dx, dy = patch_meta
                base_img = get_base_image(base_key)
                diff_xy = (dx, dy)
            ok = convert_image(
                tlg2png,
                tmp_dir,
                raw,
                entry.name,
                dest,
                is_char,
                optimize=optimize_png,
                overwrite=(force_comp and patch_meta is not None),
                base_img=base_img,
                diff_xy=diff_xy,
            )
            return name, ok

        pool = ThreadPoolExecutor(max_workers=max(1, n_jobs))
        try:
            futures = [pool.submit(worker, item) for item in todo]
            for fut in as_completed(futures):
                if cancel_flag is not None and cancel_flag.is_set():
                    pool.shutdown(wait=False, cancel_futures=True)
                    raise RuntimeError("Cancelled by user.")
                name, ok = fut.result()
                completed += 1
                if ok:
                    done += 1
                else:
                    failed.append(name)
                if progress_cb is not None and (completed % 10 == 0 or completed == len(todo)):
                    progress_cb(label, completed, len(todo))
                if completed % 100 == 0 or completed == len(todo):
                    print(f"  {label}: {completed}/{len(todo)} ({time.monotonic() - t0:.1f}s)", flush=True)
        finally:
            base_cache.clear()
            pool.shutdown(wait=cancel_flag is None or not cancel_flag.is_set(), cancel_futures=True)

        return done, missing + failed

    n_cg, missing_cg = process_batch(cgs, "bg", False, "bg/cg", event_comp, force_comp=recomposite)
    n_char, missing_char = process_batch(chars, "char", True, "char", char_comp, force_comp=recomposite)
    (out / ".sprites_composited_v1").write_text(
        f"char_comp={len(char_comp)}\nevent_comp={len(event_comp)}\n", encoding="utf-8"
    )

    def copy_ogg(name: str, subdir: str) -> bool:
        base = name.lower()
        candidates = [f"{base}.ogg"]
        if subdir == "se" and base.isdigit():
            candidates.append(f"se{base}.ogg")
        for ap, idx in ((patch_p, patch_idx), (parts_p, parts_idx)):
            for key in candidates:
                e = idx.get(key)
                if e is not None:
                    dest = out / subdir / f"{base}.ogg"
                    if not dest.is_file():
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        dest.write_bytes(read_xp3(ap, e))
                    return True
        return False

    missing_bgm: List[str] = []
    n_bgm = 0
    for name in sorted(bgms):
        check_cancel()
        if copy_ogg(name, "bgm"):
            n_bgm += 1
        else:
            missing_bgm.append(name)

    missing_se: List[str] = []
    n_se = 0
    for name in sorted(ses):
        check_cancel()
        if copy_ogg(name, "se"):
            n_se += 1
        else:
            missing_se.append(name)

    n_voice = 0
    if include_voices:
        voice_p = game_dir / "voice.xp3"
        if voice_p.is_file():
            voice_out = out / "voice"
            voice_out.mkdir(parents=True, exist_ok=True)
            print("Extracting optional voice.xp3 .ogg files...", flush=True)
            with voice_p.open("rb") as fp:
                for entry in xp3_extract.open_xp3(voice_p):
                    check_cancel()
                    ep = Path(entry.name)
                    if ep.suffix.lower() != ".ogg":
                        continue
                    dest = voice_out / f"{ep.stem.lower()}.ogg"
                    if not dest.is_file():
                        dest.write_bytes(xp3_extract.read_entry(fp, entry))
                    n_voice += 1
            print(f"  voices={n_voice}", flush=True)

    shutil.rmtree(tmp_dir, ignore_errors=True)
    for fp in archive_handles.values():
        try:
            fp.close()  # type: ignore[attr-defined]
        except Exception:
            pass

    solid_bg_count = 0
    filtered_missing_cg: List[str] = []
    for item in missing_cg:
        low = item.lower()
        if low in ("black", "white") or (item.count(",") == 2 and all(p.strip().isdigit() for p in item.split(","))):
            solid_bg_count += 1
        else:
            filtered_missing_cg.append(item)

    elapsed = time.monotonic() - t0
    print(f"PSP data ready in {out} ({elapsed:.1f}s)")
    print(f"  scripts={len(copied_scripts)} bg/cg={n_cg}/{len(cgs)} (solid={solid_bg_count}) char={n_char}/{len(chars)} bgm={n_bgm}/{len(bgms)} se={n_se}/{len(ses)}")
    for label, items in (("bg/cg", filtered_missing_cg), ("char", missing_char), ("bgm", missing_bgm), ("se", missing_se)):
        if items:
            sample = ", ".join(items[:12])
            extra = f" ... (+{len(items) - 12} more)" if len(items) > 12 else ""
            print(f"  missing {label} ({len(items)}): {sample}{extra}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Build PSP-ready data/ folder for Luminous Rabbit.")
    parser.add_argument("--game-dir", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--scenarios", nargs="*", default=None, help="Scenario stems (default: all)")
    parser.add_argument("--jobs", type=int, default=min(12, os.cpu_count() or 4), help="Parallel worker threads")
    parser.add_argument("--optimize-png", action="store_true", help="Run slower Pillow PNG optimize pass")
    parser.add_argument("--include-voices", action="store_true", help="Also extract voice.xp3 .ogg lines (~900 MB)")
    parser.add_argument("--recomposite", action="store_true", help="Rebuild only diff-patch sprites & Event CGs")
    args = parser.parse_args()
    return run_build(
        game_dir=args.game_dir,
        work_dir=args.work,
        out_dir=args.out,
        scenarios=args.scenarios,
        jobs=args.jobs,
        optimize_png=args.optimize_png,
        include_voices=args.include_voices,
        recomposite=args.recomposite,
    )


if __name__ == "__main__":
    raise SystemExit(main())
