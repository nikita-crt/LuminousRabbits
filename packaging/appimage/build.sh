#!/usr/bin/env bash
set -euo pipefail

# Builds LuminousRabbitSetup-x86_64.AppImage — the full Linux GUI Installer
# (1:1 with Windows LuminousRabbitSetup.exe) PLUS the bundled LuminousRabbit PC player!
# Contains ZERO copyrighted game assets; players supply their own legal PC copy.
#
# Usage: packaging/appimage/build.sh [OUT_DIR]

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
OUT_DIR="${1:-$ROOT/dist_linux}"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

APPDIR="$WORK/AppDir"
PLAYER_DIR="$APPDIR/usr/bin/pc_bin"
PLAYER_BIN="$PLAYER_DIR/LuminousRabbit"
PLAYER_LIBDIR="$APPDIR/usr/lib/player"
SETUP_STAGE="$WORK/pyinstaller"
mkdir -p "$PLAYER_DIR" "$PLAYER_LIBDIR" "$APPDIR/usr/lib" "$OUT_DIR"

echo "==> 1/4 Compiling Linux tlg2png..."
CC="${CC:-gcc}"
"$CC" -O3 -Wall -Wextra "$ROOT/tools/tlg2png.c" -lpng -lz -o "$WORK/tlg2png"
strip --strip-unneeded "$WORK/tlg2png" || true

echo "==> 2/4 Compiling Linux LuminousRabbit player..."
CXX="${CXX:-g++}"
read -r -a SDL_CFLAGS <<< "$(pkg-config --cflags sdl2 SDL2_ttf SDL2_image SDL2_mixer vorbisfile)"
read -r -a SDL_LIBS <<< "$(pkg-config --libs sdl2 SDL2_ttf SDL2_image SDL2_mixer vorbisfile)"

"$CXX" -std=c++17 -O2 -Wall -Wextra \
  "$ROOT/src/main.cpp" \
  "$ROOT/src/museum.cpp" \
  "$ROOT/src/music_player.cpp" \
  "$ROOT/src/pak_archive.cpp" \
  "$ROOT/src/soft_ui.cpp" \
  "$ROOT/src/theme.cpp" \
  "$ROOT/src/vn_engine.cpp" \
  "${SDL_CFLAGS[@]}" "${SDL_LIBS[@]}" -lz \
  -o "$PLAYER_BIN"
strip --strip-unneeded "$PLAYER_BIN" || true

# Exclude host core runtime, GPU/display drivers, and audio server libraries so
# the AppImage works across Ubuntu, Fedora, Arch, SteamOS, etc.
should_exclude() {
  local name
  name="$(basename "$1")"
  case "$name" in
    linux-vdso.so*|ld-linux*.so*) return 0 ;;
    libc.so.*|libm.so.*|libpthread.so.*|libdl.so.*|librt.so.*|libresolv.so.*|libutil.so.*) return 0 ;;
    libstdc++.so.*|libgcc_s.so.*) return 0 ;;
    libz.so.*|libexpat.so.*|libuuid.so.*|libmount.so.*|libblkid.so.*|libselinux.so.*) return 0 ;;
    libGL*.so*|libEGL*.so*|libGLES*.so*|libOpenGL.so.*|libGLdispatch.so.*|libGLX*.so*) return 0 ;;
    libdrm*.so*|libgbm.so.*|libvulkan.so.*|libcuda*.so*|libnvidia*.so*) return 0 ;;
    libX11*.so*|libXau.so.*|libXdmcp.so.*|libXext.so.*|libXfixes.so.*|libXi.so.*|libXrandr.so.*|libXrender.so.*|libXcursor.so.*|libXss.so.*|libXinerama.so.*|libxcb*.so*) return 0 ;;
    libwayland-*.so*|libxkbcommon*.so*|libdecor*.so*) return 0 ;;
    libasound.so.*|libpulse*.so*|libpipewire*.so*|libjack*.so*|libsndio.so.*) return 0 ;;
    libdbus-1.so.*|libsystemd.so.*|libudev.so.*|libcap.so.*|libgcrypt.so.*|libgpg-error.so.*|liblz4.so.*|liblzma.so.*|libzstd.so.*) return 0 ;;
    libfontconfig.so.*|libfribidi.so.*|libgmp.so.*|libnettle.so.*|libhogweed.so.*|libgnutls.so.*|libp11-kit.so.*|libtasn1.so.*|libffi.so.*|libcom_err.so.*|libkrb5*.so*|libk5crypto.so.*|libkeyutils.so.*) return 0 ;;
    libglib-2.0.so.*|libgobject-2.0.so.*|libgmodule-2.0.so.*|libgio-2.0.so.*|libpcre*.so*) return 0 ;;
    libasyncns.so.*|libapparmor.so.*|libwrap.so.*|libnsl.so.*|libnss_*.so*|libbsd.so.*|libmd.so.*) return 0 ;;
    libusb-*.so*|libiconv.so.*|libintl.so.*) return 0 ;;
    libtinfo.so.*|libncurses*.so*|libreadline.so.*) return 0 ;;
    *) return 1 ;;
  esac
}

echo "==> Bundling SDL2 & codec shared libraries for player..."
declare -A SEEN=()
queue=("$PLAYER_BIN")
while ((${#queue[@]} > 0)); do
  cur="${queue[0]}"
  queue=("${queue[@]:1}")
  while IFS= read -r lib; do
    [[ -z "$lib" || ! -f "$lib" ]] && continue
    base="$(basename "$lib")"
    [[ -n "${SEEN[$base]:-}" ]] && continue
    SEEN["$base"]=1
    if should_exclude "$base"; then
      continue
    fi
    cp -L "$lib" "$PLAYER_LIBDIR/$base"
    chmod u+w "$PLAYER_LIBDIR/$base"
    queue+=("$PLAYER_LIBDIR/$base")
  done < <(ldd "$cur" 2>/dev/null | awk '/=> \// {print $3}')
done
echo "    Bundled $(find "$PLAYER_LIBDIR" -maxdepth 1 -type f | wc -l) player libraries."

echo "==> 3/4 Bundling LuminousRabbitSetup GUI (PyInstaller --onedir)..."
PY="${PYTHON:-python3}"
"$PY" -m PyInstaller --noconfirm --onedir \
  --name LuminousRabbitSetup \
  --distpath "$SETUP_STAGE/dist" \
  --workpath "$SETUP_STAGE/build" \
  --specpath "$SETUP_STAGE" \
  --collect-data certifi \
  --collect-binaries imageio_ffmpeg \
  --hidden-import imageio_ffmpeg \
  --add-data "$ROOT/tools/xp3_extract.py:." \
  --add-data "$ROOT/tools/kag_compile.py:." \
  --add-data "$ROOT/tools/build_psp_data.py:." \
  --add-data "$ROOT/tools/pack_pak.py:." \
  --add-data "$ROOT/tools/pack_movie.py:." \
  --add-data "$ROOT/tools/convert_movies.py:." \
  --add-data "$ROOT/assets/logo_120.png:." \
  --add-binary "$WORK/tlg2png:." \
  "$ROOT/tools/setup_gui.py"

mv "$SETUP_STAGE/dist/LuminousRabbitSetup" "$APPDIR/usr/lib/setup"
cp "$WORK/tlg2png" "$APPDIR/usr/bin/tlg2png"
chmod +x "$APPDIR/usr/bin/tlg2png" "$APPDIR/usr/lib/setup/LuminousRabbitSetup"

cat > "$APPDIR/AppRun" <<'EOF'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
case "${1:-}" in
  --play)
    shift
    export LD_LIBRARY_PATH="$HERE/usr/lib/player${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
    exec "$HERE/usr/bin/pc_bin/LuminousRabbit" "$@"
    ;;
  --version|-v|--help|-h)
    export LD_LIBRARY_PATH="$HERE/usr/lib/player${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
    exec "$HERE/usr/bin/pc_bin/LuminousRabbit" "$@"
    ;;
  *)
    export LUMINOUS_RABBIT_APP_DIR="$HERE/usr/bin"
    if [ -z "${SSL_CERT_FILE:-}" ]; then
      for ca in /etc/ssl/certs/ca-certificates.crt /etc/pki/tls/certs/ca-bundle.crt /etc/ssl/ca-bundle.pem /etc/ssl/cert.pem; do
        if [ -f "$ca" ]; then
          export SSL_CERT_FILE="$ca"
          break
        fi
      done
    fi
    exec "$HERE/usr/lib/setup/LuminousRabbitSetup" "$@"
    ;;
esac
EOF
chmod +x "$APPDIR/AppRun"

cat > "$APPDIR/LuminousRabbitSetup.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=Luminous Rabbit Setup
Comment=Install & Update Luminous Rabbit on PSP and PC (bring your own game data)
Exec=LuminousRabbitSetup
Icon=luminousrabbit
Categories=Game;
Terminal=false
EOF

cp "$ROOT/assets/logo_120.png" "$APPDIR/luminousrabbit.png"
cp "$ROOT/assets/logo_120.png" "$APPDIR/.DirIcon"

APPIMAGETOOL="${APPIMAGETOOL:-}"
if [[ -z "$APPIMAGETOOL" ]]; then
  if command -v appimagetool >/dev/null 2>&1; then
    APPIMAGETOOL="$(command -v appimagetool)"
  else
    APPIMAGETOOL="$WORK/appimagetool"
    echo "==> Downloading appimagetool 1.9.1..."
    curl -fsSLo "$APPIMAGETOOL" \
      "https://github.com/AppImage/appimagetool/releases/download/1.9.1/appimagetool-x86_64.AppImage"
    chmod +x "$APPIMAGETOOL"
  fi
fi

OUT_APPIMAGE="$OUT_DIR/LuminousRabbitSetup-x86_64.AppImage"
echo "==> 4/4 Packaging $OUT_APPIMAGE..."
ARCH=x86_64 APPIMAGE_EXTRACT_AND_RUN=1 "$APPIMAGETOOL" "$APPDIR" "$OUT_APPIMAGE"
chmod +x "$OUT_APPIMAGE"
ls -lh "$OUT_APPIMAGE"
