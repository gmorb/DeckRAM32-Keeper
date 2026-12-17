# DeckRAM32 Keeper — native AppImage build

A single double-click app. No terminal, no local web server, no `pip install`,
no internet at runtime. The UI is a native Qt (PySide6) window; the patch tool
(`SD-APCB-Tool`, MIT) and the signing library (`cryptography`) are bundled inside.

## What's here

- `../app/deckram32.py` — the application (native edition, v3).
- `assemble.sh` — builds `DeckRAM32.AppDir`: a relocatable CPython + PySide6 +
  cryptography + the vendored tools, plus `AppRun`, `.desktop`, and icon.
- `package.sh` — wraps the AppDir into `DeckRAM32_Keeper-x86_64.AppImage`.
- `build.sh` — runs assemble → headless self-test → package.
- `make_icon.py` — generates the app icon.
- `DeckRAM32_Keeper-x86_64.AppImage` — the built app.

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
≤ 2.41 (an older base is safer and widens compatibility). PySide6 and
cryptography ship as manylinux_2_34 wheels (glibc ≥ 2.34), well within range.

## The one unavoidable prompt

Reading and writing the SPI flash needs root, so a graphical **polkit password
dialog** appears before the backup and the flash. That is not a terminal.

## How the elevated flash stays safe inside an AppImage

An AppImage mounts via FUSE, which **root cannot read**. So the app never runs
the bundled interpreter as root. Instead, before flashing it:

1. stages `secureflash_resign.py` + `cryptography` to `~/DeckRAM32/priv` (real
   disk, root-readable);
2. verifies the **system** `python3` can import that staged `cryptography`
   (as the user) — if it can't, it refuses to flash **before** touching firmware,
   never halfway through;
3. elevates once: `h2offt <patched> -all` then the system `python3` runs the
   re-sign with `PYTHONPATH` pointed at the staged library.

## Safety gates (all preserved from the original)

Verified backup (size floor + sha256), pre-flight hard-blocks (LCD model, backup,
h2offt, AC/battery, disk), typed **FLASH** confirmation, OLED refusal,
family-matched stock BIOS, check-only guardian, one job at a time.

BIOS flashing can brick the device. Keep a CH341A programmer and your backup safe.
