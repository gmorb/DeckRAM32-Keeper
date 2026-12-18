See [AGENTS.md](AGENTS.md) for contributor and agent instructions.

Key rule for this repo: it flashes a Steam Deck's BIOS, so never weaken the
safety gates. There are **two flashing paths** — a QA-signed image (LCD & OLED)
and, since 3.8.0, a self-signed path for LCD and OLED (LCD proven on hardware, two-stage, via
a bundled UEFI helper). Don't re-enable or extend the self-signed path for any
model/scenario that hasn't been proven on hardware. Full details, architecture,
safety gates, and build/test commands are in AGENTS.md.
