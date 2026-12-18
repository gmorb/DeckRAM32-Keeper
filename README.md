# DeckRAM32 Keeper

![DeckRAM32 Keeper](docs/banner.png)

A desktop utility for the Steam Deck (LCD and OLED) that keeps the 32 GB RAM
hardware mod working after SteamOS updates.

Doing the mod physically is only half the job. The BIOS ships with a memory
configuration table (APCB) whose SPD entries describe the stock 16 GB modules;
a BIOS update replaces that table and the Deck comes back up with 16 GB. This
app puts a 32 GB-capable, properly signed BIOS back on the device without a
trip to the terminal.

## Why the app exists

SteamOS updates ship a stock BIOS image (`/usr/share/jupiter_bios/F7A0133_sign.fd`
and friends). The patched tables needed for the 32 GB modules have to be in a
BIOS image that the firmware will accept, which means it must be signed with a
certificate the firmware trusts. Community maintainers publish such images for
the current BIOS releases. This app downloads them, checks them, backs up the
device, and drives `h2offt` (SteamOS's own flash tool) to apply them, gated
behind the usual safety checks.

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

Download the AppImage from the releases page and make it executable.

**No terminal needed:** in Desktop Mode, right-click the file, choose
**Properties → Permissions**, tick **Is executable** (sometimes labelled "Allow
executing file as program"), click **OK**, then double-click the file to launch.

Prefer the terminal? `chmod` does the same thing, then run it:

```sh
chmod +x DeckRAM32_Keeper-3.6.2-x86_64.AppImage
./DeckRAM32_Keeper-3.6.2-x86_64.AppImage
```

No installation or Python environment is required; the runtime and the patch
analysis tool are bundled inside the AppImage.

On FUSE-less setups use `--appimage-extract-and-run`.

## Usage

1. Press **Get a 32GB BIOS**. Pick a maintainer and an image for your BIOS
   release, then **Download & use**. (Or use **Flash a provided .fd** to pick a
   QA-signed image you already have.)
2. Press **Flash ready - review and apply**, type `FLASH` and confirm.
3. The Deck reboots and shows a flash progress bar. After it comes back, use
   **Verify live BIOS** to confirm the SPD slots are patched.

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

The app does not modify the BIOS image itself. It reads the image to show you
what it contains (BIOS version, SPD patch state, signature, screen patches) and
drives the official flash tool.

## Safety

BIOS flashing carries a small risk of bricking the device. The app mitigates
what it can:

- refuses to flash without a valid backup image
- refuses an image built for the other model family (F7A vs F7G)
- requires AC power and frees space before dumping the backup
- requires typing `FLASH` rather than a single click
- shows what the image is before you commit to it

None of this removes the risk. Keep the backup off the device. A CH341A SPI
programmer and the backup image are the recovery path if a flash goes wrong.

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
