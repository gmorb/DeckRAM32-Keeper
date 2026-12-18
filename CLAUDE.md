See [AGENTS.md](AGENTS.md) for contributor and agent instructions.

Key rule for this repo: it flashes a Steam Deck's BIOS, so never weaken the
safety gates. There are **two flashing paths** — a QA-signed image (LCD & OLED)
and a self-signed path (two-stage, via a bundled UEFI helper). The self-signed
path is **proven on real LCD hardware only**; the OLED self-signed path has
NEVER been run on a real OLED Deck, so it must NOT be the one-click default —
the OLED hero button uses the proven QA-signed download path, and OLED
self-signed stays behind an explicit "experimental/untested" warning (3.8.1).
Don't re-enable or extend the self-signed path for any model/scenario that
hasn't been proven on hardware, and don't promote the OLED self-signed path to a
default until it has. Full details, architecture, safety gates, and build/test
commands are in AGENTS.md.
