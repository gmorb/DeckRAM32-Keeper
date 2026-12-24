# Changelog

## 3.9.0-screentest1

**Test build. The screen route has never been run on a real Deck.**

- **New, hidden: Screen upgrade (test)**, shown only with `--screen-test`. Installs
  the DeckHD or DeckSight 32 GB BIOS through the self-signed route, so a leftover
  certificate can't make the Deck ignore it. Can also go back to the original
  screen. See docs/SCREEN_TEST.md.
- It uses the maker's checksummed image unchanged except for the signatures, and
  checks the controller firmware's checksum. It does not use SD-APCB-Tool's
  `--screen` option, which breaks that checksum and omits panel start-up commands.
- **Fix: Verify live BIOS reported a stock 16 GB OLED as patched.** A raw dump has
  no model header, so the LCD rules were applied.
- Verify live BIOS now names the screen the LCD BIOS supports.
- Downloaded screen images now warn when a leftover certificate may block them.

## 3.8.15

- **Fix: DeckHD BIOS images and Decks were never recognised.** The screen ID had its
  two bytes swapped, so DeckHD builds showed as "stock" and the 3.8.14 check that
  stops Flash 32 GB from removing DeckHD support did not trigger.

## 3.8.14

Safety release. Tested on genuine Valve LCD and OLED BIOS files and in the UI,
**not yet on a real Deck**: do one full Flash 32 GB run before publishing.

- **New: protection for Decks with original 16 GB chips.** A 32 GB BIOS describes
  memory such a Deck doesn't have and can stop it booting. The app now asks whether
  32 GB chips are fitted unless it has seen this board run 32 GB, and the flash
  jobs refuse without that. The main screen no longer tells every 16 GB Deck that
  it "needs re-flash".
- **Unknown Steam Deck model or unknown image model now blocks a flash.**
- **Backups are re-checked before flashing**: checksum, and not from the other model.
- **Finish 32 GB flash** now re-runs the pre-flight checks, verifies the prepared
  image is unchanged, and reboots only if the image is really staged. It can no
  longer run before the reboot, or start a new flash without the typed FLASH.
- Cancelling the password no longer loses the prepared flash or leaves a false
  "last flash" record.
- The app no longer guesses which memory entries to patch, and checks its own
  patched image before arming.
- h2offt errors other than the known 0/194 are no longer reported as success.
- Flash 32 GB refuses on Decks running a DeckHD / DeckSight screen BIOS, because it
  would remove the screen support.
- Image warnings (other screen, older BIOS, no checksum) are back in the flash
  dialog; the 3.8.10 redesign had dropped them.
- Confirmation dialogs no longer cut off their warning text on the Deck's screen.
- The window can't be closed while a job is running.
- Block / Unblock updates report failure honestly; Unblock removes only its own file.
- Manual: removed the wrong claim that a failed flash "falls back to the previous
  firmware and nothing is lost", and added a recovery section.

## 3.8.13

- **OLED hero button now leads with self-signed Flash 32 GB, matching LCD.** The
  app-driven OLED self-signed flow is proven on real hardware (F7G0114, 30,902 MB;
  3.8.12), so OLED no longer defaults to the Download path. `on_cta`/`update_cta`
  now route both LCD and OLED to self-sign; **Download a BIOS image** is the
  secondary route on both. Unknown models still default to Download. UI/routing
  only - no flash, signing or safety-gate logic changed.
- Docs: README (intro, Usage, Known issues), CLAUDE.md and AGENTS.md updated to
  reflect OLED self-signed as a proven default and that the leftover-AW-cert case
  is now detected and warned (3.8.12).

## 3.8.12

- **The leftover AW certificate is now surfaced instead of silently ignored.** A
  self-signed flash leaves an *authenticated* `SecureFlashCertData` EFI variable
  in place, and Linux cannot delete that kind of variable (`chattr -i` + `rm -f`
  return success but it stays). The firmware then keeps verifying against the
  leftover self-signed certificate, so a QA-signed flash or 16 GB revert done
  right after a self-signed flash can be silently ignored. The app now detects
  it before a QA flash / revert, says so in the Activity log and the confirm
  dialog, and prints a warning if the variable survives cleanup. Workaround
  unchanged: redo the flash through **Flash 32 GB** (self-signed).
- README: Known issues section (leftover AW cert; OLED self-signed proven on
  hardware but not yet clicked through end-to-end in the app); the intro now
  says self-signed is proven on both LCD (F7A0133) and OLED (F7G0114).
- Stale code comments calling the OLED self-signed route "experimental" cleaned up.

## 3.8.11


- **Fix: self-signed flash on the Steam Deck OLED.** The OLED BIOS layout keeps a
  16-byte zero gap between the `_IFLASH_BIOSCR2` certificate and the PE
  certificate table (the LCD layout has none, the two are adjacent).
  `sign_dual()` replaced everything from the BIOSCR2 certificate to the end of
  the file with the new certificate, so the gap disappeared and the OLED
  firmware rejected the image. It now replaces only the old BIOSCR2
  WIN_CERTIFICATE in place and preserves whatever follows it. Verified on an OLED
  Deck: the staged self-signed image applied on the next boot (F7G0114 32GB,
  30,902 MB).
- Self-signed flashing is now hardware-proven on both models: LCD (F7A0133) and
  OLED (F7G0114).

## 3.8.10

- **Sidebar UI.** Switched the interface to the sidebar layout: a fixed left rail
  with a live status chip (RAM + verdict pill), the blue pinned **Flash 32 GB**
  button, and the actions grouped under "Other flash routes" and "Safety &
  maintenance"; the right pane is the status workspace (hero, fact tiles, and a
  large activity log). Fills 1280x800 (Game Mode) with no scrolling. Replaces the
  toolbar / centered-card layout. UI only - no flash, signing, boot or safety
  logic changed (all of 3.8.6-3.8.9 is intact).
- **Block / unblock updates** is a single nav that runs the right job for the
  current state.
- OLED keeps the safe default (pinned button = Download; "Self-sign flash
  (experimental)" stays reachable with its warning).

## 3.8.9

- **Fix: "Staging reported an error - the old BIOS is still intact" even though the
  flash was staged.** `h2offt` returns a non-zero exit code (194) even when it
  succeeded; with `set -e` the stage script aborted right after h2offt, leaving
  the helper boot entry in place and never rebooting. The three flash scripts
  (self-signed stage, QA flash, 16 GB revert) now tolerate h2offt's exit code and
  continue. Verified on the LCD Deck: the staged self-signed image applied on the
  next boot (30,902 MB, F7A0133 32GB).

## 3.8.8

- **Fix: the self-signed helper now resets the machine itself, so the firmware
  no longer drops into the boot menu after the arm reboot.** On the Deck, a
  BootNext app that simply returns makes the Insyde firmware show its boot
  manager menu (BootOrder was already restored in 3.8.6 - the menu came from the
  returning app). The bundled helper (`sfapp.efi`) now deletes BootNext and calls
  `ResetSystem` (cold reset) right after writing the AW certificate and
  `SecureFlashSetupMode`. The firmware then boots the normal BootOrder. Verified
  on the LCD Deck: reboot -> helper runs -> Deck comes straight back to SteamOS.

## 3.8.7

- Polish from the v3.8.6 review (no behavioural change beyond the messages):
  - the self-signed arm now logs the leftover-boot-state message only after the
    pre-flight / backup gates pass, so "clearing it..." is printed only when the
    clear will actually run;
  - the BootOrder restore in the arm script now warns instead of silently
    degrading when `efibootmgr -o` fails, and says so when there was no
    `BootOrder` to restore before creating the helper entry.

## 3.8.6

- **Fix: the Deck could boot into the boot menu after the self-signed "arm"
  reboot.** `efibootmgr -c` adds the new `DeckRAM32 SelfSign` entry to the
  **front of BootOrder**. After BootNext ran the helper once, the firmware then
  tried that entry again from BootOrder and fell into its boot menu instead of
  SteamOS (the user had to pick the drive by hand). The arm script now saves
  `BootOrder` before creating the entry and restores it right after, so the
  helper entry never becomes a boot candidate — whatever the machine's boot
  order is (no Clover / specific boot manager assumed).
- **Boot-state hygiene before any flash.** A retry after a failed/abandoned
  attempt now checks for leftovers and clears them before staging: a stale
  `BootNext`, a leftover `DeckRAM32 SelfSign` boot entry (or one sitting first
  in `BootOrder`), and leftover `SecureFlashCertData` / `SecureFlashSetupMode` /
  `SecureFlashInfo` variables. The Activity log says what was found and fixed,
  so the user is no longer left blind when a boot landed in the menu. Applies
  to the self-signed arm, the QA-signed flash and the 16 GB revert.

## 3.8.5

- **Desktop-app redesign (fills the window, no scrolling in Game Mode).** The UI
  is now framed like a native desktop app: a top toolbar (title, model/BIOS,
  status pill) and a bottom status bar (verdict on the left; colour-coded
  updates / backup / power on the right - these replace the old facts row). The
  workspace between them fills 1280x800 edge to edge.
- **Centered Flash action.** "Flash 32 GB" is now a single centered primary
  button (normal height, not a full-height slab) inside a highlighted, glowing
  "Get to 32 GB" card - the clear focal point. The second route sits centered
  just beneath it.
- **Secondary actions** (back up, pre-flight, verify, flash-a-file, block,
  unblock, guardian, add-to-menu, downgrade) are a 3x3 pill grid; the activity
  log is a console panel below.
- **Download button** reads "Download" (was "Download & use").
- **OLED safety preserved.** The centered primary follows the per-model default
  (LCD = self-signed Flash; OLED = proven Download). On OLED the second route
  becomes "Self-sign flash (experimental)" with its untested-hardware warning,
  so OLED self-signed stays reachable without ever being the one-click default.
- No flash logic, signing, preflight or other safety gate changed - layout and
  styling only.

## 3.8.4

- **Fix: "Arming the UEFI helper failed" after the 3.8.2 ESP fix.** The AppImage is
  a per-user FUSE mount (`user_id=1000`), so **root cannot read files inside it** —
  the arm script runs under `pkexec` and its `cp <appimage>/opt/SD-APCB-Tool/sfapp.efi`
  failed with Permission denied. The helper is now staged into `~/DeckRAM32/sfapp.efi`
  (as the user, mode 0644) and the root script copies it from there.

## 3.8.3

- **UI redesign.** Modernised the whole interface: layered gradient cards, soft
  drop shadows for depth, a gradient primary button, refined palette, clearer
  typography, and gradient hover/pressed states on steps, keypad and dialogs.
  No behavioural or safety-gate changes - styling and layout only.
- **Fits Steam Deck Game Mode (1280x800) with no scrolling.** Reworked the main
  view into two columns - status (memory, facts, primary action) and the
  activity log on the left, the manual-steps list on the right - and tightened
  the step rows. The whole page now fits in 1280x800 (content ~740px tall); the
  outer scroll area remains only as a fallback for very small windows.
- **Download button says "Download"** (was "Download & use").
- **Ship a `.tar.gz` so there's no "make executable" step.** A browser/GitHub
  download of a bare `.AppImage` loses the Unix execute bit (HTTP carries no
  permissions), so users had to `chmod +x` it. `package.sh` now also emits a
  `.tar.gz`, which preserves the +x bit - extracting it yields a ready-to-run
  binary. README updated with both paths and the reason.

## 3.8.2

- **Fix: self-signed flash failed with "Could not find the Insyde staging ESP (EFI/Insyde)"**
  on a Deck where it had never been run before. On SteamOS the `/efi` ESP is
  mounted `0700` (root-only) and through autofs, so the unprivileged app cannot
  see `EFI/Insyde` — and `findmnt -no SOURCE /efi` reports the autofs source
  `systemd-1` instead of the block device. The arm script now resolves the ESP
  and its block device **as root** (`findmnt -no SOURCE -T <esp>/EFI/Insyde`,
  `lsblk` / `/sys/class/block/.../partition`), creates `EFI/Insyde` if missing,
  and copies the UEFI helper there.

## 3.8.1

- **Safety: the OLED one-click default is no longer the unproven self-signed
  flash.** 3.8.0 made self-signed the OLED hero button, but that path has never
  run on a real OLED Deck (see 3.8.0 note). Per the repo invariant ("don't
  extend the self-signed path for any scenario not proven on hardware"), the
  OLED hero button now points at the proven QA-signed **download** path. OLED
  self-signed is still reachable from the "Flash 32 GB" step, but its dialog now
  carries an explicit "experimental, never tested on OLED hardware" warning.
  LCD is unchanged (self-signed is hardware-proven there).
- **Clearer step buttons.** The red/danger step list was condensed and
  de-jargoned: "Flash 32 GB", "Download a BIOS image", "Flash a BIOS file",
  "Downgrade to 16 GB". The word "self-signed" no longer appears on the buttons
  (it's an implementation detail); the confirm dialogs still explain exactly
  what will happen.
- **Downgrade to 16 GB (revert the mod).** New step + confirm dialog that
  flashes the Deck's *installed* genuine stock BIOS back (firmware-verified),
  returning a modded Deck to stock 16 GB. Requires a valid backup and passes the
  same preflight gates as any flash.
- **Downloader: 16 GB stock images too.** The download dialog gained a size
  filter (32 GB / 16 GB / all) and now lists a genuine Valve stock 16 GB image
  (evlaV mirror, pinned commit, checksummed) for reverting. Title generalised
  from "Download a 32GB BIOS".
- **Flashing genuine stock no longer blocked by the QA-signed gate.** A stock
  image is production-signed, not "QA Certificate"-signed, so the old gate
  refused it even though the firmware accepts it. The gate now also trusts an
  image whose **checksum matches a vetted catalogue entry** — the only relaxation
  (never on filename, size, or self-signing). Self-signed images are still
  refused by the direct path.
- Picking a 16 GB `.fd` on the "Flash a BIOS file" path now explains it's a
  stock/revert image and points to "Downgrade to 16 GB" instead of a bare refusal.
- **CBS/PBS unlock is not added to the self-signed path.** That unlock is a
  separate BIOS modification (evlaV/smokeless jupiter-bios-unlock), not something
  the SPD-only patcher does; faking a toggle would be dishonest. To get it, use a
  downloader image that advertises CBS/PBS unlock.

## 3.8.0

- **Self-signed flash now also supports the Steam Deck OLED.** Same two-stage
  flow as LCD: patch the installed stock OLED BIOS (`F7G0114_sign.fd`), sign both
  layers, arm the helper, stage and reboot.
  - The OLED 32GB image patches **all nine** SPD slots (the LCD patch flips only
    the 32GB-capable module slots) — the app now passes all nine indices for
    OLED and the name-matched slots for LCD.
  - Verified on the OLED firmware image: the SecureFlash modules are present
    with the same verification code shape (`SecurityStubDxe`, `SecureFlashDxe`,
    `SecureFlashCertData` / `SecureFlashSetupMode` strings, the `InsydeVariableLock`
    setter the UEFI helper patches, `$BVDT$`, `_IFLASH_BIOSCR2`).
  - The hero button / self-sign dialog / step wording now cover LCD and OLED.
  - **Not yet run on a real OLED Deck** — the first real attempt is the test.
    The QA-signed downloader path for OLED is unchanged.

## 3.7.1

- Review fixes for the self-signed two-stage flow:
  - the arm step no longer reboots inside the checked script (a script ending in
    `systemctl reboot` returns an unreliable exit code that could wipe the
    just-written armed state); arm is checked first, then it reboots separately;
  - stale `DeckRAM32 SelfSign` boot entries are deleted before creating a new
    one, and an empty boot number is guarded;
  - clicking the hero button before rebooting no longer destroys the arm - a
    boot-id records whether the Deck has rebooted since arming;
  - the "provided .fd" path no longer says self-signed has no working path;
  - CLAUDE.md / AGENTS.md corrected for the two-path reality (patch helpers are
    no longer vestigial).
- The self-signed flash is now the primary hero action on LCD, behind a typed
  **FLASH** confirmation (`SelfSignDialog`) - the "nothing is flashed without
  typing FLASH" rule now holds for it too. OLED still falls back to Download.
- README rewritten to lead with self-signed flashing (no maintainer image needed),
  with the download path secondary; install example bumped to 3.7.1.

## 3.7.0

- **Self-signed SecureFlash flashing works again** — and needs no QA key.
  The self-signed path removed in 3.5.0 was believed impossible; it was
  re-established on real hardware (Steam Deck LCD): patch the installed stock
  BIOS, re-sign both signature layers with the bundled certificate, arm a small
  UEFI helper that writes an Authenticated-Write `SecureFlashCertData` variable,
  stage with `h2offt -all -N`, reboot. The firmware accepts the image.

  What the working path needs, and the app now does:
  - the certificate is re-issued with the QA certificate's extensions —
    `2.5.29.1` AuthorityKeyIdentifier, `basicConstraints CA:TRUE`, `keyUsage`
    digitalSignature + keyCertSign. Without them the firmware rejected the
    image;
  - **both** signature layers are re-signed (`_IFLASH_BIOSCR2` and the PE
    Authenticode certificate), with the Authenticode hash covering complete
    sections;
  - the `SecureFlashCertData` certificate is written as an **Authenticated-Write
    (AW, attrs `0x17`)** variable by a bundled UEFI helper (`sfapp.efi`), booted
    once through `BootNext` — Linux cannot write that attribute itself;
  - `SecureFlashSetupMode = 1` must exist; the image is staged with
    `h2offt -all -N` so the resign/AW state survives until the reboot.

- New step **Self-signed 32GB flash** (two reboots): the first patches the
  installed stock BIOS for 32 GB, signs it and arms the helper; the second
  (`Finish self-signed flash`) stages the image and reboots to apply it.
- `cryptography`, `secureflash_resign.py` (with the dual-layer `sign_dual()`)
  and the self-sign identity are bundled again.

## 3.6.2

- Third-party license compliance: added `NOTICE.md` (every bundled library
  and its license — PySide6 LGPL-3.0, py7zr LGPL-2.1+, MIT/BSD others) and a
  `licenses/` folder of canonical FSF texts; `assemble.sh` now ships all of
  them inside the AppImage under `usr/share/licenses/`.

- Fix OLED detection in `image_info()` and `Verify live BIOS`: both judged a
  patched BIOS by the LCD module part numbers (`CAPABLE_MODULE_PREFIXES`), which
  don't match OLED memory — so a correctly-flashed OLED could be misreported as
  "stock / flash never took effect". OLED (all SPD entries at 0xB5/0x0A) is now
  detected by the all-entries signal; the LCD logic is unchanged.
- README banner now mentions Steam Deck LCD **& OLED**.
- AGENTS.md: corrected the stale "OLED refused" safety-gate note (OLED is
  supported; `job_flash` enforces a model match instead) and documented the
  OLED SPD detection split and the not-yet-tested-on-OLED-hardware caveat.

## 3.6.1

- Catalogue refresh scrapes F7G (OLED) files as well as F7A.

## 3.6.0

- Steam Deck OLED (F7G) support. The downloader now offers OLED 32GB images
  (stanto F7G0114 32GB, QA-signed) and the download list is filtered to the model
  of the installed BIOS. Flashing refuses an LCD image on an OLED and vice versa.

## Unreleased

- Repo cleanup after the 3.5.0 self-signed removal: stopped bundling
  `cryptography` and `secureflash_resign.py` (only the removed path used them),
  and pruned the now-dead signing/staging helpers from the app. No behaviour
  change; the offscreen self-test still passes.
- Fixed the Steam header artwork (`make_art.py`): the title no longer overlaps
  the chip glyph (layout now measures text width and fits the font).
- Reworked the app/Steam icon to stay legible at the small size the Steam library
  list shows (bold "32", chunky chip border); also emit a multi-res `icon.ico`.
- Added `AGENTS.md` / `CLAUDE.md` with architecture, safety invariants, and
  build/test instructions for contributors and agents.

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
