See [AGENTS.md](AGENTS.md) for contributor and agent instructions.

Key rule for this repo: it flashes a Steam Deck's BIOS, so never weaken the
safety gates. There are **two flashing paths** — a QA-signed image (LCD & OLED)
and a self-signed path (two-stage, via a bundled UEFI helper). The self-signed
path is **proven on real LCD and OLED hardware** (F7A0133 and F7G0114, 3.8.11).
The OLED hero button still defaults to the QA-signed download path; OLED
self-signed is reachable as "Self-sign flash" and is no longer labelled
experimental. Don't extend the self-signed path to any other model/scenario
without a hardware run. Full details, architecture, safety gates, and build/test
commands are in AGENTS.md.
