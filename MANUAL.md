# DeckRAM32 Keeper — User Manual

This manual covers installing and using DeckRAM32 Keeper on a Steam Deck LCD with
the 32 GB RAM hardware modification.

## 1. What you need

- A Steam Deck LCD (model 1010) with 32 GB RAM physically installed.
- SteamOS 3.x. The app uses the `h2offt` flash tool that SteamOS ships.
- A charger. Flashing on battery is refused.
- A copy of your BIOS backup, off the device (see section 4).

An OLED Deck is not supported. The app detects the model and will refuse to
flash an OLED.

## 2. Installing

1. Copy `DeckRAM32_Keeper-<version>-x86_64.AppImage` to the Deck (USB, scp, or
   download it on the Deck).
2. In Desktop Mode, make it executable:

   ```sh
   chmod +x DeckRAM32_Keeper-3.5.0-x86_64.AppImage
   ```

3. Run it:

   ```sh
   ./DeckRAM32_Keeper-3.5.0-x86_64.AppImage
   ```

If FUSE is unavailable, use `--appimage-extract-and-run`.

The app is also usable from Game Mode if added to the library. The **Add to app
menu + Steam** step in Manual steps does that and installs artwork.

## 3. The window at a glance

- **Big number** — installed RAM. 16 GB means the mod is not active. About 31 GB
  (reported as `30xxx MB` in `free -m`) means it is active.
- **Hero button** — the main action. It reads **Get a 32GB BIOS** when nothing is
  prepared, and **Flash ready - review and apply** when an image is ready.
- **Facts row** — BIOS auto-update block state, backup presence, power state.
- **Manual steps** — individual operations described below.
- **Activity** — a log of everything the app does, with the exact commands it
  runs.

## 4. First run: make a backup

Press **Back up BIOS**. Enter your password in the polkit prompt. The app runs

```
h2offt ~/BIOS_Backup/bios-backup-<BIOS>-<timestamp>.bin -O
```

and writes a `.sha256` file beside the dump. Copy the backup off the Deck.

This backup is your recovery image. With a CH341A SPI programmer and a clip it
can restore a bricked Deck. Without it, a failed flash can mean a trip to a
repair shop.

## 5. Getting a 32 GB BIOS

Press **Get a 32GB BIOS** (or **Download 32GB BIOS** in Manual steps). A dialog
lists known signed 32 GB images by maintainer.

1. Pick a maintainer from the drop-down, or leave it on **All maintainers**.
2. Pick an image. The list shows the BIOS version and screen type. A `[cached]`
   marker means the file is already on disk and its checksum matched.
3. Press **Download & use**. The app downloads, verifies the checksum, extracts
   the archive if needed, checks the image, and stages it.

Images marked for a replacement screen (**DeckHD** / **DeckSight**) only belong
on a Deck with that screen fitted. On a stock panel choose a `stock` entry.

**Refresh list** re-scans the maintainer pages for new files. The result is
cached in `~/DeckRAM32/cache/catalog.json`, so the list opens instantly next
time without a network.

If you already have a signed `.fd`, use **Flash a provided .fd** instead. The
app accepts only images carrying the Insyde QA signature.

## 6. Flashing

With an image prepared, press the hero button. A confirmation dialog appears.

1. Read the checklist — model, backup, power.
2. Type `FLASH` into the box.
3. Press **Flash now**.

The app clears any leftover SecureFlash state, runs `h2offt <image>.fd -all`,
and the Deck reboots. The firmware verifies the signature and shows a progress
bar while it writes.

### After the reboot

First boot after a flash can take a minute or two while memory is trained. The
Deck then boots with the new memory size.

Open the app again. The big number should read about 31 GB. Optionally run
**Verify live BIOS** to double-check the live flash contents.

## 7. If a SteamOS update resets you to 16 GB

SteamOS updates can ship a new stock BIOS and reset the memory configuration.
The app shows **Needs re-flash** in that case.

1. Press **Get a 32GB BIOS** and download an image for the new BIOS version if
   one exists yet, or use a known-good older image (a downgrade works).
2. Flash it as in section 6.

To avoid this, use **Block updates**. It masks the BIOS update service and
creates `/foxnet/bios/INHIBIT`. SteamOS itself keeps updating.

**Unblock updates** reverses it.

## 8. Verify live BIOS

**Verify live BIOS** dumps the running SPI flash and reads the APCB memory
table out of it. It reports:

- the SPD slots in the live flash (the two bytes that make a module 32 GB are
  `B5/0A`)
- how many of the 32 GB-capable slots are patched
- whether the `32GB` version tag is present (images from this app carry it)

This answers the important question after a flash that did not seem to work:
did the patched BIOS actually get written, or is the device still running the
old one?

## 9. Pre-flight check

**Run pre-flight check** runs the same checks the flash uses, without flashing:
model, backup size, power, disk space.

## 10. Guardian

**Install guardian** installs a user systemd service that checks RAM at login
and sends a notification if it drops to 16 GB. It never flashes anything.

## 11. Notes on safety

- A flash writes firmware. Interrupting it can brick the Deck.
- Keep the charger connected.
- Keep the backup off the device.
- If a flash goes wrong and the Deck will not boot, a CH341A programmer plus
  the backup is the recovery path.
- Do not use an image labelled for a replacement screen unless that screen is
  fitted.

## 12. Files and folders

| Path | Purpose |
|---|---|
| `~/DeckRAM32/` | Working directory: staged images, signing material, last flash record |
| `~/DeckRAM32/cache/` | Downloaded images and the image catalogue |
| `~/DeckRAM32/last_flash.json` | Details of the last flash attempt |
| `~/DeckRAM32/live_dump.bin` | Most recent live-flash dump from Verify live BIOS |
| `~/BIOS_Backup/` | BIOS backups and their `.sha256` sidecars |
| `/foxnet/bios/INHIBIT` | Present when BIOS updates are blocked |

## 13. Troubleshooting

**Polkit password prompt does not appear in Game Mode.**
Use Desktop Mode, or let the app start the KDE polkit agent (it tries
automatically).

**"This image is NOT QA-signed"**
The file is a self-signed build. Self-signed images cannot be flashed on current
Steam Deck firmware. Download a QA-signed image instead.

**Flash happened but RAM is still 16 GB.**
Run **Verify live BIOS**. If the live flash is stock, the flash did not take
effect. If it is patched, memory training fell back to the 16 GB configuration.
Either way, flash a known-good QA-signed image again.

**The Deck sits at the boot logo after a flash.**
Give it a few minutes first — memory training. If it does not come back, hold
the power button for about 15 seconds, then power on. The Deck boots the old
firmware in that case.
