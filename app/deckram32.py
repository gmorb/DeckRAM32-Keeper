#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
DeckRAM32 Keeper  (native edition, v3)
======================================
A Steam Deck / SteamOS themed control panel that keeps the 32GB RAM mod alive on
a Steam Deck LCD, the safe way:

    1. BACK UP the current BIOS       (you cannot recover a bad flash without it)
    2. PATCH the current stock BIOS for 32GB and sign it   (via SD-APCB-Tool)
    3. BLOCK SteamOS BIOS auto-updates  (optional; the hands-off alternative is
       to leave updates on and just re-apply after each one)
    4. FLASH once, gated behind a verified backup + typing FLASH + pre-flight OK
    +  GUARDIAN: on login it only CHECKS RAM and alerts you if it dropped to 16GB.
       It never re-flashes on its own.

This is the NATIVE edition. There is no web server, no loopback port and no
browser: the UI is a real Qt (PySide6) window. The APCB read/parse tool is
bundled INSIDE the app, so nothing is installed and no internet is needed to run
it (a network connection is only used to download BIOS images). It is meant to
ship as a single AppImage.

It flashes only genuine Insyde QA-signed images; the firmware verifies them
natively. (The old self-signed / CVE-2025-4275 re-sign path was removed in 3.5.0
because it never applied on real hardware - see CHANGELOG.)

It orchestrates proven tools, it does NOT reimplement SPI flashing:
    * h2offt                         (ships in SteamOS)
    * SD-APCB-Tool  sd_apcb_tool.py  (bundled; https://github.com/djanice1980/SD-APCB-Tool)

Use at your own risk: BIOS flashing can brick the device.  Keep a CH341A
programmer and your backup safe.  This tool adds pre-flight checks (model match,
backup sanity, AC power / battery, free space) to reduce the risk, but no
software can make a flash truly impossible to brick.

The one unavoidable prompt is the graphical polkit password dialog before the
backup and the flash: reading and writing the SPI flash needs root.

Flags:
    --self-test    build the window off-screen and exit 0   (used for CI)
    --game-mode    force Game Mode behaviour (fullscreen, best-effort polkit)
    --desktop      force Desktop Mode behaviour
    --version      print version and exit
"""

import os
import re
import sys
import time
import shlex
import shutil
import hashlib
import datetime
import struct
import json
import importlib.util
import subprocess
from shutil import which, copy2, disk_usage

# ============================================================================
#  Constants
# ============================================================================

APP_NAME     = "DeckRAM32 Keeper"
APP_VERSION  = "3.9.0-screentest1"

H2OFFT       = "/usr/share/jupiter_bios_updater/h2offt"
JUPITER_BIOS = "/usr/share/jupiter_bios"
BACKUP_DIR   = os.path.expanduser("~/BIOS_Backup")
WORK_DIR     = os.path.expanduser("~/DeckRAM32")
PRIV_DIR     = os.path.join(WORK_DIR, "priv")          # root-readable staging
RUNTIME_DIR  = os.path.join(PRIV_DIR, "runtime")       # staged copy of the bundle python
INHIBIT_DIR  = "/foxnet/bios"
INHIBIT_FILE = "/foxnet/bios/INHIBIT"
BIOS_SERVICE = "jupiter-biosupdate"

# A Steam Deck SPI flash image is 16 MiB. Treat anything well below that as a
# failed/partial dump and refuse to trust it as a recovery backup.
MIN_BIOS_BYTES = 8  * 1024 * 1024          # hard floor for a usable backup
MAX_BIOS_BYTES = 48 * 1024 * 1024          # sanity ceiling
NEED_FREE_MB   = 64                        # headroom for a backup dump
MIN_BATTERY    = 25                        # % required when not on AC power

# SPD entries the LCD patch sets to B5/0A, matched by module name because entry
# order can change between BIOS releases. These names are the FACTORY 16GB parts
# (the entry the board selects does not change when bigger chips are soldered
# on), so the patched table is WRONG for a Deck that still has its original
# chips. Checked against Valve's F7A0131/F7A0133: entry 5 (Micron) already ships
# as B5/0A, entries 6-8 (Samsung) ship as 95/02 and are changed.
CAPABLE_MODULE_PREFIXES = ("MT62F1G32D4DR", "K3LK7K70BM")

# The OLED image sets every entry. Refuse to patch a BIOS with another count.
OLED_SPD_ENTRIES = 9

# Marker appended to the BIOS version string (e.g. "F7A0133 32GB"). It shows
# up in dmidecode / /sys/class/dmi/id/bios_version, so we can tell whether the
# patched BIOS is actually the one that booted.
VERSION_TAG   = "32GB"
QA_CERT_MARK  = b"QA Certificate"          # Insyde's genuine Authenticode signer
FLASH_MARKER  = os.path.join(WORK_DIR, "last_flash.json")
HW_PROOF_FILE = os.path.join(WORK_DIR, "hw32_proof.json")   # "this board has run 32GB"

# --- 32GB image catalogue / downloader -------------------------------------
CACHE_DIR     = os.path.join(WORK_DIR, "cache")        # downloaded images + catalogue
CATALOG_FILE  = os.path.join(CACHE_DIR, "catalog.json")
HTTP_TIMEOUT  = 60
HTTP_UA       = "DeckRAM32-Keeper/" + APP_VERSION

# EDID manufacturer ids of the aftermarket screens (DeckHD / DeckSight).
# A stock panel's EDID has another id, so this detects screen-patched images.
# EDID bytes 8-9; must match the vendored tool's SCREEN_PROFILES (0x1104 = "DHD").
SCREEN_MFR_IDS = {bytes([0x11, 0x04]): "DeckHD", bytes([0x12, 0x6F]): "DeckSight"}

# Seeded catalogue of verified QA-signed 32GB images. "sha256"/"md5" are the
# expected digest of the extracted .fd (checked after download and on cache use).
KNOWN_IMAGES = [
    {"id": "evlav-F7A0133-stock16", "maintainer": "valve-evlaV",
     "title": "F7A0133 stock (16GB) - revert LCD to stock",
     "url": "https://gitlab.com/evlaV/jupiter-hw-support/-/raw/5c14655a762870754f9d8574682b6727cb640904/usr/share/jupiter_bios/F7A0133_sign.fd",
     "file": "F7A0133_sign.fd", "bios": "F7A0133", "model": "lcd",
     "screen": "stock", "ram": "16GB",
     "md5": "e0888c2513790e38e082d77e4d5755be",
     "notes": "Official Valve stock BIOS (evlaV mirror, pinned commit). 16GB - "
              "flashing this REVERTS a 32GB Deck back to stock 16GB."},
    {"id": "stanto-F7G0114-32gb", "maintainer": "stanto",
     "title": "F7G0114 32GB (Steam Deck OLED)",
     "url": "https://www.stanto.com/files/F7G0114_sign_32gb-sb-cbs-pbs.7z",
     "file": "F7G0114_sign_32gb-sb-cbs-pbs.fd", "archive": "7z",
     "bios": "F7G0114", "model": "oled", "screen": "stock", "ram": "32GB",
     "md5": "bd5874a8e587cac95a4f0e23e768ea52",
     "sha256": "e55a0fc1e9fd5f586f9b60836b6062df75bcf51a8f0ce83eff1ae564349741e4",
     "size": 17778968,
     "notes": "Genuine Insyde QA signature. Steam Deck OLED only (BIOS family F7G). "
              "All SPD entries 32GB. Unlocks Secure Boot, AMD CBS/PBS."},
    {"id": "stanto-F7A0133-32gb", "maintainer": "stanto",
     "title": "F7A0133 32GB (Secure Boot + CBS/PBS unlock)",
     "url": "https://www.stanto.com/files/F7A0133_sign_32gb-sb-cbs-pbs.7z",
     "file": "F7A0133_sign_32gb-sb-cbs-pbs.fd", "archive": "7z",
     "bios": "F7A0133", "model": "lcd", "screen": "stock", "ram": "32GB",
     "md5": "b942e799b368b2298619175542f3c9df",
     "sha256": "8bcba523191fcde08ddba85c7f6958f6d0c9a23e76deb8d9c65d7c06601bad9d",
     "size": 17778952,
     "notes": "Genuine Insyde QA signature. Plain stock screen. Unlocks Secure Boot, "
              "AMD CBS/PBS, raises PPT, no splash."},
    {"id": "balika-F7A0131-32gb", "maintainer": "balika011",
     "title": "F7A0131 32GB (plain, known-good)",
     "url": "https://balika011.hu/deck_32gb/F7A0131_32GB.fd",
     "file": "F7A0131_32GB.fd", "bios": "F7A0131", "model": "lcd", "screen": "stock", "ram": "32GB",
     "md5": "2162ad61a0b5b07f9385ba0e64765e64",
     "notes": "The historically proven 32GB image."},
    {"id": "balika-F7A0121-32gb", "maintainer": "balika011",
     "title": "F7A0121 32GB", "url": "https://balika011.hu/deck_32gb/F7A0121_32GB.fd",
     "file": "F7A0121_32GB.fd", "bios": "F7A0121", "model": "lcd", "screen": "stock", "ram": "32GB",
     "md5": "5eeb7110f6dcb0a0f1e5f8547ee338e4"},
    {"id": "balika-F7A0120-32gb", "maintainer": "balika011",
     "title": "F7A0120 32GB", "url": "https://balika011.hu/deck_32gb/F7A0120_32GB.fd",
     "file": "F7A0120_32GB.fd", "bios": "F7A0120", "model": "lcd", "screen": "stock", "ram": "32GB",
     "md5": "d5e586c679df2c7e6de72dcb52440a15"},
    {"id": "balika-F7A0131-deckhd-32gb", "maintainer": "balika011",
     "title": "F7A0131 32GB + DeckHD screen",
     "url": "https://balika011.hu/deck_32gb/F7A0131_DeckHD_32GB.fd",
     "file": "F7A0131_DeckHD_32GB.fd", "bios": "F7A0131", "model": "lcd", "screen": "deckhd", "ram": "32GB",
     "md5": "8cf8fe417f1c26862eaf2e80d210561b"},
    {"id": "shade-F7A0133-32gb-decksight", "maintainer": "shadetechnik",
     "title": "F7A0133 32GB + DeckSight screen",
     "url": "https://www.shadetechnik.com/s/F7A0133_DeckSight_32GB_signed_r04.fd",
     "file": "F7A0133_DeckSight_32GB_signed_r04.fd", "bios": "F7A0133", "model": "lcd", "screen": "decksight",
     "ram": "32GB", "md5": "d8ff24fe4fadd5981a9a5e3f0672f9d1", "size": 17778952,
     "notes": "DeckSight panel EDID - only for a DeckSight-modded screen."},
]

# Maintainers whose index page is scraped on "Refresh" to discover NEW images.
LIST_SOURCES = {
    "stanto": {"label": "stanto.com (signed, unlocks)",
               "index": "https://www.stanto.com/steam-deck/unlocking-the-steam-deck-bios-secure-boot-options-higher-tdp-and-amd-cbs-pbs-for-ram-tweaking-with-a-flash/",
               "regex": r"https://www\.stanto\.com/files/[A-Za-z0-9._+-]+\.7z"},
    "balika011": {"label": "balika011.hu (32GB images)",
                 "index": "https://balika011.hu/deck_32gb/",
                 "regex": r"[A-Za-z0-9._+-]+\.fd"},
    "shadetechnik": {"label": "shadetechnik.com (DeckSight)",
                    "index": "https://www.shadetechnik.com/decksight-bios-versions",
                    "regex": r"/s/[A-Za-z0-9._+-]+\.fd"},
}

POLKIT_AGENTS = [
    "/usr/lib/polkit-kde-authentication-agent-1",
    "/usr/libexec/polkit-kde-authentication-agent-1",
    "/usr/lib/polkit-gnome/polkit-gnome-authentication-agent-1",
    "/usr/libexec/polkit-gnome-authentication-agent-1",
]


# ============================================================================
#  Bundle / environment awareness
# ============================================================================

def app_root():
    """Directory that holds bundled resources. Inside an AppImage this is
    $APPDIR; in a plain checkout it's the folder next to this file."""
    d = os.environ.get("APPDIR")
    if d and os.path.isdir(d):
        return d
    return os.path.dirname(os.path.abspath(__file__))


APPDIR = app_root()

# Where the bundled SD-APCB-Tool lives (AppImage layout first, then dev layouts).
_VENDOR_CANDIDATES = [
    os.path.join(APPDIR, "opt", "SD-APCB-Tool"),
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "SD-APCB-Tool"),
    os.path.expanduser("~/SD-APCB-Tool"),
    os.path.join(WORK_DIR, "SD-APCB-Tool"),
]


# EXPERIMENTAL: the screen-upgrade route has never been run on a real Deck. It is
# hidden unless the app is started with --screen-test. Do not enable it by
# default until a DeckHD and a DeckSight run have both been confirmed.
SCREEN_TEST = "--screen-test" in sys.argv
SCREEN_NAMES = {"deckhd": "DeckHD", "decksight": "DeckSight"}


def is_game_mode():
    """Best-effort detection of SteamOS Game Mode (gamescope session)."""
    if "--game-mode" in sys.argv:
        return True
    if "--desktop" in sys.argv:
        return False
    de = os.environ.get("XDG_CURRENT_DESKTOP", "").lower()
    if "gamescope" in de:
        return True
    if "kde" in de or "plasma" in de:
        return False
    if os.environ.get("GAMESCOPE_WAYLAND_DISPLAY") and not os.environ.get("KDE_FULL_SESSION"):
        return True
    return False


IS_GAME_MODE = is_game_mode()


def system_python():
    """Resolve the SYSTEM python3 (never the bundled interpreter). The root
    re-sign step runs under this, with the staged 'cryptography' on PYTHONPATH,
    because the bundled interpreter inside an AppImage's FUSE mount is not
    reachable by root."""
    for cand in ("/usr/bin/python3", "/bin/python3", "/usr/local/bin/python3"):
        if os.path.isfile(cand):
            return cand
    # Last resort: PATH, but skip anything inside our own bundle.
    exe = which("python3")
    if exe and not os.path.abspath(exe).startswith(os.path.abspath(APPDIR) + os.sep):
        return exe
    return "python3"


def clean_system_env(extra_pythonpath=None):
    """Env for invoking the system python3 from inside our bundle: drop every
    variable the AppImage runtime injects (they point at bundled libs / a
    bundled home and would break a system interpreter)."""
    env = dict(os.environ)
    for k in ("LD_LIBRARY_PATH", "LD_PRELOAD", "PYTHONHOME", "PYTHONPATH",
              "PYTHONSTARTUP", "PYTHONDONTWRITEBYTECODE", "QT_PLUGIN_PATH",
              "QT_QPA_PLATFORM_PLUGIN_PATH"):
        env.pop(k, None)
    if extra_pythonpath:
        env["PYTHONPATH"] = extra_pythonpath
    return env


# ============================================================================
#  System detection
# ============================================================================

def _run(cmd, timeout=30, env=None):
    # System programs must NOT inherit the bundle's PYTHONHOME/PYTHONPATH/
    # LD_LIBRARY_PATH (they break a system python child with "No module named
    # 'encodings'"). Default to a sanitized env; callers can override.
    if env is None:
        env = clean_system_env()
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)
        return p.returncode, p.stdout.strip(), p.stderr.strip()
    except FileNotFoundError:
        return 127, "", "not found: %s" % cmd[0]
    except subprocess.TimeoutExpired:
        return 124, "", "timeout"
    except Exception as e:
        return 1, "", str(e)


def detect_bios_version():
    try:
        with open("/sys/class/dmi/id/bios_version") as f:
            v = f.read().strip()
            if v:
                return v
    except Exception:
        pass
    rc, out, _ = _run(["dmidecode", "-s", "bios-version"])
    return out.splitlines()[0].strip() if (rc == 0 and out) else None


def detect_model():
    v = detect_bios_version() or ""
    if v.startswith("F7A"):
        return "lcd"
    if v.startswith("F7G"):
        return "oled"
    return None


def bios_family(bios):
    """"lcd" for F7A BIOS versions, "oled" for F7G, else None."""
    v = bios or ""
    if v.startswith("F7A"):
        return "lcd"
    if v.startswith("F7G"):
        return "oled"
    return None


def detect_total_ram_gb():
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemTotal:"):
                    return round(int(line.split()[1]) / 1024 / 1024, 1)
    except Exception:
        return None
    return None


def ram_looks_modded(total_gb):
    return total_gb is not None and total_gb >= 20.0


def board_id():
    """Stable id of THIS mainboard/radio (hashed permanent Wi-Fi address), or
    None. Not /etc/machine-id: that travels with the SSD to another Deck."""
    try:
        base = "/sys/class/ieee80211"
        for phy in sorted(os.listdir(base)):
            with open(os.path.join(base, phy, "macaddress")) as f:
                mac = f.read().strip().lower()
            if mac and mac != "00:00:00:00:00:00":
                return hashlib.sha256(mac.encode()).hexdigest()[:16]
    except Exception:
        pass
    return None


def hw32_proven(total_gb):
    """True when this board is known to have 32GB chips fitted.

    With a stock BIOS a modded and a factory Deck both report 16GB, so software
    cannot tell them apart. The one proof is having seen this board run with
    more: record that when it happens, so it survives a SteamOS BIOS reset."""
    bid = board_id()
    try:
        with open(HW_PROOF_FILE) as f:
            known = json.load(f).get("board")
    except Exception:
        known = None
    if ram_looks_modded(total_gb):
        if bid and known != bid:
            try:
                os.makedirs(WORK_DIR, exist_ok=True)
                with open(HW_PROOF_FILE, "w") as f:
                    json.dump({"board": bid, "ram_gb": total_gb,
                               "at": datetime.datetime.now().isoformat(timespec="seconds")}, f)
            except Exception:
                pass
        return True
    return bool(bid and known == bid)


def flash_payload(data):
    """The raw 16 MB flash contents inside a .fd, or the data itself for a dump."""
    i = data.find(b"$_IFLASH_BIOSIMG")
    if i < 0:
        return data
    size = struct.unpack_from("<I", data, i + 20)[0]
    return data[i + 24:i + 24 + size]


def lcd_controller_ok(data):
    """True if both copies of the LCD Deck's embedded-controller firmware pass
    their own checksum (sum of 0x2000..0x1F7FD, stored big-endian at 0x1F7FE).

    The panel start-up commands live in that firmware. A screen patch that edits
    it without fixing the checksum - as the vendored tool's --screen option
    does - leaves the Deck's power controller with a corrupt image."""
    rom = flash_payload(data)
    if len(rom) < 0x60000:
        return False
    for base in (0, 0x40000):
        ec = rom[base:base + 0x20000]
        want = struct.unpack_from(">H", ec, 0x1F7FE)[0]
        if not want or sum(ec[0x2000:0x1F7FE]) & 0xFFFF != want:
            return False
    return True


def screen_in(data):
    """Which panel a BIOS image or dump is built for: deckhd/decksight/stock."""
    pos = 0
    while True:
        j = data.find(bytes([0, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0]), pos)
        if j < 0:
            return "stock"
        if data[j + 8:j + 10] in SCREEN_MFR_IDS:
            return SCREEN_MFR_IDS[data[j + 8:j + 10]].lower()
        pos = j + 1


def screen_image_problem(path, screen):
    """Why this file must not be used as the BIOS for that screen, or None."""
    e = trusted_catalog_entry(path) or {}
    if e.get("screen") != screen or e.get("ram") != "32GB" or entry_model(e) != "lcd":
        return "is not the checksummed %s 32 GB image" % SCREEN_NAMES.get(screen, screen)
    info = image_info(path) or {}
    if info.get("model") != "lcd" or info.get("is_32gb") is not True:
        return "is not a 32 GB Steam Deck LCD BIOS"
    with open(path, "rb") as f:
        data = f.read()
    if screen_in(data) != screen:
        return "does not contain %s support" % SCREEN_NAMES[screen]
    if not lcd_controller_ok(data):
        return "has a damaged controller section"
    return None


def image_needs_32gb(path):
    """True unless this image certainly keeps the stock 16GB memory table: a
    checksummed stock image, or no 32GB entry beyond the one Valve ships."""
    if (trusted_catalog_entry(path) or {}).get("ram") == "16GB":
        return False
    n = (image_info(path) or {}).get("spd_32gb")
    return n is None or n > 1


def hw32_gate(j, st):
    """Refuse a 32GB flash unless the 32GB chips are proven or the user has just
    confirmed them. Wrong memory settings can stop the Deck booting at all."""
    if st.get("hw32") or getattr(j, "hw_ok", False):
        return True
    j.add("BLOCKED: this Deck has never been seen running 32 GB, and 32 GB chips "
          "were not confirmed. A 32 GB BIOS on factory 16 GB chips can leave the "
          "Deck unable to boot.", "bad")
    return False


def panel_screen():
    """"deckhd"/"decksight" if the running BIOS drives a replacement screen,
    "stock" for another built-in panel, None if it cannot be read."""
    try:
        for c in sorted(os.listdir("/sys/class/drm")):
            if "eDP" not in c:
                continue
            with open(os.path.join("/sys/class/drm", c, "edid"), "rb") as f:
                e = f.read(16)
            if len(e) >= 10:
                return SCREEN_MFR_IDS.get(e[8:10], "stock").lower()
    except Exception:
        pass
    return None


def detect_updates_blocked():
    masked = False
    rc, out, _ = _run(["systemctl", "is-enabled", BIOS_SERVICE])
    if rc != 0 and "masked" in (out.lower() + " "):
        masked = True
    inhibit = os.path.exists(INHIBIT_FILE)
    return (masked or inhibit), masked, inhibit


def find_stock_bios(model=None):
    """Highest-version stock _sign.fd in the jupiter dir, restricted to this
    model's family so we never stage an OLED image on an LCD (or vice-versa)."""
    fam = {"lcd": "F7A", "oled": "F7G"}.get(model)
    try:
        cands = [f for f in os.listdir(JUPITER_BIOS)
                 if re.match(r"F7[AG]\d+_sign\.fd$", f)]
    except Exception:
        return None
    if fam:
        cands = [f for f in cands if f.startswith(fam)]
    if not cands:
        return None

    def ver(name):
        m = re.search(r"F7[AG](\d+)_sign", name)
        return int(m.group(1)) if m else -1

    cands.sort(key=ver, reverse=True)
    return os.path.join(JUPITER_BIOS, cands[0])


def find_apcb_tool():
    for base in _VENDOR_CANDIDATES:
        cand = os.path.join(base, "sd_apcb_tool.py")
        if os.path.isfile(cand):
            return cand
    return None




def http_get(url, timeout=HTTP_TIMEOUT):
    """Download a URL with a browser-ish UA. Returns bytes.
    Only http(s) is allowed - urllib also handles file:// and ftp://."""
    import urllib.request, urllib.parse
    if urllib.parse.urlparse(url).scheme not in ("https", "http"):
        raise ValueError("unsupported URL scheme: %s" % url)
    req = urllib.request.Request(url, headers={"User-Agent": HTTP_UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def http_text(url, timeout=HTTP_TIMEOUT):
    return http_get(url, timeout).decode("utf-8", "replace")


def _fd_for_name(name):
    """Best guess of the .fd file name inside an archive / at a URL."""
    base = os.path.basename(name)
    for ext in (".7z", ".zip", ".bz2", ".gz"):
        if base.lower().endswith(ext):
            return base[:-len(ext)] + ".fd"
    if base.lower().endswith(".fd"):
        return base
    return base


def _guess_bios(name):
    m = re.search(r"F7[AG]\d+", name or "")
    return m.group(0) if m else None


def _screen_of(name):
    low = (name or "").lower()
    if "deckhd" in low:
        return "deckhd"
    if "decksight" in low:
        return "decksight"
    return "stock"


def load_cached_catalog():
    try:
        with open(CATALOG_FILE) as f:
            return json.load(f) or {}
    except Exception:
        return {}


def save_cached_catalog(cat):
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        with open(CATALOG_FILE, "w") as f:
            json.dump(cat, f, indent=1)
    except Exception:
        pass


def fetch_catalog(refresh=False):
    """Return the image catalogue (seeded + previously discovered entries).

    `refresh=True` also scrapes the maintainer index pages to discover new
    files, and saves them to CATALOG_FILE so the dialog opens instantly next
    time (no network needed to show the list).
    """
    saved = load_cached_catalog()
    entries = [dict(e) for e in KNOWN_IMAGES]
    seen = {e.get("id") for e in entries}
    for e in saved.get("discovered", []):
        if e.get("id") not in seen:
            entries.append(e); seen.add(e.get("id"))
    if refresh:
        disc = []
        import urllib.parse
        for key, src in LIST_SOURCES.items():
            try:
                html = http_text(src["index"])
            except Exception:
                continue
            want_host = urllib.parse.urlparse(src["index"]).netloc
            for u in re.findall(src["regex"], html):
                url = urllib.parse.urljoin(src["index"], u)
                if urllib.parse.urlparse(url).scheme != "https":
                    continue
                if urllib.parse.urlparse(url).netloc != want_host:
                    continue          # off-domain link on a maintainer page
                base = os.path.basename(url.split("?")[0])
                low = base.lower()
                if "32gb" not in low.replace("_", "").replace("-", ""):
                    continue
                if not (low.startswith("f7a") or low.startswith("f7g")):
                    continue
                eid = "disc:%s:%s" % (key, base)
                if eid in seen:
                    continue
                disc.append({"id": eid, "maintainer": key, "title": base,
                             "url": url, "file": _fd_for_name(base),
                             "archive": "7z" if base.lower().endswith(".7z") else None,
                             "bios": _guess_bios(base), "screen": _screen_of(base),
                             "ram": "32GB", "verified": False})
                seen.add(eid)
        # keep the previously discovered list too, newest first
        saved["discovered"] = disc + [e for e in saved.get("discovered", [])
                                      if e.get("id") not in {d["id"] for d in disc}]
        saved["fetched_at"] = datetime.datetime.now().isoformat(timespec="seconds")
        save_cached_catalog(saved)
        entries += disc
    return entries


def catalog_entry_for_filename(name):
    """Catalogue entry whose file matches `name` (or None). Read-only, local."""
    base = os.path.basename(name or "")
    for e in fetch_catalog():
        f = e.get("file") or _fd_for_name(e.get("url", ""))
        if f == base:
            return e
    return None


def cached_image_path(entry):
    fname = entry.get("file") or _fd_for_name(entry.get("url", ""))
    return os.path.join(CACHE_DIR, fname)


def digest_of(path, algo="sha256"):
    try:
        h = hashlib.new(algo)
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                h.update(chunk)
        return h.hexdigest()
    except Exception:
        return None


def verify_entry_digest(path, entry):
    """True if the file matches the catalogue digest (or no digest is known)."""
    if entry.get("sha256"):
        return digest_of(path, "sha256") == entry["sha256"]
    if entry.get("md5"):
        return digest_of(path, "md5") == entry["md5"]
    return True


def trusted_catalog_entry(path):
    """Return the KNOWN_IMAGES entry this file's checksum matches, else None.

    Only entries that carry a real digest can match: a byte-for-byte match with
    a vetted catalogue image (e.g. genuine Valve stock) means the firmware will
    accept it even though it is production-signed rather than QA-signed. A bare
    entry with no digest never trusts a file. This is the ONLY way the QA gate
    is relaxed - never trust an image on filename, size, or self-signing."""
    try:
        for e in KNOWN_IMAGES:
            if not (e.get("sha256") or e.get("md5")):
                continue
            if verify_entry_digest(path, e):
                return e
    except Exception:
        pass
    return None


def extract_7z(archive_path, outdir):
    """Extract a .7z archive. Uses bundled py7zr, falls back to 7z binaries.
    Returns a list of extracted file paths (or [])."""
    os.makedirs(outdir, exist_ok=True)
    try:
        import py7zr
        with py7zr.SevenZipFile(archive_path, "r") as z:
            z.extractall(outdir)
        return [os.path.join(outdir, n) for n in os.listdir(outdir)
                if n.lower().endswith(".fd")]
    except ImportError:
        pass
    except Exception:
        return []
    for exe in ("7z", "7za", "7zz"):
        if which(exe):
            try:
                subprocess.run([exe, "x", "-y", "-o" + outdir, archive_path],
                               capture_output=True, timeout=120)
                return [os.path.join(outdir, n) for n in os.listdir(outdir)
                        if n.lower().endswith(".fd")]
            except Exception:
                pass
    return []


_IMAGE_INFO_CACHE = {}


def image_info(path):
    """Best-effort description of a .fd image.

    Returns a dict: bios (F7Axxxx from $BVDT$), tag (full version string),
    is_32gb (32GB-capable SPD slots patched?), qa_signed (genuine Insyde QA
    signature?), screen (stock/deckhd/decksight), size. Cached by path+mtime."""
    try:
        mt = os.path.getmtime(path)
    except Exception:
        return {}
    ck = (path, mt)
    if ck in _IMAGE_INFO_CACHE:
        return _IMAGE_INFO_CACHE[ck]
    info = {"path": path, "bios": None, "tag": None, "is_32gb": None,
            "qa_signed": None, "screen": "stock", "size": _safe_size(path),
            "model": None, "spd_entries": None, "spd_32gb": None}
    try:
        with open(path, "rb") as f:
            head = f.read(2)
        if head != b"MZ":
            _IMAGE_INFO_CACHE[ck] = info
            return info
        info["qa_signed"] = is_qa_signed(path)
        with open(path, "rb") as f:
            data = f.read()
    except Exception:
        return info
    try:
        i = data.find(b"$BVDT$")
        if i >= 0:
            vo = i + 0x0E
            nxt = data.find(b"$", vo)
            fl = (nxt - vo) if (nxt != -1 and 1 <= nxt - vo <= 32) else 24
            field = data[vo:vo + fl]
            k = field.find(bytes([0]))
            ver = field[:k if k >= 0 else fl].decode("ascii", "replace").strip()
            info["tag"] = ver
            info["bios"] = (ver.split()[0] if ver else None)
            info["model"] = bios_family(info["bios"])
    except Exception:
        pass
    info["screen"] = screen_in(data)
    try:
        mod = load_apcb_module(find_apcb_tool())
        if mod:
            for b in mod.find_apcb_blocks(data):
                if b.content_type != "MEMG":
                    continue
                ents = mod.parse_spd_entries(data, b.offset, b.data_size)
                info["spd_entries"] = len(ents)
                info["spd_32gb"] = sum(e.byte6 == 0xB5 and e.byte12 == 0x0A for e in ents)
                if info.get("model") == "oled":
                    # On OLED the 32GB image flips ALL of
                    # them to 0xB5/0x0A. The LCD module-name prefixes don't apply
                    # to OLED memory, so use the all-entries signal instead.
                    info["is_32gb"] = bool(ents) and all(
                        e.byte6 == 0xB5 and e.byte12 == 0x0A for e in ents)
                    break
                cap = [e for e in ents
                       if any(e.module_name.startswith(p) for p in CAPABLE_MODULE_PREFIXES)]
                if cap:
                    info["is_32gb"] = all(e.byte6 == 0xB5 and e.byte12 == 0x0A for e in cap)
                    break
    except Exception:
        pass
    _IMAGE_INFO_CACHE[ck] = info
    return info


def entry_model(e):
    """Model of a catalogue entry: its explicit "model", or from its bios."""
    return e.get("model") or bios_family(e.get("bios"))


def newest_stock_image(entries=None, model=None):
    """Newest catalogue entry for the stock (non-modded) screen + 32GB."""
    cat = entries if entries is not None else fetch_catalog()
    best = None
    for e in cat:
        if (e.get("ram") == "32GB" and (e.get("screen") or "stock") == "stock"
                and e.get("bios")):
            if model and entry_model(e) != model:
                continue
            if best is None or e["bios"] > best["bios"]:
                best = e
    return best


def load_apcb_module(tool_path):
    """Import the bundled sd_apcb_tool.py as a module (stdlib only, safe)."""
    if not tool_path or not os.path.isfile(tool_path):
        return None
    try:
        spec = importlib.util.spec_from_file_location("sd_apcb_tool", tool_path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    except Exception:
        return None


def detect_32gb_entries(stock_path, tool_path):
    """Which SPD entries hold the 32GB-capable modules in THIS BIOS?

    Only the slots for the physical 32GB modules (Micron MT62F1G32D4DR and
    Samsung K3LK7K70BM) may be flipped to 32GB. Patching the 16GB-only slots
    as well breaks memory training, and the entry order can differ between
    BIOS versions - so match by module name, not by fixed index.
    Returns 0-based indices, or None if it cannot be determined.
    """
    mod = load_apcb_module(tool_path)
    if mod is None:
        return None
    try:
        with open(stock_path, "rb") as f:
            data = f.read()
        for b in mod.find_apcb_blocks(data):
            if b.content_type != "MEMG":
                continue
            ents = mod.parse_spd_entries(data, b.offset, b.data_size)
            idx = [i for i, e in enumerate(ents)
                   if any(e.module_name.startswith(p) for p in CAPABLE_MODULE_PREFIXES)]
            if idx:
                return idx
        return None
    except Exception:
        return None


def is_qa_signed(path):
    """True when a .fd is signed with Insyde's genuine 'QA Certificate'.
    h2offt accepts such images directly, so they must NOT go through the
    CVE-2025-4275 re-sign / NVRAM injection path."""
    try:
        with open(path, "rb") as f:
            d = f.read()
        if d[:2] != b"MZ":
            return False
        pe = struct.unpack_from("<I", d, 0x3C)[0]
        if d[pe:pe + 4] != b"PE\x00\x00":
            return False
        opt = pe + 4 + 20
        magic = struct.unpack_from("<H", d, opt)[0]
        dd = opt + (112 if magic == 0x20B else 96)
        sva, ssz = struct.unpack_from("<II", d, dd + 32)
        if not sva or not ssz or sva + ssz > len(d):
            return False
        return QA_CERT_MARK in d[sva:sva + ssz]
    except Exception:
        return False


def read_flash_marker():
    try:
        with open(FLASH_MARKER) as f:
            return json.load(f)
    except Exception:
        return None




def _restore_marker(old):
    """Put back the last-flash record after a flash that did not happen."""
    try:
        if old is None:
            os.remove(FLASH_MARKER)
        else:
            with open(FLASH_MARKER, "w") as f:
                json.dump(old, f)
    except Exception:
        pass


def latest_backup():
    try:
        files = [os.path.join(BACKUP_DIR, f) for f in os.listdir(BACKUP_DIR)
                 if f.endswith((".bin", ".rom", ".fd"))]
    except Exception:
        return None
    files = [f for f in files if _safe_size(f) >= MIN_BIOS_BYTES]
    if not files:
        return None
    files.sort(key=os.path.getmtime, reverse=True)
    return files[0]


def _safe_size(path):
    try:
        return os.path.getsize(path)
    except Exception:
        return 0


def power_status():
    """Return (on_ac, battery_pct). Either may be None if undetectable."""
    base = "/sys/class/power_supply"
    on_ac, pct = None, None
    try:
        for name in os.listdir(base):
            p = os.path.join(base, name)
            try:
                ptype = open(os.path.join(p, "type")).read().strip()
            except Exception:
                continue
            if ptype == "Mains":
                try:
                    on_ac = open(os.path.join(p, "online")).read().strip() == "1"
                except Exception:
                    pass
            elif ptype == "Battery":
                try:
                    pct = int(open(os.path.join(p, "capacity")).read().strip())
                except Exception:
                    pass
    except Exception:
        pass
    return on_ac, pct


def free_mb(path):
    try:
        target = path if os.path.isdir(path) else os.path.dirname(path) or "/"
        os.makedirs(target, exist_ok=True)
        return int(disk_usage(target).free / 1024 / 1024)
    except Exception:
        return None


def sha256_file(path):
    try:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                h.update(chunk)
        return h.hexdigest()
    except Exception:
        return None


def gather_status():
    total = detect_total_ram_gb()
    model = detect_model()
    blocked, masked, inhibit = detect_updates_blocked()
    on_ac, batt = power_status()
    backup = latest_backup()
    bios = detect_bios_version()
    return {
        "bios":        bios,
        "bios_tagged": bool(bios and VERSION_TAG in bios),
        "flash_attempt": read_flash_marker(),
        "model":       model,
        "ram_gb":      total,
        "ram_modded":  ram_looks_modded(total),
        "hw32":        hw32_proven(total),
        "blocked":     blocked, "masked": masked, "inhibit": inhibit,
        "apcb_tool":   find_apcb_tool(),
        "backup":      backup,
        "backup_size": _safe_size(backup) if backup else 0,
        "h2offt":      os.path.isfile(H2OFFT),
        "on_ac":       on_ac,
        "battery":     batt,
        "free_mb":     free_mb(BACKUP_DIR),
        "game_mode":   IS_GAME_MODE,
    }


def privileged(argv):
    """Wrap so polkit (pkexec) shows a graphical password prompt."""
    if which("pkexec"):
        return ["pkexec"] + argv
    return ["sudo"] + argv


def ensure_polkit_agent():
    """Game Mode has no graphical polkit agent by default, so pkexec can't
    prompt. Best-effort: start the KDE agent if none is running. Safe no-op in
    Desktop Mode or if nothing is found."""
    if not IS_GAME_MODE:
        return
    rc, out, _ = _run(["pgrep", "-f", "authentication-agent"])
    if rc == 0 and out.strip():
        return
    for agent in POLKIT_AGENTS:
        if os.path.isfile(agent):
            try:
                subprocess.Popen([agent], stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, env=clean_system_env())
                time.sleep(1.0)
                return
            except Exception:
                pass


# ============================================================================
#  Pre-flight safety evaluation (shared by the preflight action and job_flash)
# ============================================================================

def backup_problem(path, model):
    """Why this file cannot serve as THIS Deck's recovery image, or None."""
    try:
        with open(path, "rb") as f:
            data = f.read()
    except Exception as e:
        return "cannot be read (%s)" % e
    side = path + ".sha256"
    if os.path.isfile(side):
        try:
            want = open(side).read().split()[0].lower()
        except Exception:
            want = ""
        if want != hashlib.sha256(data).hexdigest():
            return "does not match its .sha256 file - it is damaged"
    m = re.search(rb"\$BVDT\$[^F]{0,16}(F7[AG])\d{4}", data, re.S)
    fam = bios_family(m.group(1).decode()) if m else None   # no version: not judged
    if model and fam and fam != model:
        return "is from a Steam Deck %s, not this %s" % (fam.upper(), model.upper())
    return None


def preflight_checks(st):
    """Return (checks, blockers). level: 'ok' | 'warn' | 'bad'.
    A 'bad' is a brick-risk blocker that refuses the flash."""
    checks = []

    def add(key, label, level, detail):
        checks.append({"key": key, "label": label, "level": level, "detail": detail})

    if st["model"] == "lcd":
        add("model", "Steam Deck LCD", "ok", st.get("bios") or "")
    elif st["model"] == "oled":
        add("model", "Steam Deck OLED", "ok", st.get("bios") or "")
    else:
        add("model", "Model unknown", "bad",
            "Could not tell LCD from OLED. The wrong model's BIOS bricks the Deck.")

    problem = (backup_problem(st["backup"], st["model"])
               if st["backup"] and st["backup_size"] >= MIN_BIOS_BYTES else None)
    if problem:
        add("backup", "Backup not usable", "bad", "%s %s. Make a new one with Back up BIOS."
            % (os.path.basename(st["backup"]), problem))
    elif st["backup"] and st["backup_size"] >= MIN_BIOS_BYTES:
        add("backup", "Backup present", "ok",
            "%s (%.1f MB)" % (os.path.basename(st["backup"]),
                              st["backup_size"] / 1048576))
    elif st["backup"]:
        add("backup", "Backup too small", "bad",
            "%.1f MB is below the %d MB floor - looks truncated. Re-run Back up."
            % (st["backup_size"] / 1048576, MIN_BIOS_BYTES // 1048576))
    else:
        add("backup", "No backup", "bad", "Make a backup before flashing.")

    add("h2offt", "h2offt available", "ok" if st["h2offt"] else "bad",
        H2OFFT if st["h2offt"] else "Missing - are you on SteamOS?")

    if st["on_ac"] is True:
        add("power", "On AC power", "ok", "")
    elif st["on_ac"] is False:
        if st["battery"] is not None and st["battery"] < MIN_BATTERY:
            add("power", "On battery, %d%%" % st["battery"], "bad",
                "Plug in the charger. A flash on low battery risks a brick.")
        else:
            add("power", "On battery", "bad",
                "Plug in the charger before flashing.")
    else:
        pct = (" (%d%%)" % st["battery"]) if st["battery"] is not None else ""
        add("power", "Power state unknown" + pct, "warn",
            "Could not read AC status. Make sure the charger is connected.")

    if st["free_mb"] is None:
        add("disk", "Disk space unknown", "warn", "")
    elif st["free_mb"] < NEED_FREE_MB:
        add("disk", "Low disk space", "warn",
            "%d MB free in %s (want %d)." % (st["free_mb"], BACKUP_DIR, NEED_FREE_MB))
    else:
        add("disk", "Disk space OK", "ok", "%d MB free" % st["free_mb"])

    blockers = [c for c in checks if c["level"] == "bad"]
    return checks, blockers


# ============================================================================
#  Privileged-step staging  (the brick-safety-critical part)
# ============================================================================

def _bundle_usr():
    u = os.path.join(APPDIR, "usr")
    return u if os.path.isdir(u) else None












# ============================================================================
#  Job engine  (one job at a time, on a worker thread, streamed via signals)
# ============================================================================

def _backup_path(st):
    os.makedirs(BACKUP_DIR, exist_ok=True)
    name = "bios-backup-%s-%s.bin" % (st.get("bios") or "unknown",
                                      datetime.datetime.now().strftime("%Y%m%d-%H%M%S"))
    return os.path.join(BACKUP_DIR, name)


def job_backup(j):
    j.set_step("backup")
    st = gather_status()
    if not st["h2offt"]:
        j.add("h2offt not found - are you on SteamOS?", "bad"); return False
    if st["free_mb"] is not None and st["free_mb"] < NEED_FREE_MB:
        j.add("Only %d MB free in %s; need ~%d. Free some space first."
              % (st["free_mb"], BACKUP_DIR, NEED_FREE_MB), "bad")
        return False
    ensure_polkit_agent()
    out = _backup_path(st)
    j.add("Dumping current BIOS to %s (a password prompt will appear)." % out)
    rc = j.popen_stream("backup", privileged([H2OFFT, out, "-O"]))
    size = _safe_size(out)
    if rc == 0 and os.path.exists(out) and size >= MIN_BIOS_BYTES:
        j.backup_ok = True
        digest = sha256_file(out)
        if digest:
            try:
                with open(out + ".sha256", "w") as f:
                    f.write("%s  %s\n" % (digest, os.path.basename(out)))
            except Exception:
                pass
        _write_backup_readme()
        j.add("Backup OK (%.1f MB). sha256 %s"
              % (size / 1048576, (digest[:16] + "...") if digest else "n/a"), "ok")
        j.add("COPY IT OFF THE DECK now and keep it safe - it is your only "
              "recovery if a flash goes wrong.", "warn")
        return True
    if rc == 0 and 0 < size < MIN_BIOS_BYTES:
        j.add("Backup file is only %.1f MB (expected ~16). Treating as FAILED. "
              "Do NOT flash." % (size / 1048576), "bad")
    else:
        j.add("Backup did not produce a valid file. Do NOT flash.", "bad")
    return False


def _write_backup_readme():
    try:
        p = os.path.join(BACKUP_DIR, "READ_ME_FIRST.txt")
        if os.path.exists(p):
            return
        with open(p, "w") as f:
            f.write(
                "Steam Deck BIOS backups\n"
                "=======================\n\n"
                "These .bin files are full SPI dumps of your Deck's BIOS.\n"
                "Copy them to another computer / USB stick. If a flash ever\n"
                "bricks the Deck, a CH341A programmer + one of these images is\n"
                "how you recover. The .sha256 file lets you verify integrity:\n"
                "    sha256sum -c <file>.sha256\n")
    except Exception:
        pass




def job_block(j):
    ensure_polkit_agent()
    j.add("Blocking BIOS auto-updates (password prompt will appear).")
    # Masking is what must work; the INHIBIT file is extra (the root filesystem
    # is read-only on SteamOS, so creating it may fail).
    script = ("systemctl mask %s || exit 1; "
              "{ mkdir -p %s && touch %s; } || echo 'note: INHIBIT file not created'; "
              "echo blocked"
              % (shlex.quote(BIOS_SERVICE), shlex.quote(INHIBIT_DIR),
                 shlex.quote(INHIBIT_FILE)))
    rc = j.popen_stream("block", privileged(["bash", "-c", script]))
    j.add("BIOS auto-updates blocked." if rc == 0 else "Block failed.",
          "ok" if rc == 0 else "bad")
    return rc == 0


def job_unblock(j):
    ensure_polkit_agent()
    j.add("Unblocking BIOS auto-updates.")
    script = ("systemctl unmask %s || exit 1; rm -f %s; "
              "rmdir -p %s 2>/dev/null || true; echo unblocked"
              % (shlex.quote(BIOS_SERVICE), shlex.quote(INHIBIT_FILE),
                 shlex.quote(INHIBIT_DIR)))
    rc = j.popen_stream("unblock", privileged(["bash", "-c", script]))
    j.add("BIOS auto-updates allowed again." if rc == 0 else "Unblock failed.",
          "ok" if rc == 0 else "bad")
    return rc == 0


def job_flash(j, patched):
    j.set_step("flash")
    st = gather_status()

    # Hard brick-risk gates. These refuse, they don't just warn.
    _, blockers = preflight_checks(st)
    if blockers:
        for b in blockers:
            j.add("BLOCKED: %s - %s" % (b["label"], b["detail"]), "bad")
        j.add("Flash refused by pre-flight checks. Fix the items above.", "bad")
        return False

    if not (st["backup"] or j.backup_ok):
        j.add("No valid BIOS backup found. Make a backup first.", "bad"); return False
    if not patched or not os.path.isfile(patched):
        j.add("No BIOS image selected. Download or pick a QA-signed image first.", "bad")
        return False
    if _safe_size(patched) < MIN_BIOS_BYTES:
        j.add("Selected file looks too small (%.1f MB)."
              % (_safe_size(patched) / 1048576), "bad"); return False

    # Only genuine Insyde QA-signed images can be flashed: h2offt stages them and
    # the firmware verifies them against its built-in QA certificate. Self-signed
    # images need the two-stage path in job_selfsign and are refused here.
    qa_signed = is_qa_signed(patched)
    trusted = None if qa_signed else trusted_catalog_entry(patched)
    if not qa_signed and not trusted:
        j.add("This image is NOT QA-signed and does not match any known-good "
              "catalogue image, so it is refused here. Use Flash 32 GB (which signs "
              "and flashes your own BIOS), or Download a BIOS image.", "bad")
        return False
    if trusted and not qa_signed:
        j.add("Flashing genuine Valve stock (%s), verified by checksum against the "
              "catalogue. This reverts the Deck to stock %s."
              % (trusted.get("title") or trusted.get("bios") or "?",
                 trusted.get("ram") or ""), "warn")
    # The image must be for this model: an F7A (LCD) image on an OLED, or vice
    # versa, is the wrong firmware family. Not knowing is not good enough.
    info = image_info(patched) or {}
    known = trusted or trusted_catalog_entry(patched) or {}
    img_model = info.get("model") or entry_model(known)
    dev_model = st.get("model")
    if not img_model:
        j.add("Could not tell which Steam Deck model this image is for. Refusing "
              "to flash.", "bad")
        return False
    if img_model != dev_model:
        j.add("Model mismatch: this is a Steam Deck %s but the image is a %s "
              "BIOS (%s). Refusing to flash."
              % (dev_model.upper(), img_model.upper(), info.get("bios") or "?"), "bad")
        return False
    if image_needs_32gb(patched) and not hw32_gate(j, st):
        return False
    if qa_signed:
        j.add("This .fd carries Insyde's genuine QA signature - h2offt accepts it "
              "directly and the firmware verifies it natively.", "acc")

    ensure_polkit_agent()
    j.add("FLASHING. Do NOT touch the power. The Deck reboots automatically on "
          "success.", "warn")
    j.add("After it reboots, the first boot re-trains RAM (memory size changed) and may "
          "sit on the boot logo for up to ~10 min - this is NORMAL. Do NOT force-reboot "
          "early: interrupting the retrain can drop it back to 16GB. Only if stuck well "
          "past ~10 min, hold POWER ~15s to force off, then press Power to boot.", "warn")
    st_now = gather_status()
    if not st_now.get("blocked"):
        j.add("Reminder: BIOS auto-updates are not blocked - SteamOS may revert this on a "
              "later boot. Run 'Block updates' to keep the mod.", "warn")
    _log_boot_issues(j, "flashing")
    if _aw_cert_note():
        j.add("An authenticated SecureFlashCertData variable is present (left over "
              "from a self-signed flash). Linux cannot delete it, and the firmware "
              "keeps verifying against it - if this QA flash appears to do nothing, "
              "redo the flash through Flash 32 GB (self-signed).", "warn")
    # Genuine Insyde-signed image: h2offt stages it and the firmware verifies it
    # against the built-in QA certificate. Clear any SecureFlash variables left
    # over from an earlier (now-removed) self-signed attempt so they cannot interfere.
    script = (
        "set -e; "
        "echo '== clearing any old SecureFlash NVRAM state =='; "
        "for v in SecureFlashCertData SecureFlashSetupMode SecureFlashInfo; do "
        "p=/sys/firmware/efi/efivars/$v-382af2bb-ffff-abcd-aaee-cce099338877; "
        "if [ -e $p ]; then chattr -i $p 2>/dev/null || true; "
        "rm -f $p 2>/dev/null || true; fi; done; "
        "if [ -e /sys/firmware/efi/efivars/SecureFlashCertData-382af2bb-ffff-abcd-aaee-cce099338877 ]; "
        "then echo 'WARNING: an authenticated SecureFlashCertData survived cleanup - "
        "a QA flash may be ignored by the firmware (see README Known issues).'; fi; "
        "echo '== clearing leftover self-signed boot state =='; "
    ) + _boot_clean_shell() + (
        "echo '== staging firmware with h2offt =='; "
        + _h2offt_shell(patched, "-all") +
        "echo '== done; reboot to apply =='"
    )
    rc = j.popen_stream("flash", privileged(["bash", "-c", script]))
    if rc == 0:
        try:
            os.makedirs(WORK_DIR, exist_ok=True)
            with open(FLASH_MARKER, "w") as f:
                json.dump({
                    "at": datetime.datetime.now().isoformat(timespec="seconds"),
                    "file": os.path.basename(patched),
                    "path": patched,
                    "mode": "qa-direct",
                    "bios_before": st.get("bios"),
                    "sha256": sha256_file(patched),
                }, f)
        except Exception:
            pass
        j.add("Flash staged. Reboot to apply, then re-open to confirm 32GB.", "ok")
        j.add("After the reboot, check the RAM size, or run Verify live BIOS. (The "
              "BIOS version text does not change for downloaded images.)", "acc")
    else:
        j.add("Flash reported an error. If the Deck still boots, your old BIOS is "
              "intact - do not reboot into a half-written state; re-run or recover "
              "from your backup.", "bad")
    return rc == 0



# --- self-signed SecureFlash path (v3.7.0) ---------------------------------
SELFSIGN_STATE      = os.path.join(WORK_DIR, "selfsign_state.json")
SELFSIGN_BOOT_LABEL = "DeckRAM32 SelfSign"
SELFSIGN_EFI_REL    = "EFI/Insyde/sfapp.efi"
SELFSIGN_SETUP_PATH = "/sys/firmware/efi/efivars/SecureFlashSetupMode-382af2bb-ffff-abcd-aaee-cce099338877"
SELFSIGN_CERT_PATH  = "/sys/firmware/efi/efivars/SecureFlashCertData-382af2bb-ffff-abcd-aaee-cce099338877"


def selfsign_asset(name):
    tool = find_apcb_tool()
    if not tool:
        return None
    pth = os.path.join(os.path.dirname(tool), name)
    return pth if os.path.isfile(pth) else None


def load_resign_module():
    pth = selfsign_asset("secureflash_resign.py")
    if not pth:
        return None
    try:
        spec = importlib.util.spec_from_file_location("secureflash_resign", pth)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    except Exception:
        return None


def read_selfsign_state():
    try:
        with open(SELFSIGN_STATE) as f:
            return json.load(f)
    except Exception:
        return None


def write_selfsign_state(d):
    try:
        os.makedirs(WORK_DIR, exist_ok=True)
        with open(SELFSIGN_STATE, "w") as f:
            json.dump(d, f)
    except Exception:
        pass


def clear_selfsign_state():
    try:
        os.remove(SELFSIGN_STATE)
    except Exception:
        pass


def _current_boot_id():
    """A value that changes on every boot - used to tell whether the Deck has
    actually rebooted since the self-signed helper was armed."""
    try:
        with open("/proc/sys/kernel/random/boot_id") as f:
            return f.read().strip()
    except Exception:
        return ""


def find_insyde_esp():
    u"""The ESP that holds EFI/Insyde (where h2offt stages isflash.bin)."""
    for mnt in ("/efi", "/esp", "/boot/efi"):
        if os.path.isdir(os.path.join(mnt, "EFI", "Insyde")):
            return mnt
    return None



def _boot_clean_shell():
    """Shell snippet (root, set -e safe) that drops leftover one-shot self-sign
    boot state: the 'DeckRAM32 SelfSign' boot entry, BootNext, and the
    SecureFlash variables.  Deleting the entry with efibootmgr -B also removes
    it from BootOrder, so a stale helper can no longer be tried on every boot.
    Nothing here assumes a particular boot manager (Clover etc.)."""
    return (
        "efibootmgr | awk -v L='%s' 'index($0,L){print substr($1,5,4)}' | "
        "while read n; do efibootmgr -b \"$n\" -B >/dev/null 2>&1 || true; done; "
        "efibootmgr -N >/dev/null 2>&1 || true; "
    ) % SELFSIGN_BOOT_LABEL


def stale_boot_issues():
    """Leftover boot state from an earlier (failed or abandoned) flash attempt
    that can send the Deck into the boot menu instead of SteamOS.  A one-shot
    self-sign 'arm' creates a 'DeckRAM32 SelfSign' boot entry and sets
    BootNext; if the attempt never finished, a stale BootNext / helper entry
    (and, in builds before 3.8.6, its promotion to the front of BootOrder) can
    make the next boot land in the menu with no visible reason.

    Read-only: efibootmgr and the efivarfs files work unprivileged.  Returns a
    list of human-readable issue strings ([] when clean)."""
    issues = []
    try:
        rc, out, _ = _run(["efibootmgr"])
    except Exception:
        return issues
    if rc != 0:
        return issues
    order, helper = "", []
    for ln in out.splitlines():
        t = ln.strip()
        if t.startswith("BootNext:"):
            issues.append("stale BootNext = %s (a one-shot helper is still armed)"
                          % t.split(":", 1)[1].strip())
        elif t.startswith("BootOrder:"):
            order = t.split(":", 1)[1].strip()
        elif t.startswith("Boot") and SELFSIGN_BOOT_LABEL in t:
            helper.append(t[4:8])
    if helper:
        issues.append("leftover '%s' boot entry (%s)"
                      % (SELFSIGN_BOOT_LABEL, ", ".join(helper)))
        if order and order.split(",")[0] in helper:
            issues.append("the helper entry is FIRST in BootOrder (boot menu on "
                          "every boot)")
    if os.path.isfile(SELFSIGN_CERT_PATH) or os.path.isfile(SELFSIGN_SETUP_PATH):
        issues.append("leftover SecureFlash variables from a previous attempt")
    return issues


def _aw_cert_note():
    """True when an authenticated SecureFlashCertData is present.  An AW variable
    cannot be removed from Linux (chattr -i + rm return success but the variable
    stays), so a QA flash after a self-signed attempt can be silently ignored by
    the firmware.  Surface it instead of pretending the cleanup worked."""
    try:
        with open(SELFSIGN_CERT_PATH, "rb") as f:
            attrs = struct.unpack("<I", f.read(4))[0]
        return bool(attrs & 0x10) or bool(attrs & 0x20)
    except Exception:
        return False


def _h2offt_shell(image, flags):
    """Shell snippet running h2offt. It returns 194 on success (seen on a real
    Deck), so accept 0 and 194; any other code ends the script with that code
    instead of being reported as a successful flash."""
    return ("rc=0; %s %s %s || rc=$?; "
            "if [ $rc -ne 0 ] && [ $rc -ne 194 ]; then "
            "echo \"h2offt failed with code $rc\" >&2; exit $rc; fi; "
            % (shlex.quote(H2OFFT), shlex.quote(image), flags))


def armed_state():
    """The self-sign state if it is armed AND its image still exists, else None."""
    ss = read_selfsign_state() or {}
    if ss.get("phase") == "armed" and os.path.isfile(ss.get("image") or ""):
        return ss
    return None


def _log_boot_issues(j, where):
    """Report leftover boot state (if any) in the activity log.  The caller's
    root script then clears it (see _boot_clean_shell())."""
    issues = stale_boot_issues()
    if issues:
        for it in issues:
            j.add("Leftover boot state from a previous flash: %s" % it, "warn")
        j.add("Clearing it before %s so the next boot stays on SteamOS." % where, "acc")
    return issues


def _selfsign_stage(j, state):
    """Second stage of the self-signed path: the UEFI helper has run, so the AW
    certificate and SecureFlashSetupMode are in place. Stage the image with
    h2offt (-N: no auto reboot) and reboot so the firmware applies it."""
    j.set_step("selfsign")
    img = state.get("image")
    if not img or not os.path.isfile(img):
        j.add("The self-signed image is missing - re-run the self-signed flash.", "bad")
        clear_selfsign_state(); return False
    # Check this first: variables left by an older attempt can already be there.
    if state.get("boot_id") and state.get("boot_id") == _current_boot_id():
        j.add("Not rebooted yet - the UEFI helper runs at boot and sets up "
              "SecureFlash. Reboot the Deck first, then press Finish 32 GB flash.", "warn")
        return False                # keep the armed state so it survives the reboot
    # Things may have changed since the first stage (charger, image, SSD moved).
    st = gather_status()
    _, blockers = preflight_checks(st)
    if blockers:
        for b in blockers:
            j.add("BLOCKED: %s - %s" % (b["label"], b["detail"]), "bad")
        j.add("Not finished. Fix the items above, then press Finish 32 GB flash again.", "bad")
        return False
    if state.get("board") and board_id() and state["board"] != board_id():
        j.add("This flash was prepared on a different Steam Deck. Starting over.", "bad")
        clear_selfsign_state(); return False
    j.hw_ok = getattr(j, "hw_ok", False) or bool(state.get("hw_ok"))
    if not hw32_gate(j, st):
        clear_selfsign_state(); return False
    if ((image_info(img) or {}).get("model") != st["model"]
            or (state.get("sha256") and state["sha256"] != sha256_file(img))):
        j.add("The prepared image changed or is not for this Deck. Run Flash 32 GB "
              "again.", "bad")
        clear_selfsign_state(); return False
    if not (os.path.isfile(SELFSIGN_SETUP_PATH) and os.path.isfile(SELFSIGN_CERT_PATH)):
        j.add("The UEFI helper did not set up SecureFlash on the last boot - "
              "starting over. Run the self-signed flash again to re-arm.", "bad")
        clear_selfsign_state(); return False
    ensure_polkit_agent()
    j.add("Staging the self-signed image and rebooting to let the firmware apply it.", "acc")
    if state.get("screen"):
        j.add("The original screen is expected to go black after this. Use the external "
              "monitor, run Verify live BIOS, and only then swap the screen.", "warn")
    script = (
        "set -e; "
        # h2offt returns 194 even when it staged fine, so do not trust its code
        # here: a good stage leaves an identical isflash.bin on the ESP (seen on
        # the LCD and OLED runs). Without it, stop before touching anything else.
        "%s %s -all -N || echo \"note: h2offt exit code $?\"; "
        "ok=; for m in /efi /esp /boot/efi; do "
        "cmp -s %s $m/EFI/Insyde/isflash.bin && ok=1; done; "
        "[ -n \"$ok\" ] || { echo 'the image was not staged - not rebooting' >&2; exit 1; }; "
        "efibootmgr | awk -v L='%s' 'index($0,L){print substr($1,5,4)}' | "
        "while read n; do efibootmgr -b $n -B >/dev/null 2>&1 || true; done; "
        "efibootmgr -N >/dev/null 2>&1 || true; "
        "sync; systemctl reboot"
        % (shlex.quote(H2OFFT), shlex.quote(img), shlex.quote(img), SELFSIGN_BOOT_LABEL)
    )
    old_marker = read_flash_marker()
    try:
        with open(FLASH_MARKER, "w") as f:
            json.dump({"at": datetime.datetime.now().isoformat(timespec="seconds"),
                       "file": os.path.basename(img), "path": img,
                       "mode": "self-signed", "sha256": sha256_file(img)}, f)
    except Exception:
        pass
    clear_selfsign_state()
    rc = j.popen_stream("stage", privileged(["bash", "-c", script]))
    if rc == 0:
        j.add("Flash staged. The Deck is rebooting; the first boot re-trains RAM "
              "and may sit on the boot logo for a while.", "ok")
    else:
        # e.g. the password prompt was cancelled: keep the armed state, the
        # helper's certificate is still in place and Finish can be retried.
        write_selfsign_state(state)
        _restore_marker(old_marker)
        j.add("Not staged - the old BIOS is still in place. You can press Finish "
              "32 GB flash again.", "bad")
    return rc == 0


def _selfsign_prepare_and_arm(j):
    """First stage: patch the installed stock BIOS for 32 GB, sign BOTH layers
    with our own (extended) certificate, then arm a one-shot BootNext for the
    UEFI helper that writes the AW SecureFlashCertData variable. Reboots."""
    j.set_step("selfsign")
    st = gather_status()
    if st.get("model") not in ("lcd", "oled"):
        j.add("Self-signed flash needs a Steam Deck LCD or OLED (model unknown).", "bad")
        return False
    _, blockers = preflight_checks(st)
    if blockers:
        for b in blockers:
            j.add("BLOCKED: %s - %s" % (b["label"], b["detail"]), "bad")
        j.add("Self-signed flash refused by pre-flight checks.", "bad"); return False
    if not (st.get("backup") or j.backup_ok):
        j.add("No valid BIOS backup found. Make a backup first.", "bad"); return False
    if not hw32_gate(j, st):
        return False
    scr = panel_screen()
    if scr in ("deckhd", "decksight") and not getattr(j, "to_stock_screen", False):
        j.add("This Deck runs a %s screen BIOS. Flash 32 GB builds from Valve's stock "
              "BIOS, which does not support that screen. Use Download a BIOS image and "
              "pick the %s build." % (scr, scr), "bad")
        return False
    _log_boot_issues(j, "arming")
    tool, stock = st.get("apcb_tool"), find_stock_bios(st.get("model"))
    if not tool or not stock:
        j.add("Could not find the patch tool or the installed stock BIOS.", "bad"); return False
    key = selfsign_asset("selfsign_key.pem")
    if not key:
        j.add("The bundled self-sign assets are missing - this build is broken.", "bad")
        return False
    os.makedirs(WORK_DIR, exist_ok=True)
    base = os.path.basename(stock).replace("_sign.fd", "")
    out = os.path.join(WORK_DIR, base + "_32GB_selfsign.fd")
    cmd = [sys.executable, tool, "modify", stock, out, "--target", "32",
           "--tag", VERSION_TAG, "--signing-key", key]
    if st.get("model") == "oled":
        # The OLED 32GB image patches ALL nine SPD slots (the LCD patch only
        # flips the 32GB-capable module slots). Pass every index explicitly.
        n = (image_info(stock) or {}).get("spd_entries")
        if n != OLED_SPD_ENTRIES:
            j.add("This BIOS has %s memory entries, not the %d this patch was proven "
                  "with. Refusing to guess." % (n, OLED_SPD_ENTRIES), "bad")
            return False
        entries = list(range(OLED_SPD_ENTRIES))
        for e in entries:
            cmd += ["--entry", str(e)]
        j.add("Patching %s for 32 GB (all nine SPD slots, OLED)." % stock)
    else:
        entries = detect_32gb_entries(stock, tool)
        if not entries:
            j.add("Could not find the known memory entries in this BIOS. Refusing to "
                  "guess.", "bad")
            return False
        for e in entries:
            cmd += ["--entry", str(e)]
        j.add("Patching %s for 32 GB (slots %s)."
              % (stock, ", ".join(str(e + 1) for e in entries)))
    rc = j.popen_stream("patch", cmd, cwd=os.path.dirname(tool), clean_env=False)
    if rc != 0 or _safe_size(out) < MIN_BIOS_BYTES:
        j.add("Patch failed or produced an undersized file.", "bad"); return False
    return _selfsign_sign_and_arm(j, st, out)


def _selfsign_sign_and_arm(j, st, out, screen=None):
    """Sign both layers of `out` in place with the bundled identity, check the
    result, arm the UEFI helper for the next boot and reboot."""
    key = selfsign_asset("selfsign_key.pem")
    cert = selfsign_asset("selfsign_cert.der")
    sfapp = selfsign_asset("sfapp.efi")
    resign = load_resign_module()
    if not (key and cert and sfapp and resign):
        j.add("The bundled self-sign assets are missing - this build is broken.", "bad")
        return False
    try:
        from cryptography.hazmat.primitives.serialization import load_pem_private_key
        with open(key, "rb") as f:
            k = load_pem_private_key(f.read(), None)
        with open(cert, "rb") as f:
            der = f.read()
        with open(out, "rb") as f:
            raw = f.read()
        signed = resign.sign_dual(raw, k, der)
        with open(out, "wb") as f:
            f.write(signed)
    except Exception as e:
        j.add("Re-signing failed: %s" % e, "bad"); return False
    made = image_info(out) or {}
    if (made.get("is_32gb") is not True or made.get("model") != st["model"]
            or made.get("screen") != (screen or "stock")
            or flash_payload(signed) != flash_payload(raw)):
        j.add("The patched image failed its self-check. Nothing was flashed.", "bad")
        return False
    j.add("Patched and signed (both layers): %s (%.1f MB)" % (out, _safe_size(out) / 1048576), "ok")
    # The AppImage is a per-user FUSE mount (user_id=1000): root - the arm
    # script runs under pkexec - cannot read files inside it (Permission
    # denied). Stage the helper into the user's work dir, which root can read.
    try:
        sfapp_local = os.path.join(WORK_DIR, "sfapp.efi")
        if os.path.abspath(sfapp) != os.path.abspath(sfapp_local):
            copy2(sfapp, sfapp_local)
        os.chmod(sfapp_local, 0o644)
        sfapp = sfapp_local
    except Exception as e:
        j.add("Could not stage the UEFI helper: %s" % e, "bad"); return False
    ensure_polkit_agent()
    # The Deck's /efi ESP is mounted 0700 root-only and through autofs, so the
    # unprivileged app cannot see EFI/Insyde (and findmnt reports the autofs
    # source "systemd-1"). Resolve the ESP and its block device inside the
    # privileged script, and create EFI/Insyde if it does not exist yet.
    # Arm WITHOUT rebooting, so success is known from the exit status; the reboot
    # is a separate fire-and-forget call afterwards.
    script = r"""set -e
ESP=
for m in /efi /esp /boot/efi; do [ -d "$m/EFI/Insyde" ] && { ESP="$m"; break; }; done
if [ -z "$ESP" ]; then for m in /efi /esp /boot/efi; do [ -d "$m/EFI" ] && { ESP="$m"; break; }; done; fi
[ -n "$ESP" ] || { echo "no ESP with EFI/Insyde was found" >&2; exit 1; }
mkdir -p "$ESP/EFI/Insyde"
cp %s "$ESP/EFI/Insyde/sfapp.efi"
SRC=$(findmnt -no SOURCE -T "$ESP/EFI/Insyde" | tail -1)
DISK=/dev/$(lsblk -no PKNAME "$SRC" | head -1)
PART=$(cat /sys/class/block/"$(basename "$SRC")"/partition)
efibootmgr | awk -v L='%s' 'index($0,L){print substr($1,5,4)}' | while read n; do efibootmgr -b "$n" -B >/dev/null 2>&1 || true; done
efibootmgr -N >/dev/null 2>&1 || true
for v in SecureFlashCertData SecureFlashSetupMode SecureFlashInfo; do
p=/sys/firmware/efi/efivars/$v-382af2bb-ffff-abcd-aaee-cce099338877
if [ -e "$p" ]; then chattr -i "$p" 2>/dev/null || true; rm -f "$p" 2>/dev/null || true; fi
done
ORIG_ORDER=$(efibootmgr | awk '/^BootOrder:/{print $2}')
efibootmgr -c -d "$DISK" -p "$PART" -L '%s' -l '\EFI\Insyde\sfapp.efi' >/dev/null
# efibootmgr -c PREPENDS the new entry to BootOrder. Restore the original order
# so that, after BootNext runs the helper once, the firmware boots the normal
# BootOrder again - otherwise the helper entry is tried again and the firmware
# drops into its boot menu (no Clover assumed; any BootOrder is restored).
if [ -n "$ORIG_ORDER" ]; then
  efibootmgr -o "$ORIG_ORDER" >/dev/null 2>&1 || echo "warning: could not restore BootOrder ($ORIG_ORDER)" >&2
else
  echo "warning: no BootOrder was found before creating the helper entry" >&2
fi
NUM=$(efibootmgr | awk -v L='%s' 'index($0,L){print substr($1,5,4)}' | head -1)
[ -n "$NUM" ] || { echo "no boot entry was created" >&2; exit 1; }
efibootmgr -n "$NUM" >/dev/null
""" % (shlex.quote(sfapp), SELFSIGN_BOOT_LABEL, SELFSIGN_BOOT_LABEL, SELFSIGN_BOOT_LABEL)
    j.add("Arming the UEFI helper for the next boot...", "acc")
    rc = j.popen_stream("arm", privileged(["bash", "-c", script]))
    if rc != 0:
        j.add("Arming the UEFI helper failed - no changes were applied.", "bad")
        return False
    write_selfsign_state({"phase": "armed", "image": out, "sha256": sha256_file(out),
                          "board": board_id(), "hw_ok": True, "screen": screen,
                          "boot_id": _current_boot_id()})
    j.add("Armed. Rebooting to run the UEFI helper; reopen the app afterwards and "
          "press Finish 32 GB flash.", "ok")
    j.popen_stream("reboot", privileged(["bash", "-c", "sync; systemctl reboot"]))
    return True


def job_selfsign(j):
    """Self-signed SecureFlash flash, two stages one reboot apart.

    Stage 1: patch the installed stock BIOS for 32 GB, sign both layers with the
    bundled certificate, arm the UEFI helper via BootNext, reboot.
    Stage 2 (after the helper ran): stage the image with h2offt -all -N, reboot.
    The firmware then applies the self-signed image - no QA key needed.
    """
    state = armed_state()
    if state:
        return _selfsign_stage(j, state)
    if not getattr(j, "confirmed", False):
        j.add("Nothing is prepared to finish. Press Flash 32 GB to start.", "bad")
        clear_selfsign_state(); return False
    return _selfsign_prepare_and_arm(j)


def job_screen(j):
    """EXPERIMENTAL (--screen-test): flash the screen maker's 32 GB BIOS through the
    self-signed route, so a certificate left by an earlier self-signed flash does
    not make the firmware ignore it.

    The maker's image is used complete and unmodified apart from its signatures.
    Never build one with the vendored tool's --screen option: it swaps the EDID but
    not the panel start-up commands, and breaks the controller checksum."""
    j.set_step("screen")
    if not SCREEN_TEST or not getattr(j, "confirmed", False):
        j.add("The screen upgrade test is not enabled.", "bad"); return False
    if armed_state():
        j.add("Another flash is already prepared. Finish that one first.", "bad")
        return False
    screen = getattr(j, "screen", None)
    if screen == "stock":
        j.to_stock_screen = True
        j.add("Preparing 32 GB for the original Steam Deck screen.", "acc")
        return _selfsign_prepare_and_arm(j)
    st = gather_status()
    if st.get("model") != "lcd":
        j.add("DeckHD and DeckSight only fit the Steam Deck LCD.", "bad"); return False
    _, blockers = preflight_checks(st)
    if blockers:
        for b in blockers:
            j.add("BLOCKED: %s - %s" % (b["label"], b["detail"]), "bad")
        return False
    if not (st.get("backup") or j.backup_ok):
        j.add("No valid BIOS backup found. Make a backup first.", "bad"); return False
    if not hw32_gate(j, st):
        return False
    entry = next((e for e in KNOWN_IMAGES if e.get("screen") == screen
                  and e.get("ram") == "32GB" and (e.get("sha256") or e.get("md5"))), None)
    if screen not in SCREEN_NAMES or not entry:
        j.add("No checksummed image is available for that screen.", "bad"); return False
    j.entry = entry
    ok = job_download(j)
    src, j.last_patched = j.last_patched, None
    j.set_step("screen")
    if not ok or not src:
        return False
    problem = screen_image_problem(src, screen)
    if problem:
        j.add("Not flashing: %s %s." % (os.path.basename(src), problem), "bad")
        return False
    if (image_info(src) or {}).get("bios", "") < (st.get("bios") or ""):
        j.add("This image is based on an older BIOS (%s) than the installed %s."
              % (image_info(src)["bios"], st["bios"]), "warn")
    _log_boot_issues(j, "arming")
    out = os.path.join(WORK_DIR, "%s_%s_32GB_selfsign.fd"
                       % (image_info(src)["bios"], SCREEN_NAMES[screen]))
    try:
        copy2(src, out)
    except Exception as e:
        j.add("Could not prepare the image: %s" % e, "bad"); return False
    return _selfsign_sign_and_arm(j, st, out, screen)


def job_revert16(j):
    """Flash the installed stock BIOS to undo the 32 GB mod (back to 16 GB).

    The stock BIOS already on the device is genuine Valve firmware, so h2offt
    flashes it directly - no signing or self-sign path needed. Gated behind the
    same pre-flight + backup checks as a flash."""
    j.set_step("revert16")
    st = gather_status()
    _, blockers = preflight_checks(st)
    if blockers:
        for b in blockers:
            j.add("BLOCKED: %s - %s" % (b["label"], b["detail"]), "bad")
        j.add("Downgrade refused by pre-flight checks.", "bad"); return False
    if not (st.get("backup") or j.backup_ok):
        j.add("No valid BIOS backup found. Make a backup first.", "bad"); return False
    stock = find_stock_bios(st.get("model"))
    if not stock or _safe_size(stock) < MIN_BIOS_BYTES:
        j.add("Could not find the installed stock BIOS to revert to.", "bad"); return False
    ensure_polkit_agent()
    j.add("Reverting to the stock 16 GB BIOS: %s" % stock, "acc")
    _log_boot_issues(j, "reverting")
    # Clear any leftover self-signed SecureFlash state, then flash the genuine
    # stock image (firmware verifies it natively) and let h2offt reboot.
    script = (
        "set -e; "
        "for v in SecureFlashCertData SecureFlashSetupMode SecureFlashInfo; do "
        "p=/sys/firmware/efi/efivars/$v-382af2bb-ffff-abcd-aaee-cce099338877; "
        "if [ -e $p ]; then chattr -i $p 2>/dev/null || true; "
        "rm -f $p 2>/dev/null || true; fi; done; "
        "if [ -e /sys/firmware/efi/efivars/SecureFlashCertData-382af2bb-ffff-abcd-aaee-cce099338877 ]; "
        "then echo 'WARNING: an authenticated SecureFlashCertData survived cleanup - "
        "a QA flash may be ignored by the firmware (see README Known issues).'; fi; "
    ) + _boot_clean_shell() + (
        _h2offt_shell(stock, "-all")
    )
    old_marker = read_flash_marker()
    try:
        with open(FLASH_MARKER, "w") as f:
            json.dump({"at": datetime.datetime.now().isoformat(timespec="seconds"),
                       "file": os.path.basename(stock), "path": stock,
                       "mode": "revert-stock-16gb", "sha256": sha256_file(stock)}, f)
    except Exception:
        pass
    rc = j.popen_stream("flash", privileged(["bash", "-c", script]))
    if rc == 0:
        j.add("Stock BIOS staged. The Deck reboots and comes back at 16 GB.", "ok")
    else:
        _restore_marker(old_marker)
        j.add("The revert did not complete. If the Deck restarts at 16 GB it did apply; "
              "otherwise the current BIOS is unchanged.", "bad")
    return rc == 0


def job_verify_live(j):
    """Dump the LIVE SPI flash and check whether the 32GB SPD patch is in it.

    This is the definitive answer to "did the flash apply?": if the SPD slots
    in the live flash are 0xB5/0x0A the patched BIOS is running (and a 16GB
    result means memory training fell back); if they are 0x95/0x02 the flash
    never took effect.
    """
    j.set_step("verify")
    st = gather_status()
    if not st["h2offt"]:
        j.add("h2offt not found - are you on SteamOS?", "bad"); return False
    mod = load_apcb_module(st["apcb_tool"])
    if mod is None:
        j.add("The bundled patch tool could not be loaded for analysis.", "bad")
        return False
    os.makedirs(WORK_DIR, exist_ok=True)
    dump = os.path.join(WORK_DIR, "live_dump.bin")
    ensure_polkit_agent()
    j.add("Dumping the live SPI flash (password prompt)...")
    rc = j.popen_stream("dump", privileged([H2OFFT, dump, "-O"]))
    size = _safe_size(dump)
    if rc != 0 or size < MIN_BIOS_BYTES:
        j.add("Could not read the live flash (%.1f MB) - no verification possible."
              % (size / 1048576), "bad"); return False
    try:
        with open(dump, "rb") as f:
            data = f.read()
    except Exception as e:
        j.add("Could not read the dump: %s" % e, "bad"); return False
    memg = [b for b in mod.find_apcb_blocks(data) if b.content_type == "MEMG"]
    if not memg:
        j.add("No APCB MEMG block found in the live dump.", "bad"); return False
    # The "patched" signal differs by model:
    #  - LCD: stock firmware ALREADY has the Micron 32GB-capable slot (entry 5) at
    #    0xB5/0x0A, so counting "any 0xB5/0x0A slot" would wrongly flag stock as
    #    patched. The real signal is the OTHER 32GB-capable slots (the Samsung
    #    K3LK7K70BM entries, stock 0x95/0x02) reading 0xB5/0x0A.
    #  - OLED: ships NO slot at 32GB and its 32GB image flips ALL of them, and the
    #    LCD module-name prefixes don't match OLED memory - so use the all-slots
    #    signal (every entry at 0xB5/0x0A).
    # A raw dump has no .fd header, so image_info() cannot name its model.
    dev_model = (image_info(dump) or {}).get("model") or st.get("model")
    capable = capable_ok = already = total = 0
    for b in memg:
        try:
            ents = mod.parse_spd_entries(data, b.offset, b.data_size)
        except Exception as ex:
            j.add("  MEMG @0x%08X: could not parse SPD (%s)" % (b.offset, ex), "warn")
            continue
        slots = [(i + 1, e.byte6, e.byte12) for i, e in enumerate(ents)]
        total += len(slots)
        already += sum(1 for _, b6, b12 in slots if b6 == 0xB5 and b12 == 0x0A)
        for e in ents:
            if any(e.module_name.startswith(p) for p in CAPABLE_MODULE_PREFIXES):
                capable += 1
                if e.byte6 == 0xB5 and e.byte12 == 0x0A:
                    capable_ok += 1
        j.add("  MEMG @0x%08X checksum %s: %s"
              % (b.offset, "VALID" if b.checksum_valid else "INVALID",
                 ", ".join("%d:%02X/%02X" % s for s in slots)), "dim")
    if dev_model == "lcd":
        scr = screen_in(data)
        j.add("Screen support in the live BIOS: %s"
              % SCREEN_NAMES.get(scr, "original Steam Deck screen"), "acc")
        if scr != "stock" and not lcd_controller_ok(data):
            j.add("The controller section of the live BIOS fails its checksum.", "warn")
    tagged = VERSION_TAG.encode() in data
    j.add("BIOS version tag '%s' present in live flash: %s"
          % (VERSION_TAG, "YES" if tagged else "no"), "ok" if tagged else "warn")
    if dev_model == "oled":
        patched = bool(total and already == total)
        j.add("SPD entries at 0xB5/0x0A (OLED - all must be 32GB): %d of %d"
              % (already, total), "ok" if patched else "bad")
    else:
        patched = bool(capable and capable_ok == capable)
        j.add("32GB-capable slots patched: %d of %d (all SPD slots at 0xB5/0x0A: %d)"
              % (capable_ok, capable, already), "ok" if patched else "bad")
    if patched:
        j.add("LIVE BIOS IS PATCHED. A 16GB result therefore means memory training "
              "fell back to the 16GB config.", "ok")
    else:
        j.add("LIVE BIOS IS STOCK - the flash never took effect.", "bad")
    return patched


def job_refresh_catalog(j):
    """Scrape the maintainer index pages for new 32GB images (saved to cache)."""
    j.set_step("catalog")
    j.add("Refreshing the 32GB image catalogue from the maintainer pages...")
    try:
        cat = fetch_catalog(refresh=True)
    except Exception as e:
        j.add("Catalogue refresh failed: %s" % e, "bad"); return False
    j.add("Catalogue: %d image(s) known (cached in %s)." % (len(cat), CATALOG_FILE), "ok")
    best = newest_stock_image(cat)
    if best:
        j.add("Newest signed 32GB image for a stock screen: %s (%s)"
              % (best.get("bios") or "?", best.get("maintainer") or "?"), "acc")
    return True


def job_download(j):
    """Download a catalogue image (cached), verify its digest, extract if needed and
    stage it as the prepared patch for the QA-direct flash path."""
    j.set_step("download")
    e = getattr(j, "entry", None)
    if not e:
        j.add("No image selected.", "bad"); return False
    os.makedirs(CACHE_DIR, exist_ok=True)
    os.makedirs(WORK_DIR, exist_ok=True)
    fname = e.get("file") or _fd_for_name(e.get("url", ""))
    dest = os.path.join(CACHE_DIR, fname)
    # reuse the cache when the digest still matches
    if (os.path.isfile(dest) and _safe_size(dest) >= MIN_BIOS_BYTES
            and verify_entry_digest(dest, e)):
        j.add("Using cached %s" % fname, "ok")
    else:
        j.add("Downloading %s ..." % e.get("url"))
        try:
            raw = http_get(e["url"])
        except Exception as ex:
            j.add("Download failed: %s" % ex, "bad"); return False
        j.add("Downloaded %.1f MB." % (len(raw) / 1048576), "dim")
        tmp = dest + ".part"
        try:
            with open(tmp, "wb") as f:
                f.write(raw)
        except Exception as ex:
            j.add("Could not save the download: %s" % ex, "bad"); return False
        is_7z = raw[:6] == bytes([0x37, 0x7A, 0xBC, 0xAF, 0x27, 0x1C])
        if is_7z or (e.get("archive") or "").lower() == "7z":
            j.add("Extracting the .7z archive...")
            out = extract_7z(tmp, CACHE_DIR)
            try:
                os.unlink(tmp)
            except Exception:
                pass
            if not out:
                j.add("Could not extract the archive (py7zr/7z unavailable?)", "bad")
                return False
            got = None
            for o in out:
                if os.path.basename(o) == fname:
                    got = o; break
            if not got:
                got = max(out, key=_safe_size)
            if os.path.abspath(got) != os.path.abspath(dest):
                try:
                    os.replace(got, dest)
                except Exception as ex:
                    j.add("Could not stage the extracted file: %s" % ex, "bad"); return False
        else:
            os.replace(tmp, dest)
    # verify + describe
    if not verify_entry_digest(dest, e):
        j.add("Checksum MISMATCH for %s - the download is not what the catalogue "
              "expects. Not using it." % fname, "bad")
        return False
    if _safe_size(dest) < MIN_BIOS_BYTES:
        j.add("Downloaded file is too small (%.1f MB)." % (_safe_size(dest) / 1048576), "bad")
        return False
    info = image_info(dest)
    if info.get("is_32gb") is False:
        j.add("WARNING: this image does NOT have the 32GB SPD patch.", "warn")
    qa = info.get("qa_signed")
    j.add("Image: %s  BIOS %s  %s  screen=%s  %s"
          % (fname, info.get("bios") or "?", "QA-signed" if qa else "self-signed",
             info.get("screen") or "stock",
             "32GB patched" if info.get("is_32gb") else "NOT 32GB patched"),
          "acc" if qa else "warn")
    trusted = None if qa else trusted_catalog_entry(dest)
    if not qa and not trusted:
        j.add("This image is NOT QA-signed and does not match any known-good "
              "catalogue image. Self-signed images cannot be flashed on current "
              "Steam Deck firmware, so it will not be staged. Pick a QA-signed or "
              "known stock image instead.", "bad")
        return False
    staged = os.path.join(WORK_DIR, fname)
    try:
        if os.path.abspath(dest) != os.path.abspath(staged):
            copy2(dest, staged)
    except Exception as ex:
        j.add("Could not stage the image: %s" % ex, "bad"); return False
    j.last_patched = staged
    if qa:
        j.add("Ready to flash: %s (QA-signed - flashes directly, firmware-verified)."
              % os.path.basename(staged), "ok")
    else:
        j.add("Ready to flash: %s (genuine Valve stock, %s - firmware-verified by "
              "checksum). NOTE: this is a %s image; flashing it REVERTS your Deck to "
              "stock. To stay 32 GB, use a 32 GB image instead."
              % (os.path.basename(staged), e.get("ram") or "stock",
                 e.get("ram") or "stock"), "warn")
    if not (e.get("sha256") or e.get("md5")):
        j.add("NOTE: no known checksum for this image (scraped from the maintainer "
              "page) - integrity not verified against a known digest.", "warn")
    return True


def job_preflight(j):
    st = gather_status()
    checks, blockers = preflight_checks(st)
    j.add("Pre-flight check:", "acc")
    for c in checks:
        j.add("  %s - %s%s" % (c["label"], c["level"].upper(),
                               (": " + c["detail"]) if c["detail"] else ""),
              c["level"] if c["level"] != "warn" else "warn")
    if blockers:
        j.add("NOT ready to flash: %d blocker(s) above." % len(blockers), "bad")
        return False
    j.add("All critical checks passed. You may flash (you'll still type FLASH).", "ok")
    return True




def job_guardian(j):
    os.makedirs(WORK_DIR, exist_ok=True)
    checker = os.path.join(WORK_DIR, "guardian_check.py")
    with open(checker, "w") as f:
        f.write(_GUARDIAN_SRC)
    os.chmod(checker, 0o755)
    unit_dir = os.path.expanduser("~/.config/systemd/user")
    os.makedirs(unit_dir, exist_ok=True)
    # Use the SYSTEM python3, not the bundled one: the service must keep working
    # when the AppImage is not mounted. The guardian only reads /proc/meminfo
    # and calls notify-send, so it needs no third-party libraries.
    with open(os.path.join(unit_dir, "deckram32-guardian.service"), "w") as f:
        f.write(_GUARDIAN_UNIT % (system_python(), checker))
    _run(["systemctl", "--user", "daemon-reload"])
    rc, out, err = _run(["systemctl", "--user", "enable", "--now",
                         "deckram32-guardian.service"])
    j.add("Guardian installed (check-only; never flashes). " + (out or err or "enabled"),
          "ok" if rc == 0 else "warn")
    return rc == 0


# ---- Steam library integration (shortcut with a clean name + custom art) ----

ART_DIR = os.path.join(APPDIR, "art")
STEAM_APPNAME = "DeckRAM32 Keeper"


GRID_SUFFIXES = [("capsule.png", "%dp.png"),      # vertical capsule (grid thumbnail)
                 ("hero.png",    "%d_hero.png"),  # hero banner
                 ("logo.png",    "%d_logo.png"),  # transparent logo
                 ("header.png",  "%d.png"),       # horizontal capsule
                 ("icon.png",    "%d_icon.png")]  # icon


def _import_vdf():
    try:
        import vdf
        return vdf
    except Exception:
        return None


def _steam_configs():
    roots = [
        os.path.expanduser("~/.local/share/Steam/userdata"),
        os.path.expanduser("~/.steam/steam/userdata"),
        os.path.expanduser("~/.var/app/com.valvesoftware.Steam/.local/share/Steam/userdata"),
    ]
    cfgs = []
    for r in roots:
        try:
            for uid in os.listdir(r):
                if uid.isdigit() and uid != "0":
                    c = os.path.join(r, uid, "config")
                    os.makedirs(c, exist_ok=True)
                    cfgs.append(c)
        except Exception:
            pass
    return cfgs


def _copy_grid_art(grid, appid):
    os.makedirs(grid, exist_ok=True)
    n = 0
    for src, pat in GRID_SUFFIXES:
        s = os.path.join(ART_DIR, src)
        if os.path.isfile(s):
            try:
                copy2(s, os.path.join(grid, pat % appid)); n += 1
            except Exception:
                pass
    return n


def steam_appid(exe_q, appname):
    import binascii
    return (binascii.crc32((exe_q + appname).encode("utf-8")) | 0x80000000) & 0xffffffff


def _as_signed32(u):
    return u - 0x100000000 if u >= 0x80000000 else u


def _new_entry(appname, exe_q, startdir_q, icon, appid):
    return {
        "appid": _as_signed32(appid),
        "AppName": appname, "Exe": exe_q, "StartDir": startdir_q, "icon": icon,
        "ShortcutPath": "", "LaunchOptions": "",
        "IsHidden": 0, "AllowDesktopConfig": 1, "AllowOverlay": 1,
        "OpenVR": 0, "Devkit": 0, "DevkitGameID": "", "DevkitOverrideAppID": 0,
        "LastPlayTime": 0, "FlatpakAppID": "", "tags": {},
    }


def add_steam_shortcut(j, target, appname):
    """Merge a Steam shortcut (clean name) + custom art using the canonical 'vdf'
    format. ONLY safe to call with Steam fully closed (the caller enforces this).

    Safety: backs up shortcuts.vdf; writes atomically; then re-reads and VERIFIES
    that every pre-existing shortcut is still present AND its appid is unchanged
    (a changed appid is what orphans library collections). Any mismatch -> full
    rollback to the original bytes, and the add is skipped. Returns (configs, appid)."""
    vdf = _import_vdf()
    if vdf is None:
        j.add("The 'vdf' library is missing from this build.", "warn")
        return 0, 0
    exe_q = '"%s"' % target
    startdir_q = '"%s"' % os.path.dirname(target)
    icon = os.path.join(ART_DIR, "icon.png")
    if not os.path.isfile(icon):
        icon = target
    appid = steam_appid(exe_q, appname)
    cfgs = _steam_configs()
    if not cfgs:
        return 0, appid
    done = 0
    for cfg in cfgs:
        vdfpath = os.path.join(cfg, "shortcuts.vdf")
        raw = None
        try:
            data = {"shortcuts": {}}
            if os.path.isfile(vdfpath):
                raw = open(vdfpath, "rb").read()
                bak = vdfpath + ".deckram32.bak"
                if not os.path.exists(bak):
                    try:
                        open(bak, "wb").write(raw)
                    except Exception:
                        pass
                data = vdf.binary_loads(raw, mapper=dict)
            shortcuts = data.get("shortcuts", {}) or {}
            # name -> appid for every existing shortcut; none of these may change
            orig = {}
            for e in shortcuts.values():
                orig[e.get("AppName", "")] = e.get("appid")
            kept = [e for e in shortcuts.values()
                    if e.get("AppName") != appname and e.get("Exe") != exe_q]
            new_map = {str(i): e for i, e in enumerate(kept)}
            new_map[str(len(new_map))] = _new_entry(appname, exe_q, startdir_q, icon, appid)
            out = vdf.binary_dumps({"shortcuts": new_map})
            tmp = vdfpath + ".tmp"
            with open(tmp, "wb") as f:
                f.write(out)
            os.replace(tmp, vdfpath)
            # VERIFY: all originals present with identical appids (ours may be new)
            check = vdf.binary_loads(open(vdfpath, "rb").read(), mapper=dict).get("shortcuts", {})
            post = {e.get("AppName", ""): e.get("appid") for e in check.values()}
            good = all(n in post and post[n] == a for n, a in orig.items() if n != appname)
            if not good:
                if raw is not None:
                    open(vdfpath, "wb").write(raw)
                else:
                    try:
                        os.remove(vdfpath)
                    except Exception:
                        pass
                j.add("Safety check failed for a Steam profile; restored your original "
                      "shortcuts and skipped the add (your categories are untouched).", "bad")
                continue
            _copy_grid_art(os.path.join(cfg, "grid"), appid)
            done += 1
        except Exception as e:
            if raw is not None:
                try:
                    open(vdfpath, "wb").write(raw)
                except Exception:
                    pass
            j.add("Steam profile %s left unchanged (%s)."
                  % (os.path.basename(os.path.dirname(cfg)), e), "warn")
    return done, appid


def place_art_only(j, target):
    """Read-only: find our shortcut's appid (e.g. created by steamos-add-to-steam)
    and drop artwork into each grid. Never writes shortcuts.vdf."""
    vdf = _import_vdf()
    if vdf is None:
        return 0
    exe_q = '"%s"' % target
    n = 0
    for cfg in _steam_configs():
        vdfpath = os.path.join(cfg, "shortcuts.vdf")
        if not os.path.isfile(vdfpath):
            continue
        try:
            sc = vdf.binary_loads(open(vdfpath, "rb").read(), mapper=dict).get("shortcuts", {})
        except Exception:
            continue
        for e in sc.values():
            ex = e.get("Exe", "") or ""
            if target in ex or exe_q == ex:
                ap = e.get("appid")
                if ap is not None:
                    _copy_grid_art(os.path.join(cfg, "grid"), int(ap) & 0xffffffff); n += 1
    return n


def job_launcher(j):
    """Add a Desktop-Mode menu entry (safe) and apply custom artwork to an EXISTING
    Steam shortcut (read-only lookup).

    IMPORTANT: this app deliberately does NOT create or edit Steam's shortcuts.vdf.
    Editing that file can disturb your Steam library categories/collections, so the
    safe flow is: you add the Non-Steam game yourself in Steam (a two-click native
    action), then this applies the artwork by reading the shortcut's id. We only
    ever write image files into the grid folder - never Steam's shortcut file."""
    appimage = os.environ.get("APPIMAGE")
    if appimage and os.path.isfile(appimage):
        target = appimage
        exec_line = shlex.quote(target)
        custom_ok = True
    else:
        target = os.path.abspath(__file__)
        exec_line = "/usr/bin/env python3 %s" % shlex.quote(target)
        custom_ok = False
        try:
            os.chmod(target, 0o755)
        except Exception:
            pass

    # Desktop menu entry (Desktop Mode). This lives in ~/.local/share/applications
    # and has nothing to do with Steam's shortcuts, so it is safe.
    icon = "application-x-executable"
    for cand in (os.path.join(ART_DIR, "icon.png"), os.path.join(APPDIR, "deckram32.png")):
        if os.path.isfile(cand):
            try:
                os.makedirs(WORK_DIR, exist_ok=True)
                copy2(cand, os.path.join(WORK_DIR, "icon.png"))
                icon = os.path.join(WORK_DIR, "icon.png")
            except Exception:
                icon = cand
            break
    appdir = os.path.expanduser("~/.local/share/applications")
    os.makedirs(appdir, exist_ok=True)
    with open(os.path.join(appdir, "deckram32-keeper.desktop"), "w") as f:
        f.write(_DESKTOP % (exec_line, icon))
    _run(["update-desktop-database", appdir])
    j.add("Added 'DeckRAM32 Keeper' to the app menu (Desktop Mode).", "ok")

    rc, out, _ = _run(["pgrep", "-x", "steam"])
    steam_running = (rc == 0 and out.strip() != "")

    # SAFETY GATE: only edit Steam's library when Steam is FULLY CLOSED. Writing
    # shortcuts.vdf while Steam runs is what corrupted library categories before.
    if steam_running:
        j.add("Steam is OPEN - not touching the Steam library while it's running "
              "(that's what messed up categories before).", "warn")
        j.add("FULLY QUIT Steam first, then press this again: in Game Mode hold the STEAM "
              "button > Power > 'Exit to Desktop', or in Desktop Mode right-click the Steam "
              "tray icon > Quit. (Returning to Desktop is NOT enough - Steam must be closed.)",
              "warn")
        arts = place_art_only(j, target)   # safe: only writes image files
        if arts:
            j.add("(Refreshed artwork on an existing shortcut; restart Steam to see it.)", "acc")
        return True

    # Steam closed -> safe to write the shortcut (clean name + art), with verify/rollback.
    if custom_ok:
        try:
            added, _appid = add_steam_shortcut(j, target, STEAM_APPNAME)
        except Exception as e:
            j.add("Steam add failed (%s); your shortcuts were left intact." % e, "warn")
            added = 0
        if added > 0:
            j.add("Added to Steam as '%s' with custom artwork (%d profile%s). Start Steam "
                  "/ Game Mode to see it." % (STEAM_APPNAME, added, "" if added == 1 else "s"),
                  "ok")
            return True
        j.add("Could not add to Steam automatically (no Steam profile, or safety "
              "rollback). You can add it manually below.", "warn")

    if which("steamos-add-to-steam"):
        j.add("Manual option: Steam > Add a Non-Steam Game > %s" % target, "acc")
    else:
        j.add("To add it: Steam > Add a Game (bottom-left) > Add a Non-Steam Game > %s"
              % target, "acc")
    return True


# ============================================================================
#  Guardian + launcher templates
# ============================================================================

_GUARDIAN_SRC = r'''#!/usr/bin/env python3
# DeckRAM32 Keeper guardian: CHECK ONLY. It never flashes anything.
import os, time, subprocess
LOG = os.path.expanduser("~/DeckRAM32/guardian.log")
def ram_gb():
    try:
        for l in open("/proc/meminfo"):
            if l.startswith("MemTotal:"):
                return round(int(l.split()[1]) / 1024 / 1024, 1)
    except Exception:
        return None
g = ram_gb()
active = g is not None and g >= 20.0
os.makedirs(os.path.dirname(LOG), exist_ok=True)
try:
    open(LOG, "a").write("%s  RAM=%s  %s\n" % (
        time.strftime("%Y-%m-%d %H:%M:%S"), g, "OK" if active else "32GB-OFF"))
except Exception:
    pass
if not active:
    try:
        subprocess.run(["notify-send", "-u", "critical", "DeckRAM32 Keeper",
            "32GB is NOT active (RAM=%s GB). Open DeckRAM32 Keeper to restore it." % g])
    except Exception:
        pass
'''

_GUARDIAN_UNIT = """[Unit]
Description=DeckRAM32 Keeper - check-only RAM guardian (never flashes)
After=graphical-session.target

[Service]
Type=oneshot
ExecStart=%s %s

[Install]
WantedBy=default.target
"""

_DESKTOP = """[Desktop Entry]
Type=Application
Name=DeckRAM32 Keeper
GenericName=Steam Deck 32GB RAM mod keeper
Comment=Back up, patch and keep the 32GB RAM mod alive on Steam Deck LCD and OLED
Exec=%s
Icon=%s
Terminal=false
StartupWMClass=DeckRAM32
Categories=Utility;System;Settings;
Keywords=bios;ram;32gb;steamdeck;flash;
"""


# ============================================================================
#  The jobs that each button runs
# ============================================================================

JOB_FUNCS = {
    "backup":    job_backup,
    "block":     job_block,
    "unblock":   job_unblock,
    "preflight": job_preflight,
    "selfsign":  job_selfsign,
    "screen":    job_screen,
    "revert16":  job_revert16,
    "verify_live": job_verify_live,
    "download":    job_download,
    "catalog":     job_refresh_catalog,
    "guardian":  job_guardian,
    "launcher":  job_launcher,
}


# ============================================================================
#  Qt front-end
# ============================================================================

def build_gui():
    """Imported lazily so the module can be inspected without Qt present."""
    from PySide6.QtCore import Qt, QThread, QTimer, Signal, QObject
    from PySide6.QtGui import QFont, QColor
    from PySide6.QtWidgets import (
        QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
        QLabel, QPushButton, QTextEdit, QFrame, QDialog, QLineEdit, QSizePolicy,
        QScrollArea, QFileDialog, QComboBox, QCheckBox, QListWidget, QGraphicsDropShadowEffect,
    )

    def add_shadow(w, blur=22, dy=5, alpha=150):
        """Soft drop shadow for depth. One effect per widget (never nest)."""
        try:
            eff = QGraphicsDropShadowEffect(w)
            eff.setBlurRadius(blur)
            eff.setXOffset(0)
            eff.setYOffset(dy)
            eff.setColor(QColor(0, 0, 0, alpha))
            w.setGraphicsEffect(eff)
        except Exception:
            pass
        return w

    ACCENT = "#1a9fff"
    OK     = "#5bc88a"
    WARN   = "#e3b23c"
    DANGER = "#ff5d5d"
    FAINT  = "#5f7084"
    MUTED  = "#93a2b6"
    LOGCLS = {"cmd": "#9d8dff", "ok": OK, "warn": WARN, "bad": DANGER,
              "acc": ACCENT, "dim": FAINT, "": "#e8eef6"}

    QSS = """
    QMainWindow, QWidget#root, QWidget#shell { background: #080b11; }
    QScrollArea#scroll, QScrollArea#scroll > QWidget > QWidget { background: #080b11; }
    QFrame#sidebar { background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                     stop:0 #0e141f, stop:1 #0a0e16); border-right: 1px solid #1d2635; }
    QPushButton.nav { text-align: left; border: 1px solid transparent; border-radius: 9px;
        padding: 8px 12px; color: #cdd6e3; font-size: 13px; font-weight: 600; background: transparent; }
    QPushButton.nav:hover { background: #141d2c; border-color: #263349; }
    QPushButton.nav:pressed { background: #10151e; }
    QPushButton.nav:disabled { color: #46566a; }
    QPushButton.navd { color: #ff9d9d; }
    QPushButton.navd:hover { background: #1c1216; border-color: #3a2330; }
    QLabel { color: #e9eef7; }
    QLabel#title { font-size: 21px; font-weight: 800; letter-spacing: 0.3px; color: #f4f8ff; }
    QLabel#meta  { color: %(faint)s; font-size: 12px; }
    QLabel#big   { font-size: 56px; font-weight: 800; color: #f4f8ff; }
    QLabel#unit  { color: %(muted)s; font-size: 18px; font-weight: 700; }
    QLabel#cap   { color: %(faint)s; font-size: 12px; letter-spacing: 0.3px; }
    QLabel#verdict { font-size: 16px; font-weight: 700; }
    QLabel#sub   { color: %(muted)s; font-size: 12px; }

    QFrame.card  {
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #192231, stop:1 #111722);
        border: 1px solid #27344a; border-radius: 16px;
    }
    QFrame.fact  {
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #161d2a, stop:1 #10151f);
        border: 1px solid #222d40; border-radius: 13px;
    }
    QLabel.factk { color: %(faint)s; font-size: 11px; font-weight: 700; letter-spacing: 0.6px; }
    QLabel.factv { font-size: 15px; font-weight: 700; }
    QLabel.factd { color: %(muted)s; font-size: 11px; }

    QLabel#pill  { color: %(muted)s; font-size: 12px; font-weight: 600;
                   border: 1px solid #30405a; border-radius: 13px; padding: 6px 13px;
                   background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                               stop:0 #1b2534, stop:1 #141b27); }

    QPushButton#cta {
        min-height: 56px; border: 1px solid #2f9bff; border-radius: 13px;
        color: #ffffff; font-size: 16px; font-weight: 700; letter-spacing: 0.3px;
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #32a8ff, stop:1 #1479d8);
    }
    QPushButton#cta:hover {
        border-color: #63bdff;
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #4cb6ff, stop:1 #1f89ec);
    }
    QPushButton#cta:pressed {
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #1479d8, stop:1 #1067c0);
    }
    QPushButton#cta:disabled { background: #1b2430; color: #5a6b80; border-color: #243040; }

    QFrame#routep { border: 1px solid #2f9bff; border-radius: 16px;
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #163a5e, stop:1 #112235); }

    QPushButton.pill { border: 1px solid #27344a; border-radius: 12px; padding: 10px 14px;
        color: #e9eef7; font-size: 13px; font-weight: 700; text-align: center;
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #18202e, stop:1 #121824); }
    QPushButton.pill:hover { border-color: #3a7bd0;
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #1f2b3d, stop:1 #161e2c); }
    QPushButton.pill:pressed { background: #10151e; }
    QPushButton.pill:disabled { color: #4a5868; background: #0e131b; border-color: #1a212c; }
    QPushButton.pilld { color: #ff9d9d; border-color: #4a2733; }
    QPushButton.pilld:hover { border-color: #b23b3b; }

    QPushButton.step {
        text-align: left; border: 1px solid #202c3e; border-radius: 12px;
        padding: 6px 14px; min-height: 32px; color: #e9eef7; font-size: 13px; font-weight: 600;
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #161d2a, stop:1 #121824);
    }
    QPushButton.step:hover {
        border-color: #3a7bd0;
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #1d2838, stop:1 #151d2b);
    }
    QPushButton.step:pressed { background: #10151e; }
    QPushButton.step:disabled { color: #4a5868; background: #0e131b; border-color: #1a212c; }
    QPushButton.danger { color: #ff9d9d; }
    QPushButton.danger:hover { border-color: #b23b3b; }

    QTextEdit#log { background: #060910; border: 1px solid #1d2635; border-radius: 13px;
                    color: #e9eef7; font-family: "Cascadia Code","JetBrains Mono",monospace;
                    font-size: 12px; padding: 6px; }
    QScrollArea#scroll { background: #080b11; border: none; }
    QScrollArea#scroll > QWidget > QWidget { background: #080b11; }
    QScrollBar:vertical { background: transparent; width: 12px; margin: 2px; }
    QScrollBar::handle:vertical {
        border-radius: 5px; min-height: 32px;
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #30405a, stop:1 #3a4e6e); }
    QScrollBar::handle:vertical:hover {
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #3f567a, stop:1 #4a6186); }
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }

    QDialog { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #141b26, stop:1 #0d121b); }
    QLineEdit#cf { background: #060910; border: 2px solid #2d3a4c; border-radius: 11px;
                   color: #e9eef7; font-size: 18px; padding: 12px; }
    QLineEdit#cf:focus { border-color: #2f9bff; }
    QPushButton.key { min-width: 46px; min-height: 52px; border-radius: 10px; color: #e9eef7;
                      border: 1px solid #2d3a4c; font-size: 18px; font-weight: 700;
                      background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                  stop:0 #1a2230, stop:1 #141a25); }
    QPushButton.key:hover { border-color: #3a7bd0;
                            background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                        stop:0 #22304a, stop:1 #182236); }
    QPushButton.key:pressed { background: #2f9bff; color: #06121f; border-color: #2f9bff; }
    QPushButton#go { min-height: 48px; border-radius: 11px; font-weight: 700;
                     background: #241319; border: 1px solid #45232a; color: #8a5a5a; }
    QPushButton#go[armed="true"] {
        border-color: #ff5d5d; color: #fff;
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #e24646, stop:1 #c22d2d); }
    QPushButton#go[armed="true"]:hover {
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #f25555, stop:1 #d23636); }
    QPushButton#cancel { min-height: 48px; border-radius: 11px; color: %(muted)s;
                         border: 1px solid #2d3a4c;
                         background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                     stop:0 #1a2230, stop:1 #141a25); }
    QPushButton#cancel:hover { border-color: #3a4a5e; }

    QComboBox { background: #141a25; border: 1px solid #2d3a4c; border-radius: 9px;
                color: #e9eef7; padding: 7px 10px; font-size: 13px; min-height: 20px; }
    QComboBox:hover { border-color: #3a7bd0; }
    QComboBox::drop-down { border: none; width: 22px; }
    QComboBox QAbstractItemView { background: #141a25; color: #e9eef7;
                                  border: 1px solid #2d3a4c; selection-background-color: #1f89ec;
                                  outline: none; }
    QListWidget { background: #060910; border: 1px solid #1d2635; border-radius: 11px;
                  color: #e9eef7; padding: 4px; }
    QListWidget::item { padding: 9px 10px; border-radius: 8px; }
    QListWidget::item:selected { background: #1f3350; color: #ffffff; }
    QListWidget::item:hover { background: #141d2c; }
    """ % {"faint": FAINT, "muted": MUTED}

    class Emitter(QObject):
        line = Signal(str, str)
        step = Signal(str)
        done = Signal(str, bool)

        def __init__(self):
            super().__init__()
            self.backup_ok = False
            self.last_patched = None

        def add(self, msg, cls=""):
            self.line.emit(str(msg), cls)

        def set_step(self, s):
            self.step.emit(s or "")

        def popen_stream(self, label, argv, cwd=None, show_cmd=True, clean_env=True):
            # clean_env=True: run a SYSTEM program with a sanitized environment
            # (the default - stops the bundle's PYTHONHOME/LD_LIBRARY_PATH from
            # breaking a system python child). clean_env=False: keep the bundle
            # env, used only for the bundled interpreter (the patch step).
            if show_cmd:
                self.add("$ " + " ".join(shlex.quote(a) for a in argv), "cmd")
            env = clean_system_env() if clean_env else None
            try:
                # stdin=DEVNULL: never inherit a tty. A stray interactive prompt
                # then fails fast (EOF) instead of hanging the UI forever.
                p = subprocess.Popen(argv, cwd=cwd, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                     text=True, bufsize=1, env=env)
                for ln in p.stdout:
                    self.add(ln.rstrip("\n"))
                p.wait()
                return p.returncode
            except FileNotFoundError:
                self.add("command not found: %s" % argv[0], "bad"); return 127
            except Exception as e:
                self.add("error: %s" % e, "bad"); return 1

    class JobThread(QThread):
        def __init__(self, name, fn, emitter):
            super().__init__()
            self.name, self.fn, self.em = name, fn, emitter

        def run(self):
            ok = False
            try:
                ok = bool(self.fn(self.em))
            except Exception as e:
                self.em.add("job error: %s" % e, "bad")
            finally:
                self.em.set_step("")
                self.em.done.emit(self.name, ok)

    class StatusThread(QThread):
        got = Signal(dict)

        def run(self):
            try:
                st = gather_status()
                st["last_patched"] = self._last
                st["last_patched_size"] = _safe_size(self._last) if self._last else 0
                self.got.emit(st)
            except Exception:
                pass

        _last = None

    def mkfact():
        fr = QFrame(); fr.setProperty("class", "fact"); fr.setStyleSheet("")
        fr.setObjectName("")
        lay = QVBoxLayout(fr); lay.setContentsMargins(13, 11, 13, 11); lay.setSpacing(3)
        k = QLabel(); k.setProperty("class", "factk")
        v = QLabel(); v.setProperty("class", "factv")
        d = QLabel(); d.setProperty("class", "factd")
        lay.addWidget(k); lay.addWidget(v); lay.addWidget(d)
        return fr, k, v, d

    class FitDialog(QDialog):
        """Opens tall enough for its wrapped text. Qt caps a new dialog at 2/3 of
        the screen height, which cut warnings off on the Deck's 800px screen."""
        def showEvent(self, ev):
            super().showEvent(ev)
            lay = self.layout()
            if lay is None or not lay.hasHeightForWidth():
                return
            room = self.screen().availableGeometry()
            w = self.width()
            while lay.totalHeightForWidth(w) > room.height() - 40 and w < room.width() - 80:
                w += 40
            h = min(lay.totalHeightForWidth(w), room.height())
            if w > self.width() or h > self.height():
                self.resize(max(w, self.width()), max(h, self.height()))
                self.move(room.center() - self.rect().center())

    class HardwareDialog(FitDialog):
        """Asked before a 32 GB flash on a Deck never seen running 32 GB."""
        def __init__(self, parent):
            super().__init__(parent)
            self.setWindowTitle("Are 32 GB chips fitted?")
            self.setModal(True); self.setMinimumWidth(520)
            lay = QVBoxLayout(self); lay.setContentsMargins(22, 22, 22, 22); lay.setSpacing(12)
            h = QLabel("Has this Deck had 32 GB memory chips soldered in?")
            h.setWordWrap(True)
            h.setStyleSheet("font-size:18px;font-weight:600;color:%s" % DANGER)
            lay.addWidget(h)
            p = QLabel("This app does not add memory. It only makes the BIOS use 32 GB "
                       "chips that someone has already soldered onto the board.\n\n"
                       "On a Deck with its original 16 GB chips, a 32 GB BIOS can stop it "
                       "from starting at all. Fixing that can need the Deck opened and the "
                       "BIOS chip rewritten with a hardware programmer.\n\n"
                       "The app cannot check this for you: with a stock BIOS, both kinds of "
                       "Deck report 16 GB. If you bought it used or are unsure, choose No.")
            p.setWordWrap(True); p.setStyleSheet("color:#e8eef6;font-size:13px")
            lay.addWidget(p)
            row = QHBoxLayout()
            no = QPushButton("No, or not sure"); no.setObjectName("cta")
            no.clicked.connect(self.reject); no.setDefault(True)
            yes = QPushButton("Yes, the chips were replaced"); yes.setObjectName("cancel")
            yes.setAutoDefault(False); yes.clicked.connect(self.accept)
            row.addWidget(no, 1); row.addWidget(yes, 1); lay.addLayout(row)
            self.setStyleSheet(QSS)
            no.setFocus()

    class FlashDialog(FitDialog):
        def __init__(self, parent, st):
            super().__init__(parent)
            self.setWindowTitle("Confirm flash")
            self.setModal(True)
            self.setMinimumWidth(440)
            lay = QVBoxLayout(self); lay.setContentsMargins(22, 22, 22, 22); lay.setSpacing(10)

            h = QLabel("Confirm flash"); h.setStyleSheet("font-size:18px;font-weight:600;color:%s" % DANGER)
            lay.addWidget(h)
            p = QLabel("Flashing modifies firmware and can brick the Deck. Keep the "
                       "charger plugged in and a backup copied off the device.")
            p.setWordWrap(True); p.setStyleSheet("color:%s;font-size:13px" % MUTED)
            lay.addWidget(p)

            pat = st.get("last_patched")
            info = QLabel("Patched file:  %s\nBackup:  %s"
                          % (os.path.basename(pat) if pat else "none - download or pick one",
                             os.path.basename(st["backup"]) if st.get("backup") else "MISSING"))
            info.setStyleSheet("color:#e8eef6;font-size:12px;background:#0b0f16;"
                               "border:1px solid #1f2834;border-radius:10px;padding:11px")
            lay.addWidget(info)

            def mark(level, text):
                dot = {"ok": OK, "bad": DANGER, "warn": WARN}[level]
                q = QLabel("●  " + text)
                q.setStyleSheet("color:%s;font-size:12px" % dot)
                return q
            lay.addWidget(mark("ok" if st["model"] in ("lcd", "oled") else "warn",
                               "Steam Deck LCD" if st["model"] == "lcd"
                               else "Steam Deck OLED" if st["model"] == "oled" else "Model unknown"))
            lay.addWidget(mark("ok" if st.get("backup") else "bad",
                               "Backup present" if st.get("backup") else "No backup"))
            lay.addWidget(mark("ok" if st["on_ac"] is True else "bad" if st["on_ac"] is False else "warn",
                               "On AC power" if st["on_ac"] is True
                               else "On battery - plug in" if st["on_ac"] is False else "Power unknown"))

            if st.get("notes"):
                nl = QLabel("Check this image before you flash:\n" +
                            "\n".join("-  " + x for x in st["notes"]))
                nl.setWordWrap(True)
                nl.setStyleSheet("color:%s;font-size:12px;background:#231b10;"
                                 "border:1px solid #4a3a1a;border-radius:10px;padding:10px" % WARN)
                lay.addWidget(nl)

            if not st.get("blocked"):
                nb = QLabel(
                    "SteamOS BIOS auto-updates are NOT blocked. SteamOS can revert this "
                    "flash back to stock (16GB) on a later boot. Recommended: Cancel, run "
                    "'Block updates' first, then flash.")
                nb.setWordWrap(True)
                nb.setStyleSheet("color:%s;font-size:12px;background:#2a1416;"
                                 "border:1px solid #4a2327;border-radius:10px;padding:10px" % DANGER)
                lay.addWidget(nb)

            if _aw_cert_note():
                aw = QLabel(
                    "An authenticated SecureFlashCertData variable is present (left over "
                    "from a self-signed flash). Linux cannot delete it, and the firmware "
                    "keeps verifying against it - if this QA flash appears to do nothing, "
                    "redo the flash through Flash 32 GB (self-signed).")
                aw.setWordWrap(True)
                aw.setStyleSheet("color:%s;font-size:12px;background:#231b10;"
                                 "border:1px solid #3a2d18;border-radius:8px;padding:8px" % WARN)
                lay.addWidget(aw)

            qa_mark = "  This image carries Insyde's QA signature." if st.get("last_patched") and is_qa_signed(st.get("last_patched")) else ""
            if qa_mark:
                ql = QLabel(qa_mark.strip())
                ql.setWordWrap(True)
                ql.setStyleSheet("color:%s;font-size:12px" % OK)
                lay.addWidget(ql)

            warn = QLabel(
                "After flashing it reboots itself. First boot re-trains RAM and may sit on "
                "the logo up to ~10 min - normal, don't pull power. Don't force-reboot early "
                "(can fall back to 16GB). Only if stuck past ~10 min: hold POWER 15s, then "
                "power on.")
            warn.setWordWrap(True)
            warn.setStyleSheet("color:%s;font-size:12px;background:#231b10;"
                               "border:1px solid #4a3a1a;border-radius:10px;padding:10px" % WARN)
            lay.addWidget(warn)

            typ = QLabel('Type <b style="color:%s">FLASH</b> to proceed.' % DANGER)
            typ.setStyleSheet("font-size:13px"); lay.addWidget(typ)
            self.cf = QLineEdit(); self.cf.setObjectName("cf")
            self.cf.setPlaceholderText("type FLASH")
            self.cf.textChanged.connect(self._changed)
            lay.addWidget(self.cf)

            if IS_GAME_MODE:
                lay.addLayout(self._keyboard())

            row = QHBoxLayout()
            cancel = QPushButton("Cancel"); cancel.setObjectName("cancel")
            cancel.clicked.connect(self.reject)
            self.go = QPushButton("Flash now"); self.go.setObjectName("go")
            self.go.setProperty("armed", "false")
            self.go.clicked.connect(self._try_accept)
            row.addWidget(cancel); row.addWidget(self.go)
            lay.addLayout(row)
            self.setStyleSheet(QSS)

        def _keyboard(self):
            grid = QVBoxLayout()
            for rowchars in ("QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM"):
                hr = QHBoxLayout()
                for ch in rowchars:
                    b = QPushButton(ch); b.setProperty("class", "key")
                    b.clicked.connect(lambda _=False, c=ch: self.cf.setText(self.cf.text() + c))
                    hr.addWidget(b)
                if rowchars.startswith("Z"):
                    bk = QPushButton("⌫"); bk.setProperty("class", "key")
                    bk.clicked.connect(lambda: self.cf.setText(self.cf.text()[:-1]))
                    hr.addWidget(bk)
                grid.addLayout(hr)
            return grid

        def _changed(self):
            armed = self.cf.text().strip() == "FLASH"
            self.go.setProperty("armed", "true" if armed else "false")
            self.go.style().unpolish(self.go); self.go.style().polish(self.go)

        def _try_accept(self):
            if self.cf.text().strip() == "FLASH":
                self.accept()

    class SelfSignDialog(FitDialog):
        """Typed-FLASH confirmation for the self-signed (patch-your-own-BIOS) path.
        Keeps the 'nothing is flashed without typing FLASH' invariant for the
        self-signed flow too, and spells out that it's two reboots."""
        def __init__(self, parent, st):
            super().__init__(parent)
            self.setWindowTitle("Confirm 32 GB flash")
            self.setModal(True); self.setMinimumWidth(460)
            lay = QVBoxLayout(self); lay.setContentsMargins(22, 22, 22, 22); lay.setSpacing(10)
            h = QLabel("Flash 32 GB")
            h.setStyleSheet("font-size:18px;font-weight:600;color:%s" % DANGER)
            lay.addWidget(h)
            p = QLabel("This patches the BIOS already on your Deck for 32 GB and signs "
                       "it, using a one-time UEFI helper so the firmware accepts it. It "
                       "takes TWO reboots: start now, then reopen the app and press "
                       "Finish. Flashing firmware can brick the Deck - keep the charger "
                       "plugged in and a backup copied off the device.")
            p.setWordWrap(True); p.setStyleSheet("color:%s;font-size:13px" % MUTED)
            lay.addWidget(p)

            def mark(level, text):
                dot = {"ok": OK, "bad": DANGER, "warn": WARN}[level]
                q = QLabel("●  " + text); q.setStyleSheet("color:%s;font-size:12px" % dot)
                return q
            lay.addWidget(mark("ok" if st.get("model") in ("lcd", "oled") else "bad",
                               {"lcd": "Steam Deck LCD", "oled": "Steam Deck OLED"}.get(
                                   st.get("model"), "Unknown model - LCD or OLED only")))
            if st.get("model") == "oled":
                ow = QLabel("Proven on a real OLED Deck (F7G0114). This still flashes "
                            "your BIOS: have a backup and a hardware programmer handy; "
                            "'Download a BIOS image' is the alternative.")
                ow.setWordWrap(True)
                ow.setStyleSheet("color:%s;font-size:12px;background:#2a1416;"
                                 "border:1px solid #4a2327;border-radius:10px;padding:10px" % DANGER)
                lay.addWidget(ow)
            lay.addWidget(mark("ok" if st.get("backup") else "bad",
                               "Backup present" if st.get("backup") else "No backup - make one first"))
            lay.addWidget(mark("ok" if st.get("on_ac") is True else "bad" if st.get("on_ac") is False else "warn",
                               "On AC power" if st.get("on_ac") is True
                               else "On battery - plug in" if st.get("on_ac") is False else "Power unknown"))
            if not st.get("blocked"):
                nb = QLabel("SteamOS BIOS auto-updates are NOT blocked - a later update "
                            "can revert this to stock 16GB. Consider 'Block updates' first.")
                nb.setWordWrap(True)
                nb.setStyleSheet("color:%s;font-size:12px;background:#2a1416;"
                                 "border:1px solid #4a2327;border-radius:10px;padding:10px" % DANGER)
                lay.addWidget(nb)

            typ = QLabel('Type <b style="color:%s">FLASH</b> to proceed.' % DANGER)
            typ.setStyleSheet("font-size:13px"); lay.addWidget(typ)
            self.cf = QLineEdit(); self.cf.setObjectName("cf")
            self.cf.setPlaceholderText("type FLASH")
            self.cf.textChanged.connect(self._changed)
            lay.addWidget(self.cf)
            if IS_GAME_MODE:
                lay.addLayout(self._keyboard())
            row = QHBoxLayout()
            cancel = QPushButton("Cancel"); cancel.setObjectName("cancel")
            cancel.clicked.connect(self.reject)
            self.go = QPushButton("Arm self-signed flash"); self.go.setObjectName("go")
            self.go.setProperty("armed", "false")
            self.go.clicked.connect(self._try_accept)
            row.addWidget(cancel); row.addWidget(self.go); lay.addLayout(row)
            self.setStyleSheet(QSS)

        _keyboard = FlashDialog._keyboard
        _changed = FlashDialog._changed
        _try_accept = FlashDialog._try_accept

    class ScreenDialog(FitDialog):
        """EXPERIMENTAL screen upgrade. finish=True is the second-stage reminder."""
        def __init__(self, parent, finish=None):
            super().__init__(parent)
            self.setWindowTitle("Screen upgrade (test)")
            self.setModal(True); self.setMinimumWidth(560)
            lay = QVBoxLayout(self); lay.setContentsMargins(22, 18, 22, 18); lay.setSpacing(9)
            h = QLabel("Finish the %s BIOS" % finish if finish else "Screen upgrade (test)")
            h.setStyleSheet("font-size:18px;font-weight:600;color:%s" % DANGER)
            lay.addWidget(h)
            p = QLabel(
                "After this reboot the original screen is expected to stay black. That is "
                "normal: carry on using the external monitor." if finish else
                "This has never been run on a real Deck. It installs the screen maker's "
                "32 GB BIOS, signed by this app, before you swap the screen. Only continue "
                "if you can recover the BIOS with a CH341A programmer.")
            p.setWordWrap(True); p.setStyleSheet("color:#e8eef6;font-size:13px")
            lay.addWidget(p)
            self.pick = QComboBox()
            if not finish:
                self.pick.addItem("Choose the screen", None)
                self.pick.addItem("DeckHD (BIOS F7A0131)", "deckhd")
                self.pick.addItem("DeckSight (BIOS F7A0133)", "decksight")
                self.pick.addItem("Original Steam Deck screen (go back)", "stock")
                self.pick.currentIndexChanged.connect(lambda *_: self._changed())
                lay.addWidget(self.pick)
            self.mon = QCheckBox("An external monitor is connected and shows this window")
            self.mon.setStyleSheet("color:#e8eef6;font-size:13px")
            self.mon.toggled.connect(lambda *_: self._changed()); lay.addWidget(self.mon)
            self.cf = QLineEdit(); self.cf.setObjectName("cf")
            self.cf.setPlaceholderText("type FLASH")
            self.cf.textChanged.connect(lambda *_: self._changed())
            if not finish:
                lay.addWidget(self.cf)
                if IS_GAME_MODE:
                    lay.addLayout(self._keyboard())
            self.finish = finish
            row = QHBoxLayout()
            no = QPushButton("Cancel"); no.setObjectName("cancel"); no.clicked.connect(self.reject)
            self.go = QPushButton("Finish and reboot" if finish else "Prepare and reboot")
            self.go.setObjectName("go"); self.go.clicked.connect(self._try_accept)
            row.addWidget(no); row.addWidget(self.go); lay.addLayout(row)
            self.setStyleSheet(QSS); self._changed()

        _keyboard = FlashDialog._keyboard

        def _ready(self):
            return self.mon.isChecked() and bool(self.finish or (
                self.pick.currentData() and self.cf.text().strip() == "FLASH"))

        def _changed(self):
            self.go.setProperty("armed", "true" if self._ready() else "false")
            self.go.style().unpolish(self.go); self.go.style().polish(self.go)

        def _try_accept(self):
            if self._ready():
                self.accept()

    class RevertDialog(FitDialog):
        """Typed-FLASH confirmation for downgrading back to the stock 16 GB BIOS."""
        def __init__(self, parent, st):
            super().__init__(parent)
            self.setWindowTitle("Confirm downgrade to 16 GB")
            self.setModal(True); self.setMinimumWidth(460)
            lay = QVBoxLayout(self); lay.setContentsMargins(22, 22, 22, 22); lay.setSpacing(10)
            h = QLabel("Downgrade to 16 GB")
            h.setStyleSheet("font-size:18px;font-weight:600;color:%s" % DANGER)
            lay.addWidget(h)
            p = QLabel("This flashes the stock BIOS already installed on your Deck and "
                       "returns it to 16 GB - it UNDOES the 32 GB mod. Your extra RAM "
                       "chips stay soldered on, but the firmware will only use 16 GB "
                       "until you flash a 32 GB image again. Keep the charger plugged in "
                       "and a backup copied off the device.")
            p.setWordWrap(True); p.setStyleSheet("color:%s;font-size:13px" % MUTED)
            lay.addWidget(p)

            def mark(level, text):
                dot = {"ok": OK, "bad": DANGER, "warn": WARN}[level]
                q = QLabel("●  " + text); q.setStyleSheet("color:%s;font-size:12px" % dot)
                return q
            lay.addWidget(mark("ok" if st.get("backup") else "bad",
                               "Backup present" if st.get("backup") else "No backup - make one first"))
            lay.addWidget(mark("ok" if st.get("on_ac") is True else "bad" if st.get("on_ac") is False else "warn",
                               "On AC power" if st.get("on_ac") is True
                               else "On battery - plug in" if st.get("on_ac") is False else "Power unknown"))

            typ = QLabel('Type <b style="color:%s">FLASH</b> to proceed.' % DANGER)
            typ.setStyleSheet("font-size:13px"); lay.addWidget(typ)
            self.cf = QLineEdit(); self.cf.setObjectName("cf")
            self.cf.setPlaceholderText("type FLASH")
            self.cf.textChanged.connect(self._changed)
            lay.addWidget(self.cf)
            if IS_GAME_MODE:
                lay.addLayout(self._keyboard())
            row = QHBoxLayout()
            cancel = QPushButton("Cancel"); cancel.setObjectName("cancel")
            cancel.clicked.connect(self.reject)
            self.go = QPushButton("Downgrade to 16 GB"); self.go.setObjectName("go")
            self.go.setProperty("armed", "false")
            self.go.clicked.connect(self._try_accept)
            row.addWidget(cancel); row.addWidget(self.go); lay.addLayout(row)
            self.setStyleSheet(QSS)

        _keyboard = FlashDialog._keyboard
        _changed = FlashDialog._changed
        _try_accept = FlashDialog._try_accept

    class DownloadDialog(FitDialog):
        """Pick a maintainer, choose a 32GB image, download from cache or the web."""
        def __init__(self, parent, device_model=None):
            super().__init__(parent)
            self.device_model = device_model
            self.setWindowTitle("Download a BIOS image")
            self.setModal(True)
            self.setMinimumWidth(560)
            self.selected = None
            self.entries = []
            lay = QVBoxLayout(self); lay.setContentsMargins(20, 20, 20, 20); lay.setSpacing(8)
            h = QLabel("Signed BIOS images - QA-signed 32 GB (some unlock CBS/PBS) and stock 16 GB")
            h.setWordWrap(True); h.setStyleSheet("font-size:14px;font-weight:600;color:#e8eef6")
            lay.addWidget(h)
            row = QHBoxLayout()
            self.src = QComboBox()
            self.src.addItem("All maintainers", "")
            for key, src in LIST_SOURCES.items():
                self.src.addItem(src["label"], key)
            self.src.currentIndexChanged.connect(self._fill)
            row.addWidget(self.src, 1)
            self.ram = QComboBox()
            self.ram.addItem("32 GB (mod)", "32GB")
            self.ram.addItem("16 GB (stock)", "16GB")
            self.ram.addItem("All sizes", "")
            self.ram.currentIndexChanged.connect(self._fill)
            row.addWidget(self.ram)
            self.refresh_btn = QPushButton("Refresh list")
            self.refresh_btn.clicked.connect(self._refresh)
            row.addWidget(self.refresh_btn)
            lay.addLayout(row)
            self.listw = QListWidget()
            self.listw.currentRowChanged.connect(self._picked)
            lay.addWidget(self.listw, 1)
            self.detail = QLabel(""); self.detail.setWordWrap(True)
            self.detail.setStyleSheet("color:#8aa0b8;font-size:12px")
            lay.addWidget(self.detail)
            brow = QHBoxLayout()
            cancel = QPushButton("Cancel"); cancel.clicked.connect(self.reject)
            self.go = QPushButton("Download"); self.go.setObjectName("go")
            self.go.clicked.connect(self._accept)
            brow.addWidget(cancel); brow.addWidget(self.go)
            lay.addLayout(brow)
            self.setStyleSheet(QSS)
            self._fill()

        def _fill(self):
            key = self.src.currentData() or ""
            ram = self.ram.currentData()
            model = getattr(self, "device_model", None)
            self.entries = [e for e in fetch_catalog()
                            if (not key or e.get("maintainer") == key)
                            and (not model or entry_model(e) == model)
                            and (not ram or (e.get("ram") or "32GB") == ram)]
            self.listw.clear()
            self.entries.sort(key=lambda e: (e.get("bios") or "", e.get("screen") == "stock"), reverse=True)
            for e in self.entries:
                path = cached_image_path(e)
                cached = os.path.isfile(path) and _safe_size(path) >= MIN_BIOS_BYTES and verify_entry_digest(path, e)
                mark = "[cached] " if cached else ("" if e.get("md5") or e.get("sha256") else "[unverified] ")
                self.listw.addItem("%s%s  -  %s  (%s, %s screen)"
                                   % (mark, e.get("title") or e.get("file"),
                                      e.get("bios") or "?",
                                      (entry_model(e) or "?").upper(),
                                      e.get("screen") or "stock"))
            if self.entries:
                self.listw.setCurrentRow(0)
            else:
                self.detail.setText("No images for this maintainer yet - press 'Refresh list'.")

        def _refresh(self):
            self.detail.setText("Refreshing from the maintainer pages...")
            try:
                fetch_catalog(refresh=True)
            except Exception as ex:
                self.detail.setText("Refresh failed: %s" % ex); return
            self._fill()

        def _picked(self, row):
            if row < 0 or row >= len(self.entries):
                return
            e = self.entries[row]
            bits = ["%s" % (e.get("url") or "")]
            if e.get("notes"): bits.append(str(e["notes"]))
            if e.get("md5"): bits.append("md5 " + e["md5"])
            self.detail.setText("\n".join(bits))

        def _accept(self):
            row = self.listw.currentRow()
            if row < 0 or row >= len(self.entries):
                return
            self.selected = self.entries[row]
            self.accept()

    class MainWindow(QMainWindow):
        def __init__(self):
            super().__init__()
            self.setWindowTitle(APP_NAME)
            self.busy = False
            self.st = {}
            self.emitter = None
            self.jobthread = None
            self._pending_reapply_flash = False
            # Path of a patched BIOS prepared THIS session (None until a patch
            # succeeds). Drives the primary button and avoids re-patching.
            self._prepared_patch = None
            self._prepared_info = None
            self._download_entry = None
            # Fit small screens (Steam Deck Desktop Mode is 1280x800): the whole
            # page scrolls, and the window can shrink well below the content.
            self.setMinimumSize(360, 480)

            # ---- Sidebar layout: a fixed left rail (status chip, the blue
            # pinned Flash button, and the grouped action nav) and a right main
            # pane (status hero + facts + activity log). Fills 1280x800 (Game
            # Mode) with no scrolling; the main pane scrolls only if the window
            # is made much smaller.
            central = QWidget(); central.setObjectName("shell")
            cvl = QHBoxLayout(central); cvl.setContentsMargins(0, 0, 0, 0); cvl.setSpacing(0)
            self.setCentralWidget(central)
            self.step_buttons = []

            # ---------- left sidebar ----------
            side = QFrame(); side.setObjectName("sidebar"); side.setFixedWidth(300)
            sl = QVBoxLayout(side); sl.setContentsMargins(16, 16, 16, 12); sl.setSpacing(6)
            brand = QLabel(APP_NAME); brand.setObjectName("title")
            sl.addWidget(brand)
            brandsub = QLabel("Keeper  \u00b7  v%s" % APP_VERSION); brandsub.setObjectName("meta")
            sl.addWidget(brandsub)
            sl.addSpacing(6)

            # status chip card: RAM + verdict pill
            chip = QFrame(); chip.setProperty("class", "card2")
            chl = QVBoxLayout(chip); chl.setContentsMargins(13, 11, 13, 11); chl.setSpacing(2)
            crow = QHBoxLayout(); crow.setSpacing(5)
            self.side_ram = QLabel("--")
            self.side_ram.setStyleSheet("color:#f4f8ff;font-size:28px;font-weight:800;background:transparent")
            sgb = QLabel("GB"); sgb.setStyleSheet("color:%s;font-size:12px;font-weight:700;background:transparent" % MUTED)
            sgbbox = QVBoxLayout(); sgbbox.setContentsMargins(0, 0, 0, 3); sgbbox.addStretch(1); sgbbox.addWidget(sgb)
            crow.addWidget(self.side_ram); crow.addLayout(sgbbox); crow.addStretch(1)
            self.pill = QLabel("Checking..."); self.pill.setObjectName("pill")
            crow.addWidget(self.pill)
            chl.addLayout(crow)
            chipcap = QLabel("installed memory"); chipcap.setObjectName("cap")
            chl.addWidget(chipcap)
            add_shadow(chip, 14, 3, 110); sl.addWidget(chip)
            sl.addSpacing(4)

            # pinned blue Flash button (primary action, routed by on_cta)
            self.cta = QPushButton("Flash 32 GB"); self.cta.setObjectName("cta")
            self.cta.setMinimumHeight(50); self.cta.setCursor(Qt.PointingHandCursor)
            self.cta.clicked.connect(self.on_cta)
            sl.addWidget(self.cta)
            self.lead_label = QLabel("patch your own BIOS - no download")
            self.lead_label.setStyleSheet("color:%s;font-size:11px;background:transparent" % MUTED)
            self.lead_label.setAlignment(Qt.AlignHCenter); self.lead_label.setWordWrap(True)
            sl.addWidget(self.lead_label)
            sl.addSpacing(6)

            def navlabel(t):
                x = QLabel(t)
                x.setStyleSheet("color:%s;font-size:10px;font-weight:700;letter-spacing:0.8px;"
                                "background:transparent" % FAINT)
                sl.addWidget(x)

            def navbtn(text, handler, danger=False):
                b = QPushButton(text); b.setProperty("class", "nav navd" if danger else "nav")
                b.setMinimumHeight(37); b.setCursor(Qt.PointingHandCursor)
                b.clicked.connect(handler)
                self.step_buttons.append(b); sl.addWidget(b); return b

            navlabel("OTHER FLASH ROUTES")
            # route2: Download (LCD) / self-sign (OLED); update_cta()
            # sets its label + danger style per model, on_route2() dispatches.
            self.route2_title = QLabel(""); self.route2_title.hide()
            self.route2_sub = QLabel(""); self.route2_sub.hide()
            self.route2_btn = QPushButton("Download a BIOS image"); self.route2_btn.setProperty("class", "nav")
            self.route2_btn.setMinimumHeight(37); self.route2_btn.setCursor(Qt.PointingHandCursor)
            self.route2_btn.clicked.connect(self.on_route2)
            self.step_buttons.append(self.route2_btn); sl.addWidget(self.route2_btn)
            navbtn("Flash a BIOS file", self.pick_and_flash_provided)
            navbtn("Downgrade to 16 GB", self.open_revert16, danger=True)
            if SCREEN_TEST:
                navbtn("Screen upgrade (test)", self.open_screen, danger=True)

            navlabel("SAFETY & MAINTENANCE")
            navbtn("Back up BIOS",        lambda _=False: self.start_job("backup"))
            navbtn("Run pre-flight check", lambda _=False: self.start_job("preflight"))
            navbtn("Verify live BIOS",    lambda _=False: self.start_job("verify_live"))
            navbtn("Install guardian",    lambda _=False: self.start_job("guardian"))
            navbtn("Block / unblock updates", self.on_block_toggle)
            navbtn("Add to app menu + Steam", lambda _=False: self.start_job("launcher"))
            sl.addStretch(1)
            cvl.addWidget(side)

            # ---------- right main pane (scrollable fallback) ----------
            scroll = QScrollArea(); scroll.setObjectName("scroll")
            scroll.setWidgetResizable(True); scroll.setFrameShape(QFrame.NoFrame)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            root = QWidget(); root.setObjectName("root"); scroll.setWidget(root)
            ml = QVBoxLayout(root); ml.setContentsMargins(22, 16, 22, 18); ml.setSpacing(12)

            hr = QHBoxLayout()
            htitle = QLabel("Status")
            htitle.setStyleSheet("color:#f4f8ff;font-size:17px;font-weight:700;background:transparent")
            hr.addWidget(htitle); hr.addStretch(1)
            self.meta = QLabel("Reading system..."); self.meta.setObjectName("meta")
            hr.addWidget(self.meta)
            ml.addLayout(hr)

            # hero (big RAM + verdict)
            hero = QFrame(); hero.setProperty("class", "card")
            hl = QHBoxLayout(hero); hl.setContentsMargins(22, 15, 22, 15); hl.setSpacing(20)
            left = QVBoxLayout(); left.setSpacing(2)
            bigrow = QHBoxLayout(); bigrow.setSpacing(4)
            self.big = QLabel("--"); self.big.setObjectName("big")
            unit = QLabel("GB"); unit.setObjectName("unit"); unit.setAlignment(Qt.AlignBottom)
            bigrow.addWidget(self.big); bigrow.addWidget(unit); bigrow.addStretch(1)
            cap = QLabel("installed memory"); cap.setObjectName("cap")
            left.addLayout(bigrow); left.addWidget(cap)
            hl.addLayout(left)
            vbox = QVBoxLayout(); vbox.setSpacing(3)
            self.verdict = QLabel("--"); self.verdict.setObjectName("verdict")
            self.vsub = QLabel(""); self.vsub.setObjectName("sub"); self.vsub.setWordWrap(True)
            vbox.addStretch(1); vbox.addWidget(self.verdict); vbox.addWidget(self.vsub); vbox.addStretch(1)
            hl.addLayout(vbox, 1)
            ml.addWidget(hero)

            # facts row
            factrow = QHBoxLayout(); factrow.setSpacing(12)
            self.f_upd = mkfact(); self.f_bak = mkfact(); self.f_pow = mkfact()
            for fr, _, _, _ in (self.f_upd, self.f_bak, self.f_pow):
                factrow.addWidget(fr, 1)
            ml.addLayout(factrow)

            # activity log (fills the rest)
            logcard = QFrame(); logcard.setProperty("class", "card")
            lc = QVBoxLayout(logcard); lc.setContentsMargins(12, 12, 12, 12); lc.setSpacing(6)
            lh = QLabel("Activity"); lh.setStyleSheet("color:%s;font-size:12px;font-weight:600" % MUTED)
            self.log = QTextEdit(); self.log.setObjectName("log"); self.log.setReadOnly(True)
            self.log.setMinimumHeight(120)
            lc.addWidget(lh); lc.addWidget(self.log, 1)
            ml.addWidget(logcard, 1)
            cvl.addWidget(scroll, 1)

            for _c in (hero, logcard):
                add_shadow(_c, blur=24, dy=6, alpha=140)
            for _fr, _, _, _ in (self.f_upd, self.f_bak, self.f_pow):
                add_shadow(_fr, blur=14, dy=3, alpha=110)

            self.setStyleSheet(QSS)
            self._log("Ready. Follow the steps top to bottom. Nothing is flashed "
                      "without you typing FLASH.", "acc")

            # status polling
            self.statusthread = StatusThread()
            self.statusthread.got.connect(self.render_status)
            self.update_cta()
            self.refresh_status()
            self.timer = QTimer(self); self.timer.timeout.connect(self.refresh_status)
            self.timer.start(6000)

        # ---- lifecycle ----
        def closeEvent(self, ev):
            # Closing kills the running job's output pipe, which could stop a
            # backup or flash halfway. Wait for it instead.
            if self.busy:
                self._log("A job is still running - wait for it to finish before "
                          "closing.", "warn")
                ev.ignore(); return
            try:
                self.timer.stop()
            except Exception:
                pass
            for t in (getattr(self, "statusthread", None), getattr(self, "jobthread", None)):
                try:
                    if t is not None and t.isRunning():
                        t.wait(4000)
                except Exception:
                    pass
            super().closeEvent(ev)

        # ---- status ----
        def refresh_status(self):
            if self.statusthread.isRunning():
                return
            self.statusthread._last = self._prepared_patch
            self.statusthread.start()

        def render_status(self, d):
            self.st = d
            modded = d["ram_modded"]
            self.big.setText("--" if d["ram_gb"] is None else str(round(d["ram_gb"])))
            if hasattr(self, "side_ram"):
                self.side_ram.setText(self.big.text())
            if d["ram_gb"] is None:
                self.verdict.setText("Status unknown"); self.verdict.setStyleSheet("color:%s;font-size:15px;font-weight:600" % MUTED)
                self.vsub.setText("Could not read /proc/meminfo")
            elif modded:
                self.verdict.setText("32GB mod is active"); self.verdict.setStyleSheet("color:%s;font-size:15px;font-weight:600" % OK)
                self.vsub.setText("Nothing to do - you are good.")
            else:
                self.verdict.setText("Running at stock memory"); self.verdict.setStyleSheet("color:%s;font-size:15px;font-weight:600" % WARN)
                self.vsub.setText(
                    "This Deck has run 32 GB before, so a SteamOS update likely reset the "
                    "BIOS. Flash 32 GB to restore it." if d.get("hw32") else
                    "Only flash 32 GB if 32 GB chips have been soldered into this Deck. "
                    "On original 16 GB chips it can stop the Deck from starting.")

            model = {"lcd": "Steam Deck LCD", "oled": "Steam Deck OLED"}.get(d["model"], "Model unknown")
            self.meta.setText("%s,  BIOS %s%s" % (model, d["bios"] or "?",
                                                  "   [Game Mode]" if d["game_mode"] else ""))

            # Did the last flash actually take effect? The patch marks the BIOS
            # version (e.g. "F7A0133 32GB"), so a mismatch after a flash means
            # the image was staged but never applied.
            fa = d.get("flash_attempt") or {}
            if fa and not modded:
                if fa.get("mode") == "revert-stock-16gb":
                    self.vsub.setText("Running the stock 16 GB BIOS you went back to.")
                elif d.get("bios_tagged"):
                    self.vsub.setText("Patched BIOS %s is running, but RAM is still "
                                      "stock - memory training fell back to 16GB."
                                      % (d["bios"] or ""))
                else:
                    self.vsub.setText("RAM is still 16 GB after the last flash (%s, %s). "
                                      "Run Verify live BIOS to see why."
                                      % (fa.get("at", "?")[5:16].replace("T", " "),
                                         fa.get("mode", "?")))
            elif fa and modded:
                self.vsub.setText("32GB active - patched BIOS %s booted and trained."
                                  % (d["bios"] or ""))

            def setfact(fact, k, v, d_, color):
                _, kl, vl, dl = fact
                kl.setText(k); vl.setText(v); dl.setText(d_)
                vl.setStyleSheet("color:%s;font-size:15px;font-weight:600" % color)

            blk = d["blocked"]
            setfact(self.f_upd, "Auto-update", "Blocked" if blk else "Allowed",
                    "mod protected" if blk else "re-flash after updates",
                    OK if blk else WARN)
            setfact(self.f_bak, "Backup", "Present" if d["backup"] else "None",
                    ("%.1f MB - copy it off" % (d["backup_size"] / 1048576)) if d["backup"] else "make one before flashing",
                    OK if d["backup"] else DANGER)
            if d["on_ac"] is True:
                pw, pc, pd = "On AC power", OK, (("%d%%" % d["battery"]) if d["battery"] is not None else "")
            elif d["on_ac"] is False:
                pw, pc, pd = "On battery", DANGER, (("%d%%" % d["battery"]) if d["battery"] is not None else "")
            else:
                pw, pc, pd = "Power unknown", WARN, (("%d%%" % d["battery"]) if d["battery"] is not None else "")
            setfact(self.f_pow, "Power", pw, pd, pc)

            good = modded
            self.pill.setText("32GB active" if good else ("Unknown" if d["ram_gb"] is None else
                              "Needs re-flash" if d.get("hw32") else "16GB"))
            self.update_cta()

        # ---- primary button ----
        def on_cta(self):
            if self.busy:
                self._log("Busy - one job at a time.", "warn"); return
            if armed_state():
                # Stage 2: already armed and confirmed earlier - just finish.
                self._finish_armed(); return
            if self._prepared_patch and os.path.isfile(self._prepared_patch):
                # A QA image is already prepared this session: go straight to flash.
                self.open_flash(); return
            # Default: lead with the 32 GB self-signed flash on LCD and OLED - both
            # are now proven on real hardware (F7A0133 and F7G0114), including the
            # app-driven OLED run. Unknown models fall back to the Download path.
            if (self.st or {}).get("model") in ("lcd", "oled"):
                self.open_selfsign()
            else:
                self.open_download()

        def on_block_toggle(self):
            """Single nav that blocks or unblocks SteamOS BIOS updates depending
            on the current state."""
            if self.busy:
                self._log("Busy - one job at a time.", "warn"); return
            self.start_job("unblock" if (self.st or {}).get("blocked") else "block")

        def on_route2(self):
            """Second route card: the Download path. The hero button is the
            self-signed Flash on both LCD and OLED now, so the second route is the
            QA-signed downloader for anyone who prefers a ready-made image."""
            if self.busy:
                self._log("Busy - one job at a time.", "warn"); return
            self.open_download()

        def open_selfsign(self):
            """Confirm (typed FLASH) and start the self-signed flash's first stage.
            LCD or OLED; if already armed, finishes without re-confirming."""
            if self.busy:
                self._log("Busy - one job at a time.", "warn"); return
            if armed_state():
                self._finish_armed(); return
            st = self.st or {}
            if st.get("model") not in ("lcd", "oled"):
                self._log("Self-signed flash needs a Steam Deck LCD or OLED (model "
                          "unknown). Use Download instead.", "bad")
                return
            if not self._confirm_hardware():
                return
            dlg = SelfSignDialog(self, st)
            if dlg.exec() == QDialog.Accepted:
                self.start_job("selfsign", confirmed=True)

        def _finish_armed(self):
            scr = (armed_state() or {}).get("screen")
            if scr and ScreenDialog(self, SCREEN_NAMES.get(scr, scr)).exec() != QDialog.Accepted:
                return
            self.start_job("selfsign")

        def open_screen(self):
            """EXPERIMENTAL: install a DeckHD/DeckSight 32 GB BIOS (or go back)."""
            if self.busy:
                self._log("Busy - one job at a time.", "warn"); return
            if armed_state():
                self._finish_armed(); return
            if (self.st or {}).get("model") != "lcd":
                self._log("DeckHD and DeckSight only fit the Steam Deck LCD.", "bad"); return
            if not self._confirm_hardware():
                return
            dlg = ScreenDialog(self)
            if dlg.exec() == QDialog.Accepted:
                self.start_job("screen", confirmed=True, screen=dlg.pick.currentData())

        def _confirm_hardware(self):
            """True if 32 GB chips are proven, or the user says they are fitted."""
            if (self.st or {}).get("hw32"):
                return True
            if HardwareDialog(self).exec() == QDialog.Accepted:
                return True
            self._log("Not flashed. A 32 GB BIOS is only for a Deck with 32 GB chips "
                      "soldered in.", "warn")
            return False

        def open_revert16(self):
            """Confirm (typed FLASH) and flash the stock BIOS to go back to 16 GB."""
            if self.busy:
                self._log("Busy - one job at a time.", "warn"); return
            dlg = RevertDialog(self, self.st or {})
            if dlg.exec() == QDialog.Accepted:
                self.start_job("revert16")

        def pick_and_flash_provided(self):
            """Let the user flash a QA-signed BIOS .fd they supply (a known-good,
            already-patched 32GB image for their BIOS version). h2offt stages it and
            the firmware verifies it natively. Self-signed images are refused."""
            if self.busy:
                self._log("Busy - one job at a time.", "warn"); return
            st = self.st or {}
            path, _ = QFileDialog.getOpenFileName(
                self, "Choose a BIOS .fd to flash",
                os.path.expanduser("~"), "Firmware (*.fd *.bin);;All files (*)")
            if not path:
                return
            sz = _safe_size(path)
            if sz < MIN_BIOS_BYTES or sz > MAX_BIOS_BYTES:
                self._log("That file is %.1f MB - not a Steam Deck BIOS image. Aborted."
                          % (sz / 1048576), "bad"); return
            try:
                with open(path, "rb") as f:
                    head = f.read(2)
            except Exception as e:
                self._log("Could not read that file: %s" % e, "bad"); return
            if head != b"MZ":
                self._log("That file isn't a Steam Deck .fd (no PE header). Aborted.", "bad")
                return
            os.makedirs(WORK_DIR, exist_ok=True)
            if (image_info(path) or {}).get("is_32gb") is False:
                self._log("That's a stock / 16 GB BIOS, not a 32 GB image. Flashing it "
                          "would undo your 32 GB mod. To go back to stock, use "
                          "'Downgrade to 16 GB'. To go 32 GB, use 'Flash 32 GB' or "
                          "'Download a BIOS image'.", "bad")
                return
            if not is_qa_signed(path):
                self._log("That .fd is not QA-signed, so it can't be flashed directly. "
                          "This 'Flash a BIOS file' path is for genuine Insyde QA-signed "
                          "images only. To make 32 GB from your own BIOS, use the "
                          "'Flash 32 GB' step instead.", "bad")
                return
            dest = os.path.join(WORK_DIR, os.path.basename(path))
            try:
                if os.path.abspath(path) != os.path.abspath(dest):
                    copy2(path, dest)
            except Exception as e:
                self._log("Could not stage the provided file: %s" % e, "bad"); return
            self._prepared_patch = dest
            self.update_cta()
            self._log("Selected provided BIOS: %s (%.1f MB). It carries Insyde's QA "
                      "signature - h2offt will flash it directly. Confirm below (type FLASH)."
                      % (os.path.basename(dest), sz / 1048576), "acc")
            self._log("Note: if this is an OLDER BIOS version than what's installed, this is "
                      "a downgrade - that's expected for restoring a known-good 32GB image.", "dim")
            self.open_flash()

        def open_download(self):
            if self.busy:
                self._log("Busy - one job at a time.", "warn"); return
            dlg = DownloadDialog(self, device_model=(self.st or {}).get("model"))
            if dlg.exec() != QDialog.Accepted or not dlg.selected:
                return
            self._download_entry = dlg.selected
            self._log("Selected download: %s (%s)"
                      % (dlg.selected.get("title"), dlg.selected.get("url")), "acc")
            self.start_job("download")

        def _prepared_warnings(self):
            """Short warnings about the prepared image: outdated / unsigned / screen."""
            notes = []
            if not self._prepared_patch or not os.path.isfile(self._prepared_patch):
                return notes
            info = image_info(self._prepared_patch) or {}
            inst = (self.st or {}).get("bios") or ""
            ib = info.get("bios") or ""
            if ib and inst and ib < inst:
                notes.append("image is %s - OLDER than the installed %s (downgrade)" % (ib, inst))
            elif ib and inst and ib > inst:
                notes.append("image is %s - NEWER than the installed %s" % (ib, inst))
            im = info.get("model")
            dm = (self.st or {}).get("model")
            if im and dm and im != dm:
                notes.append("image is for a Steam Deck %s - this is a %s"
                             % (im.upper(), dm.upper()))
            if info.get("is_32gb") is False:
                notes.append("NOT 32GB-patched")
            if info.get("qa_signed") is False:
                notes.append("not QA-signed - a genuine Valve stock image, or use Flash 32 GB")
            scr = info.get("screen") or "stock"
            if scr != "stock" and scr != panel_screen():
                notes.append("this is a %s SCREEN build. On an original Steam Deck screen "
                             "you may get no picture" % scr)
            if scr != "stock" and _aw_cert_note():
                notes.append("a certificate from an earlier Flash 32 GB may make the Deck "
                             "ignore this image. Do not swap the screen until Verify live "
                             "BIOS shows %s support" % scr)
            ce = catalog_entry_for_filename(self._prepared_patch)
            if ce is not None and not (ce.get("sha256") or ce.get("md5")):
                notes.append("integrity not verified against a known checksum "
                             "(scraped catalogue entry)")
            return notes

        def update_cta(self):
            ready = bool(self._prepared_patch and os.path.isfile(self._prepared_patch))
            if armed_state():
                self.cta.setText("Finish 32 GB flash")
                self.lead_label.setText("helper armed - click to finish & reboot")
            elif ready:
                self.cta.setText("Flash ready")
                self.lead_label.setText("image prepared - review & type FLASH")
            elif (self.st or {}).get("model") in ("lcd", "oled"):
                self.cta.setText("Flash 32 GB")
                self.lead_label.setText("patch your own BIOS - no download")
            else:
                self.cta.setText("Get a 32GB BIOS")
                self.lead_label.setText("download a signed image, then flash")

            # Second route card: the Download path on both LCD and OLED now that
            # self-signed is the proven hero action on each.
            if hasattr(self, "route2_btn"):
                self.route2_btn.setText("Download a BIOS image")
                self.route2_btn.setProperty("class", "nav")
                self.route2_btn.style().unpolish(self.route2_btn)
                self.route2_btn.style().polish(self.route2_btn)

        # ---- jobs ----
        def start_job(self, action, confirmed=False, screen=None):
            if self.busy:
                self._log("Busy - one job at a time.", "warn"); return
            fn = JOB_FUNCS.get(action)
            if not fn:
                self._log("Unknown action: %s" % action, "bad"); return
            self.busy = True
            self._set_enabled(False)
            self.emitter = Emitter()
            self.emitter.last_patched = self._prepared_patch   # carry readiness forward
            self.emitter.confirmed = self.emitter.hw_ok = confirmed
            self.emitter.screen = screen
            if action == "download":
                self.emitter.entry = self._download_entry
            self.emitter.line.connect(self._log)
            self.emitter.done.connect(self._job_done)
            self._current_action = action
            self.jobthread = JobThread(action, fn, self.emitter)
            self.jobthread.start()

        def run_flash(self, patched, hw_ok=False):
            if self.busy:
                self._log("Busy - one job at a time.", "warn"); return
            self.busy = True
            self._set_enabled(False)
            self.emitter = Emitter()
            self.emitter.last_patched = patched
            self.emitter.hw_ok = hw_ok
            self.emitter.line.connect(self._log)
            self.emitter.done.connect(self._job_done)
            self._current_action = "flash"
            self.jobthread = JobThread("flash", lambda e: job_flash(e, patched), self.emitter)
            self.jobthread.start()

        def _job_done(self, name, ok):
            self.busy = False
            self._set_enabled(True)
            # Track the prepared image so the button can go straight to flashing.
            if ok and name == "download" and self.emitter and self.emitter.last_patched:
                self._prepared_patch = self.emitter.last_patched
            if name == "flash" and ok:
                self._prepared_patch = None      # consumed by the flash
            self.update_cta()
            self.refresh_status()
            if name == "download" and ok:
                # offer the flash confirm right away once an image is prepared
                QTimer.singleShot(400, lambda: self.open_flash(auto=True))

        def _set_enabled(self, on):
            self.cta.setEnabled(on)
            for b in self.step_buttons:
                b.setEnabled(on)

        # ---- flash dialog ----
        def open_flash(self, auto=False):
            if self.busy and not auto:
                self._log("Busy - one job at a time.", "warn"); return
            patched = self._prepared_patch or (self.emitter.last_patched if self.emitter else None)
            st = dict(self.st)
            st["last_patched"] = patched
            st["notes"] = self._prepared_warnings()
            if patched and image_needs_32gb(patched) and not self._confirm_hardware():
                return
            dlg = FlashDialog(self, st)
            if dlg.exec() == QDialog.Accepted:
                self.run_flash(patched, hw_ok=True)

        # ---- log ----
        def _log(self, msg, cls=""):
            color = LOGCLS.get(cls, LOGCLS[""])
            ts = datetime.datetime.now().strftime("%H:%M:%S")
            safe = (msg.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))
            self.log.append('<span style="color:#43566b">[%s]</span> '
                            '<span style="color:%s">%s</span>' % (ts, color, safe))

    return QApplication, MainWindow


def main():
    if "--version" in sys.argv:
        print("%s %s" % (APP_NAME, APP_VERSION)); return 0

    QApplication, MainWindow = build_gui()

    if "--self-test" in sys.argv:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        app = QApplication(sys.argv)
        w = MainWindow()
        app.processEvents()
        w.close()
        app.processEvents()
        print("SELF-TEST OK: %s %s built a window." % (APP_NAME, APP_VERSION))
        return 0

    if "--screenshot" in sys.argv:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        path = sys.argv[sys.argv.index("--screenshot") + 1]
        app = QApplication(sys.argv)
        w = MainWindow()
        w.resize(1000, 640)   # a Steam Deck Desktop-Mode-sized window
        # pretend a patch is already prepared so the "Flash ready" button shows
        import tempfile
        tf = os.path.join(tempfile.gettempdir(), "F7A0131_32GB.fd")
        try:
            open(tf, "w").close()
            w._prepared_patch = tf
        except Exception:
            pass
        # feed a representative status so the hero/facts aren't blank
        w.render_status({
            "bios": "F7A0131", "model": "lcd", "ram_gb": 16.0, "ram_modded": False,
            "blocked": False, "masked": False, "inhibit": False,
            "backup": "/home/deck/BIOS_Backup/bios-backup.bin", "backup_size": 16 * 1048576,
            "on_ac": True, "battery": 95, "game_mode": False,
        })
        w._log("Patched BIOS ready: F7A0131_32GB.fd (16.0 MB)", "ok")
        w._log("Patch done. Confirm the flash below (you'll type FLASH).", "acc")
        app.processEvents()
        w.grab().save(path)
        w.close(); app.processEvents()
        print("SCREENSHOT ->", path)
        return 0

    app = QApplication(sys.argv)
    w = MainWindow()
    if IS_GAME_MODE:
        w.showFullScreen()
    else:
        # Fit within the Steam Deck's 1280x800 Desktop Mode (leaving room for the
        # taskbar); the page scrolls if it's taller than the window.
        w.resize(1100, 680)
        w.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
