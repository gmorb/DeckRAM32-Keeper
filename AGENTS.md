# AGENTS.md — working on DeckRAM32 Keeper

**Canonical repository: https://github.com/gmorb/DeckRAM32-Keeper** (owner
`gmorb`). Releases, issues and PRs live there; don't reference any other owner or
URL.

Instructions for an AI agent (or any contributor) editing this repo. Read this
before changing code. This app **flashes a Steam Deck's BIOS**; a bad change can
brick a device, so correctness and the safety gates matter more than features.

## What this project is

A native Qt (PySide6) desktop app, shipped as a single AppImage, that keeps the
**32 GB RAM hardware mod** working on a **Steam Deck LCD** (model 1010, BIOS
family F7A) across SteamOS updates. It does **not** reimplement flashing — it
orchestrates proven tools:

- `h2offt` — SteamOS's own flash tool (already on the device).
- `SD-APCB-Tool` (`sd_apcb_tool.py`, vendored) — used **only to read/parse**
  BIOS images (APCB/SPD tables, QA-signature detection, 32 GB-capable slots).

The app downloads or accepts a BIOS image, backs up the current firmware, runs
pre-flight checks, and flashes behind a typed confirmation.

## Two flashing paths

**QA-signed images** (`job_flash`): `h2offt <image>.fd -all` stages the image and
the firmware verifies it natively against its built-in QA certificate.
`job_flash` refuses non-QA-signed images, with **one** narrow, checksum-based
exception: a file whose digest byte-for-byte matches a vetted `KNOWN_IMAGES`
entry (`trusted_catalog_entry()`) is accepted even if it is production-signed
rather than QA-signed. This is how genuine Valve **stock** images flash (the
firmware accepts them, but they lack the "QA Certificate" string `is_qa_signed()`
looks for). The trust signal is the checksum only — never filename, size, or
self-signing — and only catalogue entries that carry a real digest can match.
Self-signed images Keeper produces are still refused by this path.

**Self-signed images** (`job_selfsign`, restored in 3.7.0; proven on LCD
and OLED; see "OLED support" below): patch the installed
stock BIOS for 32 GB, re-sign **both** signature layers (`sign_dual()` in
`secureflash_resign.py`: `_IFLASH_BIOSCR2` + PE Authenticode) with the bundled
identity, then arm the UEFI helper. The helper (`sfapp.efi`) flips
`InsydeVariableLock` and writes `SecureFlashCertData` as an **AW (0x17)**
variable + `SecureFlashSetupMode=1`; Linux cannot write AW itself. Stage with
`h2offt -all -N`, reboot — the firmware applies the image. Requirements proven
on real hardware: the certificate needs the QA-style extensions (`2.5.29.1`
AKI, `basicConstraints CA:TRUE`, `keyUsage` digitalSignature + keyCertSign),
the AW cert must be present at verification, and ImageSize must match the
staged file. `BootNext` must be cleared after the helper runs or the Deck
boots into the UEFI menu.

## Steam Deck OLED support

The app supports both the LCD (Jupiter, `F7A`) and the OLED (Galileo, `F7G`).
The model is read from the installed BIOS family. Catalogue entries carry a
`model` field (`lcd`/`oled`); `entry_model()` falls back to the BIOS prefix. The
downloader filters the list to the device model, and `job_flash` refuses an
image for the other family.

The OLED 32 GB image is stanto's `F7G0114_sign_32gb-sb-cbs-pbs.fd` (QA-signed,
md5 bd5874a8e587cac95a4f0e23e768ea52). Unlike the LCD images (which flip only
SPD entries 5-8), the OLED image flips **all 9 entries** to `0xB5/0x0A` — OLED
ships none at 32 GB. Because the LCD `CAPABLE_MODULE_PREFIXES` don't match OLED
memory, `image_info()` and `job_verify_live()` detect a patched OLED by the
all-entries-at-32GB signal instead; keep that model split if you touch either.

Caveat: the QA-signed OLED *download* has not been confirmed on real OLED
hardware (the self-signed route has). Never add an OLED entry without a real URL and a verified checksum, and never
relabel an LCD image as OLED or vice versa.

**OLED self-signed is hardware-proven and, as of 3.8.13, the OLED default.** 3.8.0
wired the OLED hero to self-sign; 3.8.1 reverted it pending hardware proof. The
OLED self-signed flow was proven on a real OLED Deck in 3.8.11 (F7G0114, 32 GB,
30,902 MB) once `sign_dual()` stopped dropping the 16-byte gap the OLED layout
keeps between the `_IFLASH_BIOSCR2` certificate and the PE certificate table, and
the **app-driven** OLED run was confirmed in 3.8.12. With both LCD and OLED proven
through the app, 3.8.13 makes the hero button the self-signed **Flash 32 GB** on
both (`on_cta`/`update_cta` route `model in ("lcd","oled")` to self-sign, unknown
to download); the QA-signed Download is the secondary route on both.

## Screen upgrade route (experimental, hidden)

`job_screen` (only with `--screen-test`) re-signs the screen maker's complete,
checksummed 32 GB image and sends it through the self-signed stages. **Not proven
on hardware. Never show it by default until DeckHD and DeckSight runs are both
confirmed.**

**Never use the vendored tool's `--screen` option for a flash.** It replaces only
the EDID. DeckHD's own patcher (github.com/DeckHD/BiosMaker) also rewrites the
display ID, panel start-up commands and timings in the controller firmware, at
flash offsets 0x0 and 0x40000, and then fixes its checksum. The tool leaves both
copies with a bad checksum. `screen_image_problem()` refuses such an image.

## Reverting to stock 16 GB

Two ways to undo the mod, both firmware-verified:
- **`job_revert16`** ("Downgrade to 16 GB" step): flashes the Deck's *installed*
  genuine stock BIOS (`find_stock_bios(model)`), after clearing any SecureFlash
  efivars. Same preflight gates and typed confirm (`RevertDialog`) as any flash.
- **Downloading a stock image**: the downloader's size filter (32 GB / 16 GB /
  all) lists a checksummed Valve stock 16 GB image; it flashes via the
  `trusted_catalog_entry()` exception above. Flashing a 16 GB image reverts.

## Never weaken a safety gate

These exist because the downside is a bricked device. Keep them all:

- A **verified backup** (size floor + sha256) must exist before a flash.
- **32 GB chips** (`hw32_gate`): a 32 GB flash needs either proof this board has
  run 32 GB (`hw32_proof.json`, written when >= 20 GB is seen and tied to the
  Wi-Fi address, not the SSD) or the user's answer in `HardwareDialog`. The
  patched SPD entries are the *factory* 16 GB parts, so a 32 GB BIOS is wrong for
  an unmodded Deck and can stop it booting. Software can't tell the two apart on a
  stock BIOS. Never default the answer to yes or infer it from anything else.
- **Never guess SPD entries.** If detection fails, refuse.
- **Pre-flight hard-blocks**: known model (LCD or OLED; unknown → block), usable
  backup (checksum matches, not the other model), `h2offt` present, AC power / battery, free disk space.
- **Model match**: `job_flash` refuses an image whose BIOS family (`F7A`=LCD,
  `F7G`=OLED) differs from the device. Never bypass this.
- **Typed `FLASH`** confirmation in the UI before flashing.
- **QA-signature requirement** on every image that reaches `job_flash`.
- **Guardian** only *alerts* when RAM drops to 16 GB; it must never flash.
- One job at a time.

If you add a flow that reaches `job_flash`, it must pass through these.

## Repo layout

```
app/deckram32.py            The whole app (single file, ~2460 lines). Qt is
                            imported lazily in build_gui(), so the module can be
                            exec-loaded for inspection without PySide6.
vendor/SD-APCB-Tool/        Vendored read tool (sd_apcb_tool.py + LICENSE).
build/assemble.sh           Builds DeckRAM32.AppDir (CPython + PySide6 + tools).
build/package.sh            Wraps the AppDir into the AppImage.
build/build.sh              assemble → headless self-test → package.
build/make_art.py           Generates ALL Steam/app art the build uses
                            (capsule/hero/header/logo/icon + icon.ico). Run into
                            an output dir. assemble.sh calls this; the icon it
                            emits is reused for the desktop entry, .DirIcon, the
                            Steam grid icon and the shortcut's icon field.
build/make_icon.py          Standalone icon generator; NOT used by the build
                            (assemble.sh uses make_art.py's icon). Vestigial.
build/make_manual.py        Renders MANUAL.md -> DeckRAM32-Keeper-Manual.pdf, a
                            sleek release PDF (needs python3-markdown + weasyprint
                            + the Inter font). build.sh runs it; the PDF is a
                            release asset (gitignored, not committed) to upload
                            alongside the AppImage.
build/make_banner.py        Generates docs/banner.png (the README banner). Needs
                            Pillow + Inter. Distinct from the Steam art; run it if
                            you restyle the README header.
build/make_social.py        Generates docs/social-preview.png (1280x640 GitHub
                            social card). Needs Pillow + Inter. Upload it under
                            the repo's Settings -> Social preview (browser-only).
docs/banner.png             README banner (committed asset; make_banner.py).
docs/social-preview.png     GitHub social preview (committed asset; make_social.py).
NOTICE.md                   Third-party components bundled in the AppImage and
                            their licenses (PySide6 LGPL-3.0, py7zr LGPL-2.1+, …).
licenses/                   Canonical FSF LGPL/GPL texts that assemble.sh copies
                            into the AppImage (usr/share/licenses/) since the Qt
                            wheels don't embed them. Keep NOTICE.md in sync if the
                            bundled dependency set changes.
README.md MANUAL.md CHANGELOG.md   MANUAL.md is the source of the PDF manual;
                            keep it current when you change user-facing behaviour.
```

## Build & test

Full build (needs a Linux x86_64 host, Python 3, pip, curl; `xvfb-run` helps):

```bash
bash build/build.sh
```

Fast checks you should run after **any** edit to `app/deckram32.py` (no PySide6
needed — the module exec-loads because Qt is lazy):

```bash
# 1. syntax
python3 -c "import ast; ast.parse(open('app/deckram32.py').read()); print('ok')"
# 2. exec-load + confirm the job table resolves
python3 -I -c "import types; s=open('app/deckram32.py').read(); m=types.ModuleType('d'); exec(compile(s,'d','exec'),m.__dict__); print(m.APP_VERSION, sorted(m.JOB_FUNCS))"
```

Offscreen GUI self-test (builds a real window, needs the bundle's PySide6 — run
against a built AppDir/AppImage):

```bash
QT_QPA_PLATFORM=offscreen ./build/DeckRAM32.AppDir/AppRun --self-test
# expect: SELF-TEST OK: DeckRAM32 Keeper <version> built a window.
```

Changing `build/make_art.py`? Regenerate into a temp dir and **look at the
output** — the title text must not overlap the chip glyph:

```bash
python3 build/make_art.py /tmp/art && ls /tmp/art
```

The real test of any flash change is on an actual Deck; there is no CI for that.

## Conventions

- One source file for the app. Keep Qt imports inside `build_gui()`.
- Bump `APP_VERSION` in `app/deckram32.py` and add a `CHANGELOG.md` entry for any
  user-visible change. Removing a feature is a minor bump (e.g. 3.4.x → 3.5.0).
- `JOB_FUNCS` is the action table; GUI buttons map to its keys (or to
  `open_*`/`pick_*` handlers). Add a job by adding the function + a `JOB_FUNCS`
  entry + a `STEPS` button.
- Catalogue of downloadable images is `KNOWN_IMAGES` (seeded, checksum-verified);
  scraped entries have no checksum and are flagged `[unverified]` — keep that
  distinction, and keep `http_get`'s http/https scheme allowlist.

## Note on the patch helpers

`find_stock_bios`, `detect_32gb_entries` and `MOD_ENTRIES` were dormant while the
app was QA-only (3.5–3.6); the **self-signed path (3.7.0) uses them again** to
patch the installed stock BIOS, so they are live code now — keep them in sync
with the SPD layout. The `PRIV_DIR`/`RUNTIME_DIR` constants from the old staging
approach are still unused and can be removed.

## Hardware facts worth knowing (so you don't repeat dead ends)

- The Deck has **two** vfat EFI partitions: `/esp` (64 MB, SteamOS ESP) and
  `/efi` (32 MB, holds `EFI/Insyde/isflash.bin` where h2offt stages). `/efi` is
  small and can be ~full.
- `h2offt … -all` requests a reboot ~3 s after staging; **use `-all -N`** when
  more steps must run before the reboot (the self-signed path does).
- `efibootmgr -c -d <disk> -p <part> -L <label> -l '\EFI\Insyde\sfapp.efi'`
  + `efibootmgr -n <num>` works on the Deck to run the UEFI helper once.
- The DMI BIOS version is read from the `$BVDT$` table, so a `32GB` version tag
  there is a valid "did the patched BIOS boot" signal. "Verify live BIOS" reads
  the actual SPD slots from a live SPI dump — that's the definitive check.
- Known-good QA-signed 32 GB images come from community maintainers (stanto,
  balika011, Shade Technik). The QA private key is Insyde's and is not derivable.
