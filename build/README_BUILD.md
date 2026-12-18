# DeckRAM32 Keeper — native AppImage build

A single double-click app. No terminal, no local web server, no `pip install`,
no internet at runtime (a connection is only used to download BIOS images). The
UI is a native Qt (PySide6) window; the APCB read/parse tool (`SD-APCB-Tool`,
MIT) is bundled inside.

## What's here

- `../app/deckram32.py` — the application (native edition, v3).
- `assemble.sh` — builds `DeckRAM32.AppDir`: a relocatable CPython + PySide6 +
  the vendored read tool, plus `AppRun`, `.desktop`, and icon.
- `package.sh` — wraps the AppDir into `DeckRAM32_Keeper-x86_64.AppImage` and a
  `DeckRAM32_Keeper-x86_64.tar.gz` (the tarball preserves the +x bit so users
  don't have to `chmod` after download). Attach **both** to the release.
- `build.sh` — runs assemble → headless self-test → package.
- `make_icon.py` — generates the app icon.
- `DeckRAM32_Keeper-x86_64.AppImage` — the built app.
- `DeckRAM32_Keeper-x86_64.tar.gz` — the same AppImage, already executable.

## Rebuild

```bash
./build.sh
```

Requires: a Linux x86_64 host with Python 3, `pip`, `curl`, and (for the
self-test) `xvfb-run`. The vendored tool is expected at `../vendor/SD-APCB-Tool`.

## Portability note (important)

The AppImage bundles the **build host's** CPython. A glibc binary runs on the
same or a **newer** glibc, never an older one, so the host's glibc is the floor.
This build targets **SteamOS 3.9.8 (glibc ~2.41)**; build on a host with glibc
≤ 2.41 (an older base is safer and widens compatibility). PySide6 ships as
manylinux_2_34 wheels (glibc ≥ 2.34), well within range.

## The one unavoidable prompt

Reading and writing the SPI flash needs root, so a graphical **polkit password
dialog** appears before the backup and the flash. That is not a terminal.

## How the flash works

The app flashes only genuine Insyde **QA-signed** images. It elevates once and
runs `h2offt <image>.fd -all`; the firmware verifies the image against its
built-in QA certificate, so there is no re-signing and no NVRAM injection. (The
old self-signed / CVE-2025-4275 path, which staged a re-sign helper to
`~/DeckRAM32/priv`, was removed in 3.5.0 — it never applied on real hardware.)

## Safety gates (all preserved from the original)

Verified backup (size floor + sha256), pre-flight hard-blocks (LCD model, backup,
h2offt, AC/battery, disk), typed **FLASH** confirmation, OLED refusal,
QA-signature requirement, check-only guardian, one job at a time.

BIOS flashing can brick the device. Keep a CH341A programmer and your backup safe.
