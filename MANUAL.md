# DeckRAM32 Keeper — User Manual

## Overview

DeckRAM32 Keeper is a desktop utility for the **Steam Deck LCD** with the
**32 GB RAM hardware modification** fitted. Swapping the memory chips is only
half the job: the Deck's BIOS carries a memory configuration table (APCB) that
describes the stock 16 GB modules, and every SteamOS BIOS update rewrites that
table — so the Deck boots back at 16 GB until the configuration is restored.

This app restores it the safe way. It does not reimplement firmware flashing; it
drives `h2offt`, the flash tool SteamOS already ships, and only ever applies a
**genuine, signed** 32 GB BIOS image that the Deck's firmware verifies for
itself. Around that it adds the parts a careful person would do by hand: a
verified backup, a catalogue of known-good images, pre-flight safety checks, and
a typed confirmation before anything is written.

> **This tool writes firmware. A mistake can brick the device.** Read
> *Before you begin* and keep a backup off the Deck before you flash anything.

---

## Before you begin

**Which Steam Decks this covers**

Both the **Steam Deck LCD** and the **Steam Deck OLED** are supported. They use
different hardware, memory layouts and BIOS families, and an image for one model
is not usable on the other. The app reads the BIOS family from the installed
BIOS, filters the download list to your model, and refuses to flash the wrong one.

| Model | Board / BIOS | Supported? |
|---|---|---|
| Steam Deck LCD — 64 GB (eMMC) | Jupiter · F7A | **Yes** |
| Steam Deck LCD — 256 GB (NVMe) | Jupiter · F7A | **Yes** |
| Steam Deck LCD — 512 GB (NVMe) | Jupiter · F7A | **Yes** |
| Steam Deck OLED — 512 GB / 1 TB | Galileo · F7G | **Yes** (F7G0114 32GB image) |

**You also need**

- 32 GB of RAM physically installed in a supported Deck.
- **SteamOS** (the app uses its built-in `h2offt`).
- The Deck on **AC power** — flashing on battery is refused.
- A few hundred MB free for the backup and the downloaded image.

**The one rule**

Make a backup, and copy it off the Deck, *before* your first flash. With a CH341A
SPI programmer and a clip, that backup is what turns a bricked Deck back into a
working one. Without it, a failed flash can mean a board swap. The app walks you
through the backup, but keeping the copy somewhere safe is on you.

---

## Installing and launching

1. Copy `DeckRAM32_Keeper-<version>-x86_64.AppImage` onto the Deck.
2. Make it executable — **no terminal required.** In Desktop Mode, right-click
   the file in the file manager, choose **Properties → Permissions**, tick **Is
   executable** (sometimes labelled "Allow executing file as program"), and click
   **OK**. Then double-click the file to launch it.

Prefer the terminal? `chmod` does the same thing, then run it:

```sh
chmod +x DeckRAM32_Keeper-3.5.0-x86_64.AppImage
./DeckRAM32_Keeper-3.5.0-x86_64.AppImage
```

If FUSE is unavailable, launch with `--appimage-extract-and-run`. To use the app
from Game Mode, run the **Add to app menu + Steam** step once — it installs a
launcher and artwork so the app appears in your library.

---

## The main window

| Element | What it tells you |
|---|---|
| **Big number** | Installed RAM. ~16 GB means the mod is inactive; ~31 GB (shown as `30xxx MB`) means it is active. |
| **Hero button** | The primary action. Reads **Get a 32GB BIOS** when nothing is staged, and **Flash ready — review and apply** once an image is prepared. |
| **Facts row** | BIOS auto-update block state, backup presence, and power state at a glance. |
| **Manual steps** | Every individual operation, described below. |
| **Activity** | A running log of exactly what the app does, including the commands it runs. |

The intended path is top to bottom: **back up → get an image → flash → verify.**
Nothing is ever written without you typing `FLASH` first.

---

## Core workflow

### 1 · Back up the BIOS

Press **Back up BIOS** and enter your password at the system prompt. The app runs

```sh
h2offt ~/BIOS_Backup/bios-backup-<BIOS>-<timestamp>.bin -O
```

and writes a `.sha256` checksum beside the dump. **Copy the backup off the Deck
now.** This is your only recovery image if a flash goes wrong.

### 2 · Get a 32 GB image

Press **Get a 32GB BIOS** (or **Download 32GB BIOS**). A dialog lists known
signed 32 GB images by maintainer.

1. Choose a maintainer, or leave it on **All maintainers**.
2. Pick an image. Each entry shows its BIOS version and screen type. A
   `[cached]` tag means the file is already downloaded and its checksum matched;
   `[unverified]` means it was discovered by scraping and has no known checksum.
3. Press **Download & use**. The app downloads, verifies the checksum, extracts
   the archive if needed, inspects the image, and stages it.

Already have a signed `.fd`? Use **Flash a provided .fd** instead. Either way,
the app accepts **only images carrying the Insyde QA signature** — the firmware
checks that signature itself at flash time, which is what makes the operation
safe.

> **Match the screen.** Images labelled **DeckHD** or **DeckSight** are built for
> those replacement screens. On a stock panel, pick a `stock` entry.

### 3 · Flash

With an image staged, press the hero button to open the confirmation dialog.

1. Review the checklist — model, backup, power.
2. Type **`FLASH`** in the box.
3. Press **Flash now**.

The app clears any stale SecureFlash state, runs `h2offt <image>.fd -all`, and
the Deck reboots. The firmware verifies the signature and shows a progress bar as
it writes.

> **Do not interrupt a flash or cut the power.** Let it finish and reboot on its
> own.

### 4 · Verify

The first boot after a flash retrains memory and can sit on the boot logo for a
minute or two — this is normal. Once it is up, reopen the app: the big number
should read about 31 GB. For certainty, run **Verify live BIOS** (below).

---

## Tools in detail

### Verify live BIOS

Dumps the *running* SPI flash and reads the APCB memory table straight out of it
— the definitive answer to "did the flash actually take?" It reports the SPD
slots present in the live flash (the two bytes that mark a 32 GB-capable module
are `B5/0A`), how many of those slots are patched, and whether the app's `32GB`
version tag is present. If the live flash is still stock, the image never
applied; if it is patched but RAM is 16 GB, memory training fell back.

### Pre-flight check

Runs the same hard checks the flash uses — model, backup size, power, disk space
— without flashing. A quick way to confirm you are ready.

### Block / Unblock updates

**Block updates** masks the SteamOS BIOS-update service and writes
`/foxnet/bios/INHIBIT`, so a later system update will not quietly overwrite your
32 GB BIOS. SteamOS itself keeps updating normally. **Unblock updates** reverses
both changes.

### Guardian

Installs a lightweight user service that checks your RAM at login and notifies
you if it has dropped to 16 GB. It only ever *alerts* — it never flashes anything
on its own.

### Add to app menu + Steam

Adds a Desktop-Mode menu entry and, when Steam is closed, a Steam library
shortcut with artwork — so you can reach the app from Game Mode.

---

## When a SteamOS update resets you to 16 GB

A system update can ship a new stock BIOS and wipe the 32 GB configuration. The
app will show **Needs re-flash**.

1. Press **Get a 32GB BIOS** and download an image for the new BIOS version if
   one is available, or re-use a known-good older image — a downgrade is fine.
2. Flash it exactly as in the core workflow.

To avoid the surprise, run **Block updates** after a successful flash.

---

## Safety and recovery

- A flash writes firmware; interrupting it can brick the Deck. Keep it on AC
  power and let it complete.
- Keep your backup **off** the device. If the Deck will not boot after a flash, a
  CH341A programmer plus that backup is the recovery path.
- Never flash an image built for a replacement screen onto a stock panel, or vice
  versa.
- The app refuses to flash without a verified backup, on battery, with an image
  for the other model, or with an image that is not QA-signed. These refusals are
  deliberate.

---

## Files and folders

| Path | Purpose |
|---|---|
| `~/DeckRAM32/` | Working directory: staged image, last-flash record |
| `~/DeckRAM32/cache/` | Downloaded images and the image catalogue (`catalog.json`) |
| `~/DeckRAM32/last_flash.json` | Details of the most recent flash attempt |
| `~/DeckRAM32/live_dump.bin` | Latest live-flash dump from *Verify live BIOS* |
| `~/BIOS_Backup/` | BIOS backups and their `.sha256` sidecars |
| `/foxnet/bios/INHIBIT` | Present while BIOS updates are blocked |

---

## Troubleshooting

**The password prompt never appears in Game Mode.**
Use Desktop Mode, or let the app start the KDE polkit agent (it attempts this
automatically).

**"This image is NOT QA-signed."**
The file is a self-signed build. Use the **Self-signed 32GB flash** step to
patch, sign and flash the installed stock BIOS with the bundled key, or
download a QA-signed image instead.

**The flash ran but RAM is still 16 GB.**
Run **Verify live BIOS**. If the live flash is stock, the image did not apply; if
it is patched, memory training fell back to 16 GB. Either way, flash a known-good
QA-signed image again.

**The Deck sits at the boot logo after a flash.**
Give it a few minutes first — that is memory training. If it does not return,
hold **Power** for about 15 seconds to force off, then power on. In that case the
Deck boots the previous firmware and nothing is lost.

---

*DeckRAM32 Keeper orchestrates `h2offt` (SteamOS) and the vendored SD-APCB-Tool.
It flashes only genuine Insyde QA-signed images. Use at your own risk — keep a
CH341A programmer and your backup within reach.*
