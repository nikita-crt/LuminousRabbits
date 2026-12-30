#!/usr/bin/env python3
"""Build a complete PSP/PC-ready data/ folder for Haruka na Sora (Entis GLS / Cotopha).

Pipeline (100% outside git):
  1. system/Haruka.csx -> scripts/*.lrvn + scripts/order.txt (via csx_compile.py)
  2. data1.noa         -> bg/*.png    (480x272 cover-crop via EntisCli.exe + Pillow)
  3. data2.noa         -> char/*.png  (height 272 RGBA flush-bottom via EntisCli.exe + Pillow)
  4. sound.noa         -> bgm/*.ogg & se/*.ogg (via EntisCli.exe + ffmpeg)
  5. voice.noa         -> voice.pak   (LRPK v1 mono .ogg archive via EntisCli.exe + ffmpeg + pack_pak.py)

Usage:
    python3 tools/build_haruka_data.py \
        --game-dir "/mnt/BIG_GAMES/YosugaNoSoraPSP-work/Haruka na Sora" \
        --work "/mnt/BIG_GAMES/YosugaNoSoraPSP-work/haruka"
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Callable, List, Optional, Tuple

from PIL import Image

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import csx_compile
import pack_pak

PSP_W, PSP_H = 480, 272


def entis_cmd() -> List[str]:
    exe = TOOLS_DIR / "entis" / "EntisCli.exe"
    if not exe.is_file():
        raise SystemExit(f"Missing {exe}. Compile with mcs -unsafe -optimize+ -out:{exe} ...")
    if os.name == "nt":
        return [str(exe)]
    return ["mono", str(exe)]


def load_pam(path: Path) -> Image.Image:
    raw = path.read_bytes()
    end = raw.index(b"ENDHDR\n") + 7
    hdr = raw[:end].decode("ascii")
    w = h = 0
    for line in hdr.splitlines():
        if line.startswith("WIDTH "):
            w = int(line.split()[1])
        elif line.startswith("HEIGHT "):
            h = int(line.split()[1])
    return Image.frombytes("RGBA", (w, h), raw[end:])


def resize_bg(img: Image.Image) -> Image.Image:
    rgb = img.convert("RGB")
    sw, sh = rgb.size
    scale = max(PSP_W / sw, PSP_H / sh)
    nw, nh = max(PSP_W, round(sw * scale)), max(PSP_H, round(sh * scale))
    resized = rgb.resize((nw, nh), Image.Resampling.LANCZOS)
    left = (nw - PSP_W) // 2
    top = (nh - PSP_H) // 2
    return resized.crop((left, top, left + PSP_W, top + PSP_H))


def measure_bottom_pad(img: Image.Image) -> int:
    alpha = img.getchannel("A")
    bbox = alpha.getbbox()
    if bbox is None:
        return 0
    return img.height - bbox[3]


def resize_char(img: Image.Image) -> Image.Image:
    rgba = img.convert("RGBA")
    sw, sh = rgba.size
    # Trim any transparent bottom gap so characters sit flush on the PSP bottom edge.
    pad = measure_bottom_pad(rgba)
    if pad > 0:
        rgba = rgba.crop((0, 0, sw, sh - pad))
        sw, sh = rgba.size
    scale = min(PSP_H / sh, PSP_W / sw)
    nw = max(1, round(sw * scale))
    nh = max(1, round(sh * scale))
    return rgba.resize((nw, nh), Image.Resampling.LANCZOS)


def convert_pam_dir(
    pam_dir: Path,
    out_dir: Path,
    is_char: bool,
    workers: int,
    progress_cb: Optional[Callable[[int, int], None]] = None,
) -> int:
    out_dir.mkdir(parents=True, exist_ok=True)
    pams = sorted(pam_dir.glob("*.pam"))
    total = len(pams)

    def do_one(p: Path) -> bool:
        dst = out_dir / f"{p.stem.lower()}.png"
        if dst.exists() and dst.stat().st_size > 0:
            return True
        im = load_pam(p)
        im = resize_char(im) if is_char else resize_bg(im)
        im.save(dst, optimize=False)
        return True

    done = 0
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(do_one, p) for p in pams]
        for f in as_completed(futs):
            if f.result():
                done += 1
            if progress_cb is not None and (done % 25 == 0 or done == total):
                progress_cb(done, total)
    return done


_FFMPEG_CACHE: Optional[str] = None


def ffmpeg_exe() -> str:
    global _FFMPEG_CACHE
    if _FFMPEG_CACHE is not None:
        return _FFMPEG_CACHE
    try:
        import imageio_ffmpeg
        p = imageio_ffmpeg.get_ffmpeg_exe()
        if p and Path(p).is_file():
            _FFMPEG_CACHE = p
            return p
    except Exception:
        pass
    _FFMPEG_CACHE = shutil.which("ffmpeg") or "ffmpeg"
    return _FFMPEG_CACHE


def wav_to_ogg(wav: Path, ogg: Path, quality: str = "2", mono: bool = False) -> bool:
    if ogg.exists() and ogg.stat().st_size > 0:
        return True
    ogg.parent.mkdir(parents=True, exist_ok=True)
    cmd = [ffmpeg_exe(), "-y", "-v", "error", "-i", str(wav), "-vn", "-c:a", "libvorbis", "-q:a", quality]
    if mono:
        cmd += ["-ac", "1"]
    cmd.append(str(ogg))
    extra_kw = {"creationflags": 0x08000000} if os.name == "nt" else {}
    res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **extra_kw)
    return res.returncode == 0 and ogg.exists()


def wav_batch_to_ogg(pairs: List[Tuple[Path, Path]], quality: str = "1", mono: bool = True) -> int:
    """Convert a batch of (wav, ogg) pairs in ONE ffmpeg invocation (~30x fewer process launches on Windows)."""
    todo = [(w, o) for w, o in pairs if not (o.exists() and o.stat().st_size > 0)]
    if not todo:
        return len(pairs)
    for _, o in todo:
        o.parent.mkdir(parents=True, exist_ok=True)
    cmd = [ffmpeg_exe(), "-y", "-v", "error"]
    for w, _ in todo:
        cmd += ["-i", str(w)]
    for idx, (_, o) in enumerate(todo):
        cmd += ["-map", f"{idx}:a", "-vn", "-c:a", "libvorbis", "-q:a", quality]
        if mono:
            cmd += ["-ac", "1"]
        cmd.append(str(o))
    extra_kw = {"creationflags": 0x08000000} if os.name == "nt" else {}
    res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **extra_kw)
    if res.returncode == 0:
        return sum(1 for _, o in pairs if o.exists() and o.stat().st_size > 0)
    # Fallback: convert individually so one corrupt file never drops the whole batch.
    return sum(1 for w, o in pairs if wav_to_ogg(w, o, quality=quality, mono=mono))


def convert_sound_dir(
    wav_dir: Path,
    bgm_dir: Path,
    se_dir: Path,
    workers: int,
    progress_cb: Optional[Callable[[int, int], None]] = None,
) -> Tuple[int, int]:
    wavs = sorted(wav_dir.glob("*.wav"))
    bgm_dir.mkdir(parents=True, exist_ok=True)
    se_dir.mkdir(parents=True, exist_ok=True)
    total = len(wavs)

    def do_one(w: Path) -> str:
        stem = w.stem.lower()
        is_bgm = stem.startswith("bgm")
        dst = (bgm_dir if is_bgm else se_dir) / f"{stem}.ogg"
        wav_to_ogg(w, dst, quality="4" if is_bgm else "2", mono=not is_bgm)
        return "bgm" if is_bgm else "se"

    bgm_n = se_n = done = 0
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for kind in as_completed([ex.submit(do_one, w) for w in wavs]):
            if kind.result() == "bgm":
                bgm_n += 1
            else:
                se_n += 1
            done += 1
            if progress_cb is not None and (done % 10 == 0 or done == total):
                progress_cb(done, total)
    return bgm_n, se_n


def convert_voice_pak(
    wav_dir: Path,
    out_pak: Path,
    workers: int,
    progress_cb: Optional[Callable[[int, int], None]] = None,
    batch_size: int = 32,
) -> int:
    wavs = sorted(wav_dir.glob("*.wav"))
    ogg_tmp = wav_dir.parent / "voice_ogg"
    ogg_tmp.mkdir(parents=True, exist_ok=True)
    total = len(wavs)
    pairs = [(w, ogg_tmp / f"{w.stem.lower()}.ogg") for w in wavs]
    batches = [pairs[i : i + batch_size] for i in range(0, total, batch_size)]

    ok = 0
    with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        futs = [ex.submit(wav_batch_to_ogg, b, "1", True) for b in batches]
        for f in as_completed(futs):
            ok += f.result()
            if progress_cb is not None:
                progress_cb(min(ok, total), total)
    pack_pak.pack_dir_to_pak(ogg_tmp, out_pak)
    return ok


def build_scripts(csx_path: Path, out_scripts: Path) -> int:
    out_scripts.mkdir(parents=True, exist_ok=True)
    data = csx_path.read_bytes()
    sections = csx_compile.parse_csx_sections(data)
    img = sections["image"]
    funcs = csx_compile.parse_functions(sections["function"])
    sc_indices = [idx for idx, (_, name) in enumerate(funcs) if csx_compile.is_scenario_func(name)]
    known = {csx_compile.norm_scene_id(funcs[idx][1]): csx_compile.norm_scene_id(funcs[idx][1]) for idx in sc_indices}

    order: List[str] = []
    for pos_i, fi in enumerate(sc_indices):
        start, name = funcs[fi]
        end = funcs[fi + 1][0] if fi + 1 < len(funcs) else len(img)
        sid = csx_compile.norm_scene_id(name)
        next_scene = ""
        if pos_i + 1 < len(sc_indices):
            nxt = funcs[sc_indices[pos_i + 1]][1]
            if nxt[:6] == name[:6]:
                next_scene = csx_compile.norm_scene_id(nxt)
        calls = csx_compile.extract_calls_in_range(img, start, end)
        ops, st, _stats = csx_compile.compile_scenario(name, calls, known, next_scene)
        # Ensure lowercase references match bg/, char/, bgm/, se/, voice.pak on Linux/PSP.
        (out_scripts / f"{sid}.lrvn").write_bytes(csx_compile.encode_lrvn(ops, st))
        order.append(sid)

    # Put Sora's main Haruka route (sc00_h001) or Kozue (sc00_a001) cleanly in order.txt.
    (out_scripts / "order.txt").write_text("\n".join(order) + "\n", encoding="utf-8")
    return len(order)


def main() -> int:
    ap = argparse.ArgumentParser(description="Build Haruka na Sora PSP/PC data pack.")
    ap.add_argument("--game-dir", type=Path, required=True)
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--skip-voices", action="store_true")
    ap.add_argument("--workers", type=int, default=max(2, os.cpu_count() or 4))
    args = ap.parse_args()

    t0 = time.time()
    g = args.game_dir
    out = args.work / "psp_data"
    tmp = args.work / "_tmp_entis"
    out.mkdir(parents=True, exist_ok=True)
    tmp.mkdir(parents=True, exist_ok=True)

    ec = entis_cmd()

    print("[1/5] Compiling system/Haruka.csx -> scripts/...")
    n_sc = build_scripts(g / "system" / "Haruka.csx", out / "scripts")
    print(f"      {n_sc} scenarios compiled.")

    print("[2/5] Decoding data1.noa -> bg/ (480x272)...")
    bg_pam = tmp / "bg_pam"
    subprocess.run(ec + ["eri-noa", str(g / "data1.noa"), str(bg_pam)], check=False)
    n_bg = convert_pam_dir(bg_pam, out / "bg", is_char=False, workers=args.workers)
    shutil.rmtree(bg_pam, ignore_errors=True)
    print(f"      {n_bg} backgrounds/CGs ready.")

    print("[3/5] Decoding data2.noa -> char/ (height 272 RGBA)...")
    ch_pam = tmp / "char_pam"
    subprocess.run(ec + ["eri-noa", str(g / "data2.noa"), str(ch_pam)], check=False)
    n_ch = convert_pam_dir(ch_pam, out / "char", is_char=True, workers=args.workers)
    shutil.rmtree(ch_pam, ignore_errors=True)
    print(f"      {n_ch} character sprites ready.")

    print("[4/5] Decoding sound.noa -> bgm/ & se/ (.ogg)...")
    snd_wav = tmp / "sound_wav"
    subprocess.run(ec + ["mio-noa", str(g / "sound.noa"), str(snd_wav)], check=False)
    n_bgm, n_se = convert_sound_dir(snd_wav, out / "bgm", out / "se", workers=args.workers)
    shutil.rmtree(snd_wav, ignore_errors=True)
    print(f"      {n_bgm} BGM, {n_se} SFX ready.")

    if not args.skip_voices:
        print("[5/5] Decoding voice.noa -> voice.pak (LRPK v1)...")
        v_wav = tmp / "voice_wav"
        subprocess.run(ec + ["mio-noa", str(g / "voice.noa"), str(v_wav)], check=False)
        n_v = convert_voice_pak(v_wav, out / "voice.pak", workers=args.workers)
        shutil.rmtree(v_wav, ignore_errors=True)
        shutil.rmtree(tmp / "voice_ogg", ignore_errors=True)
        print(f"      {n_v} voice lines packed into voice.pak.")
    else:
        print("[5/5] Skipping voices (--skip-voices).")

    shutil.rmtree(tmp, ignore_errors=True)
    print(f"DONE in {time.time() - t0:.1f}s -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
