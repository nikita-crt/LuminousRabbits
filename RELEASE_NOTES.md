## v0.1.31

- **Much faster Windows 11 voice conversion (`tools/build_haruka_data.py`, `tools/setup_gui.py`):** batched `ffmpeg` encoding (32 WAVs per invocation — ~32× fewer `ffmpeg.exe` process launches & Windows Defender scans), cached `ffmpeg_exe()` lookup, and gentler Windows worker cap (`min(4, max(2, cpu_count - 1))`) so the desktop stays responsive.
- **Live progress & reuse existing `voice.pak` (`tools/setup_gui.py`):** added live progress counters across backgrounds, sprites, audio, and voices (`Converting voices (d / t)...`), and automatically reuses an existing valid `voice.pak` (`>= 8,000` lines) instead of re-encoding all 8,433 files.
- No script rebuild or `EBOOT.PBP` change required — this upgrade speeds up the Windows/Linux Setup installer.

---

## v0.1.30

- **Fixed hidden `Screen Mode` option in Text Box & Audio Settings (`src/main.cpp`):** bumped `kTotalRows` from `22` to `23` to match `kBoxRows = 23` so row 22 (`Screen Mode: Original 4:3 / Cropped (Fill) / Stretched`) is now visible and selectable in the menu.
- No script rebuild required — just update **`EBOOT.PBP`** (via Luminous Hub or GitHub Releases).

---

## v0.1.29

- **Fixed reversed `Transition(rule, ms)` & real Cotopha FX (`tools/csx_compile.py`, `tools/kag_compile.py`, `src/vn_vm.cpp`):** fixed swapped `Transition` arguments (`args[0]` rule string, `args[1]` duration ms — unlocking **200 real rule wipes** across `WIP_MOZRL`, `WIP_MOZLR`, `CLOUD_A`, `MOZCIR`, `SLIDE_L/R/T/B`), and mapped `Flush` -> `OP_FLASH` (50), `Shake` + `Quake` -> `OP_SHAKE` (176), and `Scroll` -> `OP_CAMERA` (68). Expanded `OP_UPDATE` in `src/vn_vm.cpp` to support all 16 Haruka wipe rules.
- **Fixed >512 px wide sprites at converter source (`tools/build_haruka_data.py`):** `resize_char()` now scales by `min(272/h, 480/w)`, capping the 7 `540×272` wide sprites cleanly within PSP GU limits.
- **Authentic em-dash rendering (`src/vn_engine.cpp`):** `to_ascii_safe()` now preserves `U+2014`/`U+2015` (`—`) as true UTF-8 em-dashes.
- **Upgrade tip:** Update **`EBOOT.PBP`** and run **Rebuild Scripts** in Luminous Hub (`v0.2.5+`) to activate all 200 rule transitions, 176 shakes/quakes, 50 flashes, and 68 camera scrolls!

---

## v0.1.28

- **Deferred FX clocks & responsive transitions (`src/vn_engine.cpp`, `src/vn_vm.cpp`, `src/vn_render.cpp`):** defers `bg_fade`, `flash`, `camera`, `zoom`, `shake`, `char_fade`, `move_char`, and `trans_start` until the first rendered frame (`-1.f`/`-2.f`) so Memory Stick I/O never eats animations; pauses typewriter/Auto Mode during active transitions and lets Confirm (`X`) finish transitions immediately without skipping unread dialogue. Also wired decaying `OP_SHAKE` camera offset into `vn_render.cpp`.
- **80% fewer textbox draw calls (`src/vn_render.cpp`):** replaced the 74–110 per-row `Original` gradient loop with crisp 7 px rounded top rows + 10 smooth vertical bands (17 draw calls, 0 extra VRAM).
- **`SoftText` VRAM halving & `wrap_px` LRU cache (`src/soft_ui.hpp`, `src/soft_ui.cpp`):** renders pure-white glyph textures once and tints via hardware `SDL_SetTextureColorMod`/`AlphaMod` (cuts outlined/shadowed dialogue VRAM in half and stops fading alpha from thrashing cache), lowers PSP glyph cap to `48`, and caches the last 16 `wrap_px()` layouts to eliminate per-frame `TTF_SizeUTF8()` storms on 333 MHz MIPS.
- **Reduced Memory Stick FAT32 wear (`src/vn_vm.cpp`, `src/vn_render.cpp`):** raised periodic autosave interval from every `10` to every `25` lines (scenario transitions, choices, and pause/exit still save immediately).
- No script rebuild required — just update **`EBOOT.PBP`** (via Luminous Hub or GitHub Releases).
- Synced `kVersion` and `APP_VERSION` to **`0.1.28`**.

---

## v0.1.27

- **Instant memory-only Save/Load replay (`src/vn_engine.hpp`, `src/vn_engine.cpp`):** rewritten `load_state_file()` replays `0..saved.pc` purely in RAM (zero intermediate Memory Stick I/O), committing only the final visible BG, sprites, BGM, env SE, tone, camera, zoom, and CRT state.
- **Choice-branch & scene-cut fidelity on load:** saves and restores `C <last_select>` (backward-compatible with older saves), restores `flags_` + `last_select_` before replay for `OP_IF`/`OP_JUMP`, and clears sprites on `OP_BLACKOUT` and location changes (`bXX` -> `bYY`).
- No script rebuild required — just update **`EBOOT.PBP`** (via Luminous Hub or GitHub Releases).
- Synced `kVersion` and `APP_VERSION` to **`0.1.27`**.

---

## v0.1.26

- **Fixed PSP GU `> 512 px` sprite crash/invisibility (`src/vn_engine.cpp`):** added `clamp_char_surface()` downscale guard (`<= 480 px`) in both `set_char()` and `restore_vram()`, immediately rescuing wide sprites (such as `540×272` `cc03_13m.png`) on real PSP hardware without requiring asset re-extraction.
- **PSP VRAM protection & `OP_UPDATE` transitions (`src/vn_engine.cpp`, `src/vn_vm.cpp`, `src/vn_render.cpp`):** added `#ifdef __PSP__` 4-sprite VRAM slot cap (protects 8-character group scenes like `sc00_g007`), `std::stable_sort` for deterministic Z-order, and zero-VRAM `OP_UPDATE` / `OP_TRANSITION` wipe rendering with deferred clocks and `X`-to-complete support.
- No script rebuild required — just update **`EBOOT.PBP`** (via Luminous Hub or GitHub Releases).
- Synced `kVersion` and `APP_VERSION` to **`0.1.26`**.

> **Note:** No copyrighted game files are included. Supply your own PC copy of the game.

---

## v0.1.25

- **Fixed ghost characters & 2 MB PSP VRAM overflow across location cuts (`src/vn_vm.cpp`):** `OP_CG` now clears active character textures when transitioning between different `bXX*` location backgrounds (e.g. `b19a` → `b18a`), while preserving characters during same-room lighting swaps (`b02a` → `b02c`). Prevents lingering sprites from stacking past the PSP's 2 MB VRAM limit and dropping newly appearing characters (fixes **314** scene cuts across *Haruka na Sora*).
- **Improved 4:3 sprite framing & edge clamping (`src/vn_render.cpp`):**
  - Tightened auto-distributed spacing in `Original 4:3` mode (`off=72` for 2 sprites, `span=216` for 3+).
  - When 2 characters share the stage and one stays at `x=0` while the other shifts sideways (`|other_x| >= 120`), gently nudges the centered character opposite (`±58px` in 4:3 / `±64px` in wide) and scales offsets proportionally (`105/320` in 4:3) so both stay clearly visible side-by-side.
  - Clamps multi-character positions inside active pillarbox bounds (`stage_x + pad .. stage_x + stage_w - pad`).
- No script rebuild required — just update **`EBOOT.PBP`** (via Luminous Hub or GitHub Releases).
- Synced `kVersion` and `APP_VERSION` to **`0.1.25`**.

> **Note:** No copyrighted game files are included. Supply your own PC copy of the game.

---

## v0.1.24

- **Setup Launcher reliability & Windows/Linux polish (`tools/setup_gui.py`, `tools/setup_base.py`):**
  - Fixed Python 3 `NameError` closure bug in conversion error dialogs.
  - Fixed **Play on PC** inside Linux AppImages (auto-injects bundled `usr/lib/player` into `LD_LIBRARY_PATH`) and Windows `pc_bin` DLL lookup, plus checks for `data/scripts` before launch.
  - Enabled **Windows HiDPI awareness** (`SetProcessDpiAwareness`), safe Windows PSP drive detection (`GetLogicalDrives` + `GetDriveTypeW` + `SetErrorMode`, zero "No Disk" popups), silent `CREATE_NO_WINDOW` `ffmpeg` calls, window icon (`iconphoto`), cross-platform fonts (`Segoe UI` / `Noto Sans`), remembered source/output folders, and `--version` CLI flag.
- Synced `kVersion` and `APP_VERSION` to **`0.1.24`**.

> **Note:** No copyrighted game files are included. Supply your own PC copy of the game.

---

## v0.1.23

- **Performance optimization (`src/vn_engine.cpp`):** added early-return in `VnEngine::set_char()` when the same sprite is already active at the slot (eliminating redundant `IMG_Load()`, RGBA conversion, CPU pixel scans, and VRAM uploads) plus in-memory `s_bottom_pad_cache` per sprite stem.
- Synced `kVersion` and `APP_VERSION` to **`0.1.23`**.

> **Note:** No copyrighted game files are included. Supply your own PC copy of the game.

---

## v0.1.22

- **Fixed long-paragraph truncation & unbroken token overflow:** `SoftText::wrap_px()` now breaks long unbroken tokens safely (UTF-8), and the `Original` textbox wraps once before sizing, raises the line cap to `7`, and auto-expands height cleanly accounting for the speaker header.
- Synced `kVersion` and `APP_VERSION` to **`0.1.22`**.

> **Note:** No copyrighted game files are included. Supply your own PC copy of the game.

---

## v0.1.21

- Synced `kVersion` and installer `APP_VERSION` to **`0.1.21`**.

> **Note:** No copyrighted game files are included. Supply your own PC copy of the game.

---

## v0.1.20

- Added **Screen Mode** (`Original 4:3` default / `Cropped (Fill)` / `Stretched`, saved as `aspect_mode` in `ui.cfg`) with a centered `362×272` `4:3` stage matching the native `800×600` PC release.
- Updated `Original` textbox (`350px`) to match *Haruka na Sora* PC: **mini speaker icon (`🔊`) + speaker name inside top-left** (removed outer floating tab), subtle close glyph top-right, and teal `↵` return arrow.
- Synced `kVersion` (`0.1.10 → 0.1.20`), auto-hid the textbox during background fades/transitions, and ported unified `OP_SHAKE` / `OP_ZOOM` / `OP_FX` / `OP_TRANSITION` opcodes.

## v0.1.19

- Fixed Windows self-updater asset lookup to download and extract `<Game>-Windows-and-PSP.zip` (replacing `<Game>Setup.exe` + `EBOOT.PBP` in place and relaunching automatically).
- Synced launcher `APP_VERSION` to `0.1.19`.

> **Note:** No copyrighted game files are included. Supply your own PC copy of the game.

---

## v0.1.18

- Fixed **`MissingMethodException: String.TrimEnd(Char)`** in `EntisCli.exe` on Windows .NET Framework 4.x by calling `TrimEnd(new char[] { '\0' })` inside `ReadNoaEntries()`.

> **Note:** No copyrighted game files are included. Supply your own PC copy of the game.

---

## v0.1.17

- Added Windows in-place self-updater to Setup launcher (downloads `.exe.new`, swaps via `.bat`, and relaunches automatically instead of only showing the GitHub URL).
- Synced launcher `APP_VERSION` to `0.1.17`.

> **Note:** No copyrighted game files are included. Supply your own PC copy of the game.

---

## v0.1.16

- Fixed Windows Setup launcher aborting when `EntisCli.exe` returns exit code `1` after skipping a single undecodable `.eri`/`.mio` entry in `data1.noa`, `data2.noa`, `sound.noa`, or `voice.noa`. Now logs the exact `EntisCli.exe` summary/warnings and continues as long as files were decoded (matching CLI behavior).

> **Note:** No copyrighted game files are included. Supply your own PC copy of the game.

---

## v0.1.15

- Fixed the 1-frame Auto Mode text flicker when advancing to the next line.
- Added **`Auto: Wait for Voice`** option in Settings (`Display, Fonts & Audio`).

> **Note:** No copyrighted game files are included. Supply your own PC copy of the game.

---

## v0.1.14

- Fixed `Display Font` override so dialogue fonts work independently of `GUI Font`.
- Dynamic `line_h` scaling and auto-sized choice hint pill for `480×272` PSP fit.

> **Note:** No copyrighted game files are included. Supply your own PC copy of the game.

---

# Luminous Rabbits Release Notes

## v0.1.7

### Changed
- **Right-aligned XMB `PIC1.PNG`:** moved all title text, divider, and bunny art to the right (matching the rest of the Luminous Series) so the PSP XMB game icon never covers them.

---

## v0.1.6

### Improved
- **Dynamic word-wrapping choice cards**: synced Milk's auto-wrapping `render_choices()` layout (preserving each game's signature dark palette).
- **Exact choice save/load**: saving right on a decision (`OP_START_SELECT`) now restores the exact choice menu and flags on reload.
- **UTF-8 / Latin-1 polish**: synced `utf8_snap_len()` typewriter clipping and printable Latin-1 support across all 6 Luminous engines.
- **Theme-matched backlog & comment cleanup**: matched backlog cards to each game's palette and cleaned up legacy template comments.

---

## v0.1.5

### Fixed
- **Exact save/load restoration**: `load_state_file()` now restores the exact saved dialogue line and flags without advancing past it.
- **Setup GUI**: lazy `tkinter` import (CLI works without `libtk8.6.so`) and hardened `resolve_install_target()` for SD cards labeled `PSP`.
- **Docs**: corrected save slot count from 35 to 36 to match `kSaveSlotCount = 36`.

---

## v0.1.4

### Added

- **Unified *Luminous Series* PSP XMB art:** replaced the old singular *Luminous Rabbit* background with bespoke **Luminous Rabbits** (*Haruka na Sora*) `PIC1.PNG` (`480×272`) and `ICON0.PNG` (`144×80`) featuring the twin black & white bunnies, soft radial halos, and matching **Luminous Series** layout.

---

## v0.1.3

### Added

- **Bundled `EBOOT.PBP` inside Linux AppImage:** `LuminousRabbitsSetup-x86_64.AppImage` now bundles the matching PSP `EBOOT.PBP` inside `usr/bin/EBOOT.PBP`, so selecting your PSP auto-installs **both `data/` and `EBOOT.PBP`** into `PSP/GAME/LuminousRabbits/` just like the Windows installer.

---

## v0.1.2

### Fixed

- **Voice-thread crash fix (`SDL_mutex`):** replaced legacy `SDL_LockAudio()`/`SDL_UnlockAudio()` (which only locks device #1 and did not protect `SDL_mixer`'s post-mix thread on SDL2/SDL3) with a real `SDL_mutex` guarding `g_voice_stream` in `postmix_spectrum_cb`, `is_voice_playing`, `stop_voice`, and `play_voice`.
- **Accurate Stats read percentage:** updated `kTotalScriptLines` from `39,292` (leftover *Yosuga no Sora* count) to **`16,097`** (*Haruka na Sora*), so reading the full game reaches **`100.0%`**.

### Verified (Full End-to-End QA)

- **All 114 scenarios played through end-to-end** in headless engine test (`32,156` advances, `4,089` rendered frames, `0` crashes, `0` failed loads).
- **All 11 Flowchart nodes verified** (`Sora After`, `Yahiro Route`, `Kozue Route`, `Countdown`, `Karaoke`, `Web Ep 1–6`).
- **Save/Load slot 1 verified** (`save=1 load=1`, resumes right at next line `pc=18` after `pc=16`).
- **Media integrity:** `0` corrupt PNGs (`433` BG/CG + `1,803` sprites), `0` corrupt OGGs (`28` BGM + `120` SFX + `8,433` `voice.pak` entries), `0` missing disk/voice refs, `0` non-ASCII speaker names, `0` text leaks, and intact `movies/haruka/video.lrmv` (`85.6 MB`, `1,921` frames) + `audio.ogg` (`2.0 MB`).

---

## v0.1.1

### Fixed

- **Complete *Haruka na Sora* / Entis GLS UI text pass:** replaced remaining *Yosuga no Sora* / KiriKiri / `.xp3` strings across the **History**, **Scripts**, and **Stats** museum rooms with accurate *Haruka na Sora* details (`system/Haruka.csx`, `data1.noa`, `data2.noa`, `sound.noa`, `voice.noa`, real sizes & counts).
- **Installer & start-route text:** updated `Play` start reference from `00_z000` to `sc00_a001` (Sora After) and fixed `LuminousRabbitSetup` → **`LuminousRabbitsSetup`** inside the **VN Engine Status** and **Optional Add-Ons** notices.
- **Kozue / Class Rep dialogue tint:** added dedicated dialogue text coloring for Kozue in `vn_engine.cpp`.

---

## v0.1.0

First public release of **Luminous Rabbits** — bring your legal PC copy of *Haruka na Sora* (Sphere, 2009 / Entis GLS) to **PSP**, **PPSSPP**, **Windows**, and **Linux** with zero copyrighted assets included.

### Added

- **Full Entis GLS / Cotopha conversion pipeline (100% MIT):**
  - `noa_extract.py` + standalone `EntisCli.exe` (`.eri` images & `.mio` audio using MIT-licensed GARbro decoders).
  - `csx_compile.py` compiling all **114 scenarios** directly from `system/Haruka.csx` (`16,097` dialogue lines, `8,087` voiced lines) with normalized speaker names.
  - `build_haruka_data.py` producing compact PSP-ready `480×272` backgrounds/CGs (`433`), flush-bottom RGBA sprites (`1,803`), `.ogg` BGM/SFX (`28` + `120`), and single-file `voice.pak` (`LRPK v1`, `8,433` voices).
- **Twin-bunny branding & *Haruka na Sora* menu / flowchart:**
  - New dark + white twin-bunny logo (`ICON0.PNG`, menu crest, and installer icon).
  - 7-button main menu (`Play (114 scenes)`, `Load Game`, `Episodes / Flowchart`, `Opening Movie`, `Digital Museum`, `Settings`, `Exit`).
  - 3-column route flowchart covering **Sora After**, **Yahiro Route**, **Kozue Route**, **Countdown**, **Karaoke**, and **Web Episodes 1–6**.
- **GUI installers for Windows & Linux:**
  - **`LuminousRabbits-Windows-and-PSP.zip`**: includes `LuminousRabbitsSetup.exe` (bundles `EntisCli.exe` & `ffmpeg`), `LuminousRabbits.exe` PC player, and PSP `EBOOT.PBP`.
  - **`LuminousRabbitsSetup-x86_64.AppImage`**: Linux GUI installer + bundled `LuminousRabbits` PC player (bundles `EntisCli.exe` & `ffmpeg`; requires `mono` installed on Linux).
  - Both installers feature **PSP auto-detection** (`PSP/GAME/LuminousRabbits`), fast PC staging before sequential USB copy, **Check Install** troubleshooter, **Play on PC**, and **Check Updates**.
- **Full Luminous Rabbit engine features:** 35 save slots, backlog with voice replay, auto & skip modes, CG gallery with wallpaper export, music player with WAV export, themes, Original PC / Luminous text box styles, control remapping, and crash logging.
