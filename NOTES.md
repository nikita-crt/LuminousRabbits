# Luminous Rabbit — bitácora

## 2026-12-21 — arranque del proyecto

- Repo `nikita-crt/LuminousRabbit` creado en **privado** (con aviso 18+ / NSFW y contenido sensible en `README.md`).
- Espacio verificado: SSD `/` con `8.2 GB` libres, HDD `/mnt/BIG_GAMES` con `101 GB` libres (`30 GB` RAM, `16` hilos).
- `pspdev` (`v20261203` oficial precompilado) instalado en `/mnt/BIG_GAMES/pspdev`.
- Carpeta de trabajo en `/mnt/BIG_GAMES/YosugaNoSoraPSP-work`.
- Analizados los 7 archivos `.xp3` de la copia de PC (`/mnt/BIG_GAMES/ROMS/Yosuga no Sora/Yosuga no Sora`, `1.8 GB`, KiriKiri 2 / TVP):
  - `xp3filter.tjs` es XOR simple por `adlr & 0xFF`.
  - Índices XP3 v2 estándar comprimidos en `zlib`, sin ofuscación de nombres.
  - `data.xp3`: 307 `.ks`, 46 `.tjs`
  - `patch.xp3`: 305 `.ks`, 384 `.tlg`, 48 `.tft`, 10 `.tjs`, 1 `.ogg`
  - `char.xp3`: 1,745 `.tlg`, 65 `.csv`
  - `event.xp3`: 228 `.tlg`, 79 `.csv`
  - `parts.xp3`: 1,264 `.tlg`, 142 `.ogg`, 57 `.png`, 30 `.tft`, 19 `.sli`, 2 `.mpg`
  - `voice.xp3`: 17,555 `.ogg`
  - `win11fix_yns.xp3`: 2 `.avi`
- Logo provisional generado (el usuario pasará su dibujo a mano después).
- **Extractor + herramientas verificadas (2026-12-21)**:
  - `data.xp3` (`5.6 MB`, 354 archivos) y `patch.xp3` (`73 MB`, 748 archivos) extraídos a `/mnt/BIG_GAMES/YosugaNoSoraPSP-work/`.
  - `patch/*.ks` está en **UTF-16LE con BOM** y contiene la **traducción al inglés** (sobrescribe `data/scenario/*.ks`, que está en Shift-JIS).
  - Todos los `.tlg` revisados en `patch/`, `char/`, `event/` y `parts/` son **`TLG6.0\x00raw\x1a`** (en `char`/`event`/`parts` envueltos en `TLG0.0\x00sds\x1a` de 15 bytes).
  - `tools/tlg2png.c`: decodificador TLG6.0 (+ SDS) en C puro (`-Wall -Wextra`, 0 warnings). Incluye tabla `TVPTLG6GolombCompressed` exacta, redondeo `avg2`, orden de canales `(R, G, B)` correcto y diccionario LZSS inicializado de TLG5/6. Verificado pixel-perfect en `bg/B01a.tlg` (`800×600`, `alpha=255.0`) y `patch/B07a.tlg` (`800×600`, `alpha=255.0`).
  - `tools/kag_compile.py`: compila los **306 escenarios** completos (mezclando `patch/` sobre `data/scenario/`) a bytecode binario **`LRVN` v1**: `96,056` instrucciones, `39,292` líneas de diálogo en solo **`3.82 MB`**.
- **Primer `EBOOT.PBP`** (`1.6 MB`): compila con `pspdev v20261203` y arranca limpio en `PPSSPPHeadless` (`480×272`, doble buffer `04000000` / `04044000`).
- **Primera escena jugable (`v0.2.0`, 2026-12-21)**:
  - `tools/build_psp_data.py`: convierte escenarios `.lrvn`, fondos/CGs (`480×272` PNG), sprites (`alto=272` PNG con alfa) y copia `.ogg` (BGM/SFX) a `/mnt/BIG_GAMES/YosugaNoSoraPSP-work/psp_data/`.
  - Probado con `00_a001` y `00_a002`: **`scripts=2`, `bg/cg=10/10`, `char=13/13`, `bgm=3/3`, `se=6/6`** en apenas **`8.8 MB`**.
  - `src/vn_engine.hpp` / `src/vn_engine.cpp`: motor `LRVN` nativo con `SDL2_image` y `SDL2_mixer` (`libvorbisfile`/`libvorbis`/`libogg`): fondos, capas de personajes posicionadas en `800×600` → `480×272`, caja de diálogo con nombre y ajuste de líneas, BGM con fade, SFX, ocultar UI (`Triángulo`), salto de escenario (`L`/`R`) y guardado automático (`save.dat`).
  - `build/EBOOT.PBP` (`3.9 MB`) verificado en `PPSSPPHeadless`: abre `data/scripts/order.txt`, inicializa audio PSP a `44.1 kHz` (`sceAudioChReserve` + `sceAudioOutputPannedBlocking`) y corre en `480×272` sin errores.
- **Conversión completa + Museo Digital en vivo (`v0.3.0`, 2026-12-21)**:
  - `tools/build_psp_data.py`: paralelizado con `ThreadPoolExecutor` (`--jobs 12`), archivos temporales seguros por hilo, deduplicación insensible a mayúsculas, respaldo numérico para SE (`204` → `se/se204.ogg`) y reporte de faltantes.
  - Los **306 escenarios** completos convertidos en **`22.6 s`** a `/mnt/BIG_GAMES/YosugaNoSoraPSP-work/psp_data/` (**`180 MB` totales**):
    - `scripts`: `306` `.lrvn` + `order.txt` (`4.5 MB`)
    - `bg/cg`: `339` PNG (`61 MB`) + `5` colores sólidos (`BLACK`, `WHITE`, `0,174,239`, `225,11,11`, `255,255,255`) + `2` duplicados por mayúsculas (**100%**)
    - `char`: `883/883` PNG con alfa (`69 MB`, **100%**)
    - `bgm`: `19/19` `.ogg` (`38 MB`, **100%**)
    - `se`: `115` `.ogg` únicos (`136` referencias con alias de mayúsculas, `8.2 MB`, **100%**)
  - `src/vn_engine.hpp` / `src/vn_engine.cpp`: soporte de fondos sólidos en `@Cg` (`BLACK`, `WHITE`, `R,G,B`), métodos `play_file_bgm`/`play_file_se`/`is_audio_playing`/`has_save_file`, y `Mix_HaltChannel(-1)` antes de liberar SFX para evitar uso tras liberación.
  - `src/museum.hpp` / `src/museum.cpp` + `src/main.cpp`: Museo Digital vivo (escaneo portátil con `dirent.h`):
    - **Music & SFX**: lista de `.ogg` (BGM + SE), `X` reproduce/pausa, `Cuadrado` (`S`) detiene, indicador `PLAYING`.
    - **Gallery**: visor dividido lista + vista previa `PNG` con `X` pantalla completa y `Cuadrado` (`S`) para alternar entre `BG / CG` y `Sprites`.
    - **Scripts** y **Stats**: conteos reales de la Memory Stick y estado de `save.dat`.
    - **Collection**: visor de escaneos propios en `collection/` (estado vacío si aún no hay archivos).
  - Verificado: `build/EBOOT.PBP` (`4.0 MB`, 0 warnings), host Linux (`-Wall -Wextra`, 0 warnings, `offscreen`/`dummy` sin errores), y `PPSSPPHeadless` (`sceIoDopen` OK en `data/bgm`, `data/se`, `data/bg`, `data/char`; `order.txt` OK; audio PSP OK).
- **Reproductor 2000s "Summer Piano Player" (2026-12-21)**:
  - `src/music_player.hpp` / `src/music_player.cpp`: interfaz procedural 100% SDL2 inspirada en reproductores portátiles de los 2000 y los paisajes verdes/pianos de *Yosuga no Sora* (cielo azul, nubes en movimiento, sol suave, colinas verdes japonesas, hierba animada y polen/destellos).
  - Deck metálico con LCD retroiluminado (escaneos, estado `PLAY`/`STOP`, cronómetro `MM:SS`, ecualizador de 16 bandas), teclado de piano con teclas iluminadas, barra de progreso y playlist translúcida con filtro **`Triángulo` (`H`)**: `ALL` / `BGM` / `SE`.
  - Verificado: `build/EBOOT.PBP` (0 warnings en PSP GCC) y host Linux (0 warnings, capturas `lr_v2_music_stopped.png` y `lr_v2_music_playing.png`).
- **Selector de apariencia + tema `Sora Sky 8-Bit` (2026-12-21)**:
  - `src/theme.hpp` / `src/theme.cpp`: sistema de temas con dos apariencias (`Night Rabbit` y `Sora Sky 8-Bit`).
  - `Sora Sky 8-Bit` es arte procedural 100% original inspirado en cielos de verano azules: degradado de 7 bandas con tramado pixelado 8-bit (`4×4`), nubes blancas con sombra lavanda, estelas diagonales y destellos 8-bit; tarjetas blanco hielo con borde azul cobalto y acentos carbón.
  - Añadido selector `Appearance: < ... >` en `Settings` con tarjeta de vista previa (`NIGHT` / `8-BIT`) y guardado automático en `data/ui.cfg` (también recuerda reloj `333/222 MHz` y animación de fondo).
  - El reproductor **Summer Piano Player** adapta su cielo a las bandas 8-bit cuando `Sora Sky 8-Bit` está activo.
  - Verificado: `build/EBOOT.PBP` (`4.0 MB`, 0 warnings), host Linux (0 warnings) y capturas de las 5 pantallas (`Settings`, `Home`, `Museum`, `Music & SFX`, `Stats`).
- **Motor VN completo (`v0.4.0`, 2026-12-21)**:
  - `tools/kag_compile.py`: recompilados los 306 escenarios (`96,216` ops, `3.82 MB`) añadiendo `OP_ADD_SELECT` (`8`), `OP_START_SELECT` (`4`), `OP_ON_FLAG` (`5`), `OP_ON_GLOBAL_FLAG` (`11`), `OP_IF` (`24`), `OP_JUMP` (`5`) y `OP_FLASH` (`103`), además de `@Change` en minúsculas para evitar fallos por mayúsculas (`00_Z013` → `00_z013`).
  - `src/vn_engine.hpp` / `src/vn_engine.cpp` + `src/main.cpp`:
    - **Transiciones suaves**: fundido cruzado en cambios de fondo/CG (`0.38s`), fundido en `@BlackOut`, entrada suave de sprites (`0.24s`) y destellos `@Flash` con decaimiento suave.
    - **Bifurcaciones y elecciones reales**: evalúa `IsRecollect()`, `ChkFlagOn(N)`, `ChkGlobalFlagOn(N)` y `ChkSelect(N)`; menú interactivo de opciones (adaptado al tema `Night Rabbit` / `Sora Sky 8-Bit`); guardado persistente de banderas en `save.dat` y `global.dat`.
    - **Historial de diálogo (Backlog)**: hasta 40 líneas, se abre/cierra con **`Cuadrado`** (`S` en PC) y se desplaza con `Arriba`/`Abajo`.
    - **Prólogo real**: juego nuevo arranca en `00_z000` (activa bandera `151` y global `1`).
  - Verificado: `build/EBOOT.PBP` (`4.0 MB`, 0 warnings), host Linux (`-Wall -Wextra`, 0 warnings), `PPSSPPHeadless` limpio y test de VM (`00_z000` → `00_z005`: bandera `151` activa, menú de elección alcanzado en el paso 99, rama 2 ejecutada, backlog lleno en 40 líneas).
- **Auditoría visual de gameplay y correcciones críticas (`v0.4.1`, 2026-12-21)**:
  - `tools/tlg2png.c`: corregido el intercambio **R/B** en los 16 filtros de correlación de color TLG6 (`PROTO(B, G, R, A)` vs `DO_CHROMA_DECODE(N, R, G, B)`) y corregida la lectura del bloque parcial derecho (`width % 8 != 0`) usando `start = fraction * (yy - y)`. Reconvertidas las **1,222** imágenes (`339` BG/CG + `883` sprites) en `20.6 s` con colores verdaderos y bordes limpios (alfa `corners=[0,0,0,0]`).
  - `tools/kag_compile.py`: `ATTR_RE` ya no corta valores sin comillas en espacios de ancho completo (`\u3000`), así que las opciones de `@AddSelect` ahora conservan el texto completo (`"Knock on the door."`, `"Leave her alone for now."`).
  - `src/vn_engine.cpp`: el texto de ayuda `"Up/Dn: Choose   X: Confirm"` en elecciones ahora permanece siempre visible.
  - Verificado: `build/EBOOT.PBP` (`4.0 MB`, 0 warnings), host Linux (0 warnings) y 5 capturas de gameplay (`00_z001` diálogo, `Backlog`, elecciones en `Night Rabbit` y `Sora Sky 8-Bit`).
- **Rediseño visual "Anime 2000s Cute / Lolita Summer" (`v0.5.0`, 2026-12-21)**:
  - `src/soft_ui.hpp` / `src/soft_ui.cpp` + `src/fonts_embedded.h`: integrada **`SDL2_ttf` (`libSDL2_ttf.a` + `harfbuzz` + `freetype` + `bz2`)** con fuentes libres embebidas (`Open Sans Regular` SIL OFL para texto suave de diálogo/UI y `Bitstream Vera Serif` para títulos elegantes), caché de texturas para 60 fps fluidos en PSP, ajuste de línea por píxeles y primitivas redondeadas (doble borde de encaje, moños minimalistas, diamantes perlados y separadores punteados).
  - `src/theme.cpp`: ambos temas refinados sin estética 8-bit:
    - **`Sora Summer`** (predeterminado): cielo azul cobalto → perla liso, nubes mullidas con sombra lavanda, tarjetas blanco marfil translúcido con doble borde azul cielo y acentos de cinta carbón.
    - **`Twilight Lace`**: crepúsculo índigo → ciruela wisteria con halo de luna, tarjetas de cristal nocturno y acentos oro champán.
  - `src/music_player.cpp` + `src/vn_engine.cpp` + `src/main.cpp`: todo el launcher, Museo Digital, reproductor **Summer Piano Player**, caja de diálogo, menú de elecciones y `Backlog` unificados con esta estética suave y fuentes TrueType.
  - Verificado: `build/EBOOT.PBP` (`6.3 MB`, 0 warnings), host Linux (0 warnings), `PPSSPPHeadless` limpio y 11 capturas de UI y gameplay revisadas.
- **Menú de estilo de caja de texto en vivo (`v0.5.1`, 2026-12-21)**:
  - `src/theme.hpp` / `src/theme.cpp`: añadidas preferencias `TextBoxPrefs` (guardadas en `data/ui.cfg`):
    - **Opacidad / transparencia**: `25%`, `45%`, `65%`, `85%`, `100%` (con sombra suave automática cuando ≤ `55%` para mantener legibilidad).
    - **Color**: `Match Theme`, `Ivory Lace`, `Midnight`, `Sakura Rose`, `Hydrangea`, `Sky Glass`, `Black Ribbon`.
    - **Tamaño**: `Compact` (`440×62`, `11 px`, 3 líneas), `Normal` (`456×80`, `12 px`, 4 líneas), `Large` (`464×98`, `13 px`, 5 líneas).
  - `src/vn_engine.hpp` / `src/vn_engine.cpp` + `src/main.cpp`: helper compartido `draw_styled_textbox(...)` usado tanto en gameplay real como en la **vista previa en vivo** dentro de `Settings → Text Box Style`.
  - Verificado: `build/EBOOT.PBP` (`6.3 MB`, 0 warnings), host Linux (0 warnings) y 5 capturas en vivo (`Settings`, `Match Theme 85% Normal`, `Sakura Rose 45% Normal`, `Hydrangea 45% Large`, `Black Ribbon 65% Compact`).
- **Opciones originales de *Yosuga no Sora* (`v0.6.0`, 2026-12-21)**:
  - `src/fonts_embedded.h` + `src/soft_ui.hpp` / `src/soft_ui.cpp`: 4 fuentes libres embebidas (`Open Sans`, `Vera Serif`, `Open Sans Light`, `Open Sans Italic`, `493 KB` sin comprimir).
  - `src/theme.hpp` / `src/theme.cpp` + `src/vn_engine.hpp` / `src/vn_engine.cpp` + `src/main.cpp`:
    - **`Screen Effects`** (`On/Off`): activa o desactiva fundidos de BG/CG, entrada de sprites y `@Flash`.
    - **`Effects Speed`** (slider `Slow` ↔ `Fast`, 5 pasos `1.85×` → `0.42×`).
    - **`Text Box Opacity`** (slider `Light` ↔ `Dark`, `25%` → `100%`).
    - **`Text Display Speed`** (slider `Slow` ↔ `Fast`, revela texto letra por letra; `X` completa la línea al instante).
    - **`Auto Mode Speed`** (slider `Off` ↔ `Fast`, avance automático real activable con **`START`** durante el juego, con indicador `Auto`).
    - **`Display Font`**: selector entre `Open Sans`, `Vera Serif`, `Soft Light` y `Soft Italic`.
    - **`Color Text`** (`On/Off`): tiñe sutilmente el nombre y diálogo por personaje (Sora, Nao, Akira, Kazuha, Motoka, Ryouhei, Yahiro).
    - **`Box Color`** (7 paletas) y **`Box Size`** (`Compact`, `Normal`, `Large`) + **`Text Sample`** en vivo.
    - Todo se guarda automáticamente en `data/ui.cfg`.
  - Verificado: `build/EBOOT.PBP` (`6.6 MB`, 0 warnings), host Linux (0 warnings), `PPSSPPHeadless` limpio y 3 capturas (`v6_01`, `v6_02`, `v6_03`).
- **Menú de Controles remapeables (`v0.7.0`, 2026-12-21)**:
  - `src/theme.hpp` / `src/theme.cpp` + `src/main.cpp`: añadido `ControlsPrefs` (guardado en `data/ui.cfg`) y submenú **`Settings → Controls`**:
    - Remapeo por acción (`Confirm / Advance`, `Cancel / Back`, `Hide Text Box`, `Backlog (Log)`, `Auto Mode`) entre `Cross (X)`, `Circle (O)`, `Triangle`, `Square`, `L Trigger`, `R Trigger`, `Start` y `Select`.
    - Intercambio automático de seguridad para que `Confirm` y `Cancel` nunca queden en el mismo botón.
    - Opción `Swap L / R Scene Skip`, preset rápido **`Western (X / O)` ↔ `Japan (O / X)`** y botón **`Reset Defaults`**.
    - Los controles elegidos funcionan dinámicamente en **todo** el launcher y gameplay.
  - Verificado: `build/EBOOT.PBP` (`6.6 MB`, 0 warnings), host Linux (0 warnings) y capturas `v7_01_settings.png` y `v7_02_controls.png`.
- **Menú de Pausa y Guardado / Carga de 6 slots (`v0.8.0`, 2026-12-21)**:
  - `src/vn_engine.hpp` / `src/vn_engine.cpp` + `src/main.cpp`:
    - **36 slots manuales** en 6 páginas × 6 (`data/save_1.dat`..`data/save_36.dat`, `L`/`R` o `Q`/`E` para cambiar de página) además del auto-guardado `data/save.dat`.
    - Cada slot guarda escenario, `pc`, banderas de ruta (`F <id>`), fecha/hora real (`YYYY-MM-DD HH:MM`), personaje y extracto de la línea.
    - **Menú de Pausa en juego** (al pulsar `Back`/`O`/`Esc`): `Resume`, `Save Game`, `Load Game`, `Backlog (Log)`, `Title Screen`.
    - Botón **`Load Game`** añadido en la pantalla de inicio y aviso visual (`Saved to Slot N!` / `Deleted Slot N`) en la cuadrícula 2×3.
    - Borrado de slot con **`Cuadrado`** (`S` en PC).
  - Verificado: `build/EBOOT.PBP` (`6.6 MB`, 0 warnings), binario Linux `/mnt/BIG_GAMES/YosugaNoSoraPSP-work/bin/LuminousRabbit` (0 warnings) y capturas `v8_01_home.png`, `v8_02_pause.png` y `v8_03_save_grid.png`.
- **Suite de 13 funciones modernas de VN (`v0.9.0`, 2026-12-21)**:
  - `tools/kag_compile.py`: añadidos `OP_ENV_SE` (`103`), `OP_STOP_ENV_SE` (`110`), `OP_MOVE` (`105`), `OP_LEAVE` (`18`), `OP_CAMERA` (`69`) y `OP_TONE` (`38`); recompilados los 306 escenarios `.lrvn` (`96,659` instrucciones).
  - `tools/build_psp_data.py`: bandera opcional `--include-voices` para extraer y convertir `voice.xp3` (`~908 MB`) a `data/voice/<id>.ogg`.
  - `tools/convert_movies.py`: nuevo extractor/conversor con `ffmpeg` (`parts.xp3` → `data/movies/<name>/{frames/%05d.jpg, audio.ogg, meta.txt}`). Verificado con `sphere.mpg` (`75` frames @ `15 fps`).
  - `src/theme.hpp` / `src/theme.cpp`: persistencia en `data/ui.cfg` para `skip_read_only`, `vol_master`, `vol_bgm`, `vol_sfx` y `vol_voice`.
  - `src/vn_engine.hpp` / `src/vn_engine.cpp` + `src/main.cpp`:
    1. **Mezclador de volumen independiente**: `Master`, `BGM`, `SFX` y `Voice` (`0–100%`) en `Settings → VN & Text Box Options`.
    2. **Skip Mode**: avance rápido (`Derecha` en juego o `Pause → Skip Mode`) con opción **`Skip Read Only`** que se detiene en elecciones y líneas no leídas (`data/read.dat`).
    3. **Quick Save / Quick Load**: `SELECT` en juego (`Q.Save`) y botones en `Pause` (`data/quicksave.dat`).
    4. **Rollback**: retrocede hasta 32 pasos restaurando fondo, sprites, BGM, ambiente, tono y banderas (`Izquierda` en juego).
    5. **Backlog interactivo**: filas seleccionables (`Arriba`/`Abajo`) donde `Confirm` salta al snapshot o repite la voz de esa línea.
    6. **Tiempo jugado + `%` leído**: visible en `Pause`, `Stats` y cada slot de guardado (`data/global.dat` + `data/read.dat`).
    7. **Soporte de voces (`voice.xp3`)**: reproducción automática por línea (`ch1`) + repetición con `Arriba` en juego.
    8. **Ambiente en bucle (`@PlayEnvSe`/`@StopEnvSe`) y efectos (`@Move`, `@Leave`, `@MoveCamera`, `@Tone`)**.
    9. **Reproductor de videos (`Screen::MoviePlayer`)**: reproducción MJPEG + OGG sincronizada lanzable desde **`Museum → History`**.
    10. **Miniaturas en los 36 slots de guardado** (con caché ligera de texturas) + tiempo jugado en cada slot.
    11. **Galería desbloqueable (`All CG / Unlocked` con `Triángulo` + contador) y Diagrama de Rutas (`Flowchart`)** saltable (`Common → Sora/Nao/Akira/Kazuha/Motoka → Epilogue`), accesible desde `Pause`, `Museum` (`START`) y `Scripts`.
    12. **Barra de acciones rápidas** discreta bajo el cuadro de diálogo (`QS  QL  Back  Auto  Skip  Log  Voice  Pause`).
    13. **`Settings` desde el Menú de Pausa** regresando a `Pause` al salir.
  - Verificado: `build/EBOOT.PBP` (`6.6 MB`, 0 warnings), binario Linux `/mnt/BIG_GAMES/YosugaNoSoraPSP-work/bin/LuminousRabbit` (0 warnings), `PPSSPPHeadless` limpio y 8 capturas (`v9_01`–`v9_08`) revisadas.
  - **Auditoría de voces (`voice.xp3`)**: verificado **17,468 / 17,468** referencias de `@Talk voice=` coincidentes (0 faltantes). Extraídas las **17,555 voces** (`944 MB`, Ogg Vorbis `44.1 kHz` mono `96 kbps`) a `/mnt/BIG_GAMES/YosugaNoSoraPSP-work/psp_data/voice/` y confirmada decodificación/reproducción con `SDL2_mixer`. Corregido el orden en `OP_TEXT` (frenar `skip_mode` antes de llamar a `play_voice` y detener `kChVoice` al pasar a una línea sin voz).
  - **Opening completo (`yosuga.mpg`)**: convertido a `/mnt/BIG_GAMES/YosugaNoSoraPSP-work/psp_data/movies/yosuga/` (`1,892` frames @ `15 fps`, `2:06`, `29 MB` totales incluyendo `audio.ogg`).
  - **Logo dibujado a mano de `nikita-crt`** integrado en todo el proyecto: recorte limpio transparente + sutil halo luminoso tipo pegatina en `docs/assets/luminous-rabbit.png`, `assets/logo_120.png`, `src/logo_data.h` (`120×120` ABGR8888), `assets/ICON0.PNG` (`144×80`) y `assets/PIC1.PNG` (`480×272`).
  - **Release `v1.0.0` (2026-12-22)**: versión bumped a `1.0.0`, logo oficial dibujado a mano por `nikita-crt`, todas las 17,555 voces verificadas, opening completo convertido (`yosuga.mpg`), instalador gráfico Windows (`LuminousRabbitSetup.exe`), `LuminousRabbit.exe` nativo y `EBOOT.PBP` publicados vía GitHub Actions (cero archivos con copyright).
