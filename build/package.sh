#!/usr/bin/env bash
# Stage 2: turn the assembled AppDir into a single AppImage.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE"

[ -d DeckRAM32.AppDir ] || { echo "Run ./assemble.sh first."; exit 1; }

# Fetch the packaging tools once (pinned to the AppImage project's continuous builds).
[ -f appimagetool ]   || curl -sSL -o appimagetool   "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage"
[ -f runtime-x86_64 ] || curl -sSL -o runtime-x86_64 "https://github.com/AppImage/type2-runtime/releases/download/continuous/runtime-x86_64"
chmod +x appimagetool runtime-x86_64

# APPIMAGE_EXTRACT_AND_RUN lets appimagetool work without FUSE (e.g. in a container).
# --runtime-file uses the runtime we fetched instead of downloading one.
ARCH=x86_64 APPIMAGE_EXTRACT_AND_RUN=1 ./appimagetool \
    --runtime-file runtime-x86_64 \
    DeckRAM32.AppDir DeckRAM32_Keeper-x86_64.AppImage

echo "Built: $(ls -lh DeckRAM32_Keeper-x86_64.AppImage | awk '{print $5, $9}')"
