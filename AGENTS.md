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
the firmware verifies it natively against its built-in QA certificate. The
QA-only rule for this path stays: `job_flash` refuses non-QA-signed images.

**Self-signed images** (`job_selfsign`, restored in 3.7.0): patch the installed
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

Caveats: this has **not been confirmed on real OLED hardware** — the image is
verified QA-signed and the flash path is the same `h2offt` call, but the first
real OLED flash is the true test (backup + CH341A on hand). Never add an OLED
entry without a real URL and a verified checksum, and never relabel an LCD image
as OLED or vice versa.

## Never weaken a safety gate

These exist because the downside is a bricked device. Keep them all:

- A **verified backup** (size floor + sha256) must exist before a flash.
- **Pre-flight hard-blocks**: known model (LCD or OLED; unknown → warn), backup
  present, `h2offt` present, AC power / battery, free disk space.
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

## Vestigial code — do not rewire

A few read/analysis helpers from the removed self-signed path are still defined
but unused: `find_stock_bios`, `detect_32gb_entries`, `MOD_ENTRIES`, and the
`PRIV_DIR`/`RUNTIME_DIR` constants. They are harmless and may be useful for
diagnostics, but nothing should call them to re-enable stock-BIOS patching or
self-signed flashing (see the QA-only invariant above). Remove them if you want
the file fully pruned; don't build on them.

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
