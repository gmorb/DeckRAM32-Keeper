#!/usr/bin/env python3
"""Render MANUAL.md into a sleek, release-ready PDF (DeckRAM32-Keeper-Manual.pdf).

Usage:
    python3 build/make_manual.py [OUTPUT.pdf]

Default output: ./DeckRAM32-Keeper-Manual.pdf (repo root).
Needs: python3-markdown, weasyprint, and the Inter font family. The app version
is read from app/deckram32.py so the cover stays in sync.
"""
import os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MANUAL = os.path.join(ROOT, "MANUAL.md")
BANNER = os.path.join(ROOT, "docs", "banner.png")
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "DeckRAM32-Keeper-Manual.pdf")

INTER = "/usr/share/fonts/opentype/inter"
MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"


def app_version():
    try:
        src = open(os.path.join(ROOT, "app", "deckram32.py")).read()
        m = re.search(r'APP_VERSION\s*=\s*"([^"]+)"', src)
        return m.group(1) if m else "?"
    except Exception:
        return "?"


def classify_blockquote(html):
    """Turn markdown blockquotes into styled callouts (danger vs note)."""
    def repl(m):
        inner = m.group(1)
        plain = re.sub(r"<[^>]+>", "", inner).lower()
        danger = any(w in plain for w in ("brick", "do not", "stop here",
                                          "off the deck", "cut the power"))
        cls = "callout danger" if danger else "callout note"
        label = "Important" if danger else "Note"
        return ('<div class="%s"><span class="callout-label">%s</span>%s</div>'
                % (cls, label, inner))
    return re.sub(r"<blockquote>\s*(.*?)\s*</blockquote>", repl, html, flags=re.S)


CSS = """
@font-face {{ font-family:'Inter'; font-weight:400; src:url('file://{I}/Inter-Regular.otf'); }}
@font-face {{ font-family:'Inter'; font-weight:500; src:url('file://{I}/Inter-Medium.otf'); }}
@font-face {{ font-family:'Inter'; font-weight:600; src:url('file://{I}/Inter-SemiBold.otf'); }}
@font-face {{ font-family:'Inter'; font-weight:700; src:url('file://{I}/Inter-Bold.otf'); }}
@font-face {{ font-family:'Inter'; font-weight:800; src:url('file://{I}/Inter-ExtraBold.otf'); }}
@font-face {{ font-family:'Inter'; font-weight:900; src:url('file://{I}/Inter-Black.otf'); }}
@font-face {{ font-family:'Mono'; src:url('file://{M}'); }}

:root {{ }}
@page {{
  size: A4; margin: 20mm 17mm 18mm 17mm;
  @bottom-left  {{ content:'DeckRAM32 Keeper'; font-family:'Inter'; font-size:7.5pt; color:#9fb0c0; }}
  @bottom-right {{ content:counter(page) ' / ' counter(pages); font-family:'Inter'; font-size:7.5pt; color:#9fb0c0; }}
  @bottom-center{{ content:'User Manual'; font-family:'Inter'; font-size:7.5pt; color:#c3ceda; }}
}}
@page cover {{ margin:0; @bottom-left{{content:'';}} @bottom-right{{content:'';}} @bottom-center{{content:'';}} }}

html {{ font-family:'Inter'; font-size:10.5pt; line-height:1.55; color:#28333f; }}
body {{ margin:0; counter-reset: sec; }}

/* ---------- cover ---------- */
.cover {{ page: cover; height:297mm; background:#0b1017; color:#eef4fb; position:relative; }}
.cover .band {{ position:absolute; top:0; left:0; right:0; height:150mm;
  background:linear-gradient(135deg,#0b1017 0%,#0f2740 60%,#143a5e 100%); }}
.cover .inner {{ position:absolute; top:46mm; left:0; right:0; text-align:center; }}
.cover img {{ width:170mm; border-radius:8px; }}
.cover h1 {{ font-weight:900; font-size:34pt; letter-spacing:-0.5pt; margin:16mm 0 0; color:#ffffff; }}
.cover .sub {{ font-weight:500; font-size:13pt; color:#9db4cc; margin-top:3mm; }}
.cover .pill {{ display:inline-block; margin-top:10mm; padding:3mm 7mm; border:1.5px solid #2ea0ff;
  border-radius:40px; color:#8fd0ff; font-weight:700; font-size:11pt; letter-spacing:0.3pt; }}
.cover .foot {{ position:absolute; bottom:20mm; left:0; right:0; text-align:center;
  color:#58708a; font-size:9pt; }}
.cover .rule {{ width:30mm; height:3px; background:#2ea0ff; margin:9mm auto 0; border-radius:2px; }}

/* ---------- body ---------- */
h2 {{ font-weight:800; font-size:15.5pt; color:#0f2740; margin:9mm 0 3mm;
  padding-bottom:2.5mm; border-bottom:2px solid #e3eaf1; counter-increment:sec;
  break-after:avoid; }}
h2::before {{ content:counter(sec); display:inline-block; width:7.2mm; height:7.2mm; line-height:7.2mm;
  text-align:center; background:#1a9fff; color:#fff; border-radius:50%; font-size:9.5pt; font-weight:700;
  margin-right:3.5mm; vertical-align:1px; }}
h3 {{ font-weight:700; font-size:11.5pt; color:#13456f; margin:6mm 0 2mm; break-after:avoid; }}
p {{ margin:0 0 2.6mm; }}
strong {{ font-weight:700; color:#132433; }}
a {{ color:#1569c7; text-decoration:none; }}
hr {{ border:0; border-top:1px solid #eef2f6; margin:7mm 0; }}
ul, ol {{ margin:0 0 3mm; padding-left:6mm; }}
li {{ margin:0 0 1.4mm; }}

code {{ font-family:'Mono'; font-size:8.6pt; background:#eef3f8; color:#13456f;
  padding:0.3mm 1.4mm; border-radius:3px; }}
pre {{ background:#0f2033; color:#e8eef6; padding:3.5mm 4.5mm; border-radius:7px;
  font-size:8.6pt; line-height:1.5; break-inside:avoid; margin:0 0 3.5mm; }}
pre code {{ background:none; color:inherit; padding:0; font-size:8.6pt; }}

table {{ border-collapse:collapse; width:100%; font-size:9.5pt; margin:0 0 3.5mm; break-inside:avoid; }}
th {{ background:#0f2740; color:#eaf2fb; font-weight:600; text-align:left; padding:2.4mm 3mm; }}
td {{ border-bottom:1px solid #e3eaf1; padding:2.2mm 3mm; vertical-align:top; }}
tr:nth-child(even) td {{ background:#f6f9fc; }}

.callout {{ border-radius:6px; padding:3mm 4mm 3mm 5mm; margin:0 0 3.5mm; break-inside:avoid;
  font-size:9.8pt; }}
.callout-label {{ display:block; font-weight:700; font-size:8pt; text-transform:uppercase;
  letter-spacing:0.6pt; margin-bottom:1mm; }}
.callout.note {{ background:#eef5fc; border-left:4px solid #1a9fff; }}
.callout.note .callout-label {{ color:#1569c7; }}
.callout.danger {{ background:#fdeeee; border-left:4px solid #e2574f; }}
.callout.danger .callout-label {{ color:#c0392b; }}
.callout p {{ margin:0; }}
"""


def main():
    import markdown
    from weasyprint import HTML

    md = open(MANUAL).read()
    md = re.sub(r"\A#\s+.*\n", "", md, count=1)         # drop H1 (cover has it)
    body = markdown.markdown(md, extensions=["tables", "fenced_code"])
    body = classify_blockquote(body)
    ver = app_version()
    banner = ("file://" + BANNER) if os.path.isfile(BANNER) else ""

    cover = """
    <section class="cover">
      <div class="band"></div>
      <div class="inner">
        {img}
        <h1>DeckRAM32 Keeper</h1>
        <div class="sub">User Manual</div>
        <div class="rule"></div>
        <div class="pill">Version {ver}</div>
      </div>
      <div class="foot">Steam Deck LCD &middot; 32&nbsp;GB RAM mod keeper</div>
    </section>
    """.format(img=('<img src="%s"/>' % banner) if banner else "", ver=ver)

    html = ("<!DOCTYPE html><html><head><meta charset='utf-8'><style>"
            + CSS.format(I=INTER, M=MONO) + "</style></head><body>"
            + cover + body + "</body></html>")

    HTML(string=html, base_url=ROOT).write_pdf(OUT)
    print("manual written to", OUT)


if __name__ == "__main__":
    main()
