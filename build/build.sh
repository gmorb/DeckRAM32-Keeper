#!/usr/bin/env bash
# One-shot: assemble the AppDir, self-test it headless, then package the AppImage.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"

bash "$HERE/assemble.sh"

echo "== headless self-test =="
if command -v xvfb-run >/dev/null; then
    QT_QPA_PLATFORM=offscreen xvfb-run -a "$HERE/DeckRAM32.AppDir/AppRun" --self-test
else
    QT_QPA_PLATFORM=offscreen "$HERE/DeckRAM32.AppDir/AppRun" --self-test
fi

bash "$HERE/package.sh"
echo "DONE."
