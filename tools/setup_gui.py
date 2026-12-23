#!/usr/bin/env python3
"""Luminous Rabbit Setup — GUI & CLI converter for Windows / Linux.

Takes the user's own legally obtained PC copy of Yosuga no Sora and prepares a
ready-to-play folder containing:
  - data/                (306 compiled scripts, 480x272 BG/CG, sprites, BGM, SFX, optional voices & movies)
  - EBOOT.PBP            (copied from alongside this installer, ready for PSP / PPSSPP)
  - LuminousRabbit.exe   (copied from alongside this installer, optional native PC launch)

Zero game files are ever bundled with this tool.

Usage:
    python3 tools/setup_gui.py                                  # Launch GUI
    python3 tools/setup_gui.py --cli --game-dir DIR --out OUT   # Headless CLI mode
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import webbrowser
import zipfile
from pathlib import Path
from typing import Callable, Optional

APP_VERSION = "1.9.9"
GITHUB_REPO = "nikita-crt/LuminousRabbit"
RELEASES_API_URL = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
RELEASES_PAGE_URL = f"https://github.com/{GITHUB_REPO}/releases"


def _parse_version(tag: str) -> tuple[int, ...]:
    nums = [int(x) for x in re.findall(r"\d+", tag)]
    return tuple(nums) if nums else (0,)


def _make_ssl_context() -> ssl.SSLContext:
    """Build an SSLContext that works across Ubuntu, Arch/CachyOS, Fedora, openSUSE & PyInstaller."""
    for env_var in ("SSL_CERT_FILE", "REQUESTS_CA_BUNDLE"):
        p = os.environ.get(env_var)
        if p and Path(p).is_file():
            return ssl.create_default_context(cafile=p)
    try:
        import certifi  # type: ignore

        ca = certifi.where()
        if ca and Path(ca).is_file():
            return ssl.create_default_context(cafile=ca)
    except Exception:
        pass
    for ca_path in (
        "/etc/ssl/certs/ca-certificates.crt",
        "/etc/pki/tls/certs/ca-bundle.crt",
        "/etc/ssl/ca-bundle.pem",
        "/etc/ssl/cert.pem",
    ):
        if Path(ca_path).is_file():
            return ssl.create_default_context(cafile=ca_path)
    return ssl.create_default_context()


def check_latest_release(timeout: float = 8.0) -> Optional[dict]:
    """Return {'tag', 'zip_url', 'eboot_url', 'appimage_url', 'html_url', 'is_newer'} or None if offline."""
    req = urllib.request.Request(
        RELEASES_API_URL,
        headers={"Accept": "application/vnd.github+json", "User-Agent": f"LuminousRabbitSetup/{APP_VERSION}"},
    )
    with urllib.request.urlopen(req, timeout=timeout, context=_make_ssl_context()) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    tag = str(data.get("tag_name", "")).strip()
    if not tag:
        return None
    zip_url = None
    eboot_url = None
    appimage_url = None
    for asset in data.get("assets", []):
        name = str(asset.get("name", ""))
        url = asset.get("browser_download_url")
        if name.endswith(".zip") and "Windows" in name:
            zip_url = url
        elif name == "EBOOT.PBP":
            eboot_url = url
        elif name.endswith(".AppImage"):
            appimage_url = url
    return {
        "tag": tag,
        "zip_url": zip_url,
        "eboot_url": eboot_url,
        "appimage_url": appimage_url,
        "html_url": data.get("html_url") or RELEASES_PAGE_URL,
        "is_newer": _parse_version(tag) > _parse_version(APP_VERSION),
    }


def download_file(url: str, dest: Path, progress: Callable[[float, str], None], label: str) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": f"LuminousRabbitSetup/{APP_VERSION}"})
    with urllib.request.urlopen(req, timeout=30, context=_make_ssl_context()) as resp, dest.open("wb") as out:
        total = int(resp.headers.get("Content-Length") or 0)
        got = 0
        last_ui = time.monotonic()
        while True:
            chunk = resp.read(256 * 1024)
            if not chunk:
                break
            out.write(chunk)
            got += len(chunk)
            now = time.monotonic()
            if now - last_ui >= 0.15 or (total > 0 and got >= total):
                last_ui = now
                if total > 0:
                    progress(got / total, f"{label} ({got / (1024 * 1024):.1f} / {total / (1024 * 1024):.1f} MB)...")
                else:
                    progress(0.5, f"{label} ({got / (1024 * 1024):.1f} MB)...")


def apply_windows_update(
    info: dict,
    progress: Callable[[float, str], None],
    log: Callable[[str], None],
) -> bool:
    """Downloads latest release bundle, updates EBOOT.PBP/pc_bin, and self-replaces frozen .exe.

    Returns True if the app should exit so the batch swap script can relaunch the new .exe.
    """
    zip_url = info.get("zip_url")
    if not zip_url:
        webbrowser.open(info.get("html_url") or RELEASES_PAGE_URL)
        return False

    base = app_dir()
    upd_root = Path(tempfile.gettempdir()) / "luminous_rabbit_update"
    if upd_root.exists():
        shutil.rmtree(upd_root, ignore_errors=True)
    upd_root.mkdir(parents=True, exist_ok=True)
    zip_path = upd_root / "update.zip"
    extract_dir = upd_root / "extracted"

    log(f"Downloading {info['tag']}...")
    download_file(zip_url, zip_path, progress, f"Downloading {info['tag']}")
    progress(0.95, "Extracting update...")
    with zipfile.ZipFile(zip_path, "r") as zf:
        zf.extractall(extract_dir)

    # Update companion files immediately (EBOOT.PBP, pc_bin/ LuminousRabbit.exe + DLLs).
    for item in extract_dir.iterdir():
        if item.name.lower() == "luminousrabbitsetup.exe":
            continue
        dst = base / item.name
        if item.is_dir():
            if dst.exists():
                shutil.rmtree(dst, ignore_errors=True)
            shutil.copytree(item, dst)
            log(f"Updated folder: {item.name}/")
        else:
            shutil.copy2(item, dst)
            log(f"Updated file: {item.name}")

    new_setup = extract_dir / "LuminousRabbitSetup.exe"
    if getattr(sys, "frozen", False) and os.name == "nt" and new_setup.is_file():
        cur_exe = Path(sys.executable).resolve()
        bat = upd_root / "swap_and_launch.bat"
        bat.write_text(
            "@echo off\r\n"
            "timeout /t 2 /nobreak >nul\r\n"
            f'move /Y "{new_setup}" "{cur_exe}" >nul\r\n'
            f'start "" "{cur_exe}"\r\n'
            'del "%~f0"\r\n',
            encoding="utf-8",
        )
        subprocess.Popen(["cmd", "/c", str(bat)], creationflags=0x08000000)  # CREATE_NO_WINDOW
        log(f"Relaunching LuminousRabbitSetup.exe ({info['tag']})...")
        return True

    progress(1.0, f"Updated files to {info['tag']}!")
    return False


def apply_linux_appimage_update(
    info: dict,
    progress: Callable[[float, str], None],
    log: Callable[[str], None],
) -> bool:
    """Downloads the latest AppImage, atomically replaces the running file, and relaunches it."""
    url = info.get("appimage_url")
    cur_raw = os.environ.get("APPIMAGE", "")
    if not url or not cur_raw:
        webbrowser.open(info.get("html_url") or RELEASES_PAGE_URL)
        return False

    cur = Path(cur_raw).resolve()
    tmp = cur.with_name(f".{cur.name}.upd")
    log(f"Downloading {info['tag']} AppImage...")
    download_file(url, tmp, progress, f"Downloading {info['tag']}")
    size = tmp.stat().st_size if tmp.is_file() else 0
    if size < 1_000_000:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"Downloaded AppImage looks too small ({size} bytes).")
    os.chmod(tmp, 0o755)
    os.replace(tmp, cur)
    log(f"Replaced {cur} -> {info['tag']} ({size / (1024 * 1024):.1f} MB). Relaunching...")
    subprocess.Popen(
        ["/bin/sh", "-c", 'sleep 1; exec "$1"', "_", str(cur)],
        start_new_session=True,
    )
    return True


def update_psp_eboot(
    target_path: Path,
    progress: Callable[[float, str], None],
    log: Callable[[str], None],
) -> tuple[str, Path]:
    """Downloads ONLY the latest EBOOT.PBP (~6.6 MB) and replaces it on a connected PSP.

    Leaves data/, voice.pak, movies, and all save files 100% untouched.
    """
    resolved, _is_psp = resolve_install_target(target_path)
    resolved.mkdir(parents=True, exist_ok=True)
    log(f"Checking latest EBOOT.PBP release for {resolved}...")
    progress(0.05, "Checking GitHub Releases...")
    info = check_latest_release()
    if info is None or not info.get("eboot_url"):
        raise RuntimeError("Could not find EBOOT.PBP in the latest GitHub Release.")
    tag = info["tag"]
    tmp_eboot = resolved / "EBOOT.PBP.tmp"
    final_eboot = resolved / "EBOOT.PBP"
    log(f"Downloading EBOOT.PBP ({tag})...")
    download_file(info["eboot_url"], tmp_eboot, lambda f, m: progress(0.05 + f * 0.90, m), f"Downloading EBOOT.PBP ({tag})")
    size = tmp_eboot.stat().st_size if tmp_eboot.is_file() else 0
    if size < 100_000:
        tmp_eboot.unlink(missing_ok=True)
        raise RuntimeError(f"Downloaded EBOOT.PBP looks too small ({size} bytes).")
    os.replace(tmp_eboot, final_eboot)
    try:
        # Flush to removable USB / PSP storage when supported.
        if hasattr(os, "sync"):
            os.sync()
    except Exception:
        pass
    progress(1.0, f"PSP updated to {tag}!")
    log(f"Updated {final_eboot} -> {tag} ({size / (1024 * 1024):.2f} MB). Saves & data/ kept intact!")
    return tag, final_eboot


def resource_dir() -> Path:
    if hasattr(sys, "_MEIPASS"):
        return Path(getattr(sys, "_MEIPASS"))
    return Path(__file__).resolve().parent


def app_dir() -> Path:
    override = os.environ.get("LUMINOUS_RABBIT_APP_DIR")
    if override and Path(override).is_dir():
        return Path(override)
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def find_tlg2png() -> Optional[Path]:
    exe = "tlg2png.exe" if os.name == "nt" else "tlg2png"
    candidates = [
        resource_dir() / exe,
        resource_dir() / "bin" / exe,
        app_dir() / exe,
        app_dir() / "bin" / exe,
        Path("/mnt/BIG_GAMES/YosugaNoSoraPSP-work/bin") / exe,
    ]
    for c in candidates:
        if c.is_file():
            return c
    which = shutil.which(exe)
    return Path(which) if which else None


def find_ffmpeg() -> Optional[Path]:
    exe = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    for base in (app_dir(), app_dir() / "bin", resource_dir()):
        cand = base / exe
        if cand.is_file():
            return cand
    found = shutil.which("ffmpeg")
    if found:
        return Path(found)
    try:
        import imageio_ffmpeg

        bundled = imageio_ffmpeg.get_ffmpeg_exe()
        if bundled and Path(bundled).is_file():
            return Path(bundled)
    except Exception:
        pass
    return None


def ensure_tools_on_path() -> None:
    for p in (str(resource_dir()), str(Path(__file__).resolve().parent)):
        if p not in sys.path:
            sys.path.insert(0, p)


def validate_game_dir(game_dir: Path) -> tuple[bool, list[str], dict[str, bool]]:
    required = ["data.xp3", "patch.xp3", "char.xp3", "event.xp3", "parts.xp3"]
    optional = ["voice.xp3"]
    status: dict[str, bool] = {}
    missing: list[str] = []
    for name in required:
        ok = (game_dir / name).is_file()
        status[name] = ok
        if not ok:
            missing.append(name)
    for name in optional:
        status[name] = (game_dir / name).is_file()
    return (len(missing) == 0), missing, status


def _extract_archive_to(xp3_path: Path, out_dir: Path, log: Callable[[str], None]) -> int:
    ensure_tools_on_path()
    import xp3_extract

    entries = xp3_extract.open_xp3(xp3_path)
    out_dir.mkdir(parents=True, exist_ok=True)
    count = 0
    with xp3_path.open("rb") as fp:
        for entry in entries:
            rel = entry.name.replace("\\", "/").lstrip("/")
            if rel.startswith("$$$") or ".." in Path(rel).parts:
                continue
            dest = out_dir / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(xp3_extract.read_entry(fp, entry))
            count += 1
    log(f"Extracted {xp3_path.name}: {count} files")
    return count


def _compile_all_scripts(work_dir: Path, log: Callable[[str], None]) -> int:
    ensure_tools_on_path()
    import kag_compile

    data_sc = work_dir / "data" / "scenario"
    patch_dir = work_dir / "patch"
    out_dir = work_dir / "compiled" / "scripts"
    out_dir.mkdir(parents=True, exist_ok=True)

    sources: dict[str, Path] = {}
    if data_sc.is_dir():
        for p in sorted(data_sc.glob("*.ks")):
            sources[p.stem.lower()] = p
    if patch_dir.is_dir():
        for p in sorted(patch_dir.glob("*.ks")):
            sources[p.stem.lower()] = p

    compiled = 0
    for stem in sorted(sources.keys()):
        txt = kag_compile.read_text(sources[stem])
        ops, strings = kag_compile.compile_script(txt)
        (out_dir / f"{stem}.lrvn").write_bytes(kag_compile.encode_lrvn(ops, strings))
        compiled += 1
    log(f"Compiled {compiled} LRVN scenarios")
    return compiled


def _is_psp_root(path: Path) -> bool:
    """Return True only for real PSP Memory Stick roots containing PSP/GAME/."""
    try:
        return path.is_dir() and (path / "PSP" / "GAME").is_dir()
    except OSError:
        return False


def detect_psp_roots() -> list[Path]:
    """Find connected PSP / PPSSPP Memory Stick roots containing a PSP/GAME/ directory."""
    candidates: list[Path] = []
    if os.name == "nt":
        import string

        for letter in string.ascii_uppercase:
            root = Path(f"{letter}:\\")
            if _is_psp_root(root):
                candidates.append(root)
    else:
        for base in (Path("/media"), Path("/run/media"), Path("/mnt"), Path("/Volumes")):
            if not base.is_dir():
                continue
            try:
                for child in sorted(base.iterdir()):
                    if not child.is_dir():
                        continue
                    # Only inspect mounted volumes under /run/media/<user>/<label>, never <user> itself.
                    if base != Path("/run/media") and _is_psp_root(child):
                        candidates.append(child)
                    else:
                        try:
                            for sub in sorted(child.iterdir()):
                                if _is_psp_root(sub):
                                    candidates.append(sub)
                        except OSError:
                            pass
            except OSError:
                pass
    return candidates


def resolve_install_target(raw_path: Path) -> tuple[Path, bool]:
    """Normalize a user-selected output folder so PSP installs ALWAYS land in PSP/GAME/LuminousRabbit/.

    Returns (final_dir, is_psp_layout).
    """
    p = Path(str(raw_path).strip())
    norm = str(p).replace("\\", "/").rstrip("/")
    low = norm.lower()
    parts = [part.lower() for part in p.parts]

    # Selected the root of a PSP Memory Stick (e.g. E:\ or /run/media/user/PSP)
    if _is_psp_root(p):
        return p / "PSP" / "GAME" / "LuminousRabbit", True

    # Selected E:\PSP directly (has GAME/ inside it)
    try:
        if parts and parts[-1] == "psp" and p.is_dir() and (p / "GAME").is_dir():
            return p / "GAME" / "LuminousRabbit", True
    except OSError:
        pass

    # Selected E:\PSP\GAME directly
    if len(parts) >= 2 and parts[-2] == "psp" and parts[-1] == "game":
        return p / "LuminousRabbit", True

    # Selected E:\PSP\GAME\LuminousRabbit\data directly
    if len(parts) >= 2 and parts[-1] == "data" and ("psp" in parts and "game" in parts):
        return p.parent, True

    # Already inside PSP/GAME/<folder>
    if "/psp/game/" in low or low.endswith("/psp/game"):
        if low.endswith("/psp/game"):
            return p / "LuminousRabbit", True
        return p, True

    return p, False


def _read_lrpk_count(pak_path: Path) -> Optional[int]:
    """Read entry count from an LRPK v1 header without loading the index."""
    import struct

    try:
        with pak_path.open("rb") as fp:
            hdr = fp.read(24)
        if len(hdr) != 24 or hdr[:4] != b"LRPK":
            return None
        ver, count = struct.unpack_from("<II", hdr, 4)
        return int(count) if ver == 1 else None
    except OSError:
        return None


def _count_files(directory: Path, exts: tuple[str, ...]) -> int:
    if not directory.is_dir():
        return 0
    try:
        return sum(1 for p in directory.iterdir() if p.is_file() and p.suffix.lower() in exts)
    except OSError:
        return 0


def _psp_root_for(target_dir: Path) -> Optional[Path]:
    parts = [part.lower() for part in target_dir.parts]
    if "psp" in parts:
        idx = parts.index("psp")
        return Path(*target_dir.parts[:idx]) if idx > 0 else Path(target_dir.anchor or "/")
    try:
        if (target_dir / "PSP").is_dir():
            return target_dir
    except OSError:
        pass
    return None


def _find_local_psp_data_cache(exclude_data_dir: Path) -> Optional[Path]:
    """Locate an already-converted local psp_data/ folder for fast 1-click PSP syncing."""
    candidates = [
        Path("/mnt/BIG_GAMES/YosugaNoSoraPSP-work/psp_data"),
        Path.home() / "LuminousRabbit-work" / "psp_data",
        Path.home() / "Desktop" / "LuminousRabbit" / "data",
        Path.home() / "LuminousRabbit" / "data",
        Path.home() / "Documents" / "LuminousRabbit" / "data",
    ]
    try:
        excl = exclude_data_dir.resolve()
    except OSError:
        excl = exclude_data_dir
    for cand in candidates:
        try:
            if not cand.is_dir() or cand.resolve() == excl:
                continue
            if (cand / ".sprites_composited_v1").is_file() or (cand / "movies" / "yosuga" / "video.lrmv").is_file():
                return cand
        except OSError:
            continue
    return None


def _copy_dir_files(
    src_dir: Path,
    dst_dir: Path,
    label: str,
    progress: Optional[Callable[[float, str], None]] = None,
    p_start: float = 0.0,
    p_end: float = 1.0,
) -> int:
    dst_dir.mkdir(parents=True, exist_ok=True)
    files = [p for p in sorted(src_dir.iterdir()) if p.is_file()]
    total = max(1, len(files))
    copied = 0
    for idx, src_f in enumerate(files):
        shutil.copy2(src_f, dst_dir / src_f.name)
        copied += 1
        if progress and (idx % 20 == 0 or idx + 1 == total):
            progress(p_start + (p_end - p_start) * ((idx + 1) / total), f"Copying {label}: {idx + 1:,}/{total:,}")
    return copied


def diagnose_install(raw_out_dir: Path, pc_game_dir: Optional[Path] = None) -> dict:
    """Inspect a PSP (or PC) Luminous Rabbit folder and collect findings + auto-fixes.

    Returns {'target': Path, 'is_psp': bool, 'items': list[dict], 'auto_fix_count': int, 'needs_convert': bool}.
    Each item: {'status': 'ok'|'fixable'|'warn'|'missing', 'title': str, 'detail': str, 'fix': str|None, 'src': Path|None}.
    """
    target, is_psp = resolve_install_target(raw_out_dir)
    psp_root = _psp_root_for(target) if is_psp else None
    data_dir = target / "data"
    local_cache = _find_local_psp_data_cache(data_dir)
    has_pc_xp3 = (
        pc_game_dir is not None
        and pc_game_dir.is_dir()
        and (pc_game_dir / "data.xp3").is_file()
        and (pc_game_dir / "char.xp3").is_file()
        and (pc_game_dir / "event.xp3").is_file()
    )
    items: list[dict] = []
    needs_convert = False

    def add(status: str, title: str, detail: str, fix: Optional[str] = None, src: Optional[Path] = None) -> None:
        items.append({"status": status, "title": title, "detail": detail, "fix": fix, "src": src})

    # 1. Check misplaced data/ folder (e.g. E:\data\ instead of E:\PSP\GAME\LuminousRabbit\data\)
    misplaced_data: Optional[Path] = None
    if is_psp and psp_root is not None and not (data_dir / "scripts" / "order.txt").is_file():
        for cand in (psp_root / "data", psp_root / "PSP" / "data", psp_root / "PSP" / "GAME" / "data"):
            try:
                if cand.is_dir() and cand.resolve() != data_dir.resolve():
                    if (cand / "scripts" / "order.txt").is_file() or (cand / "bg").is_dir() or (cand / "voice.pak").is_file() or (cand / "voice").is_dir():
                        misplaced_data = cand
                        break
            except OSError:
                pass
    if misplaced_data is not None:
        add("fixable", "Misplaced data/ folder", f"Found at {misplaced_data} — will move into {data_dir}", fix="move_data", src=misplaced_data)

    # 2. Check EBOOT.PBP presence (or misplaced at PSP root / PSP\ / PSP\GAME\)
    eboot_path = target / "EBOOT.PBP"
    if eboot_path.is_file() and eboot_path.stat().st_size > 1024:
        add("ok", "EBOOT.PBP", f"Found ({eboot_path.stat().st_size / (1024 * 1024):.1f} MB)")
    else:
        misplaced_eboot: Optional[Path] = None
        if is_psp and psp_root is not None:
            for cand in (psp_root / "EBOOT.PBP", psp_root / "PSP" / "EBOOT.PBP", psp_root / "PSP" / "GAME" / "EBOOT.PBP"):
                if cand.is_file():
                    misplaced_eboot = cand
                    break
        if misplaced_eboot is not None:
            add("fixable", "Misplaced EBOOT.PBP", f"Found at {misplaced_eboot} — will move into {target}", fix="move_eboot", src=misplaced_eboot)
        elif (app_dir() / "EBOOT.PBP").is_file():
            add("fixable", "EBOOT.PBP missing", "Will copy EBOOT.PBP from alongside Setup.exe", fix="copy_eboot", src=app_dir() / "EBOOT.PBP")
        else:
            add("missing", "EBOOT.PBP missing", "Download EBOOT.PBP from GitHub Releases or put it beside Setup.exe")

    # 3. Check stray Windows PC files on PSP Memory Stick
    if is_psp and target.is_dir():
        stray = [p for p in target.iterdir() if p.is_file() and (p.name.lower() == "luminousrabbit.exe" or p.suffix.lower() == ".dll")]
        if stray:
            add("fixable", "PC files on PSP", f"Found {len(stray)} Windows file(s) (.exe/.dll) — safe to remove from PSP", fix="clean_pc_files")

    # 4. Inspect data/ contents (either current data_dir or the misplaced one we'll move)
    inspect_data = misplaced_data if misplaced_data is not None else data_dir
    if not inspect_data.is_dir():
        add("missing", "data/ folder", f"Not found at {data_dir} — click 'Convert & Prepare' to generate it.")
        needs_convert = True
    else:
        scripts_n = _count_files(inspect_data / "scripts", (".lrvn",))
        has_order = (inspect_data / "scripts" / "order.txt").is_file()
        if has_order and scripts_n >= 100:
            add("ok", "Story scripts", f"{scripts_n} compiled .lrvn scenarios")
        else:
            add("missing", "Story scripts", f"Found {scripts_n} scripts (expected ~306) — run 'Convert & Prepare'")
            needs_convert = True

        bg_n = _count_files(inspect_data / "bg", (".png", ".jpg", ".jpeg"))
        if bg_n >= 50:
            add("ok", "Backgrounds & CGs", f"{bg_n} images in data/bg/")
        else:
            add("missing", "Backgrounds & CGs", f"Found {bg_n} images (expected ~339) — run 'Convert & Prepare'")
            needs_convert = True

        char_n = _count_files(inspect_data / "char", (".png", ".jpg", ".jpeg"))
        if char_n >= 50:
            add("ok", "Character sprites", f"{char_n} sprites in data/char/")
        else:
            add("warn", "Character sprites", f"Found {char_n} sprites — run 'Convert & Prepare' if incomplete")
            needs_convert = True

        bgm_n = _count_files(inspect_data / "bgm", (".ogg",))
        se_n = _count_files(inspect_data / "se", (".ogg",))
        if bgm_n > 0 and se_n > 0:
            add("ok", "BGM & SFX audio", f"{bgm_n} music tracks · {se_n} sound effects")
        else:
            add("missing", "BGM & SFX audio", f"Found {bgm_n} BGM / {se_n} SE — run 'Convert & Prepare'")
            needs_convert = True

        pak_path = inspect_data / "voice.pak"
        loose_voice_dir = inspect_data / "voice"
        if pak_path.is_file():
            v_cnt = _read_lrpk_count(pak_path)
            sz_mb = pak_path.stat().st_size / (1024 * 1024)
            if v_cnt is not None and v_cnt > 0:
                add("ok", "Voices (voice.pak)", f"{v_cnt:,} lines packed in 1 file ({sz_mb:.0f} MB)")
            else:
                add("warn", "Voices (voice.pak)", f"Corrupt/incomplete voice.pak ({sz_mb:.0f} MB) — re-run 'Convert & Prepare'")
                needs_convert = True
        elif loose_voice_dir.is_dir():
            lv_n = _count_files(loose_voice_dir, (".ogg",))
            if lv_n > 0:
                add("fixable", "Legacy loose voices", f"{lv_n:,} loose .ogg files — can pack into 1 fast voice.pak!", fix="pack_voices", src=loose_voice_dir)
            else:
                add("warn", "Voices (optional)", "data/voice/ is empty")
        else:
            add("warn", "Voices (optional)", "No voice.pak found — game works fine without voices, or run 'Convert & Prepare'")

        yosuga_dir = inspect_data / "movies" / "yosuga"
        yosuga_meta = yosuga_dir / "meta.txt"
        yosuga_lrmv = yosuga_dir / "video.lrmv"
        sphere_lrmv = inspect_data / "movies" / "sphere" / "video.lrmv"
        cache_has_lrmv = local_cache is not None and (local_cache / "movies" / "yosuga" / "video.lrmv").is_file()
        if yosuga_lrmv.is_file() and yosuga_lrmv.stat().st_size > 100_000 and sphere_lrmv.is_file():
            sz_mb = yosuga_lrmv.stat().st_size / (1024 * 1024)
            add("ok", "Opening movies (LRMV)", f"Fast PSP video.lrmv ready ({sz_mb:.1f} MB)")
        elif cache_has_lrmv and local_cache is not None:
            add(
                "fixable",
                "Fast opening movies (LRMV)",
                f"Copy ready video.lrmv files from {local_cache / 'movies'} in 1 click!",
                fix="copy_movies_cache",
                src=local_cache / "movies",
            )
        elif yosuga_meta.is_file():
            mov_n = _count_files(yosuga_dir / "frames", (".jpg",))
            if mov_n > 0:
                add("fixable", "Legacy JPEG movie", f"{mov_n:,} slow JPEGs — upgrade to fast 1-file video.lrmv!", fix="pack_movies", src=inspect_data / "movies")
            elif pc_game_dir is not None and (pc_game_dir / "parts.xp3").is_file() and find_ffmpeg() is not None:
                add("fixable", "Opening movies missing", "Convert sphere + yosuga to fast LRMV (bundled ffmpeg ready!)", fix="convert_movies_xp3", src=pc_game_dir)
            else:
                add("warn", "Opening movie (optional)", "Incomplete — re-run 'Convert & Prepare'")
        elif pc_game_dir is not None and (pc_game_dir / "parts.xp3").is_file() and find_ffmpeg() is not None:
            add("fixable", "Opening movies missing", "Convert sphere + yosuga to fast LRMV (bundled ffmpeg ready!)", fix="convert_movies_xp3", src=pc_game_dir)
        else:
            add("warn", "Opening movie (optional)", "Select your PC game folder in field 1 and click Re-Scan to install fast LRMV movies!")

        comp_marker = inspect_data / ".sprites_composited_v1"
        if (inspect_data / "char").is_dir():
            if comp_marker.is_file():
                add("ok", "Sprite compositing", "All diff-patch faces & Event CGs properly composited")
            elif local_cache is not None and (local_cache / ".sprites_composited_v1").is_file():
                add(
                    "fixable",
                    "Old uncomposited sprites",
                    f"Sync fixed char/, bg/ & marker from {local_cache} in 1 click (fixes giant faces!)",
                    fix="sync_sprites_cache",
                    src=local_cache,
                )
            elif has_pc_xp3 and pc_game_dir is not None:
                add(
                    "fixable",
                    "Old uncomposited sprites",
                    "Rebuild 411 diff-patch sprites + 59 Event CGs directly from your PC game folder!",
                    fix="recomposite_sprites",
                    src=pc_game_dir,
                )
            else:
                add(
                    "warn",
                    "Old uncomposited sprites",
                    "Select your PC game folder in field 1 and click Re-Scan to auto-fix giant zoomed-in faces!",
                )

    auto_fix_count = sum(1 for it in items if it["status"] == "fixable")
    return {
        "target": target,
        "is_psp": is_psp,
        "items": items,
        "auto_fix_count": auto_fix_count,
        "needs_convert": needs_convert,
    }


def _merge_move_dir(src: Path, dst: Path) -> None:
    dst.mkdir(parents=True, exist_ok=True)
    for item in list(src.iterdir()):
        target = dst / item.name
        if item.is_dir():
            if target.exists() and target.is_dir():
                _merge_move_dir(item, target)
                try:
                    item.rmdir()
                except OSError:
                    pass
            else:
                shutil.move(str(item), str(target))
        else:
            if target.exists():
                target.unlink()
            shutil.move(str(item), str(target))
    try:
        src.rmdir()
    except OSError:
        pass


def repair_install(
    report: dict,
    log: Callable[[str], None],
    progress: Optional[Callable[[float, str], None]] = None,
) -> list[str]:
    """Apply all safe automatic repairs discovered by diagnose_install()."""
    target: Path = report["target"]
    target.mkdir(parents=True, exist_ok=True)
    actions: list[str] = []

    for it in report["items"]:
        fix = it.get("fix")
        src: Optional[Path] = it.get("src")
        if fix == "move_data" and src is not None and src.is_dir():
            dst = target / "data"
            log(f"Moving {src} -> {dst}...")
            if progress:
                progress(0.2, "Moving misplaced data/ folder...")
            if not dst.exists():
                shutil.move(str(src), str(dst))
            else:
                _merge_move_dir(src, dst)
            actions.append(f"Moved data/ into {dst}")
        elif fix == "move_eboot" and src is not None and src.is_file():
            dst = target / "EBOOT.PBP"
            shutil.move(str(src), str(dst))
            actions.append(f"Moved EBOOT.PBP into {target}")
        elif fix == "pack_movies" and src is not None and src.is_dir():
            ensure_tools_on_path()
            import pack_movie

            for mdir in sorted(src.iterdir()):
                fdir = mdir / "frames"
                if not fdir.is_dir():
                    continue
                lrmv_out = mdir / "video.lrmv"
                if lrmv_out.is_file() and lrmv_out.stat().st_size > 100_000:
                    continue
                fps = 15
                meta_f = mdir / "meta.txt"
                if meta_f.is_file():
                    for line in meta_f.read_text(encoding="utf-8", errors="ignore").splitlines():
                        if line.startswith("fps="):
                            try:
                                fps = max(1, int(line[4:].strip()))
                            except ValueError:
                                pass
                log(f"Packing fast PSP movie {mdir.name}/video.lrmv...")
                n = pack_movie.pack_frames_to_lrmv(fdir, lrmv_out, fps=fps, width=320, height=180, progress=progress)
                actions.append(f"Upgraded {mdir.name} ({n:,} frames) -> fast video.lrmv")
                log(f"Packed {mdir.name}/video.lrmv ({n:,} frames)")
        elif fix == "copy_eboot" and src is not None and src.is_file():
            dst = target / "EBOOT.PBP"
            shutil.copy2(src, dst)
            actions.append(f"Copied EBOOT.PBP into {target}")
            log(f"Copied EBOOT.PBP -> {dst}")
        elif fix == "clean_pc_files" and target.is_dir():
            removed = 0
            for p in list(target.iterdir()):
                if p.is_file() and (p.name.lower() == "luminousrabbit.exe" or p.suffix.lower() == ".dll"):
                    p.unlink()
                    removed += 1
            actions.append(f"Removed {removed} stray PC file(s) from PSP")
            log(f"Cleaned {removed} PC file(s) from {target}")
        elif fix == "pack_voices":
            ensure_tools_on_path()
            import pack_pak

            voice_src = src if (src is not None and src.is_dir()) else (target / "data" / "voice")
            if not voice_src.is_dir():
                continue
            pak_dst = target / "data" / "voice.pak"
            log(f"Packing legacy loose voices into {pak_dst}...")
            cnt, sz = pack_pak.pack_dir_to_pak(
                voice_src,
                pak_dst,
                progress=lambda i, n: progress(0.3 + 0.65 * (i / max(1, n)), f"Packing voices ({i:,} / {n:,})...") if progress else None,
            )
            shutil.rmtree(voice_src, ignore_errors=True)
            actions.append(f"Packed {cnt:,} voices ({sz / (1024 * 1024):.0f} MB) into voice.pak")
            log(f"Packed {cnt:,} voices -> {pak_dst} (removed old loose voice/ folder)")
        elif fix == "sync_sprites_cache" and src is not None and src.is_dir():
            dst_data = target / "data"
            log(f"Syncing fixed char/ and bg/ sprites from {src} -> {dst_data}...")
            n_ch = _copy_dir_files(src / "char", dst_data / "char", "char/", progress, 0.05, 0.60)
            n_bg = _copy_dir_files(src / "bg", dst_data / "bg", "bg/", progress, 0.60, 0.90)
            marker = src / ".sprites_composited_v1"
            if marker.is_file():
                shutil.copy2(marker, dst_data / ".sprites_composited_v1")
            actions.append(f"Synced {n_ch:,} fixed sprites + {n_bg:,} CGs/BGs & marker")
            log(f"Synced {n_ch:,} char + {n_bg:,} bg -> {dst_data}")
        elif fix == "recomposite_sprites" and src is not None and src.is_dir():
            ensure_tools_on_path()
            import build_psp_data
            import tempfile

            tlg_bin = find_tlg2png()
            if tlg_bin is None or not tlg_bin.is_file():
                raise RuntimeError("Bundled tlg2png executable not found — re-download LuminousRabbitSetup.")
            log(f"Recompositing 411 diff sprites + 59 Event CGs on PC first (from {src})...")
            if progress:
                progress(0.05, "Reading char.xp3 & event.xp3 tables...")
            with tempfile.TemporaryDirectory(prefix="lr_recomp_") as td:
                work_dir = Path(td)

                def _rc_prog(phase: str, cur: int, tot: int) -> None:
                    if not progress:
                        return
                    if phase == "build":
                        progress(0.08 + 0.62 * (cur / max(1, tot)), f"Fixing sprites & CGs on PC: {cur:,}/{tot:,}")
                    else:
                        progress(0.70 + 0.28 * (cur / max(1, tot)), f"Copying fixed PNGs to PSP: {cur:,}/{tot:,}")

                ch_ok, bg_ok = build_psp_data.recomposite_existing_data(
                    game_dir=src,
                    tlg2png=tlg_bin,
                    work_dir=work_dir,
                    target_data_dir=target / "data",
                    progress_cb=_rc_prog,
                )
            actions.append(f"Recomposited {ch_ok:,} sprites + {bg_ok:,} Event CGs (saves & audio untouched)")
            log(f"Recompositing complete: {ch_ok:,} char + {bg_ok:,} bg -> {target / 'data'}")
        elif fix == "copy_movies_cache" and src is not None and src.is_dir():
            dst_movies = target / "data" / "movies"
            dst_movies.mkdir(parents=True, exist_ok=True)
            copied_mv = []
            for name in ("sphere", "yosuga"):
                msrc = src / name
                if not msrc.is_dir():
                    continue
                mdst = dst_movies / name
                mdst.mkdir(parents=True, exist_ok=True)
                for fname in ("video.lrmv", "audio.ogg", "meta.txt"):
                    fsrc = msrc / fname
                    if fsrc.is_file():
                        if progress:
                            progress(0.4 if name == "sphere" else 0.75, f"Copying {name}/{fname}...")
                        shutil.copy2(fsrc, mdst / fname)
                if (msrc / "video.lrmv").is_file():
                    copied_mv.append(f"{name}/video.lrmv")
            actions.append(f"Copied fast PSP movies: {', '.join(copied_mv)}")
            log(f"Copied fast LRMV movies -> {dst_movies}")
        elif fix == "convert_movies_xp3" and src is not None and src.is_dir():
            ensure_tools_on_path()
            import convert_movies
            import tempfile
            import xp3_extract

            ff = find_ffmpeg()
            if ff is None:
                raise RuntimeError("Bundled ffmpeg was not found.")
            parts_p = src / "parts.xp3"
            if not parts_p.is_file():
                raise RuntimeError(f"Missing {parts_p}")
            dst_movies = target / "data" / "movies"
            dst_movies.mkdir(parents=True, exist_ok=True)
            converted = []
            with tempfile.TemporaryDirectory(prefix="lr_mov_fix_") as td:
                td_p = Path(td)
                with parts_p.open("rb", buffering=1024 * 1024) as fp:
                    entries = [
                        e for e in xp3_extract.open_xp3(parts_p)
                        if Path(e.name).suffix.lower() in (".mpg", ".mpeg")
                        and Path(e.name).stem.lower() in ("sphere", "yosuga")
                    ]
                    for idx, entry in enumerate(entries):
                        ep = Path(entry.name)
                        stem = ep.stem.lower()
                        tmp_mpg = td_p / ep.name
                        tmp_mpg.write_bytes(xp3_extract.read_entry(fp, entry))
                        base_p = 0.05 + 0.85 * (idx / max(1, len(entries)))
                        span_p = 0.85 / max(1, len(entries))
                        log(f"Converting {ep.name} -> fast video.lrmv...")
                        if progress:
                            progress(base_p, f"Decoding {ep.name} (bundled ffmpeg)...")
                        stage_mv = td_p / "out" / stem
                        convert_movies.convert_one(
                            tmp_mpg,
                            stage_mv,
                            15,
                            ffmpeg_exe=str(ff),
                            lrmv_only=True,
                            progress=lambda f, msg, bp=base_p, sp=span_p: progress(bp + sp * f, msg) if progress else None,
                        )
                        mdst = dst_movies / stem
                        mdst.mkdir(parents=True, exist_ok=True)
                        for fname in ("video.lrmv", "audio.ogg", "meta.txt"):
                            fsrc = stage_mv / fname
                            if fsrc.is_file():
                                shutil.copy2(fsrc, mdst / fname)
                        converted.append(f"{stem}/video.lrmv")
            actions.append(f"Converted & installed fast movies: {', '.join(converted)}")
            log(f"Installed fast LRMV movies -> {dst_movies}")

    if progress:
        progress(1.0, "Repair complete!")
    return actions


def is_removable_drive(path: Path) -> bool:
    s = str(path).replace("\\", "/").lower()
    if "/psp/game" in s or s.startswith("ms0:"):
        return True
    if os.name == "nt":
        try:
            import ctypes

            drive = path.resolve().anchor
            if drive:
                # DRIVE_REMOVABLE == 2
                return ctypes.windll.kernel32.GetDriveTypeW(drive) == 2
        except Exception:
            pass
    return False


def fast_copy_tree(
    src_root: Path,
    dst_root: Path,
    progress: Callable[[float, str], None],
    check_cancel: Callable[[], None],
    base_frac: float,
    span_frac: float,
    label: str,
) -> tuple[int, int]:
    """Sequential 1 MB buffered copy from fast local staging to destination (e.g. PSP USB)."""
    files: list[tuple[Path, Path, int]] = []
    total_bytes = 0
    for dirpath, _dirnames, filenames in os.walk(src_root):
        dp = Path(dirpath)
        rel_dir = dp.relative_to(src_root)
        target_dir = dst_root / rel_dir
        target_dir.mkdir(parents=True, exist_ok=True)
        for fname in sorted(filenames):
            sp = dp / fname
            tp = target_dir / fname
            sz = sp.stat().st_size
            files.append((sp, tp, sz))
            total_bytes += sz

    copied_files = 0
    copied_bytes = 0
    total_files = max(1, len(files))
    total_bytes_safe = max(1, total_bytes)
    t_start = time.monotonic()
    last_ui = t_start
    buf_size = 1024 * 1024

    for sp, tp, sz in files:
        if tp.is_file() and tp.stat().st_size == sz:
            copied_files += 1
            copied_bytes += sz
            continue
        with sp.open("rb", buffering=buf_size) as fin, tp.open("wb", buffering=buf_size) as fout:
            shutil.copyfileobj(fin, fout, length=buf_size)
        copied_files += 1
        copied_bytes += sz
        now = time.monotonic()
        if now - last_ui >= 0.25 or copied_files == total_files:
            check_cancel()
            last_ui = now
            elapsed = max(0.01, now - t_start)
            speed_mb = (copied_bytes / (1024 * 1024)) / elapsed
            rem_bytes = max(0, total_bytes - copied_bytes)
            eta_s = int(rem_bytes / max(1.0, copied_bytes / elapsed))
            frac = base_frac + span_frac * (copied_bytes / total_bytes_safe)
            progress(
                frac,
                f"{label} ({copied_files:,}/{total_files:,} files · {speed_mb:.1f} MB/s · ETA {eta_s}s)...",
            )
    return copied_files, copied_bytes


def run_conversion(
    game_dir: Path,
    out_dir: Path,
    include_voices: bool,
    include_movies: bool,
    progress: Callable[[float, str], None],
    log: Callable[[str], None],
    cancel_flag: Optional[threading.Event] = None,
) -> Path:
    ensure_tools_on_path()
    import build_psp_data
    import xp3_extract

    ok, missing, status = validate_game_dir(game_dir)
    if not ok:
        raise RuntimeError("Missing required archive(s): " + ", ".join(missing))

    tlg2png = find_tlg2png()
    if tlg2png is None:
        raise RuntimeError("Could not find tlg2png decoder binary.")

    out_dir, is_psp_layout = resolve_install_target(out_dir)
    if is_psp_layout:
        log(f"PSP Memory Stick target resolved -> {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    data_out = out_dir / "data"
    data_out.mkdir(parents=True, exist_ok=True)
    removable = is_psp_layout or is_removable_drive(out_dir)

    def check_cancel() -> None:
        if cancel_flag is not None and cancel_flag.is_set():
            raise RuntimeError("Cancelled by user.")

    t0 = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="luminous_rabbit_") as tmp_str:
        work = Path(tmp_str)
        # Always convert & extract into fast local SSD/HDD staging first — writing 20,000+
        # small files directly over PSP USB 2.0 is 10x–30x slower and triggers AV thrashing.
        staged_data = work / "staged_data"
        staged_data.mkdir(parents=True, exist_ok=True)
        if removable:
            log("Removable/PSP USB drive detected — converting locally first for speed, then copying!")

        (work / "bin").mkdir(parents=True, exist_ok=True)
        local_tlg = work / "bin" / tlg2png.name
        shutil.copy2(tlg2png, local_tlg)
        if os.name != "nt":
            try:
                local_tlg.chmod(local_tlg.stat().st_mode | 0o111)
            except OSError:
                pass
        # Copy companion DLLs if sitting alongside tlg2png.exe (Windows)
        if os.name == "nt":
            for dll in tlg2png.parent.glob("*.dll"):
                shutil.copy2(dll, work / "bin" / dll.name)

        progress(0.05, "Extracting data.xp3...")
        _extract_archive_to(game_dir / "data.xp3", work / "data", log)
        check_cancel()

        progress(0.14, "Extracting patch.xp3 (English script & assets)...")
        _extract_archive_to(game_dir / "patch.xp3", work / "patch", log)
        check_cancel()

        progress(0.24, "Compiling 306 story scenarios...")
        _compile_all_scripts(work, log)
        check_cancel()

        progress(0.28, "Converting images, backgrounds, sprites, BGM & SFX (local SSD/HDD)...")
        log("Running multi-threaded PSP asset builder (480x272)...")
        jobs = max(2, min(12, os.cpu_count() or 4))

        def _asset_progress(label: str, done_n: int, total_n: int) -> None:
            ratio = done_n / max(1, total_n)
            if label == "bg/cg":
                frac = 0.28 + 0.10 * ratio
            else:
                frac = 0.38 + 0.12 * ratio
            progress(frac, f"Converting {label} ({done_n:,} / {total_n:,})...")

        build_psp_data.run_build(
            game_dir=game_dir,
            work_dir=work,
            out_dir=staged_data,
            jobs=jobs,
            progress_cb=_asset_progress,
            cancel_flag=cancel_flag,
        )
        check_cancel()

        if include_voices and status.get("voice.xp3"):
            import pack_pak

            voice_p = game_dir / "voice.xp3"
            staged_pak = staged_data / "voice.pak"
            dst_pak = data_out / "voice.pak"
            if dst_pak.is_file() and dst_pak.stat().st_size > 100 * 1024 * 1024:
                log("voice.pak already exists in output folder — skipping repack!")
            else:
                progress(0.50, "Packing 17,555 voices into a single voice.pak...")
                count, nbytes = pack_pak.pack_voice_xp3_to_pak(
                    voice_p,
                    staged_pak,
                    progress=lambda i, total: progress(
                        0.50 + 0.18 * (i / max(1, total)),
                        f"Packing voices into voice.pak ({i:,} / {total:,})...",
                    ),
                    check_cancel=check_cancel,
                )
                log(f"Packed {count:,} voices into ONE file: voice.pak ({nbytes / (1024 * 1024):.1f} MB)")
        elif include_voices:
            log("Note: voice.xp3 not found — skipped voices.")

        if include_movies:
            ffmpeg = find_ffmpeg()
            if ffmpeg is not None:
                progress(0.70, "Converting opening movies (ffmpeg)...")
                try:
                    import convert_movies

                    movies_out = staged_data / "movies"
                    parts_p = game_dir / "parts.xp3"
                    with tempfile.TemporaryDirectory(prefix="lr_mov_") as mtmp:
                        with parts_p.open("rb", buffering=1024 * 1024) as fp:
                            for entry in xp3_extract.open_xp3(parts_p):
                                ep = Path(entry.name)
                                if ep.suffix.lower() in (".mpg", ".mpeg") and ep.stem.lower() in ("sphere", "yosuga"):
                                    check_cancel()
                                    tmp_mpg = Path(mtmp) / ep.name
                                    tmp_mpg.write_bytes(xp3_extract.read_entry(fp, entry))
                                    log(f"Converting movie {ep.name}...")
                                    convert_movies.convert_one(tmp_mpg, movies_out / ep.stem.lower(), 15, ffmpeg_exe=str(ffmpeg), lrmv_only=True)
                except Exception as exc:
                    log(f"Movie conversion skipped: {exc}")
            else:
                log("ffmpeg not found — skipping opening movies (optional).")

        copy_label = "Copying to PSP (USB)" if removable else "Writing final data/"
        log(f"{copy_label}...")
        n_copied, n_bytes = fast_copy_tree(
            staged_data, data_out, progress, check_cancel, 0.74, 0.21, copy_label
        )
        log(f"Copied {n_copied:,} files ({n_bytes / (1024 * 1024):.1f} MB) -> {data_out}")

    progress(0.95, "Copying Luminous Rabbit binaries...")
    base = app_dir()
    copied = []
    # Always copy EBOOT.PBP; only copy Windows PC binaries/DLLs for local PC installs
    # so PSP Memory Sticks stay spotless.
    eboot_src = base / "EBOOT.PBP"
    if eboot_src.is_file() and eboot_src.resolve() != (out_dir / "EBOOT.PBP").resolve():
        shutil.copy2(eboot_src, out_dir / "EBOOT.PBP")
        copied.append("EBOOT.PBP")

    if not is_psp_layout:
        for fname in ("LuminousRabbit.exe", "LuminousRabbit"):
            src = base / fname
            if src.is_file() and src.resolve() != (out_dir / fname).resolve():
                shutil.copy2(src, out_dir / fname)
                copied.append(fname)
        # Copy Windows SDL2 runtime DLLs alongside LuminousRabbit.exe if present
        if os.name == "nt":
            for dll in base.glob("*.dll"):
                dst = out_dir / dll.name
                if dll.resolve() != dst.resolve():
                    shutil.copy2(dll, dst)
            # Also copy from pc_bin/ subdirectory if bundle separates them
            pc_bin = base / "pc_bin"
            if pc_bin.is_dir():
                for item in pc_bin.iterdir():
                    if item.is_file():
                        shutil.copy2(item, out_dir / item.name)
                        if item.name == "LuminousRabbit.exe":
                            copied.append(item.name)

    if copied:
        log("Copied runtime file(s): " + ", ".join(dict.fromkeys(copied)))
    else:
        log("Data folder ready! Place EBOOT.PBP next to data/ to play on PSP / PPSSPP.")

    elapsed = time.monotonic() - t0
    progress(1.0, f"Done in {elapsed:.1f}s! Ready for PSP & PC.")
    log(f"Finished in {elapsed:.1f}s -> {out_dir}")
    return out_dir


def open_folder(path: Path) -> None:
    try:
        if os.name == "nt":
            os.startfile(str(path))  # type: ignore[attr-defined]
        elif platform.system() == "Darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
    except Exception:
        pass


def launch_gui() -> int:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    root = tk.Tk()
    root.title("Luminous Rabbit Setup — Yosuga no Sora PSP & PC")
    root.geometry("760x620")
    root.minsize(700, 580)
    root.resizable(True, True)
    root.configure(bg="#EAF2FF")

    # Sora Summer inspired palette
    BG = "#EAF2FF"
    CARD = "#FFFFFF"
    BORDER = "#B9D1F5"
    HEADER = "#4A84D8"
    ACCENT = "#4A84D8"
    ACCENT_DARK = "#3668B8"
    TEXT = "#2E3A59"
    MUTED = "#657499"
    MINT = "#2D9A73"
    WARN = "#C24F6D"

    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except Exception:
        pass
    style.configure("Sora.Horizontal.TProgressbar", troughcolor="#DCE8FA", background=ACCENT, thickness=16, borderwidth=0)

    # Top sky banner
    banner = tk.Frame(root, bg=HEADER, height=78)
    banner.pack(fill="x")
    banner.pack_propagate(False)

    logo_img = None
    for cand in (resource_dir() / "logo_120.png", app_dir() / "assets" / "logo_120.png"):
        if cand.is_file():
            try:
                from PIL import Image, ImageTk

                im = Image.open(cand).resize((54, 54), Image.Resampling.LANCZOS)
                logo_img = ImageTk.PhotoImage(im)
                tk.Label(banner, image=logo_img, bg=HEADER).pack(side="left", padx=(20, 12), pady=12)
            except Exception:
                pass
            break

    title_box = tk.Frame(banner, bg=HEADER)
    title_box.pack(side="left", pady=14)
    tk.Label(title_box, text=f"Luminous Rabbit Setup  v{APP_VERSION}", font=("Segoe UI", 16, "bold"), fg="#FFFFFF", bg=HEADER).pack(anchor="w")
    tk.Label(title_box, text="Prepare your legal PC copy for PSP, PPSSPP & Windows  ·  18+ / NSFW", font=("Segoe UI", 9), fg="#E6F0FF", bg=HEADER).pack(anchor="w")

    latest_info: dict = {"data": None}
    busy = {"running": False}

    def run_update_check(silent: bool = False) -> None:
        if not silent:
            btn_update.configure(text="Checking...", state="disabled")

        def worker() -> None:
            try:
                info = check_latest_release()
            except Exception as exc:
                err_msg = str(exc)
                info = None
                if not silent:
                    root.after(0, lambda m=err_msg: (
                        btn_update.configure(text="Check Updates", state="normal"),
                        messagebox.showwarning("Updater", f"Could not check GitHub Releases:\n{m}"),
                    ))
                return
            if info is None:
                if not silent:
                    root.after(0, lambda: btn_update.configure(text="Check Updates", state="normal"))
                return
            latest_info["data"] = info

            def ui_update() -> None:
                if info["is_newer"]:
                    btn_update.configure(
                        text=f"Update -> {info['tag']}",
                        bg=MINT,
                        activebackground="#24805F",
                        fg="#FFFFFF",
                        state="normal",
                    )
                    append_log(f"Update available: {info['tag']} (current: v{APP_VERSION})")
                else:
                    btn_update.configure(text="Up to date!", bg="#3668B8", fg="#FFFFFF", state="normal")
                    if not silent:
                        messagebox.showinfo("Updater", f"You're already on the latest version (v{APP_VERSION})!")

            root.after(0, ui_update)

        threading.Thread(target=worker, daemon=True).start()

    def on_update_click() -> None:
        if busy["running"]:
            return
        info = latest_info.get("data")
        if info is None or not info.get("is_newer"):
            run_update_check(silent=False)
            return
        if not messagebox.askyesno(
            "Update Luminous Rabbit",
            f"Download and install {info['tag']}?\n\n"
            "Updates EBOOT.PBP, LuminousRabbit.exe, and this Setup app automatically.",
        ):
            return
        is_win_frozen = (os.name == "nt" and getattr(sys, "frozen", False))
        is_appimage = (os.name != "nt" and bool(os.environ.get("APPIMAGE")) and bool(info.get("appimage_url")))
        if not is_win_frozen and not is_appimage:
            webbrowser.open(info.get("html_url") or RELEASES_PAGE_URL)
            return
        busy["running"] = True
        btn_update.configure(state="disabled", text="Updating...")
        btn_go.configure(state="disabled")

        def worker() -> None:
            try:
                if is_appimage:
                    should_exit = apply_linux_appimage_update(info, set_progress, append_log)
                else:
                    should_exit = apply_windows_update(info, set_progress, append_log)
                if should_exit:
                    root.after(0, root.destroy)
                else:
                    root.after(0, lambda: (
                        busy.__setitem__("running", False),
                        btn_go.configure(state="normal"),
                        btn_update.configure(text="Up to date!", state="normal"),
                    ))
            except Exception as exc:
                err_msg = str(exc)
                tag_lbl = str(info.get("tag", ""))
                root.after(0, lambda m=err_msg, tl=tag_lbl: (
                    busy.__setitem__("running", False),
                    btn_go.configure(state="normal"),
                    btn_update.configure(text=f"Update -> {tl}", state="normal"),
                    append_log(f"UPDATE ERROR: {m}"),
                    messagebox.showerror("Update Failed", m),
                ))

        threading.Thread(target=worker, daemon=True).start()

    btn_update = tk.Button(
        banner,
        text="Check Updates",
        command=on_update_click,
        bg="#3668B8",
        activebackground="#2B569C",
        fg="#FFFFFF",
        activeforeground="#FFFFFF",
        font=("Segoe UI", 8, "bold"),
        relief="flat",
        padx=10,
        pady=5,
        cursor="hand2",
    )
    btn_update.pack(side="right", padx=(8, 18), pady=22)

    # Main white glass card
    card = tk.Frame(root, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
    card.pack(fill="both", expand=True, padx=18, pady=16)

    game_var = tk.StringVar()
    out_var = tk.StringVar(value=str(Path.home() / "Desktop" / "LuminousRabbit"))
    voices_var = tk.BooleanVar(value=True)
    movies_var = tk.BooleanVar(value=True)
    status_var = tk.StringVar(value="Select your Yosuga no Sora PC folder to begin.")
    game_check_var = tk.StringVar(value="")

    cancel_event = threading.Event()

    def update_game_status(*_args) -> None:
        p = Path(game_var.get().strip())
        if not game_var.get().strip():
            game_check_var.set("")
            return
        if not p.is_dir():
            game_check_var.set("Folder not found")
            lbl_check.configure(fg=WARN)
            return
        ok, missing, st = validate_game_dir(p)
        if ok:
            voice_note = " + voice.xp3 found!" if st.get("voice.xp3") else " (voice.xp3 missing)"
            game_check_var.set(f"All required .xp3 archives found{voice_note}")
            lbl_check.configure(fg=MINT)
        else:
            game_check_var.set("Missing: " + ", ".join(missing))
            lbl_check.configure(fg=WARN)

    game_var.trace_add("write", update_game_status)

    def pick_game() -> None:
        d = filedialog.askdirectory(title="Select Yosuga no Sora PC Game Folder")
        if d:
            game_var.set(d)

    def detect_psp_click(silent: bool = False) -> None:
        roots = detect_psp_roots()
        if roots:
            target = roots[0] / "PSP" / "GAME" / "LuminousRabbit"
            out_var.set(str(target))
            if not silent:
                append_log(f"PSP detected at {roots[0]} -> installing to {target}")
        elif not silent:
            messagebox.showinfo(
                "Detect PSP",
                "No PSP Memory Stick found.\n\n"
                "Connect your PSP in USB Mode (or insert its microSD card), make sure it has a PSP/ folder, "
                "and click 'Detect PSP' again — or pick any folder manually.",
            )

    def pick_out() -> None:
        d = filedialog.askdirectory(title="Select PSP Drive OR Output Folder")
        if d:
            resolved, is_psp = resolve_install_target(Path(d))
            out_var.set(str(resolved))
            if is_psp and str(resolved) != str(Path(d)):
                append_log(f"Auto-routed PSP folder -> {resolved}")

    pad = {"padx": 18}

    tk.Label(card, text="1. PC Game Folder (where data.xp3 & patch.xp3 are located)", font=("Segoe UI", 10, "bold"), fg=TEXT, bg=CARD).pack(anchor="w", pady=(14, 3), **pad)
    row1 = tk.Frame(card, bg=CARD)
    row1.pack(fill="x", **pad)
    tk.Entry(row1, textvariable=game_var, font=("Segoe UI", 9), fg=TEXT, bg="#F6F9FF", relief="solid", bd=1).pack(side="left", fill="x", expand=True, ipady=4)
    tk.Button(row1, text="Browse...", command=pick_game, bg="#DCE8FA", fg=TEXT, relief="flat", padx=12, pady=4, cursor="hand2").pack(side="left", padx=(8, 0))
    lbl_check = tk.Label(card, textvariable=game_check_var, font=("Segoe UI", 8), fg=MUTED, bg=CARD)
    lbl_check.pack(anchor="w", pady=(2, 6), **pad)

    out_check_var = tk.StringVar(value="")

    def update_out_status(*_args) -> None:
        raw = out_var.get().strip()
        if not raw:
            out_check_var.set("")
            return
        resolved, is_psp = resolve_install_target(Path(raw))
        if is_psp:
            out_check_var.set(f"PSP target -> {resolved}  (EBOOT.PBP + data/ · converts on PC first!)")
            lbl_out_hint.configure(fg=MINT)
        elif is_removable_drive(Path(raw)):
            out_check_var.set("USB drive detected: converts fast on PC first, then copies sequentially")
            lbl_out_hint.configure(fg="#B06B1C")
        else:
            out_check_var.set("Local PC folder (fastest!) — click 'Detect PSP' when your PSP is plugged in")
            lbl_out_hint.configure(fg=MINT)

    out_var.trace_add("write", update_out_status)

    tk.Label(card, text="2. Output Folder (auto-routes PSP drives into PSP\\GAME\\LuminousRabbit)", font=("Segoe UI", 10, "bold"), fg=TEXT, bg=CARD).pack(anchor="w", pady=(4, 3), **pad)
    row2 = tk.Frame(card, bg=CARD)
    row2.pack(fill="x", **pad)
    tk.Entry(row2, textvariable=out_var, font=("Segoe UI", 9), fg=TEXT, bg="#F6F9FF", relief="solid", bd=1).pack(side="left", fill="x", expand=True, ipady=4)
    tk.Button(row2, text="Detect PSP", command=lambda: detect_psp_click(False), bg=MINT, fg="#FFFFFF", font=("Segoe UI", 9, "bold"), relief="flat", padx=10, pady=4, cursor="hand2").pack(side="left", padx=(8, 0))
    tk.Button(row2, text="Browse...", command=pick_out, bg="#DCE8FA", fg=TEXT, relief="flat", padx=12, pady=4, cursor="hand2").pack(side="left", padx=(6, 0))
    lbl_out_hint = tk.Label(card, textvariable=out_check_var, font=("Segoe UI", 8), fg=MUTED, bg=CARD)
    lbl_out_hint.pack(anchor="w", pady=(2, 2), **pad)
    update_out_status()

    opts = tk.Frame(card, bg=CARD)
    opts.pack(fill="x", pady=(12, 6), **pad)
    tk.Checkbutton(opts, text="Include full voice acting (packed single voice.pak · ~944 MB · fast USB copy!)", variable=voices_var, bg=CARD, fg=TEXT, activebackground=CARD, font=("Segoe UI", 9)).pack(anchor="w")
    ffmpeg_note = "ffmpeg detected" if find_ffmpeg() else "optional — requires ffmpeg"
    tk.Checkbutton(opts, text=f"Include opening movies (~29 MB · {ffmpeg_note})", variable=movies_var, bg=CARD, fg=TEXT, activebackground=CARD, font=("Segoe UI", 9)).pack(anchor="w", pady=(2, 0))

    bar = ttk.Progressbar(card, style="Sora.Horizontal.TProgressbar", maximum=100.0, value=0.0)
    bar.pack(fill="x", pady=(10, 4), **pad)
    tk.Label(card, textvariable=status_var, font=("Segoe UI", 9), fg=MUTED, bg=CARD).pack(anchor="w", **pad)

    log_box = tk.Text(card, height=6, font=("Consolas", 8), fg=TEXT, bg="#F6F9FF", relief="solid", bd=1, state="disabled")
    log_box.pack(fill="x", pady=(6, 10), **pad)

    def append_log(msg: str) -> None:
        def _do() -> None:
            log_box.configure(state="normal")
            log_box.insert("end", msg + "\n")
            log_box.see("end")
            log_box.configure(state="disabled")
        root.after(0, _do)

    def set_progress(frac: float, text: str) -> None:
        def _do() -> None:
            bar["value"] = max(0.0, min(100.0, frac * 100.0))
            status_var.set(text)
        root.after(0, _do)

    btn_row = tk.Frame(card, bg=CARD)
    btn_row.pack(fill="x", pady=(2, 12), **pad)

    def open_out() -> None:
        p = Path(out_var.get().strip())
        if p.is_dir():
            open_folder(p)

    def play_pc() -> None:
        p = Path(out_var.get().strip())
        exe_name = "LuminousRabbit.exe" if os.name == "nt" else "LuminousRabbit"
        exe = p / exe_name
        if not exe.is_file():
            exe = app_dir() / "pc_bin" / exe_name
        if exe.is_file():
            env = os.environ.copy()
            player_lib = app_dir().parent / "lib" / "player"
            if os.name != "nt" and player_lib.is_dir():
                old_ld = env.get("LD_LIBRARY_PATH", "")
                env["LD_LIBRARY_PATH"] = f"{player_lib}:{old_ld}" if old_ld else str(player_lib)
            subprocess.Popen([str(exe)], cwd=str(p), env=env)

    def start_convert() -> None:
        if busy["running"]:
            cancel_event.set()
            btn_go.configure(text="Cancelling...", state="disabled")
            status_var.set("Cancelling — stopping worker threads...")
            append_log("Cancel requested — stopping...")
            return
        gpath = Path(game_var.get().strip())
        opath = Path(out_var.get().strip())
        if not gpath.is_dir():
            messagebox.showwarning("Luminous Rabbit", "Please select a valid Yosuga no Sora PC folder.")
            return
        ok, missing, _ = validate_game_dir(gpath)
        if not ok:
            messagebox.showerror("Missing Archives", "Could not find:\n" + "\n".join(missing))
            return

        cancel_event.clear()
        busy["running"] = True
        btn_go.configure(text="Cancel", bg=WARN)
        btn_open.configure(state="disabled")
        btn_play.configure(state="disabled")

        def worker() -> None:
            try:
                final_dir = run_conversion(
                    gpath, opath, voices_var.get(), movies_var.get(),
                    set_progress, append_log, cancel_event,
                )
                def on_done() -> None:
                    busy["running"] = False
                    btn_go.configure(text="Convert & Prepare", bg=ACCENT)
                    btn_open.configure(state="normal")
                    exe_name = "LuminousRabbit.exe" if os.name == "nt" else "LuminousRabbit"
                    if (final_dir / exe_name).is_file() or (app_dir() / "pc_bin" / exe_name).is_file():
                        btn_play.configure(state="normal")
                    messagebox.showinfo(
                        "Luminous Rabbit",
                        f"All done!\n\nOutput ready at:\n{final_dir}\n\n"
                        "Copy EBOOT.PBP + data/ to your PSP (ms0:/PSP/GAME/LuminousRabbit/) "
                        "or click 'Play on PC'!",
                    )
                root.after(0, on_done)
            except Exception as exc:
                err_msg = str(exc)
                cancelled = "Cancelled by user" in err_msg

                def on_err(m: str = err_msg, c: bool = cancelled) -> None:
                    busy["running"] = False
                    btn_go.configure(text="Convert & Prepare", bg=ACCENT, state="normal")
                    if c:
                        status_var.set("Cancelled.")
                        append_log("Conversion cancelled cleanly.")
                    else:
                        status_var.set(f"Error: {m}")
                        append_log(f"ERROR: {m}")
                        messagebox.showerror("Conversion Error", m)
                root.after(0, on_err)

        threading.Thread(target=worker, daemon=True).start()

    def open_troubleshooter() -> None:
        raw = out_var.get().strip()
        if not raw:
            messagebox.showwarning("Troubleshooter", "Select a PSP or output folder first.")
            return
        win = tk.Toplevel(root)
        win.title("Luminous Rabbit — PSP Troubleshooter")
        win.geometry("680x580")
        win.minsize(600, 460)
        win.resizable(True, True)
        win.configure(bg=BG)
        win.transient(root)

        hdr = tk.Frame(win, bg=HEADER, height=58)
        hdr.pack(fill="x")
        hdr.pack_propagate(False)
        tk.Label(hdr, text="PSP / Folder Troubleshooter", font=("Segoe UI", 14, "bold"), fg="#FFFFFF", bg=HEADER).pack(anchor="w", padx=18, pady=(9, 0))
        lbl_target = tk.Label(hdr, text="", font=("Segoe UI", 8), fg="#E6F0FF", bg=HEADER)
        lbl_target.pack(anchor="w", padx=18)

        body = tk.Frame(win, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        body.pack(fill="both", expand=True, padx=14, pady=12)

        # Pin footer controls to the bottom FIRST so rows can never push Auto-Fix off-screen.
        tbtns = tk.Frame(body, bg=CARD)
        tbtns.pack(side="bottom", fill="x", padx=12, pady=(6, 10))
        tstatus = tk.StringVar(value="Scanning...")
        tk.Label(body, textvariable=tstatus, font=("Segoe UI", 8), fg=MUTED, bg=CARD).pack(side="bottom", anchor="w", padx=12, pady=(0, 2))
        tbar = ttk.Progressbar(body, style="Sora.Horizontal.TProgressbar", maximum=100.0, value=0.0)
        tbar.pack(side="bottom", fill="x", padx=12, pady=(4, 2))

        scroll_wrap = tk.Frame(body, bg=CARD)
        scroll_wrap.pack(fill="both", expand=True, padx=(12, 6), pady=(10, 4))
        canvas = tk.Canvas(scroll_wrap, bg=CARD, highlightthickness=0, bd=0)
        vbar = ttk.Scrollbar(scroll_wrap, orient="vertical", command=canvas.yview)
        list_frame = tk.Frame(canvas, bg=CARD)
        list_win = canvas.create_window((0, 0), window=list_frame, anchor="nw")
        canvas.configure(yscrollcommand=vbar.set)
        vbar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)

        def _sync_scroll(_evt=None) -> None:
            canvas.configure(scrollregion=canvas.bbox("all"))

        def _sync_width(evt) -> None:
            canvas.itemconfigure(list_win, width=evt.width)

        def _on_wheel(evt) -> None:
            if getattr(evt, "num", None) == 4:
                canvas.yview_scroll(-1, "units")
            elif getattr(evt, "num", None) == 5:
                canvas.yview_scroll(1, "units")
            elif getattr(evt, "delta", 0):
                canvas.yview_scroll(int(-evt.delta / 120), "units")

        list_frame.bind("<Configure>", _sync_scroll)
        canvas.bind("<Configure>", _sync_width)
        canvas.bind("<MouseWheel>", _on_wheel)
        canvas.bind("<Button-4>", _on_wheel)
        canvas.bind("<Button-5>", _on_wheel)
        list_frame.bind("<MouseWheel>", _on_wheel)
        list_frame.bind("<Button-4>", _on_wheel)
        list_frame.bind("<Button-5>", _on_wheel)

        state: dict = {"report": None, "fixing": False}

        def render_report() -> None:
            for w in list_frame.winfo_children():
                w.destroy()
            pc_raw = game_var.get().strip()
            pc_path = Path(pc_raw) if pc_raw else None
            rep = diagnose_install(Path(out_var.get().strip()), pc_game_dir=pc_path)
            state["report"] = rep
            out_var.set(str(rep["target"]))
            lbl_target.configure(text=f"Target: {rep['target']}  ({'PSP layout' if rep['is_psp'] else 'PC folder'})")
            color_map = {"ok": MINT, "fixable": "#2A68C8", "warn": "#B06B1C", "missing": WARN}
            tag_map = {"ok": "  OK  ", "fixable": " FIX  ", "warn": " WARN ", "missing": " MISS "}
            for it in rep["items"]:
                row = tk.Frame(list_frame, bg="#F6F9FF", highlightbackground="#E0EAF8", highlightthickness=1)
                row.pack(fill="x", pady=2)
                c = color_map.get(it["status"], MUTED)
                tk.Label(row, text=tag_map.get(it["status"], " INFO "), font=("Consolas", 8, "bold"), fg="#FFFFFF", bg=c, width=6).pack(side="left", fill="y")
                info_col = tk.Frame(row, bg="#F6F9FF")
                info_col.pack(side="left", fill="x", expand=True, padx=8, pady=3)
                tk.Label(info_col, text=it["title"], font=("Segoe UI", 9, "bold"), fg=TEXT, bg="#F6F9FF", anchor="w").pack(fill="x")
                tk.Label(info_col, text=it["detail"], font=("Segoe UI", 8), fg=MUTED, bg="#F6F9FF", anchor="w", justify="left", wraplength=510).pack(fill="x")
            canvas.yview_moveto(0.0)

            nfix = rep["auto_fix_count"]
            if nfix > 0:
                btn_fix.configure(state="normal", text=f"Auto-Fix ({nfix})", bg=MINT)
                tstatus.set(f"Found {nfix} issue(s) that can be fixed automatically!")
            elif rep["needs_convert"]:
                btn_fix.configure(state="disabled", text="Auto-Fix (0)", bg="#B8C8E0")
                tstatus.set("Some game assets are missing — click 'Convert & Prepare' in the main window.")
            else:
                btn_fix.configure(state="disabled", text="All Good!", bg=MINT)
                tstatus.set("Everything looks great and ready to play!")

        def run_fix() -> None:
            rep = state.get("report")
            if state["fixing"] or rep is None or rep["auto_fix_count"] == 0:
                return
            state["fixing"] = True
            btn_fix.configure(state="disabled", text="Fixing...")
            btn_rescan.configure(state="disabled")

            def _tprog(frac: float, msg: str) -> None:
                win.after(0, lambda: (tbar.configure(value=frac * 100.0), tstatus.set(msg)))

            def worker() -> None:
                try:
                    done_actions = repair_install(rep, append_log, _tprog)
                    win.after(0, lambda: (
                        state.__setitem__("fixing", False),
                        btn_rescan.configure(state="normal"),
                        render_report(),
                        messagebox.showinfo(
                            "Auto-Fix Complete",
                            "Fixed:\n• " + "\n• ".join(done_actions) if done_actions else "Nothing needed fixing.",
                            parent=win,
                        ),
                    ))
                except (Exception, SystemExit) as exc:
                    err_msg = str(exc) or type(exc).__name__
                    win.after(0, lambda m=err_msg: (
                        state.__setitem__("fixing", False),
                        btn_rescan.configure(state="normal"),
                        render_report(),
                        messagebox.showerror("Auto-Fix Error", m, parent=win),
                    ))

            threading.Thread(target=worker, daemon=True).start()

        btn_fix = tk.Button(tbtns, text="Auto-Fix", command=run_fix, bg=MINT, fg="#FFFFFF", font=("Segoe UI", 9, "bold"), relief="flat", padx=14, pady=6, cursor="hand2")
        btn_fix.pack(side="left")
        btn_rescan = tk.Button(tbtns, text="Re-Scan", command=render_report, bg="#DCE8FA", fg=TEXT, font=("Segoe UI", 9), relief="flat", padx=12, pady=6, cursor="hand2")
        btn_rescan.pack(side="left", padx=(8, 0))
        tk.Button(tbtns, text="Close", command=win.destroy, bg="#DCE8FA", fg=TEXT, font=("Segoe UI", 9), relief="flat", padx=12, pady=6, cursor="hand2").pack(side="right")

        render_report()

    btn_go = tk.Button(
        btn_row, text="Convert & Prepare", command=start_convert,
        bg=ACCENT, activebackground=ACCENT_DARK, fg="#FFFFFF", activeforeground="#FFFFFF",
        font=("Segoe UI", 9, "bold"), relief="flat", padx=12, pady=7, cursor="hand2",
    )
    btn_go.pack(side="left")

    def start_update_psp() -> None:
        if busy["running"]:
            return
        raw = out_var.get().strip()
        roots = detect_psp_roots()
        target = Path(raw) if raw else (roots[0] if roots else Path())
        if not raw and not roots:
            messagebox.showinfo(
                "Update PSP",
                "Connect your PSP in USB Mode first (or pick your PSP folder in field 2), then click 'Update PSP'.",
            )
            return
        resolved, is_psp = resolve_install_target(target)
        if not is_psp and roots:
            if messagebox.askyesno(
                "Update PSP",
                f"Detected a connected PSP at:\n{roots[0]}\n\nUpdate EBOOT.PBP on that PSP instead of\n{resolved}?",
            ):
                resolved = roots[0] / "PSP" / "GAME" / "LuminousRabbit"
        out_var.set(str(resolved))
        if not messagebox.askyesno(
            "Update PSP Game",
            f"Download the latest EBOOT.PBP from GitHub Releases and install it to:\n\n{resolved / 'EBOOT.PBP'}\n\n"
            "Your data/, voice.pak, movies, and all save files stay 100% untouched!",
        ):
            return
        busy["running"] = True
        btn_update_psp.configure(state="disabled", text="Updating...")
        btn_go.configure(state="disabled")

        def worker() -> None:
            try:
                tag, eboot_path = update_psp_eboot(resolved, set_progress, append_log)
                pc_raw = game_var.get().strip()
                pc_path = Path(pc_raw) if pc_raw else None
                post_rep = diagnose_install(resolved, pc_game_dir=pc_path)
                n_auto = post_rep["auto_fix_count"]

                def _after_update() -> None:
                    busy.__setitem__("running", False)
                    btn_update_psp.configure(state="normal", text="Update PSP")
                    btn_go.configure(state="normal")
                    if n_auto > 0:
                        if messagebox.askyesno(
                            "PSP Updated — Sync Assets?",
                            f"EBOOT.PBP updated to {tag}!\n\n"
                            f"I also found {n_auto} data upgrade(s) (fixed sprites / fast LRMV movies) "
                            "that I can install automatically right now.\n\nOpen Check & Fix to apply them?",
                        ):
                            open_troubleshooter()
                    else:
                        messagebox.showinfo(
                            "PSP Updated!",
                            f"Updated to {tag}!\n\n{eboot_path}\n\nSafely eject your PSP before unplugging USB.",
                        )

                root.after(0, _after_update)
            except Exception as exc:
                err_msg = str(exc)
                root.after(0, lambda m=err_msg: (
                    busy.__setitem__("running", False),
                    btn_update_psp.configure(state="normal", text="Update PSP"),
                    btn_go.configure(state="normal"),
                    append_log(f"PSP UPDATE ERROR: {m}"),
                    messagebox.showerror("PSP Update Failed", m),
                ))

        threading.Thread(target=worker, daemon=True).start()

    btn_fix_main = tk.Button(
        btn_row, text="Check & Fix", command=open_troubleshooter,
        bg="#6A72C8", activebackground="#555CA8", fg="#FFFFFF", activeforeground="#FFFFFF",
        font=("Segoe UI", 9, "bold"), relief="flat", padx=11, pady=7, cursor="hand2",
    )
    btn_fix_main.pack(side="left", padx=(8, 0))

    btn_update_psp = tk.Button(
        btn_row, text="Update PSP", command=start_update_psp,
        bg="#2E8BC0", activebackground="#226E9A", fg="#FFFFFF", activeforeground="#FFFFFF",
        font=("Segoe UI", 9, "bold"), relief="flat", padx=11, pady=7, cursor="hand2",
    )
    btn_update_psp.pack(side="left", padx=(6, 0))

    btn_open = tk.Button(btn_row, text="Open Folder", command=open_out, bg="#DCE8FA", fg=TEXT, font=("Segoe UI", 9), relief="flat", padx=10, pady=7, state="disabled", cursor="hand2")
    btn_open.pack(side="right", padx=(8, 0))

    btn_play = tk.Button(btn_row, text="Play on PC", command=play_pc, bg=MINT, fg="#FFFFFF", font=("Segoe UI", 9, "bold"), relief="flat", padx=10, pady=7, state="disabled", cursor="hand2")
    btn_play.pack(side="right")

    tk.Label(root, text="No game files are included or uploaded  ·  Luminous Rabbit is open-source (MIT)", font=("Segoe UI", 8), fg=MUTED, bg=BG).pack(pady=(0, 8))

    root.after(400, lambda: detect_psp_click(silent=True))
    root.after(900, lambda: run_update_check(silent=True))
    root.mainloop()
    return 0


def main() -> int:
    # PyInstaller --windowed builds on Windows set stdout/stderr to None; guard print(..., flush=True).
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
    parser = argparse.ArgumentParser(description="Luminous Rabbit GUI/CLI Setup Tool")
    parser.add_argument("--cli", action="store_true", help="Run without GUI")
    parser.add_argument("--game-dir", type=Path, help="Path to Yosuga no Sora PC copy")
    parser.add_argument("--out", type=Path, help="Destination folder (e.g. PSP/GAME/LuminousRabbit)")
    parser.add_argument("--no-voices", action="store_true", help="Skip voice.xp3 extraction")
    parser.add_argument("--no-movies", action="store_true", help="Skip opening movie conversion")
    args = parser.parse_args()

    if args.cli:
        if not args.game_dir or not args.out:
            raise SystemExit("--cli requires --game-dir and --out")
        run_conversion(
            args.game_dir,
            args.out,
            include_voices=not args.no_voices,
            include_movies=not args.no_movies,
            progress=lambda f, s: print(f"[{int(f*100):3d}%] {s}", flush=True),
            log=lambda m: print(f"  {m}", flush=True),
        )
        return 0

    return launch_gui()


if __name__ == "__main__":
    raise SystemExit(main())
