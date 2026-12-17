# Third-party notices — DeckRAM32 Keeper

DeckRAM32 Keeper is licensed under the **MIT License** (see [LICENSE](LICENSE)).
It bundles and/or vendors the components below. Each remains under its own
license, held by its own authors. All bundled libraries are used **unmodified**
as published on PyPI (or, for the vendored tool, as published upstream); their
source is available at the links given, which also satisfies the LGPL "provide
the source" condition. Because the AppImage can be extracted
(`--appimage-extract`), the LGPL components can be replaced by the user.

## Vendored into the source tree

| Component | License | Source |
|---|---|---|
| SD-APCB-Tool (`sd_apcb_tool.py`) | MIT © Data Magic Computer Services | https://github.com/djanice1980/SD-APCB-Tool — license at `vendor/SD-APCB-Tool/LICENSE` |

## Bundled inside the AppImage (runtime)

| Component | License | Source |
|---|---|---|
| CPython (interpreter) | PSF License | https://www.python.org/ |
| PySide6-Essentials (Qt for Python) | **LGPL-3.0** (or GPL-2.0 / GPL-3.0) | https://pypi.org/project/PySide6-Essentials/ · https://doc.qt.io/qtforpython/ |
| shiboken6 | **LGPL-3.0** (or GPL-2.0 / GPL-3.0) | https://pypi.org/project/shiboken6/ |
| py7zr | **LGPL-2.1-or-later** | https://pypi.org/project/py7zr/ |
| pybcj | **LGPL-2.1-or-later** | https://pypi.org/project/pybcj/ |
| pyppmd | **LGPL-2.1-or-later** | https://pypi.org/project/pyppmd/ |
| inflate64 | **LGPL-2.1-or-later** | https://pypi.org/project/inflate64/ |
| multivolumefile | **LGPL-2.1-or-later** | https://pypi.org/project/multivolumefile/ |
| pycryptodomex | BSD-2-Clause + Public Domain | https://pypi.org/project/pycryptodomex/ |
| Brotli | MIT | https://pypi.org/project/Brotli/ |
| psutil | BSD-3-Clause | https://pypi.org/project/psutil/ |
| texttable | MIT | https://pypi.org/project/texttable/ |
| vdf | MIT | https://pypi.org/project/vdf/ |

The license text for each bundled package travels inside the AppImage under
`usr/share/licenses/`. Most packages' texts are copied from their own
distribution at build time; the Qt for Python wheels (PySide6, shiboken6) don't
embed theirs, so the canonical FSF **LGPL-3.0** and **GPL-3.0** texts (and
**LGPL-2.1** for py7zr & friends) are supplied from this repo's
[`licenses/`](licenses/) folder instead.

## Build-time only (not distributed)

- **Inter** font (SIL Open Font License 1.1) — used by `build/make_banner.py`,
  `build/make_social.py` and `build/make_manual.py` to render the README banner,
  social card and PDF. The font files themselves are not redistributed; OFL
  permits the rendered images freely.

## Not included

DeckRAM32 Keeper does **not** redistribute any Steam Deck BIOS image. Images are
downloaded at runtime, by the user, directly from the community maintainers
credited in the [README](README.md#credits). Valve, Insyde and SteamOS
trademarks belong to their owners; this project is not affiliated with or
endorsed by them.
