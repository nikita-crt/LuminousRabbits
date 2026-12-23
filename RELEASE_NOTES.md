# Luminous Rabbit Release Notes

## v1.9.9

### Added

- **Bundled `ffmpeg` (zero manual installs!):** both `LuminousRabbitSetup.exe` (Windows) and `LuminousRabbitSetup-x86_64.AppImage` (Linux) now bundle `ffmpeg` via `imageio-ffmpeg`, so opening movie conversion works completely out of the box.
- **1-click movie install inside `Check & Fix`:** when opening movies are missing and your PC game folder (`parts.xp3`) is selected, **Auto-Fix** now converts `sphere` and `yosuga` straight into fast single-file `video.lrmv` + `audio.ogg` + `meta.txt` (only 6 files copied to PSP USB instead of ~1,967 JPEGs!).

---

## v1.9.8

### Fixed

- **Windows `Check & Fix -> Auto-Fix` hanging on `Rebuilding fixed sprites & Event CGs...`:** previously `repair_install()` passed an empty temporary `work_dir` missing `tlg2png.exe`, causing a silent `SystemExit` inside the worker thread. It now uses the bundled `tlg2png` binary directly via a new `recomposite_existing_data()` fast path: stages all fixed PNGs on your fast PC SSD first (`8% -> 70%`), then copies them sequentially to PSP USB (`70% -> 98%`) with zero FAT32 thrashing, and catches `SystemExit` cleanly so errors are always shown.
- **Backlog / Auto Mode duplicate lines:** `load_state_file()` now loads scenarios with `auto_run=false` before fast-forwarding (stopping line `0` from sneaking into history on resume), and `push_backlog()` deduplicates against the last 16 entries so jumping/reloading never appends a repeated line.

---

## v1.9.7

### Fixed

- **Troubleshooter (`Check & Fix`) window overflow:** made the **PSP / Folder Troubleshooter** dialog larger, resizable (`680×580`), scrollable with mouse wheel support, pinned the progress bar and **Auto-Fix / Re-Scan / Close** buttons to the bottom so they can never get cut off, and wrapped long path details cleanly.

---

## v1.9.6

Use **Update PSP** or **Check & Fix -> Auto-Fix** in the Setup app — no more manual file copying!

### Added

- **1-click sprite & CG sync (`Check & Fix`):** automatically detects old uncomposited sprites (missing `.sprites_composited_v1`) and either syncs fixed `char/` + `bg/` from your local `psp_data/` cache in seconds, or rebuilds the 411 diff sprites + 59 Event CGs directly from your selected PC game folder (`--recomposite`).
- **1-click fast movie sync (`Check & Fix`):** automatically copies ready-made `movies/{sphere,yosuga}/video.lrmv` from your local `psp_data/` cache (or packs legacy `frames/*.jpg` into `video.lrmv`).
- **Guided update prompt:** after **Update PSP** finishes updating `EBOOT.PBP`, it checks for pending sprite/movie upgrades and offers to open **Check & Fix** right away.

---

## v1.9.5

Update your `EBOOT.PBP` via **Update PSP** in the Setup app. If you haven't overwritten `data/char/`, `data/bg/`, and `data/.sprites_composited_v1` from `v1.9.3` yet, do that once too so giant uncomposited face patches are fixed.

### Fixed

- **Off-screen right-edge sprites (e.g., Sora at `x=400` in `00_a004`):** PC 800px horizontal offsets are now softly scaled and clamped to the PSP stage so characters never get pushed halfway off the screen.
- **Simultaneous characters overlapping at center:** when two or more characters appear together with default `x=0`, they now auto-spread symmetrically side-by-side (`148` / `332` for two, evenly spaced for three+).
- **Jumping back to center on expression change:** replacing an existing character sprite with `x=0` / `y=0` now preserves their previous stage position.

---

## v1.9.4

Update your `EBOOT.PBP` via **Update PSP** in the Setup app (saves and settings are kept intact).

### Added

- **Original PC text box style:** new `Box Style` option in **Settings -> Display, Fonts & Audio** lets you switch between `Luminous` (lace & bow card) and `Original PC` — the frosted sky-blue gradient strip with crisp outlined white text and minimal teal-blue advance arrow modeled after the original PC release.

### Changed

- **Cleaner GitHub releases:** release pages now display formatted Markdown notes (matching Ocean Crab's style) instead of a raw one-line commit message.

### Verified

- **Route & decision audit:** checked all 306 compiled `.lrvn` scenarios (`0` missing `OP_CHANGE` targets, `0` invalid `OP_JUMP` targets). All 4 common-route choices (`00_z005`, `00_z008`, `00_z012`, `00_z014`) and route dispatch flags (`Sora`, `Nao`, `Akira`, `Kazuha`, `Motoka`) work properly.

---

## v1.9.3

### Fixed

- **Overlapping characters & giant zoomed-in faces:** `build_psp_data.py` now reads all `char.xp3` and `event.xp3` CSV composite tables (`909` character diff patches + `59` Event CG diff patches) and composites `base + diff` before scaling, fixing 411 character sprites and 59 Event CGs that were previously stretched as standalone face squares.
- **Stuck characters:** mapped all 10 Japanese character names used in `CLEAR_CHAR` and `MOVE` (`548` script calls across the game) to their sprite prefixes so exiting characters are properly cleared.
- **Controls remapping:** added a proper `SEL` icon for `Select`, stopped `L`/`R` scene skip from firing simultaneously when remapped to another action, and updated the bottom quick-bar legend to reflect your live remapped buttons.

### Added

- **Theme rename:** renamed `Twilight Lace` to **`Twilight Haruka`**.
- **HUD toggles:** added `Quick Control Bar` and `Top Status Pill (Scene/Log)` toggles in **Settings -> Display, Fonts & Audio**.
- **Crash log:** automatically records signals, uncaught exceptions, and unclean exits (last screen, scenario, `pc`, background, voice, and movie) to `data/crash.log`.

---

## v1.9.1

### Fixed

- **Voices cutting off on narration:** advancing to an unvoiced narration line now lets the previous voice clip finish playing cleanly instead of cutting it off immediately.
- **Skip mode on fresh saves:** `Skip Read Only` now defaults to off so `Skip` works immediately on unread routes, with `Skip Mode: On/Off` toast feedback.
- **Floating sprite bottoms:** measured bottom transparent padding on sprites so characters (including Sora's `ca10_01l.png`) sit flush with the bottom edge of the screen.

---

## v1.9.0

### Added

- **Fast PSP movie format (`LRMV v1`):** replaces thousands of slow per-frame JPEGs with a single `video.lrmv` file of zlib-compressed `320x180` `RGB565LE` frames for smooth playback on real PSP hardware. `Check & Fix` upgrades legacy JPEG movies automatically.
- **Optional add-ons notice:** prompts on startup if voice acting (`voice.pak`) or opening movies (`data/movies/`) are missing, with a `Don't Ask Again` toggle.
