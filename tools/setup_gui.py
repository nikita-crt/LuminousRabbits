#!/usr/bin/env python3
"""Luminous Rabbits Setup — GUI & CLI converter for Haruka na Sora (PSP, Linux & Windows).

Converts the user's own legally obtained PC copy of Haruka na Sora (Physical Edition,
Entis GLS / Cotopha: data1.noa, data2.noa, sound.noa, voice.noa, system/Haruka.csx)
into a compact PSP/PC-ready data/ folder running on the Luminous Rabbits engine.
Zero copyrighted game assets are included, bundled, or uploaded.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import ssl
import string
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

from setup_base import (
    detect_psp_roots as _core_detect_psp_roots,
    enable_windows_dpi_awareness as _core_enable_dpi,
    is_psp_root as _core_is_psp_root,
    launch_player_env as _core_player_env,
    load_launcher_config as _core_load_cfg,
    make_ssl_context as _core_make_ssl_context,
    parse_version as _core_parse_version,
    resolve_psp_game_dir as _core_resolve_psp_game_dir,
    save_launcher_config as _core_save_cfg,
    ui_fonts as _core_ui_fonts,
)
from typing import Callable, Optional
from urllib.request import Request, urlopen

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

APP_VERSION = "0.1.31"
GITHUB_REPO = "nikita-crt/LuminousRabbits"
RELEASES_API_URL = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
RELEASES_PAGE_URL = f"https://github.com/{GITHUB_REPO}/releases"
GAME_FOLDER_NAME = "LuminousRabbits"


def _make_ssl_context() -> ssl.SSLContext:
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def _parse_version(tag: str) -> tuple[int, ...]:
    nums = []
    for part in tag.lstrip("vV").split("."):
        try:
            nums.append(int(part))
        except ValueError:
            break
    return tuple(nums) or (0,)


def check_latest_release(timeout: float = 8.0) -> Optional[dict]:
    req = Request(RELEASES_API_URL, headers={"User-Agent": f"LuminousRabbitsSetup/{APP_VERSION}"})
    with urlopen(req, timeout=timeout, context=_make_ssl_context()) as resp:
        return json.loads(resp.read().decode("utf-8"))


def resource_dir() -> Path:
    if hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent.parent


def app_dir() -> Path:
    env_dir = os.environ.get("LUMINOUS_RABBITS_APP_DIR")
    if env_dir:
        return Path(env_dir)
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def find_entis_cli() -> Optional[Path]:
    for cand in (
        resource_dir() / "EntisCli.exe",
        resource_dir() / "tools" / "entis" / "EntisCli.exe",
        app_dir() / "EntisCli.exe",
        Path(__file__).resolve().parent / "entis" / "EntisCli.exe",
    ):
        if cand.is_file():
            return cand
    return None


def find_ffmpeg() -> Optional[Path]:
    try:
        import imageio_ffmpeg
        p = Path(imageio_ffmpeg.get_ffmpeg_exe())
        if p.is_file():
            return p
    except Exception:
        pass
    found = shutil.which("ffmpeg")
    return Path(found) if found else None


def find_player_binary() -> Optional[Path]:
    exe = "LuminousRabbits.exe" if os.name == "nt" else "LuminousRabbits"
    for cand in (
        app_dir() / "pc_bin" / exe,
        app_dir() / exe,
        Path(__file__).resolve().parent.parent / "build" / exe,
    ):
        if cand.is_file():
            return cand
    return None


def ensure_tools_on_path() -> None:
    ff = find_ffmpeg()
    if ff:
        cur = os.environ.get("PATH", "")
        d = str(ff.parent)
        if d not in cur.split(os.pathsep):
            os.environ["PATH"] = d + os.pathsep + cur


def validate_game_dir(game_dir: Path) -> tuple[bool, list[str], dict[str, bool]]:
    required = {
        "data1.noa": (game_dir / "data1.noa").is_file(),
        "data2.noa": (game_dir / "data2.noa").is_file(),
        "sound.noa": (game_dir / "sound.noa").is_file(),
        "system/Haruka.csx": (game_dir / "system" / "Haruka.csx").is_file(),
    }
    optional = {
        "voice.noa": (game_dir / "voice.noa").is_file(),
        "opening.mei": (game_dir / "opening.mei").is_file(),
    }
    missing = [k for k, ok in required.items() if not ok]
    return (len(missing) == 0), missing, {**required, **optional}


def _is_psp_root(path: Path) -> bool:
    return (path / "PSP").is_dir() and (
        (path / "PSP" / "GAME").is_dir()
        or (path / "MEMSTICK.IND").is_file()
        or (path / "MSTK_PRO.IND").is_file()
    )


def detect_psp_roots() -> list[Path]:
    return _core_detect_psp_roots()


def resolve_install_target(raw_path: Path) -> tuple[Path, bool]:
    if _is_psp_root(raw_path):
        return raw_path / "PSP" / "GAME" / GAME_FOLDER_NAME, True
    if raw_path.name.upper() == "GAME" and _is_psp_root(raw_path.parent):
        return raw_path.parent / "PSP" / "GAME" / GAME_FOLDER_NAME, True
    if raw_path.parent.name.upper() == "GAME" and _is_psp_root(raw_path.parent.parent):
        return raw_path.parent.parent / "PSP" / "GAME" / raw_path.name, True
    if raw_path.name.upper() == "PSP" and (raw_path / "GAME").is_dir():
        return raw_path / "GAME" / GAME_FOLDER_NAME, True
    if raw_path.name.upper() == "GAME" and raw_path.parent.name.upper() == "PSP":
        return raw_path / GAME_FOLDER_NAME, True
    is_psp = any(p.name.upper() == "PSP" for p in raw_path.parents)
    return raw_path, is_psp


def _count_files(directory: Path, exts: tuple[str, ...]) -> int:
    if not directory.is_dir():
        return 0
    return sum(1 for p in directory.iterdir() if p.is_file() and p.suffix.lower() in exts)


def _read_lrpk_count(pak_path: Path) -> Optional[int]:
    if not pak_path.is_file():
        return None
    try:
        with pak_path.open("rb") as f:
            hdr = f.read(24)
        if len(hdr) < 24 or hdr[:4] != b"LRPK":
            return None
        import struct
        return struct.unpack_from("<I", hdr, 8)[0]
    except Exception:
        return None


def diagnose_install(target_dir: Path) -> list[tuple[str, str, str]]:
    data_dir = target_dir / "data"
    checks: list[tuple[str, str, str]] = []
    eboot = target_dir / "EBOOT.PBP"
    checks.append(("OK" if eboot.is_file() else "MISS", "EBOOT.PBP (PSP)",
                   f"Found ({eboot.stat().st_size / 1048576:.1f} MB)" if eboot.is_file() else "Not found (optional for PC play)"))
    sc_n = _count_files(data_dir / "scripts", (".lrvn",))
    checks.append(("OK" if sc_n >= 114 else "WARN", "Story scripts", f"{sc_n} compiled .lrvn scenarios"))
    bg_n = _count_files(data_dir / "bg", (".png",))
    checks.append(("OK" if bg_n >= 400 else "WARN", "Backgrounds & CGs", f"{bg_n} images in data/bg/"))
    ch_n = _count_files(data_dir / "char", (".png",))
    checks.append(("OK" if ch_n >= 1700 else "WARN", "Character sprites", f"{ch_n} sprites in data/char/"))
    bgm_n = _count_files(data_dir / "bgm", (".ogg",))
    se_n = _count_files(data_dir / "se", (".ogg",))
    checks.append(("OK" if bgm_n >= 25 else "WARN", "BGM & SFX audio", f"{bgm_n} music tracks · {se_n} SFX"))
    vc = _read_lrpk_count(data_dir / "voice.pak")
    checks.append(("OK" if (vc and vc >= 8000) else "WARN", "Voices (voice.pak)",
                   f"{vc:,} lines packed" if vc else "Not installed (optional)"))
    mov = data_dir / "movies" / "haruka" / "video.lrmv"
    checks.append(("OK" if mov.is_file() else "WARN", "Opening movie (LRMV)",
                   f"Found ({mov.stat().st_size / 1048576:.1f} MB)" if mov.is_file() else "Not converted yet (optional)"))
    return checks


def run_conversion(
    game_dir: Path,
    out_dir: Path,
    include_voices: bool,
    log: Callable[[str], None],
    progress: Callable[[float, str], None],
) -> Path:
    ensure_tools_on_path()
    ok, missing, _ = validate_game_dir(game_dir)
    if not ok:
        raise FileNotFoundError("Missing required files: " + ", ".join(missing))

    entis = find_entis_cli()
    if entis is None:
        raise FileNotFoundError("EntisCli.exe not found next to installer.")
    if os.name != "nt" and shutil.which("mono") is None:
        raise RuntimeError("Mono runtime is required on Linux to run EntisCli.exe (install 'mono').")
    if find_ffmpeg() is None:
        raise RuntimeError("ffmpeg not found (needed to convert .mio audio to .ogg).")

    target, is_psp = resolve_install_target(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    log(f"Target folder: {target} ({'PSP layout' if is_psp else 'PC layout'})")

    import build_haruka_data as bhd

    stage_root = Path(tempfile.mkdtemp(prefix="luminous_rabbits_")) if is_psp else target
    try:
        data_out = stage_root / "data" if is_psp else target / "data"
        tmp = stage_root / "_tmp_entis"
        data_out.mkdir(parents=True, exist_ok=True)
        tmp.mkdir(parents=True, exist_ok=True)
        ec = [str(entis)] if os.name == "nt" else ["mono", str(entis)]
        cpu_n = os.cpu_count() or 4
        # Keep one core free on Windows so Defender/desktop stay responsive during batch encoding.
        workers = min(4, max(2, cpu_n - 1)) if os.name == "nt" else max(2, cpu_n)
        extra_kw = {"creationflags": 0x08000000} if os.name == "nt" else {}

        progress(0.05, "Compiling Haruka.csx story scripts...")
        n_sc = bhd.build_scripts(game_dir / "system" / "Haruka.csx", data_out / "scripts")
        log(f"Compiled {n_sc} scenarios.")

        def _run_entis(cmd: list[str], label: str, out_sub: Path, pattern: str) -> None:
            res = subprocess.run(cmd, check=False, capture_output=True, text=True, errors="replace", **extra_kw)
            summary = (res.stdout or "").strip()
            if summary:
                log(f"  {summary}")
            err_txt = (res.stderr or "").strip()
            if res.returncode != 0:
                if err_txt:
                    for ln in err_txt.splitlines()[:6]:
                        log(f"  [warn] {ln}")
                produced = sum(1 for _ in out_sub.glob(pattern)) if out_sub.is_dir() else 0
                if produced == 0:
                    detail = err_txt.splitlines()[0] if err_txt else f"exit code {res.returncode}"
                    raise RuntimeError(f"{label} failed ({detail})")
                log(f"  [warn] {label} finished with partial failures ({produced} decoded) — continuing.")

        progress(0.18, "Decoding backgrounds & CGs (data1.noa)...")
        bg_pam = tmp / "bg_pam"
        _run_entis(ec + ["eri-noa", str(game_dir / "data1.noa"), str(bg_pam)], "data1.noa", bg_pam, "*.pam")
        n_bg = bhd.convert_pam_dir(
            bg_pam, data_out / "bg", is_char=False, workers=workers,
            progress_cb=lambda d, t: progress(0.18 + 0.20 * (d / max(1, t)), f"Converting backgrounds ({d}/{t})..."),
        )
        shutil.rmtree(bg_pam, ignore_errors=True)
        log(f"Ready: {n_bg} backgrounds & CGs.")

        progress(0.40, "Decoding character sprites (data2.noa)...")
        ch_pam = tmp / "char_pam"
        _run_entis(ec + ["eri-noa", str(game_dir / "data2.noa"), str(ch_pam)], "data2.noa", ch_pam, "*.pam")
        n_ch = bhd.convert_pam_dir(
            ch_pam, data_out / "char", is_char=True, workers=workers,
            progress_cb=lambda d, t: progress(0.40 + 0.18 * (d / max(1, t)), f"Converting sprites ({d}/{t})..."),
        )
        shutil.rmtree(ch_pam, ignore_errors=True)
        log(f"Ready: {n_ch} character sprites.")

        progress(0.60, "Converting BGM & SFX (sound.noa)...")
        snd_wav = tmp / "sound_wav"
        _run_entis(ec + ["mio-noa", str(game_dir / "sound.noa"), str(snd_wav)], "sound.noa", snd_wav, "*.wav")
        n_bgm, n_se = bhd.convert_sound_dir(
            snd_wav, data_out / "bgm", data_out / "se", workers=workers,
            progress_cb=lambda d, t: progress(0.60 + 0.12 * (d / max(1, t)), f"Converting audio ({d}/{t})..."),
        )
        shutil.rmtree(snd_wav, ignore_errors=True)
        log(f"Ready: {n_bgm} BGM tracks, {n_se} SFX.")

        if include_voices and (game_dir / "voice.noa").is_file():
            existing_pak = target / "data" / "voice.pak"
            existing_cnt = _read_lrpk_count(existing_pak)
            if existing_cnt and existing_cnt >= 8000:
                log(f"Reusing existing voice.pak ({existing_cnt:,} voice lines) — skipping re-encode.")
                progress(0.88, f"Reusing existing voice.pak ({existing_cnt:,} lines)...")
            else:
                progress(0.74, "Extracting voices (voice.noa)...")
                v_wav = tmp / "voice_wav"
                _run_entis(ec + ["mio-noa", str(game_dir / "voice.noa"), str(v_wav)], "voice.noa", v_wav, "*.wav")
                n_v = bhd.convert_voice_pak(
                    v_wav, data_out / "voice.pak", workers=workers,
                    progress_cb=lambda d, t: progress(0.76 + 0.13 * (d / max(1, t)), f"Converting voices ({d:,} / {t:,})..."),
                )
                shutil.rmtree(v_wav, ignore_errors=True)
                shutil.rmtree(tmp / "voice_ogg", ignore_errors=True)
                log(f"Packed {n_v} voice lines into voice.pak.")

        shutil.rmtree(tmp, ignore_errors=True)

        if is_psp:
            progress(0.90, "Copying data/ to PSP (sequential)...")
            dest_data = target / "data"
            for item in data_out.rglob("*"):
                rel = item.relative_to(data_out)
                dst = dest_data / rel
                if item.is_dir():
                    dst.mkdir(parents=True, exist_ok=True)
                else:
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(item, dst)

        # Copy bundled PC player binary if available.
        player = find_player_binary()
        if player and not is_psp:
            dst_player = target / player.name
            if dst_player.resolve() != player.resolve():
                shutil.copy2(player, dst_player)
                if os.name == "nt":
                    for dll in player.parent.glob("*.dll"):
                        shutil.copy2(dll, target / dll.name)
            log(f"Copied PC player: {dst_player.name}")

        # Copy bundled EBOOT.PBP if available and installing to PSP.
        eboot = app_dir() / "EBOOT.PBP"
        if is_psp and eboot.is_file():
            shutil.copy2(eboot, target / "EBOOT.PBP")
            log("Installed EBOOT.PBP")

        progress(1.0, "Done!")
        return target
    finally:
        if is_psp:
            shutil.rmtree(stage_root, ignore_errors=True)


def open_folder(path: Path) -> None:
    if os.name == "nt":
        os.startfile(str(path))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])


def launch_gui() -> int:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
    BG = "#EEF6FF"
    HEADER = "#4A86E8"
    TEXT = "#1D2D44"
    MUTED = "#5C6F87"

    _core_enable_dpi()
    UI_FONT, MONO_FONT = _core_ui_fonts()
    _cfg = _core_load_cfg(GAME_FOLDER_NAME)
    root = tk.Tk()
    root.title(f"Luminous Rabbits Setup v{APP_VERSION} — Haruka na Sora PSP & PC")
    root.geometry("690x560")
    root.minsize(640, 520)
    root.configure(bg=BG)

    header = tk.Frame(root, bg=HEADER, height=74)
    header.pack(fill="x")
    header.pack_propagate(False)

    logo_img = None
    logo_path = resource_dir() / "logo_120.png"
    if not logo_path.is_file():
        logo_path = resource_dir() / "assets" / "logo_120.png"
    if logo_path.is_file():
        try:
            from PIL import Image, ImageTk
            im = Image.open(logo_path).convert("RGBA").resize((56, 56), Image.Resampling.LANCZOS)
            logo_img = ImageTk.PhotoImage(im)
            lbl = tk.Label(header, image=logo_img, bg=HEADER)
            lbl.pack(side="left", padx=(14, 10), pady=8)
        except Exception:
            pass

    title_box = tk.Frame(header, bg=HEADER)
    title_box.pack(side="left", fill="y", pady=12)
    tk.Label(title_box, text=f"Luminous Rabbits Setup  v{APP_VERSION}",
             font=(UI_FONT, 16, "bold"), fg="#FFFFFF", bg=HEADER).pack(anchor="w")
    tk.Label(title_box, text="Haruka na Sora (Entis GLS)  ·  PSP, PPSSPP, Linux & Windows",
             font=(UI_FONT, 9), fg="#E5F0FF", bg=HEADER).pack(anchor="w")

    upd_btn = tk.Button(header, text="Check Updates", relief="flat", bg="#3B73CC", fg="#FFFFFF",
                        activebackground="#2E5FA8", activeforeground="#FFFFFF", padx=12, pady=5)
    upd_btn.pack(side="right", padx=14)

    body = tk.Frame(root, bg=BG, padx=20, pady=14)
    body.pack(fill="both", expand=True)

    game_var = tk.StringVar(value=str(_cfg.get("game_dir") or ""))
    out_var = tk.StringVar(value=str(_cfg.get("out_dir") or ""))
    voices_var = tk.BooleanVar(value=True)
    status_var = tk.StringVar(value="Select your Haruka na Sora PC folder to begin.")
    game_msg_var = tk.StringVar(value="")
    out_msg_var = tk.StringVar(value="")

    tk.Label(body, text="1. PC Game Folder (where data1.noa & system/Haruka.csx live)",
             font=(UI_FONT, 10, "bold"), fg=TEXT, bg=BG).pack(anchor="w")
    r1 = tk.Frame(body, bg=BG)
    r1.pack(fill="x", pady=(3, 1))
    tk.Entry(r1, textvariable=game_var, font=(UI_FONT, 10)).pack(side="left", fill="x", expand=True, ipady=3)
    tk.Button(r1, text="Browse...", width=10, command=lambda: _pick_game()).pack(side="left", padx=(8, 0))
    tk.Label(body, textvariable=game_msg_var, font=(UI_FONT, 9), fg="#1F7A4D", bg=BG).pack(anchor="w", pady=(0, 8))

    tk.Label(body, text="2. Output Folder (auto-routes PSP drives into PSP/GAME/LuminousRabbits)",
             font=(UI_FONT, 10, "bold"), fg=TEXT, bg=BG).pack(anchor="w")
    r2 = tk.Frame(body, bg=BG)
    r2.pack(fill="x", pady=(3, 1))
    tk.Entry(r2, textvariable=out_var, font=(UI_FONT, 10)).pack(side="left", fill="x", expand=True, ipady=3)
    tk.Button(r2, text="Detect PSP", bg="#1D8F5A", fg="#FFFFFF", relief="flat", padx=10,
              command=lambda: _detect_psp()).pack(side="left", padx=(8, 0))
    tk.Button(r2, text="Browse...", width=10, command=lambda: _pick_out()).pack(side="left", padx=(6, 0))
    tk.Label(body, textvariable=out_msg_var, font=(UI_FONT, 9), fg="#1F7A4D", bg=BG).pack(anchor="w", pady=(0, 8))

    tk.Checkbutton(body, text="Include full voice acting (voice.noa → voice.pak, ~300 MB)",
                   variable=voices_var, bg=BG, fg=TEXT, activebackground=BG,
                   font=(UI_FONT, 9)).pack(anchor="w", pady=(0, 8))

    bar = ttk.Progressbar(body, mode="determinate", maximum=100)
    bar.pack(fill="x", pady=(0, 4))
    tk.Label(body, textvariable=status_var, font=(UI_FONT, 9), fg=MUTED, bg=BG).pack(anchor="w")

    log_box = tk.Text(body, height=8, font=(MONO_FONT, 9), bg="#FFFFFF", fg=TEXT, relief="solid", bd=1)
    log_box.pack(fill="both", expand=True, pady=(6, 10))

    def log(msg: str) -> None:
        root.after(0, lambda: (log_box.insert("end", msg + "\n"), log_box.see("end")))

    def set_progress(frac: float, msg: str) -> None:
        root.after(0, lambda: (bar.configure(value=int(frac * 100)), status_var.set(msg)))

    def _update_game_msg(*_):
        p = Path(game_var.get().strip())
        if not game_var.get().strip():
            game_msg_var.set("")
            return
        ok, missing, info = validate_game_dir(p)
        if ok:
            extras = " + voice.noa" if info.get("voice.noa") else ""
            extras += " + opening.mei" if info.get("opening.mei") else ""
            game_msg_var.set(f"All required .noa archives + Haruka.csx found{extras}!")
        else:
            game_msg_var.set("Missing: " + ", ".join(missing))

    def _update_out_msg(*_):
        raw = out_var.get().strip()
        if not raw:
            out_msg_var.set("")
            return
        target, is_psp = resolve_install_target(Path(raw))
        out_msg_var.set(f"{'PSP' if is_psp else 'PC'} target → {target}")

    game_var.trace_add("write", _update_game_msg)
    out_var.trace_add("write", _update_out_msg)

    def _pick_game():
        d = filedialog.askdirectory(title="Select Haruka na Sora PC Game Folder")
        if d:
            game_var.set(d)
            _cfg["game_dir"] = d
            _core_save_cfg(GAME_FOLDER_NAME, _cfg)

    def _pick_out():
        d = filedialog.askdirectory(title="Select Output Folder or PSP Drive")
        if d:
            out_var.set(d)
            _cfg["out_dir"] = d
            _core_save_cfg(GAME_FOLDER_NAME, _cfg)

    def _detect_psp():
        roots = detect_psp_roots()
        if not roots:
            messagebox.showinfo("Luminous Rabbits", "No PSP drive detected. Connect your PSP in USB Mode and try again.")
            return
        target = roots[0] / "PSP" / "GAME" / GAME_FOLDER_NAME
        out_var.set(str(target))
        log(f"PSP detected at {roots[0]} → {target}")

    def _show_check():
        raw = out_var.get().strip()
        if not raw:
            messagebox.showwarning("Luminous Rabbits", "Select an Output / PSP folder first.")
            return
        target, _ = resolve_install_target(Path(raw))
        checks = diagnose_install(target)
        win = tk.Toplevel(root)
        win.title("Luminous Rabbits — Check Install")
        win.geometry("560x420")
        win.configure(bg=BG)
        tk.Label(win, text=f"Target: {target}", font=(UI_FONT, 9, "bold"), fg=TEXT, bg=BG).pack(anchor="w", padx=16, pady=(12, 8))
        for status, title, detail in checks:
            row = tk.Frame(win, bg="#FFFFFF", bd=1, relief="solid")
            row.pack(fill="x", padx=16, pady=3)
            badge_bg = "#1D8F5A" if status == "OK" else ("#C66D12" if status == "WARN" else "#C0392B")
            tk.Label(row, text=status, width=5, fg="#FFFFFF", bg=badge_bg, font=(UI_FONT, 9, "bold")).pack(side="left", fill="y")
            info = tk.Frame(row, bg="#FFFFFF", padx=10, pady=6)
            info.pack(side="left", fill="x", expand=True)
            tk.Label(info, text=title, font=(UI_FONT, 10, "bold"), fg=TEXT, bg="#FFFFFF").pack(anchor="w")
            tk.Label(info, text=detail, font=(UI_FONT, 9), fg=MUTED, bg="#FFFFFF").pack(anchor="w")
        tk.Button(win, text="Close", command=win.destroy, padx=16, pady=4).pack(pady=12)

    def _on_check_updates():
        upd_btn.configure(state="disabled", text="Checking...")
        def work():
            try:
                rel = check_latest_release()
                tag = rel.get("tag_name", "")
                if not tag or _parse_version(tag) <= _parse_version(APP_VERSION):
                    root.after(0, lambda: upd_btn.configure(state="normal", text="Up to date!"))
                    return
                assets = {a.get("name", ""): a.get("browser_download_url", "") for a in rel.get("assets", [])}
                want_zip = f"{GAME_FOLDER_NAME}-Windows-and-PSP.zip"
                dl_url = (
                    assets.get(want_zip)
                    or next((u for n, u in assets.items() if "windows" in n.lower() and n.lower().endswith(".zip") and u), "")
                    or assets.get(f"{GAME_FOLDER_NAME}Setup.exe")
                    or next((u for n, u in assets.items() if n.lower().endswith(".exe") and u), "")
                )
                if getattr(sys, "frozen", False) and os.name == "nt" and dl_url:
                    is_zip = dl_url.lower().endswith(".zip")
                    exe_path = Path(sys.executable).resolve()
                    tmp_new = exe_path.with_suffix(".exe.new")
                    def _ask_win():
                        if not messagebox.askyesno(
                            "Update Launcher",
                            f"Luminous Rabbits Setup {tag} is available (you have v{APP_VERSION}).\n\nDownload, replace, and relaunch automatically?",
                        ):
                            upd_btn.configure(state="normal", text="Check Updates")
                            return
                        def dl_work():
                            try:
                                import zipfile
                                from urllib.request import Request, urlopen
                                dl_dst = tmp_new
                                upd_dir = None
                                if is_zip:
                                    upd_dir = Path(tempfile.mkdtemp(prefix="luminous_upd_"))
                                    dl_dst = upd_dir / "update.zip"
                                req = Request(dl_url, headers={"User-Agent": f"{GAME_FOLDER_NAME}Setup/{APP_VERSION}"})
                                with urlopen(req, timeout=60) as resp, open(dl_dst, "wb") as out_f:
                                    total = int(resp.headers.get("Content-Length") or 0)
                                    done = 0
                                    while True:
                                        chunk = resp.read(65536)
                                        if not chunk:
                                            break
                                        out_f.write(chunk)
                                        done += len(chunk)
                                        if total > 0:
                                            set_progress(min(1.0, done / total), f"Downloading {tag} ({done/1048576:.1f}/{total/1048576:.1f} MB)...")
                                if is_zip and upd_dir is not None:
                                    with zipfile.ZipFile(dl_dst, "r") as zf:
                                        zf.extractall(upd_dir / "ext")
                                    ext_root = upd_dir / "ext"
                                    found_exe = next(ext_root.rglob(f"{GAME_FOLDER_NAME}Setup.exe"), None) or next(ext_root.rglob("*Setup*.exe"), None)
                                    if found_exe is None:
                                        raise RuntimeError(f"{GAME_FOLDER_NAME}Setup.exe not found inside update zip.")
                                    shutil.copy2(found_exe, tmp_new)
                                    found_eboot = next(ext_root.rglob("EBOOT.PBP"), None)
                                    if found_eboot is not None:
                                        shutil.copy2(found_eboot, exe_path.parent / "EBOOT.PBP")
                                    shutil.rmtree(upd_dir, ignore_errors=True)
                                bat = Path(tempfile.gettempdir()) / f"luminous_swap_{os.getpid()}.bat"
                                bat.write_text(
                                    "@echo off\r\n"
                                    "setlocal\r\n"
                                    "timeout /t 2 /nobreak >nul\r\n"
                                    "set /a tries=0\r\n"
                                    ":retry\r\n"
                                    f'move /y "{tmp_new}" "{exe_path}" >nul 2>&1\r\n'
                                    "if errorlevel 1 (\r\n"
                                    "  set /a tries+=1\r\n"
                                    "  if %tries% lss 20 (\r\n"
                                    "    timeout /t 1 /nobreak >nul\r\n"
                                    "    goto retry\r\n"
                                    "  )\r\n"
                                    ")\r\n"
                                    f'start "" "{exe_path}"\r\n'
                                    'del "%~f0"\r\n',
                                    encoding="utf-8",
                                )
                                log(f"Downloaded {tag} — replacing and relaunching {exe_path.name}...")
                                subprocess.Popen(["cmd", "/c", str(bat)], creationflags=0x08000000)
                                root.after(150, root.destroy)
                            except Exception as exc:
                                try:
                                    if tmp_new.exists():
                                        tmp_new.unlink()
                                except OSError:
                                    pass
                                root.after(0, lambda err=str(exc): (
                                    upd_btn.configure(state="normal", text="Check Updates"),
                                    messagebox.showerror("Update Failed", err),
                                ))
                        threading.Thread(target=dl_work, daemon=True).start()
                    root.after(0, _ask_win)
                    return
                root.after(0, lambda: (
                    upd_btn.configure(state="normal", text="Check Updates"),
                    messagebox.showinfo("Update Available", f"Luminous Rabbits {tag} is available!\nOpen: {RELEASES_PAGE_URL}"),
                ))
            except Exception as e:
                root.after(0, lambda err=str(e): (
                    upd_btn.configure(state="normal", text="Check Updates"),
                    messagebox.showerror("Update Check", err),
                ))
        threading.Thread(target=work, daemon=True).start()

    upd_btn.configure(command=_on_check_updates)

    btns = tk.Frame(body, bg=BG)
    btns.pack(fill="x")
    go_btn = tk.Button(btns, text="Convert & Prepare", bg=HEADER, fg="#FFFFFF", relief="flat",
                       font=(UI_FONT, 10, "bold"), padx=16, pady=7)
    go_btn.pack(side="left")
    tk.Button(btns, text="Check Install", padx=12, pady=7, command=_show_check).pack(side="left", padx=(8, 0))
    tk.Button(btns, text="Open Folder", padx=12, pady=7,
              command=lambda: out_var.get().strip() and open_folder(resolve_install_target(Path(out_var.get().strip()))[0])).pack(side="right")

    def _play_pc():
        raw = out_var.get().strip()
        if not raw:
            return
        target, _ = resolve_install_target(Path(raw))
        exe = target / ("LuminousRabbits.exe" if os.name == "nt" else "LuminousRabbits")
        if not exe.is_file():
            exe = find_player_binary() or exe
        if not (target / "data" / "scripts").is_dir():
            messagebox.showwarning(GAME_FOLDER_NAME, f"No converted data/scripts found in:\n{target}\n\nRun Convert & Prepare first.")
            return
        if exe.is_file():
            subprocess.Popen([str(exe)], cwd=str(target), env=_core_player_env(exe, app_dir()))
        else:
            messagebox.showwarning("Luminous Rabbits", f"Player binary not found in {target}")

    tk.Button(btns, text="Play on PC", bg="#1D8F5A", fg="#FFFFFF", relief="flat",
              padx=12, pady=7, command=_play_pc).pack(side="right", padx=(0, 8))

    def _start():
        gp = game_var.get().strip()
        op = out_var.get().strip()
        if not gp or not op:
            messagebox.showwarning("Luminous Rabbits", "Please choose both a PC game folder and an output folder.")
            return
        go_btn.configure(state="disabled")

        def work():
            try:
                target = run_conversion(Path(gp), Path(op), voices_var.get(), log, set_progress)
                root.after(0, lambda: messagebox.showinfo("Luminous Rabbits", f"Done! Ready in:\n{target}"))
            except Exception as e:
                log(f"ERROR: {e}")
                root.after(0, lambda err=str(e): (status_var.set(f"Error: {err}"), messagebox.showerror("Error", err)))
            finally:
                root.after(0, lambda: go_btn.configure(state="normal"))

        threading.Thread(target=work, daemon=True).start()

    go_btn.configure(command=_start)

    tk.Label(root, text="No game files are included or uploaded  ·  Luminous Rabbits is open-source (MIT)",
             font=(UI_FONT, 8), fg=MUTED, bg=BG).pack(pady=(0, 8))

    root.mainloop()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Luminous Rabbits GUI/CLI Setup Tool (Haruka na Sora)")
    parser.add_argument("--version", action="version", version=f"{GAME_FOLDER_NAME} Setup {APP_VERSION}")
    parser.add_argument("--game-dir", type=Path, help="Path to Haruka na Sora PC folder")
    parser.add_argument("--out", type=Path, help="Output folder or PSP drive")
    parser.add_argument("--no-voices", action="store_true", help="Skip voice.pak conversion")
    args = parser.parse_args()
    if args.game_dir and args.out:
        run_conversion(args.game_dir, args.out, not args.no_voices, print,
                       lambda f, m: print(f"[{int(f*100):3d}%] {m}"))
        return 0
    return launch_gui()


if __name__ == "__main__":
    raise SystemExit(main())
