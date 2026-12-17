# Changelog

## 3.5.0

- Removed the self-signed firmware path (patching a stock BIOS and injecting a
  certificate into NVRAM). The firmware deletes a plain-NV SecureFlashCertData
  before verification and refuses authenticated-write variable writes from
  Linux, so the path cannot work on current Steam Deck firmware.
- The hero button is now "Get a 32GB BIOS" and opens the image downloader.
- Flashing accepts only images carrying the genuine Insyde QA signature.
- Removed the "Patch for 32GB" step and the re-apply job.
- Status text updated to refer to re-flashing rather than re-patching.

## 3.4.4

- Self-signed flash stage uses `h2offt -all -N` then reboots after re-signing
  (h2offt was rebooting on its own before the re-sign step could run).

## 3.4.3

- Find `isflash.bin` across all EFI partitions. A Steam Deck has two vfat EFI
  partitions (`/esp` and `/efi`); h2offt stages on the latter, so the old lookup
  never found it.
- Make the isflash.bin backup best-effort; a full 32 MB `/efi` partition made
  the backup copy fail with ENOSPC.

## 3.4.2

- Warn when a prepared image came from a scraped catalogue entry and has no
  known checksum.
- Restrict downloads to http/https and scraped links to the maintainer host.
- Fix a misleading success message for non-QA images.
- Tolerate malformed SPD data in Verify live BIOS.

## 3.4.1

- Attempt an authenticated-write SecureFlashCertData variable before falling
  back to a plain one.

## 3.4.0

- Image downloader: maintainer drop-down, catalogue, local cache, checksum
  verification, .7z extraction, prepared-image warnings.
- Annotate the BIOS version string on patched images.

## 3.3.3

- Verify live BIOS counts only the 32 GB-capable SPD slots. Stock firmware
  already has one 32 GB slot. Automatic detection of which SPD entries to patch.

## 3.3.2

- Added Verify live BIOS: dumps the live SPI flash and reports the SPD slots.

## 3.3.1

- Clear existing SecureFlash NVRAM variables before writing them (efivarfs
  marks them immutable once they exist).
- Tolerate the immutable flag when removing them.

## 3.3.0

- Detect the 32 GB-capable SPD slots by module name instead of fixed indices.
- Tag the BIOS version string so a boot tells whether the patch is live.
- QA-signed images are flashed directly, without the re-sign step.

## 3.2.x

- Native PySide6 rewrite, AppImage packaging, bundled runtime.
- "Flash a provided .fd".
- Verifier: patch only the 32 GB-capable module slots (entries 5-8).

## 3.0.0

- Initial native release.
