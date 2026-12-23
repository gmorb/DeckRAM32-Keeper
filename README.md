# DeckRAM32 Keeper

![DeckRAM32 Keeper](docs/banner.png)

A desktop utility for the Steam Deck (LCD and OLED) that keeps the 32 GB RAM
hardware mod working after SteamOS updates.

Doing the mod physically is only half the job. The BIOS ships with a memory
configuration table (APCB) whose SPD entries describe the stock 16 GB modules;
a BIOS update replaces that table and the Deck comes back up with 16 GB. This
app puts a 32 GB-capable, properly signed BIOS back on the device without a
trip to the terminal.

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

## Why the app exists

SteamOS updates ship a stock BIOS image (`/usr/share/jupiter_bios/F7A0133_sign.fd`
and friends). The patched tables needed for the 32 GB modules have to be in a
BIOS image the firmware will accept, which means it must be signed with a
certificate the firmware trusts.

**New in 3.7.0 — no maintainer image required.** The app can now **patch your
installed stock BIOS and self-sign it** with its own certificate, then get the
firmware to accept it through a one-time UEFI helper. You no longer have to wait
for someone to publish a signed image for your exact BIOS release — the app makes
one from the BIOS already on your Deck. (Self-signed flashing is proven on both
the Steam Deck **LCD** (F7A0133) and **OLED** (F7G0114); the one-click hero button
leads with self-signed on both, with the download path one tap away.)

If you'd rather use a ready-made image, the app also **downloads QA-signed 32 GB
images** from a catalogue of community maintainers, verifies them, and flashes
those instead. Either way it backs up the device first and drives `h2offt`
(SteamOS's own flash tool), gated behind the usual safety checks.

## Features

- **Self-signed flashing** — patch the installed stock BIOS and sign it with the
  bundled key (no QA key, no downloads). Two reboots, all in the app.
- Download QA-signed 32 GB BIOS images from a catalogue of maintainers, with
  checksum verification and a local cache
- Flash a known-good BIOS image you supply
- Automatic BIOS backup before anything is flashed (with a SHA-256 sidecar)
- Pre-flight checks: model match, backup present, AC power, disk space
- Typed confirmation gate before flashing
- Verify the running BIOS: dumps the live SPI flash and reports the actual SPD
  slots plus whether the patched BIOS is active
- Block / unblock SteamOS BIOS updates
- Optional check-only guardian service that alerts if RAM falls back to 16 GB
- Add to the application menu and Steam library, with artwork

## Requirements

- Steam Deck LCD (F7A BIOS) or OLED (F7G BIOS), 32 GB RAM mod installed
- SteamOS 3.x with `h2offt` (`/usr/share/jupiter_bios_updater/h2offt`)
- An internet connection for the downloader (optional if you supply a .fd)

## Installation

**Easiest — no "make executable" step:** download the **`.tar.gz`** from the
releases page and extract it (in Desktop Mode, double-click it, or
`tar -xzf DeckRAM32_Keeper-x86_64.tar.gz`). The extracted AppImage is already
executable — just double-click it or run it. A tar archive preserves the Unix
execute bit, so there's nothing to toggle.

> Why can't the plain `.AppImage` be executable from the start? A file
> downloaded over HTTP (from a browser or the releases page) arrives *without*
> the execute bit — the web transfer carries no Unix permissions, so the
> browser always saves it as a non-executable file. That's a property of the
> download, not something the app can set in advance. The `.tar.gz` sidesteps it
> because the archive stores the bit; extracting restores it.

**Downloaded the bare `.AppImage`?** Make it executable once:

- *No terminal:* right-click the file → **Properties → Permissions**, tick
  **Is executable** (sometimes "Allow executing file as program"), **OK**, then
  double-click it.
- *Terminal:*

  ```sh
  chmod +x DeckRAM32_Keeper-x86_64.AppImage
  ./DeckRAM32_Keeper-x86_64.AppImage
  ```

No installation or Python environment is required; the runtime and the patch
analysis tool are bundled inside the AppImage. The in-app **Add to app menu +
Steam** step then creates a desktop/Steam entry so you can launch it without a
terminal afterwards.

On FUSE-less setups use `--appimage-extract-and-run`.

## Usage

**LCD — primary path, patch your own BIOS (no download):**

1. Press **Back up BIOS** and copy the backup off the Deck.
2. Press **Flash 32 GB**. The app patches your installed BIOS, signs it, arms a
   one-time UEFI helper and reboots.
3. After the reboot, reopen the app and press **Finish 32 GB flash**. The Deck
   reboots again and the firmware applies the image.
4. Use **Verify live BIOS** to confirm the SPD slots are patched.

**OLED — same as LCD.** Both routes are proven on a real OLED Deck (F7G0114), so
OLED behaves exactly like LCD: the **Flash 32 GB** hero button patches and
self-signs your own BIOS (two reboots, all in the app), and **Download a BIOS
image** is the alternative if you'd rather flash a ready-made signed image. Either
way, finish with **Verify live BIOS** after the reboot.

**Going back to stock 16 GB:** press **Downgrade to 16 GB** (flashes your Deck's
installed genuine stock BIOS back), or download a stock 16 GB image from the
**Download a BIOS image** dialog using its size filter.

Full instructions, recovery notes and safe-operation guidance are in
[MANUAL.md](MANUAL.md).

## How it works

The APCB block in the BIOS contains a list of SPD entries, one per supported
memory module. The 32 GB-capable modules need two bytes changed in their
entries (`0xB5/0x0A` instead of `0x95/0x02`) and the APCB block checksum
recalculated. Community maintainers produce 32 GB images from the stock BIOS
and sign them with the Insyde QA certificate, which the Steam Deck firmware
trusts natively. `h2offt <image>.fd -all` stages the update; the firmware
verifies the signature and flashes at the next reboot.

For a downloaded image the app doesn't modify the BIOS itself — it reads the
image to show what it contains (BIOS version, SPD patch state, signature, screen
patches) and drives the official flash tool.

The **self-signed** path (LCD and OLED) makes the image instead: it patches the installed
stock BIOS's SPD entries, re-signs **both** signature layers (the inner
`_IFLASH_BIOSCR2` block and the PE Authenticode certificate) with its own
certificate, and — because current firmware won't trust that certificate on its
own — installs a one-time UEFI helper that, at the next boot, registers the
certificate as an authenticated SecureFlash variable the firmware will accept.
The patched image is then staged with `h2offt` and applied on the following
reboot. This was reverse-engineered and verified on real LCD hardware; see
[AGENTS.md](AGENTS.md) for the details and the safety gates around it.

## Safety

BIOS flashing carries a small risk of bricking the device. The app mitigates
what it can:

- refuses to flash without a valid backup image
- refuses an image built for the other model family (F7A vs F7G)
- requires AC power and frees space before dumping the backup
- requires typing `FLASH` rather than a single click
- asks you to confirm 32 GB chips are fitted, unless it has seen this Deck run 32 GB
- shows what the image is before you commit to it

None of this removes the risk. Keep the backup off the device. A CH341A SPI
programmer and the backup image are the recovery path if a flash goes wrong.

## Known issues

- **A QA-signed flash or 16 GB revert can fail right after a self-signed flash.**
  The self-signed path leaves an *authenticated* `SecureFlashCertData` EFI
  variable in place, and Linux can't delete that kind of variable (`chattr -i` +
  `rm -f` return success but it stays), so the firmware keeps verifying against
  the leftover self-signed certificate and rejects the QA image — the old BIOS
  stays intact, but the flash appears to do nothing. Seen on OLED. The app now
  **detects this and warns** (in the Activity log and the Flash confirm dialog)
  rather than silently proceeding. Workaround until automatic clearing is added:
  redo the flash through the **self-signed** path (**Flash 32 GB**), or overwrite
  the leftover certificate with the QA image's own certificate before the QA
  flash. This does not risk the device — a rejected image is simply not applied.

## Building

See [build/README_BUILD.md](build/README_BUILD.md). The build needs Python 3.13,
network access for pip packages, and (on a headless host) `libegl1 libgl1
libdbus-1-3 libxkbcommon0 libxcb-cursor0`.

```sh
cd build
bash build.sh
```

## Development notes

- Linux-only. The UI is native Qt (PySide6); there is no web server and no
  browser involved.
- The APCB read/parse code is vendored from
  [SD-APCB-Tool](https://github.com/djanice1980/SD-APCB-Tool) (MIT).

## Credits

DeckRAM32 Keeper only ties together work done by the Steam Deck community. All
credit for the hard parts — the signed BIOS images and the unlocks — goes to:

- **[stanto](https://www.stanto.com/)** — the QA-signed 32 GB BIOS images this
  app relies on, for both the Steam Deck **LCD** (`F7A0133`) and **OLED**
  (`F7G0114`), including the Secure Boot and AMD CBS/PBS unlocks.
- **smokeless** — the CBS/PBS BIOS unlock work (with stanto).
- **[balika011](https://balika011.hu/deck_32gb/)** — hosted known-good 32 GB
  images (`F7A0120/0121/0131`, and the DeckHD-screen variant).
- **[Shade Technik](https://www.shadetechnik.com/)** — the DeckSight-screen
  32 GB images.
- **[ryanrudolfoba / SteamDeck-BIOS-Manager](https://github.com/ryanrudolfoba/SteamDeck-BIOS-Manager)**
  — the reference for flashing signed images with plain `h2offt`.
- **[djanice1980 / SD-APCB-Tool](https://github.com/djanice1980/SD-APCB-Tool)**
  — the APCB/SPD read tool vendored here.

Not affiliated with or endorsed by Valve, Insyde, or any of the above. Trademarks
belong to their owners.

## Support

[![Buy Me a Coffee](https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png)](https://www.buymeacoffee.com/Gmorb)

## License

DeckRAM32 Keeper is **MIT** — see [LICENSE](LICENSE). It bundles third-party
components under their own licenses (PySide6 is LGPL-3.0, py7zr is LGPL-2.1+, plus
several MIT/BSD libraries); these are listed in [NOTICE.md](NOTICE.md), and their
full license texts ship inside the AppImage under `usr/share/licenses/`.
