#!/usr/bin/env python3
"""Optional movie extractor/converter for Luminous Rabbit (PSP 480x272).

Extracts sphere.mpg and yosuga.mpg from your local parts.xp3 archive and converts
them into compact MJPEG frame sequences + Ogg Vorbis audio inside data/movies/<name>/
so the PSP homebrew can play them with pure SDL2 (no external hardware decoder needed).

Usage:
    python3 tools/convert_movies.py \
        --game-dir "/mnt/BIG_GAMES/ROMS/Yosuga no Sora/Yosuga no Sora" \
        --out /mnt/BIG_GAMES/YosugaNoSoraPSP-work/psp_data/movies
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Callable, Optional


def resolve_ffmpeg(explicit: Optional[str] = None) -> str:
    if explicit and Path(explicit).is_file():
        return explicit
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg

        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and Path(exe).is_file():
            return exe
    except Exception:
        pass
    return "ffmpeg"


def _hidden_subprocess_kwargs() -> dict:
    """Prevent flashing CMD windows when run from a Windows --windowed GUI."""
    if os.name == "nt":
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 0  # SW_HIDE
        return {"creationflags": 0x08000000, "startupinfo": si}  # CREATE_NO_WINDOW
    return {}

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pack_movie
import xp3_extract


def convert_one(
    src_mpg: Path,
    dest_dir: Path,
    fps: int,
    ffmpeg_exe: Optional[str] = None,
    lrmv_only: bool = False,
    progress: Optional[Callable[[float, str], None]] = None,
) -> None:
    ff = resolve_ffmpeg(ffmpeg_exe)
    dest_dir.mkdir(parents=True, exist_ok=True)
    audio_ogg = dest_dir / "audio.ogg"

    def _run_with_frames(frames_dir: Path) -> int:
        frames_dir.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                ff, "-y", "-i", str(src_mpg),
                "-vf", f"fps={fps},scale=320:180:force_original_aspect_ratio=decrease,pad=320:180:(ow-iw)/2:(oh-ih)/2",
                "-q:v", "5",
                str(frames_dir / "%05d.jpg"),
            ],
            check=True,
            **_hidden_subprocess_kwargs(),
        )
        subprocess.run(
            [ff, "-y", "-i", str(src_mpg), "-vn", "-ar", "44100", "-ac", "2", "-c:a", "libvorbis", "-q:a", "4", str(audio_ogg)],
            check=True,
            **_hidden_subprocess_kwargs(),
        )
        frame_count = len(list(frames_dir.glob("*.jpg")))
        (dest_dir / "meta.txt").write_text(f"fps={fps}\nframes={frame_count}\n", encoding="utf-8")
        if frame_count > 0:
            pack_movie.pack_frames_to_lrmv(frames_dir, dest_dir / "video.lrmv", fps=fps, width=320, height=180, progress=progress)
        return frame_count

    if lrmv_only:
        with tempfile.TemporaryDirectory(prefix="lr_frames_") as ftmp:
            frame_count = _run_with_frames(Path(ftmp))
    else:
        frame_count = _run_with_frames(dest_dir / "frames")
    print(f"Converted {src_mpg.name} -> {dest_dir} ({frame_count} frames @ {fps} fps)")


def main() -> int:
    parser = argparse.ArgumentParser(description="Convert Yosuga no Sora openings for PSP SDL2 playback.")
    parser.add_argument("--game-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--fps", type=int, default=15)
    parser.add_argument("--only", nargs="*", default=["sphere", "yosuga"])
    args = parser.parse_args()

    parts_p = args.game_dir / "parts.xp3"
    if not parts_p.is_file():
        raise SystemExit(f"Missing {parts_p}")

    wanted = {w.lower() for w in args.only}
    with tempfile.TemporaryDirectory() as tmp:
        with parts_p.open("rb") as fp:
            for entry in xp3_extract.open_xp3(parts_p):
                p = Path(entry.name)
                if p.suffix.lower() not in (".mpg", ".mpeg"):
                    continue
                if p.stem.lower() not in wanted:
                    continue
                tmp_mpg = Path(tmp) / p.name
                tmp_mpg.write_bytes(xp3_extract.read_entry(fp, entry))
                convert_one(tmp_mpg, args.out / p.stem.lower(), args.fps)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
