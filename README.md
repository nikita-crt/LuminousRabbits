<div align="center">
  <img src="docs/assets/luminous-rabbits.png" width="220" alt="Luminous Rabbits logo — twin black and white bunnies">

  # Luminous Rabbits

  **Bring your legal PC copy of *Haruka na Sora* to PlayStation Portable (PSP), PPSSPP, Windows, and Linux.**

  Built on the **Luminous Rabbit** C++/SDL2 visual novel runtime — zero copyrighted game assets included.
</div>

---

## Screenshots

| Home Menu | Route Flowchart |
| :---: | :---: |
| ![Home Menu](docs/screenshots/home-menu.png) | ![Route Flowchart](docs/screenshots/flowchart.png) |
| **Gameplay — Sora After** | **Gameplay — Kozue Route** |
| ![Sora After Gameplay](docs/screenshots/gameplay-sora-after.png) | ![Kozue Route Gameplay](docs/screenshots/gameplay-kozue.png) |
| **History & Opening Movies** | **Music Player (28 BGM · 120 SFX)** |
| ![History Room](docs/screenshots/room-history.png) | ![Music Player](docs/screenshots/room-music.png) |

---

## What is this?

*Haruka na Sora* (Sphere, 2009) uses the **Entis GLS / Cotopha** engine (`.noa`, `.eri`, `.mio`, `.mei`, `Haruka.csx`). **Luminous Rabbits** converts your local PC copy (Physical Edition, with optional English patch) into compact PSP-ready data running on the full Luminous Rabbit engine:

- **114 scenarios** compiled directly from `system/Haruka.csx` → `scripts/*.lrvn` (`16,097` dialogue lines, `8,087` voiced lines)
- **433 backgrounds & Event CGs** from `data1.noa` (resized cleanly to `480×272`)
- **1,803 character sprites** from `data2.noa` (transparent RGBA, bottom-aligned to `272 px`)
- **148 BGM & SFX tracks** from `sound.noa` → `.ogg`
- **8,433 voice lines** from `voice.noa` → single fast `voice.pak` (`LRPK v1`)
- Full engine features inherited from Luminous Rabbit: **36 save slots**, backlog with voice replay, auto-mode, skip mode, CG gallery & wallpaper export, music player & WAV export, themes, Original PC / Luminous dialogue box styles, controls remapping, and crash logging.

## Routes & Episodes

- **Sora After** (`sc00_a001`)
- **Yahiro Route** (`sc00_g001`)
- **Kozue Route** (`sc00_h001`)
- **Countdown** (`sccountdown`)
- **Karaoke** (`sckaraoke`)
- **Web Episodes 1–6** (`scweb01`–`scweb06`)

## Quick Setup (GUI Installer)

Download the latest release from [GitHub Releases](https://github.com/nikita-crt/LuminousRabbits/releases):

- **Windows:** extract `LuminousRabbits-Windows-and-PSP.zip` and run **`LuminousRabbitsSetup.exe`** (`EntisCli.exe`, `ffmpeg`, `LuminousRabbits.exe`, and `EBOOT.PBP` are bundled!).
- **Linux:** download **`LuminousRabbitsSetup-x86_64.AppImage`**, mark it executable (`chmod +x LuminousRabbitsSetup-x86_64.AppImage`), and launch it. *(Requires `mono` installed to run the bundled MIT `EntisCli.exe` decoder.)*
- **PSP / PPSSPP:** select your **Haruka na Sora** PC folder (`data1.noa`, `data2.noa`, `sound.noa`, `system/Haruka.csx`, plus optional `voice.noa`), click **Detect PSP** (auto-targets `PSP/GAME/LuminousRabbits`), and hit **Convert & Prepare**.

The installer converts everything on your fast PC drive first and copies the finished `data/` pack sequentially to your PSP Memory Stick (with `EBOOT.PBP`).

## Building from Source

### Native Linux (for testing)

```bash
mkdir -p build
g++ -std=c++17 -O2 -Wall -Wextra -Isrc \
  src/main.cpp src/museum.cpp src/music_player.cpp src/pak_archive.cpp \
  src/soft_ui.cpp src/theme.cpp src/vn_engine.cpp \
  $(pkg-config --cflags --libs sdl2 SDL2_ttf SDL2_image SDL2_mixer vorbisfile vorbis ogg) \
  -lz -pthread -lm -o build/LuminousRabbits
```

### Converting Your Legal Copy (CLI)

Compile the MIT-licensed Entis CLI decoder (one time):

```bash
cd tools/entis
mcs -unsafe -optimize+ -out:EntisCli.exe EntisCli.cs EriReader.cs ErisaMatrix.cs ErisaNemesis.cs MioDecoder.cs
```

Then build the compact `data/` pack outside this repo:

```bash
python3 tools/build_haruka_data.py \
  --game-dir "/path/to/Haruka na Sora" \
  --work "/path/to/work_dir"
```

Copy `build/LuminousRabbits` (or `EBOOT.PBP` on PSP) alongside `psp_data/` renamed to `data/`. On PSP, place both in `ms0:/PSP/GAME/LuminousRabbits/`.

## Credits & Licenses

- **Luminous Rabbits** runtime and scripts: **MIT License** (`LICENSE`).
- **Entis `.eri`/`.mio` decoders** (`tools/entis/EriReader.cs`, `ErisaMatrix.cs`, `ErisaNemesis.cs`, `MioDecoder.cs`): **MIT License**, Copyright (c) 2014–2020 morkt (`GARbro`), see `tools/entis/GARBRO_MIT_LICENSE.txt`.
- No game assets, scripts, audio, or patches are stored in this repository.
