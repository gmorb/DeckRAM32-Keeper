# Bundled license texts

Canonical FSF license texts for the copyleft libraries DeckRAM32 Keeper bundles
in its AppImage (see ../NOTICE.md for the component → license mapping):

- `LGPL-3.0.txt` + `GPL-3.0.txt` — PySide6-Essentials, shiboken6
- `LGPL-2.1.txt` — py7zr, pybcj, pyppmd, inflate64, multivolumefile

`build/assemble.sh` copies these into the AppImage under
`usr/share/licenses/` alongside each bundled package's own license text, so the
notices travel with the distributed binary.
