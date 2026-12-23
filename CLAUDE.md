# Luminous Rabbit — guía para agentes

Motor homebrew y launcher nativo para **PSP / PPSSPP** (`EBOOT.PBP`) que lee los archivos locales de **Yosuga no Sora** (PC, Sphere, motor **KiriKiri 2 / TVP**). Incluye un **Museo Digital** al estilo de **Ocean Crab**.

## Reglas

- **CERO contenido del juego o NSFW en el repositorio.** Ni `.xp3`, ni `.tlg`, ni `.ogg`, ni `.ks`, ni `.tjs`, ni capturas/textos de escenas explícitas o diálogos del juego. Todo archivo del juego va fuera del repo (en `/mnt/BIG_GAMES/YosugaNoSoraPSP-work`) y queda cubierto por `.gitignore`.
- **Mantener el aviso 18+ / NSFW y contenido sensible** visible en `README.md`.
- **Repo público** (`nikita-crt/LuminousRabbit`), con cero archivos del juego ni contenido NSFW.
- **No tocar Ocean Crab, Cyborg Kitty, Spooky Cerberus ni Gay Unicorn.**
- **Usar el HDD (`/mnt/BIG_GAMES`)** para `pspdev` y archivos de trabajo (el SSD `/` solo tiene ~8 GB libres).
- Commits chicos, Conventional Commits.
- Responder en español; el usuario no es programador: explicar sin jerga.
- `NOTES.md` es la bitácora.

## Rutas

- Juego PC del usuario (solo lectura): `/mnt/BIG_GAMES/ROMS/Yosuga no Sora/Yosuga no Sora`
- Toolchain PSP: `/mnt/BIG_GAMES/pspdev` (`PSPDEV=/mnt/BIG_GAMES/pspdev`)
- Datos de trabajo (extracción/conversión): `/mnt/BIG_GAMES/YosugaNoSoraPSP-work`
- Logo provisional: `docs/assets/luminous-rabbit.png` (el usuario pasará un dibujo a mano después)

## Datos técnicos de los `.xp3`

- Cabecera XP3 v2 (`idx_off == 0x17`), índice comprimido en `zlib`.
- Filtro (`xp3filter.tjs`): `Storages.setXP3ArchiveExtractionFilter(function(h,o,b,l){b.xor(0,l,h);});` (XOR con el byte bajo de `adlr`).
- Archivos: `data.xp3` (1.6 MB, 307 `.ks`, 46 `.tjs`), `patch.xp3` (51.1 MB, 305 `.ks`, 384 `.tlg`, 48 `.tft`), `char.xp3` (130.5 MB, 1745 `.tlg`), `event.xp3` (73.0 MB, 228 `.tlg`), `parts.xp3` (315.2 MB, 1264 `.tlg`, 142 `.ogg`, 57 `.png`, 30 `.tft`, 19 `.sli`, 2 `.mpg`), `voice.xp3` (908.9 MB, 17555 `.ogg`), `win11fix_yns.xp3` (284.3 MB, 2 `.avi`).
- Plugins en `plugin/`: `csvParser.dll`, `extrans.dll`, `fstat.dll`, `KAGParser.dll`, `KAGParserEx.dll`, `krmovie.dll`, `layerExDraw.dll`, `menu.dll`, `saveStruct.dll`, `win32dialog.dll`, `windowEx.dll`, `wuvorbis.dll`, `yosuga.tpm`.

## Compilar y probar

```bash
export PSPDEV=/mnt/BIG_GAMES/pspdev
export PATH="$PSPDEV/bin:$PATH"
psp-cmake -S . -B build -G Ninja
cmake --build build
PPSSPPHeadless build/EBOOT.PBP
```
