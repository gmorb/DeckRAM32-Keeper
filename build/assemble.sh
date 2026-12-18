#!/usr/bin/env bash
# Stage 1: assemble the AppDir (interpreter + PySide6 + tools).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
APPDIR="$HERE/DeckRAM32.AppDir"
PYVER=3.13
PYBIN="$(command -v python$PYVER || command -v python3)"
STDLIB="$($PYBIN -c 'import sysconfig;print(sysconfig.get_path("stdlib"))')"
LIBDIR="$($PYBIN -c 'import sysconfig;print(sysconfig.get_config_var("LIBDIR"))')"
LDLIB="$($PYBIN -c 'import sysconfig;print(sysconfig.get_config_var("LDLIBRARY"))')"

echo "== clean =="
rm -rf "$APPDIR"
mkdir -p "$APPDIR/usr/bin" "$APPDIR/usr/lib" "$APPDIR/opt"

echo "== copy interpreter =="
cp "$PYBIN" "$APPDIR/usr/bin/python$PYVER"
ln -sf "python$PYVER" "$APPDIR/usr/bin/python3"
# libpython
cp -a "$LIBDIR/$LDLIB"* "$APPDIR/usr/lib/" 2>/dev/null || true
cp -a "$LIBDIR"/libpython${PYVER}.so* "$APPDIR/usr/lib/" 2>/dev/null || true

echo "== copy stdlib (pruned; exclude the host's site-packages) =="
mkdir -p "$APPDIR/usr/lib/python$PYVER"
# tar-pipe so we can exclude the host's heavy site-packages and test trees
( cd "$STDLIB" && tar cf - \
    --exclude=site-packages --exclude=dist-packages --exclude='__pycache__' \
    --exclude=test --exclude=tests --exclude=idlelib --exclude=tkinter \
    --exclude=turtledemo --exclude=lib2to3 --exclude=ensurepip \
    --exclude='config-*' . ) | ( cd "$APPDIR/usr/lib/python$PYVER" && tar xf - )
mkdir -p "$APPDIR/usr/lib/python$PYVER/site-packages"

echo "== pip install PySide6-Essentials into the bundle =="
# cryptography is used to sign patched images for the self-signed SecureFlash path.
"$PYBIN" -m pip install --quiet --no-cache-dir \
    --target "$APPDIR/usr/lib/python$PYVER/site-packages" \
    PySide6-Essentials vdf py7zr cryptography

echo "== prune unused Qt modules to cut size =="
SP="$APPDIR/usr/lib/python$PYVER/site-packages"
QTLIB="$SP/PySide6/Qt/lib"
QTPLUG="$SP/PySide6/Qt/plugins"
# PySide6 python bindings we don't use
( cd "$SP/PySide6" 2>/dev/null && rm -f \
    QtQml*.so QtQuick*.so Qt3D*.so QtCharts*.so QtDataVisualization*.so \
    QtMultimedia*.so QtMultimediaWidgets*.so QtTest*.so QtDesigner*.so \
    QtHelp*.so QtOpenGLWidgets*.so QtPdf*.so QtPdfWidgets*.so QtSql*.so \
    QtSpatialAudio*.so QtSvgWidgets*.so QtNetworkAuth*.so QtSensors*.so \
    QtSerialPort*.so QtWebSockets*.so QtWebChannel*.so QtBluetooth*.so \
    QtNfc*.so QtPositioning*.so QtRemoteObjects*.so QtScxml*.so \
    QtStateMachine*.so QtTextToSpeech*.so QtUiTools*.so QtConcurrent*.so \
    QtHttpServer*.so QtGraphs*.so QtLocation*.so || true )
# matching Qt shared libs
( cd "$QTLIB" 2>/dev/null && rm -f \
    libQt6Qml*.so* libQt6Quick*.so* libQt63D*.so* libQt6Charts*.so* \
    libQt6DataVisualization*.so* libQt6Multimedia*.so* libQt6Test*.so* \
    libQt6Designer*.so* libQt6Help*.so* libQt6Pdf*.so* libQt6Sql*.so* \
    libQt6SpatialAudio*.so* libQt6Bluetooth*.so* libQt6Nfc*.so* \
    libQt6Positioning*.so* libQt6RemoteObjects*.so* libQt6Scxml*.so* \
    libQt6StateMachine*.so* libQt6TextToSpeech*.so* libQt6Sensors*.so* \
    libQt6SerialPort*.so* libQt6WebSockets*.so* libQt6WebChannel*.so* \
    libQt6Quick3D*.so* libQt6Graphs*.so* libQt6Location*.so* \
    libQt6HttpServer*.so* libQt6NetworkAuth*.so* || true )
# plugin dirs we don't use (keep platforms, platformthemes, imageformats,
# iconengines, wayland-*, xcbglintegrations, platforminputcontexts)
( cd "$QTPLUG" 2>/dev/null && rm -rf \
    sqldrivers multimedia assetimporters sceneparsers \
    designer position texttospeech webview || true )

echo "== vendor the SD-APCB-Tool (no .git, no screenshot) =="
# Only sd_apcb_tool.py is used now, and only for READING images (APCB/SPD parse,
# QA-signature + 32GB detection). secureflash_resign.py belonged to the removed
# self-signed path and is no longer bundled.
rm -rf "$APPDIR/opt/SD-APCB-Tool"
mkdir -p "$APPDIR/opt/SD-APCB-Tool"
cp "$HERE/../vendor/SD-APCB-Tool/sd_apcb_tool.py" \
   "$HERE/../vendor/SD-APCB-Tool/secureflash_resign.py" \
   "$HERE/../vendor/SD-APCB-Tool/selfsign_cert.der" \
   "$HERE/../vendor/SD-APCB-Tool/selfsign_key.pem" \
   "$HERE/../vendor/SD-APCB-Tool/sfapp.efi" \
   "$HERE/../vendor/SD-APCB-Tool/LICENSE" \
   "$APPDIR/opt/SD-APCB-Tool/"

echo "== patch upstream tool: add missing stdlib imports (datetime, hashlib) =="
# sd_apcb_tool.py v2.0.0 uses datetime.* and hashlib.* on the h2offt signing
# path but never imports them (upstream bug -> NameError during signing). Add
# them idempotently so re-cloning the tool stays safe.
python3 - "$APPDIR/opt/SD-APCB-Tool/sd_apcb_tool.py" <<'PY'
import re, sys
p = sys.argv[1]
s = open(p, encoding="utf-8").read()
need = [m for m in ("datetime", "hashlib")
        if not re.search(r"(?m)^\s*import %s\b" % m, s)]
if need:
    marker = "import shutil\n"
    i = s.index(marker) + len(marker)
    s = s[:i] + "".join("import %s\n" % m for m in need) + s[i:]
    open(p, "w", encoding="utf-8").write(s)
    print("  patched: added", ", ".join(need))
else:
    print("  already patched")
PY

echo "== app =="
cp "$HERE/../app/deckram32.py" "$APPDIR/opt/deckram32.py"

echo "== steam library artwork (capsule, hero, logo, header, icon) =="
"$PYBIN" "$HERE/make_art.py" "$APPDIR/art"
# tab/menu icon = the branded art icon
cp "$APPDIR/art/icon.png" "$APPDIR/deckram32.png"
cp "$APPDIR/art/icon.png" "$APPDIR/.DirIcon"

echo "== .desktop =="
cat > "$APPDIR/deckram32-keeper.desktop" <<'DESK'
[Desktop Entry]
Type=Application
Name=DeckRAM32 Keeper
GenericName=Steam Deck 32GB RAM mod keeper
Comment=Back up, patch and keep the 32GB RAM mod alive on Steam Deck LCD
Exec=deckram32
Icon=deckram32
Terminal=false
StartupWMClass=DeckRAM32
Categories=Utility;System;Settings;
Keywords=bios;ram;32gb;steamdeck;flash;
DESK

echo "== collect license texts into the AppImage =="
# The AppImage redistributes PySide6 (LGPL-3.0), py7zr & friends (LGPL-2.1+) and
# several MIT/BSD libs. Carry every bundled package's own license text plus this
# project's LICENSE/NOTICE inside the artifact so the notices travel with it.
LICDIR="$APPDIR/usr/share/licenses"
SP_LIC="$APPDIR/usr/lib/python$PYVER/site-packages"
mkdir -p "$LICDIR"
cp "$HERE/../LICENSE" "$LICDIR/DeckRAM32-Keeper-LICENSE.txt" 2>/dev/null || true
cp "$HERE/../NOTICE.md" "$LICDIR/" 2>/dev/null || true
cp "$HERE/../vendor/SD-APCB-Tool/LICENSE" "$LICDIR/SD-APCB-Tool-LICENSE.txt" 2>/dev/null || true
# Canonical copyleft texts for the LGPL libraries (PySide6 wheels don't embed them)
cp "$HERE"/../licenses/*.txt "$LICDIR/" 2>/dev/null || true
for di in "$SP_LIC"/*.dist-info; do
    [ -d "$di" ] || continue
    pkg="$(basename "$di")"; pkg="${pkg%.dist-info}"
    # Only create the per-package dir when it actually has a license text, so no
    # empty dirs are left behind (and no rmdir cleanup is needed).
    while IFS= read -r f; do
        mkdir -p "$LICDIR/$pkg"
        cp "$f" "$LICDIR/$pkg/" 2>/dev/null || true
    done < <(find "$di" -maxdepth 2 -type f \
                 \( -iname 'LICENSE*' -o -iname 'COPYING*' -o -iname 'NOTICE*' \) 2>/dev/null)
done
echo "   licenses -> usr/share/licenses/ ($(find "$LICDIR" -type f | wc -l) files)"

echo "== AppRun =="
cat > "$APPDIR/AppRun" <<'RUN'
#!/bin/bash
HERE="$(dirname "$(readlink -f "${0}")")"
export APPDIR="$HERE"
PYVER=3.13
SP="$HERE/usr/lib/python$PYVER/site-packages"
export PYTHONHOME="$HERE/usr"
export PYTHONPATH="$SP"
export PYTHONDONTWRITEBYTECODE=1
export LD_LIBRARY_PATH="$HERE/usr/lib:$SP/PySide6/Qt/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export QT_QPA_PLATFORM_PLUGIN_PATH="$SP/PySide6/Qt/plugins/platforms"
export QT_PLUGIN_PATH="$SP/PySide6/Qt/plugins"
exec "$HERE/usr/bin/python$PYVER" "$HERE/opt/deckram32.py" "$@"
RUN
chmod +x "$APPDIR/AppRun"

echo "== size =="
du -sh "$APPDIR"
echo "ASSEMBLE DONE"
