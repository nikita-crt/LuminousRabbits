<div align="center">

<img src="docs/assets/luminous-rabbits.png" alt="Luminous Rabbits logo" width="160">

# Luminous Rabbits

Bring your legal PC copy of **Haruka na Sora** (Entis GLS `.noa`) to **PSP**, **PPSSPP**, **Windows**, and **Linux**.

![Platform](https://img.shields.io/badge/platform-PSP%20%7C%20PPSSPP%20%7C%20Windows%20%7C%20Linux-informational)
![Engine](https://img.shields.io/badge/engine-C%2B%2B17%20%2F%20SDL2-00599C)
![Version](https://img.shields.io/badge/version-v0.1.31-blue)
![Assets](https://img.shields.io/badge/game%20files-not%20included-green)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

</div>

> [!CAUTION]
> **18+ / NSFW & Sensitive Content Warning**
>
> *Haruka na Sora* is an adult visual novel / fan-disc (**18+ / NSFW**) containing sexually explicit scenes and **sensitive themes** (including incestuous relationships, grief/loss, and mature dramatic situations).
>
**Supported PC version:** *Haruka na Sora* — PC Windows edition with Entis GLS (`.noa`) archives.

> This repository contains **ZERO copyrighted, NSFW, or explicit game content** — only original MIT-licensed engine code, conversion tools, open-source fonts, documentation, and original branding. You must supply your own legally obtained PC copy to build and run it.

---

## Screenshots

<p align="center">
  <img src="docs/screenshots/home-menu.png" width="48%" alt="Home Menu">
  <img src="docs/screenshots/flowchart.png" width="48%" alt="Route Flowchart">
</p>
<p align="center">
  <img src="docs/screenshots/gameplay-sora-after.png" width="48%" alt="Gameplay — Sora After">
  <img src="docs/screenshots/gameplay-kozue.png" width="48%" alt="Gameplay — Kozue Route">
</p>

---

## Features & Specs

- **114 scenarios** compiled from `system/Haruka.csx` → `scripts/*.lrvn` (`16,097` lines, *Sora After*, *Yahiro*, *Kozue*, *Countdown*, *Karaoke*, *Web Episodes 1–6*)
- **433 backgrounds & CGs** (`480×272`) + **1,803 sprites** from `data1.noa` / `data2.noa`
- **148 BGM/SFX tracks** + **8,433 voice lines** packed in `voice.pak` (`LRPK v1`)
- **Themes:** *Sora Summer* & *Twilight Haruka* · **PC Original** frosted sky-blue text box
- **36 save slots**, backlog w/ voice replay, auto/skip/rollback, flowchart, Digital Museum & WAV export

- **Converter:** Python + bundled MIT `EntisCli.exe` (Linux AppImage requires `mono`; Windows bundles everything + `ffmpeg`)
- **Right-aligned XMB art:** `PIC1.PNG` (`480×272`) keeps the left side clear so the PSP XMB game icon never covers the title or logo.

## Quick Setup

Download the latest release from **[GitHub Releases](https://github.com/nikita-crt/LuminousRabbits/releases/latest)**:

- **Windows:** extract `LuminousRabbits-Windows-and-PSP.zip` and run **`LuminousRabbitsSetup.exe`** (includes PC player + `EBOOT.PBP`).
- **Linux:** download **`LuminousRabbitsSetup-x86_64.AppImage`**, run `chmod +x LuminousRabbitsSetup-x86_64.AppImage`, and launch it (bundles **`EBOOT.PBP`** inside!).
- **Update existing PSP install in one click:** use **[Luminous Hub](https://github.com/nikita-crt/LuminousHub/releases/latest)**.

### CLI Conversion

```bash
python3 tools/build_haruka_data.py --game-dir "/path/to/Haruka na Sora" --work "/path/to/work_dir"
```

---

## Luminous Series

| Project | Target | Themes | Latest |
| --- | --- | --- | --- |
| **[Luminous Rabbit](https://github.com/nikita-crt/LuminousRabbit)** | *Yosuga no Sora* (KiriKiri 2) | Sora Summer / Twilight Haruka | `v1.9.25` |
| **[Luminous Rabbits](https://github.com/nikita-crt/LuminousRabbits)** | *Haruka na Sora* (Entis GLS) | Sora Summer / Twilight Haruka | `v0.1.21` |
| **[Luminous Song](https://github.com/nikita-crt/LuminousSong)** | *Saya no Uta* (Nitroplus NPA) | Crimson Song / Saya Mist | `v0.1.21` |
| **[Luminous Milk](https://github.com/nikita-crt/LuminousMilk)** | *Milk inside a bag of milk* (Ren'Py) | Milk Void / Milk Static | `v0.1.17` |
| **[Luminous Prohibited](https://github.com/nikita-crt/LuminousProhibited)** | *euphoria* (YU-RIS v474) | Prohibited Slate / Clinical White | `v0.1.20` |
| **[Luminous Black](https://github.com/nikita-crt/LuminousBlack)** | *Bible Black* (ActiveSoft A98) | Obsidian Gold / Crimson Ritual | `v0.1.22` |
| **[Luminous Agape](https://github.com/nikita-crt/LuminousAgape)** | *Maggot Baits* (YU-RIS v481) | Agape Amber / Amber Parchment | `v0.1.21` |
| **[Luminous Dead](https://github.com/nikita-crt/LuminousDead)** | *Dead Days* (YU-RIS v500) | Dead Ash / Overcast Mist | `v0.1.21` |
| **[You Me and Luminous](https://github.com/nikita-crt/YouMeAndLuminous)** | *You and Me and Her* (Nitroplus NPK3) | Miyuki Rose / Sakura Daylight | `v0.3.7` |
| **[Luminous Muramasa](https://github.com/nikita-crt/LuminousMuramasa)** | *Full Metal Daemon Muramasa* (Nitroplus NPK3) | Forged Crimson / Ivory Washi | `v0.1.22` |
| **[Luminous Clown](https://github.com/nikita-crt/LuminousClown)** | *Gore Screaming Show* (Black Cyc GPK/SPT) | Carnival Crimson / Porcelain Big-Top | `v0.1.21` |
| **[Luminous Hub](https://github.com/nikita-crt/LuminousHub)** | All-in-one PSP `EBOOT.PBP` Updater | Detects PSP, update status & self-update | `v0.1.23` |

---

## License & Credits

MIT License (`LICENSE`). *Haruka na Sora* is © Sphere. Entis decoders in `tools/entis/` © morkt (`GARbro`, MIT).
