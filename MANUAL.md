# DeckRAM32 Keeper — User Manual

## Overview

You swapped the memory chips and your Steam Deck now has **32 GB of RAM** — but
it keeps booting at 16 GB. That's because the BIOS carries a memory
configuration table (APCB) that still describes the stock modules, and every
SteamOS BIOS update rewrites it. Until that table is fixed, the extra memory sits
there unused.

**DeckRAM32 Keeper fixes it in one click — by re-flashing the BIOS that is
already on your Deck.** You don't go hunting for a pre-built image for your exact
BIOS version, you don't open the Deck, and you don't touch a hardware programmer.
Press **Flash 32 GB**, type `FLASH`, and the app patches your own firmware to
32 GB, signs it so the Deck's firmware will accept it, and flashes it — with a
verified backup, pre-flight checks, and a live verification afterwards.

> ### Only for Decks with 32 GB chips soldered in
>
> This app does **not** add memory. **Never flash a 32 GB BIOS on a Deck that
> still has its original 16 GB chips.** The BIOS would set the memory up for chips
> that aren't there, and the Deck may not start again: no picture, no USB, no
> SteamOS. Getting it back can mean opening the Deck and rewriting the BIOS chip
> with a CH341A programmer and your backup.
>
> The app can't tell for you: on a stock BIOS, a modded Deck and an original one
> both report 16 GB. Until it has seen your Deck running 32 GB, it asks you to
> confirm the chips were replaced. If you aren't sure, don't flash.

> **This tool writes firmware. A mistake can brick the device.** Read
> *Before you begin* and keep a backup **off** the Deck before you flash anything.

---

## What makes this different

Restoring a 32 GB BIOS used to mean one of two awkward things: finding someone
else's pre-signed 32 GB image built for your *exact* BIOS version, or cracking
the Deck open and flashing the chip by hand with a CH341A clip. Both are fragile
— the first leaves you stuck whenever SteamOS ships a BIOS your image doesn't
match; the second risks the board every time.

**DeckRAM32 Keeper's headline feature is self-signed flashing.** It starts from
the BIOS *you are already running*, patches the memory table to 32 GB, re-signs
the image with a bundled key, and uses a small two-stage UEFI helper to tell the
firmware to trust that signature for one flash. Because it starts from your
installed BIOS, it works on whatever BIOS version SteamOS has given you — no
catalogue lookup, no waiting for someone to publish a match, no download at all.

**Proven on real hardware — LCD and OLED.** The self-signed path has been run
end to end on a physical **Steam Deck LCD** (BIOS F7A0133) and a physical **Steam
Deck OLED** (BIOS F7G0114), each reaching the full **30,902 MB** of usable
memory, driven entirely from the app. OLED is a first-class, supported target:
the **Flash 32 GB** button is the main action on **both** models.

Downloading a ready-made signed image is still available as a second route — but
it's the alternative now, not the main event.

---

## Before you begin

**Which Steam Decks this covers**

Both the **Steam Deck LCD** and the **Steam Deck OLED** are fully supported, and
self-signed flashing is proven on both. The two models use different hardware,
memory layouts and BIOS families, so an image for one is never valid on the
other. The app reads your BIOS family, works only with your own installed BIOS
for the self-signed flash, filters any download list to your model, and refuses
to flash an image built for the wrong one.

| Model | Board · BIOS | Self-signed Flash | Proven on hardware |
|---|---|---|---|
| Steam Deck LCD (64 GB eMMC / 256 GB / 512 GB NVMe) | Jupiter · F7A | **Yes** | **Yes** (F7A0133) |
| Steam Deck OLED (512 GB / 1 TB) | Galileo · F7G | **Yes** | **Yes** (F7G0114) |

**You also need**

- 32 GB of RAM physically installed in a supported Deck.
- **SteamOS** — the app drives the `h2offt` flasher that SteamOS already ships.
- The Deck on **AC power** — flashing on battery is refused.
- A few hundred MB free for the backup (and for a downloaded image, if you use
  that route).

**The one rule**

Make a backup, and copy it **off** the Deck, *before* your first flash. With a
CH341A SPI programmer and a clip, that backup is what turns a bricked Deck back
into a working one. The app walks you through the backup; keeping the copy
somewhere safe is on you.

---

## Installing and launching

**Easiest — no "make executable" step.** Download the **`.tar.gz`** from the
releases page and extract it (double-click it in Desktop Mode, or
`tar -xzf DeckRAM32_Keeper-x86_64.tar.gz`). A tar archive preserves the Unix
execute bit, so the extracted AppImage is ready to run — just double-click it.

Downloaded the bare `.AppImage` instead? A file fetched over the web always
arrives without the execute bit, so make it executable once:

- *No terminal:* right-click the file → **Properties → Permissions**, tick **Is
  executable** (sometimes "Allow executing file as program"), **OK**, then
  double-click it.
- *Terminal:* `chmod +x DeckRAM32_Keeper-x86_64.AppImage` then
  `./DeckRAM32_Keeper-x86_64.AppImage`.

If FUSE is unavailable, launch with `--appimage-extract-and-run`. To reach the
app from Game Mode, run the **Add to app menu + Steam** step once — it installs a
launcher and artwork so the app appears in your library.

---

## The main window

The app opens as a desktop-style window: a fixed left sidebar for actions, and a
status workspace on the right.

| Element | What it tells you |
|---|---|
| **Status chip** (sidebar, top) | Installed RAM and a verdict pill. ~16 GB means the mod is inactive; ~31 GB (shown as `30,902 MB`) means it is active. |
| **Flash 32 GB** (big blue button) | **The main action.** Patches and self-signs your own BIOS to 32 GB — no download. This is the one you want. |
| **Other flash routes** | Download a BIOS image · Flash a BIOS file · Downgrade to 16 GB. |
| **Safety & maintenance** | Back up BIOS · Run pre-flight check · Verify live BIOS · Install guardian · Block / unblock updates · Add to app menu. |
| **Status pane** (right) | The memory readout, update/backup/power facts, and a running **Activity** log of exactly what the app does, commands included. |

Nothing is ever written without you typing `FLASH` first.

---

## The main event — Flash 32 GB (self-signed)

This is the one-click path, and it needs no download. It works the same on LCD
and OLED.

**Do this first:** press **Back up BIOS** (see *Back up the BIOS* below) and copy
the backup off the Deck. Then:

1. Press the big blue **Flash 32 GB** button.
2. If the app hasn't seen this Deck run 32 GB before, confirm that 32 GB chips
   are fitted. Then read the confirmation — model, backup, power — and type **`FLASH`**.
3. The app patches the BIOS already on your Deck to 32 GB, re-signs it, arms the
   one-time UEFI helper, and reboots.
4. After that reboot, **reopen the app and press Finish 32 GB flash.** The Deck
   reboots again and the firmware writes the image.
5. When it comes back up, the status chip should read about **31 GB**. Run
   **Verify live BIOS** to be certain.

> **Two reboots are normal.** The self-signed flash is a two-stage process: the
> first reboot lets a small UEFI helper tell the firmware to trust your signed
> image; the second applies it. Don't interrupt either one or cut the power.

> **First boot after flashing can sit on the logo for a minute or two** while the
> Deck retrains memory. That is expected; leave it for at least 10 minutes. If
> it still hasn't returned, hold **Power** for ~15 seconds to force off, then
> power on. That can recover a stuck memory training, but **it does not bring the
> old BIOS back**. If the Deck still won't start, see *Recovery* below.

**Why this is safe.** The firmware still verifies a signature before it writes;
the helper simply enrols the app's key for a single operation. The app also keeps
your boot order intact, so the Deck boots straight back into SteamOS rather than
into a firmware menu, and it tears down the one-time trust after the flash.

---

## Second route — Download a BIOS image

Prefer a ready-made, QA-signed image, or want one that also unlocks extra
firmware menus? Use the downloader.

1. In the sidebar, under **Other flash routes**, press **Download a BIOS image**.
2. Use the size filter — **32 GB (mod)** or **16 GB (stock)** — and pick a
   maintainer, or leave it on **All**.
3. Choose an image. Each entry shows its BIOS version and screen type; some 32 GB
   images also **unlock CBS/PBS** advanced firmware menus. A `[cached]` tag means
   it's already downloaded and checksum-matched.
4. Press **Download**. The app downloads, verifies the checksum, extracts if
   needed, inspects the image, and stages it. Then press the hero button to review
   and flash it (type `FLASH`).

The downloader only offers images the firmware can verify itself — genuine
Insyde **QA-signed** images, plus genuine stock images for reverting. Match the
screen: images labelled **DeckHD** / **DeckSight** are for those replacement
panels; on a stock screen pick a `stock` entry.

> **CBS/PBS unlock is a property of the downloaded image**, not something the
> self-signed Flash does. If you want those menus, pick a download image that
> advertises the unlock.

---

## Flash a BIOS file

Already have a signed `.fd` on the Deck? Under **Other flash routes**, press
**Flash a BIOS file**, pick it, and flash. The app accepts an image the firmware
can verify — a genuine QA-signed image, or a genuine stock image. If you pick a
16 GB stock file it will tell you so and point you at **Downgrade to 16 GB**.

---

## Going back to stock 16 GB

Want to undo the mod — to sell the Deck, to troubleshoot, or to take a clean
SteamOS BIOS update? Under **Other flash routes**, press **Downgrade to 16 GB**.
It flashes your Deck's installed genuine stock BIOS back (firmware-verified),
behind the same backup and pre-flight gates and the same typed `FLASH`
confirmation as any other flash. You can also download a stock 16 GB image from
the downloader for the same purpose.

---

## Tools in detail

### Back up the BIOS

Press **Back up BIOS** and enter your password at the system prompt. The app runs
`h2offt ~/BIOS_Backup/bios-backup-<BIOS>-<timestamp>.bin -O` and writes a
`.sha256` checksum beside the dump. **Copy the backup off the Deck now** — it is
your only recovery image if a flash goes wrong.

### Verify live BIOS

Dumps the *running* SPI flash and reads the APCB memory table straight out of it
— the definitive answer to "did the flash actually take?" It reports the SPD
slots present in the live flash (the two bytes that mark a 32 GB-capable module
are `B5/0A`), how many are patched, and whether the app's `32GB` tag is present.
If the live flash is still stock, the image never applied; if it is patched but
RAM is 16 GB, memory training fell back.

### Pre-flight check

Runs the same hard checks the flash uses — model, backup, power, disk space —
without flashing. A quick way to confirm you are ready.

### Block / Unblock updates

**Block updates** masks the SteamOS BIOS-update service and writes
`/foxnet/bios/INHIBIT`, so a later system update won't quietly overwrite your
32 GB BIOS. SteamOS itself keeps updating normally. **Unblock updates** reverses
both. This is a single sidebar entry that runs whichever one applies.

### Install guardian

Installs a lightweight user service that checks your RAM at login and notifies
you if it has dropped to 16 GB. It only ever *alerts* — it never flashes anything
on its own.

### Add to app menu + Steam

Adds a Desktop-Mode menu entry and, when Steam is closed, a Steam library
shortcut with artwork — so you can reach the app from Game Mode.

---

## When a SteamOS update resets you to 16 GB

A system update can ship a new stock BIOS and wipe the 32 GB configuration; the
app will show **Needs re-flash**. Because the self-signed **Flash 32 GB** button
starts from whatever BIOS you're now running, you don't need a matching download
— just press it again and follow the two-stage flow. To avoid the surprise, run
**Block updates** after a successful flash.

---

## Safety and recovery

- A flash writes firmware; interrupting it can brick the Deck. Keep it on AC
  power and let both reboots complete.
- Keep your backup **off** the device. If the Deck won't boot after a flash, a
  CH341A programmer plus that backup is the recovery path.
- Never flash an image built for a replacement screen onto a stock panel, or vice
  versa.
- The app refuses to flash without a verified backup, on battery, with an image
  for the other model, or with an image the firmware can't verify. These refusals
  are deliberate.

---

## Known issue — a download flash right after a self-signed flash

The self-signed flash enrols a trust certificate in firmware as an *authenticated*
EFI variable, which Linux cannot simply delete. On a clean, successful flash the
firmware consumes it automatically. But if a self-signed attempt is interrupted,
that certificate can linger — and a later **Download / QA-signed** flash may then
be rejected (the firmware verifies the new image against the stale certificate),
so the flash appears to do nothing. The old BIOS stays intact; it is not a brick.

The app **detects this and warns you** (in the Activity log and the Flash confirm
dialog) rather than failing silently. The simplest fix is to redo the flash
through **Flash 32 GB** (self-signed), which re-enrols a fresh certificate and
clears cleanly on success.

---

## Files and folders

| Path | Purpose |
|---|---|
| `~/DeckRAM32/` | Working directory: patched/staged image, last-flash record, UEFI helper |
| `~/DeckRAM32/cache/` | Downloaded images and the catalogue (`catalog.json`) |
| `~/DeckRAM32/last_flash.json` | Details of the most recent flash attempt |
| `~/DeckRAM32/live_dump.bin` | Latest live-flash dump from *Verify live BIOS* |
| `~/BIOS_Backup/` | BIOS backups and their `.sha256` sidecars |
| `/foxnet/bios/INHIBIT` | Present while BIOS updates are blocked |

---

## Troubleshooting

**The flash ran but RAM is still 16 GB.**
Run **Verify live BIOS**. If the live flash is stock, the image did not apply; if
it is patched, memory training fell back. Re-run **Flash 32 GB**.

**A downloaded (QA-signed) image won't flash after I used self-sign.**
See *Known issue* above — a leftover trust certificate. Re-flash via **Flash
32 GB** (self-signed) to clear it.

**The Deck sits at the boot logo after a flash.**
Give it at least 10 minutes — that is memory training. If it doesn't return, hold
**Power** ~15 seconds to force off, then power on.

**Recovery: the Deck won't start at all after a flash.**
The new BIOS is already written, so the old one does not come back by itself.
The dependable fix is to rewrite the BIOS chip with a CH341A programmer (with a
1.8 V adapter) and the backup you copied off the Deck. This is why the backup has
to be somewhere other than the Deck.

**The password prompt never appears in Game Mode.**
Use Desktop Mode, or let the app start the KDE polkit agent (it attempts this
automatically).

---

## How self-signing works (under the hood)

For the curious — you don't need any of this to use the app.

1. **Patch.** The app reads the BIOS already on your Deck and rewrites the APCB
   memory table so all the module slots describe 32 GB-capable memory
   (`B5/0A`), recomputing the table checksum.
2. **Sign.** It re-signs both layers the firmware checks — the inner
   `_IFLASH_BIOSCR2` certificate and the outer PE Authenticode signature — with a
   bundled key, preserving the exact layout the firmware expects (including a
   small gap the OLED layout keeps between the two certificates; getting this
   right is what made OLED work).
3. **Arm.** A one-time UEFI helper is scheduled for the next boot. On that boot it
   writes the app's certificate into firmware as a trusted SecureFlash key, puts
   the firmware into setup mode for a single operation, deletes its own boot entry
   and resets — so the Deck comes straight back into SteamOS, not a firmware menu.
4. **Flash & finish.** Back in SteamOS you press **Finish 32 GB flash**; the app
   stages the signed image with `h2offt` and the Deck reboots once more to apply
   it. The firmware verifies the signature against the key the helper enrolled,
   writes the image, and your boot order is restored.

The result is a genuinely signed, firmware-verified 32 GB BIOS built from your
own installed firmware — proven on real LCD and OLED hardware.

---

*DeckRAM32 Keeper orchestrates `h2offt` (SteamOS), a bundled UEFI helper, and the
vendored SD-APCB-Tool. Use at your own risk — keep a CH341A programmer and your
backup within reach.*
