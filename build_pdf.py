#!/usr/bin/env python3
"""Build a typeset A5 PDF from the Torah reading-cycle markdown.

Usage:
    python build_pdf.py [SOURCE.md] [OUTPUT.pdf]

Defaults: Torah_Reading_Cycle_5787.md -> Torah_Reading_Cycle_5787.pdf

Requires pandoc on PATH, the Python packages in requirements.txt, and a
Playwright Chromium (`python -m playwright install chromium`). Fonts
(EB Garamond, Cormorant Garamond) are downloaded once from jsDelivr into
.fonts/ next to this script.
"""
import io
import re
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

from bs4 import BeautifulSoup
from fontTools.ttLib import TTFont as FTFont
from playwright.sync_api import sync_playwright
from pypdf import PdfReader, PdfWriter
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

HERE = Path(__file__).resolve().parent
FONT_DIR = HERE / '.fonts'

TITLE = 'Torah Reading Cycle 5787'
COVER = {
    'kicker': 'Weekly portions · Diaspora',
    'title': 'Torah Reading<br/>Cycle',
    'year': '5787',
    'dates': 'October 2026 – October 2027',
    'desc': ('The fifty-four portions as read in the synagogue, Bereshit to Vezot '
             'HaBerakhah, each with a page of commentary on Golden Dawn symbolism, '
             'Kabbalah and comparative myth.'),
    'versions': 'King James Version · Names of God Bible',
}

PAGE_W, PAGE_H = 148 * mm, 210 * mm  # A5
INK, ACC, MUTE, RULE = '#1d1b19', '#7d2a1e', '#6f6a63', '#cfc6b8'

# ---------------------------------------------------------------- fonts

FONTSOURCE = 'https://cdn.jsdelivr.net/npm/@fontsource/{pkg}@5.3.0/files/{name}.woff2'
FAMILIES = {'EBG': 'eb-garamond', 'CG': 'cormorant-garamond'}
LATIN = ('U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,'
         'U+0308,U+0329,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD')
LATIN_EXT = ('U+0100-02BA,U+02BD-02C5,U+02C7-02CC,U+02CE-02D7,U+02DD-02FF,U+0304,U+0308,'
             'U+0329,U+1D00-1DBF,U+1E00-1E9F,U+1EF2-1EFF,U+2020,U+20A0-20AB,U+20AD-20C0,'
             'U+2113,U+2C60-2C7F,U+A720-A7FF')


def font_file(pkg, subset, weight, style):
    name = f'{pkg}-{subset}-{weight}-{style}'
    path = FONT_DIR / f'{name}.woff2'
    if not path.exists():
        FONT_DIR.mkdir(exist_ok=True)
        url = FONTSOURCE.format(pkg=pkg, name=name)
        print(f'  fetching {name}')
        with urllib.request.urlopen(url) as r:
            path.write_bytes(r.read())
    return path


def font_faces():
    css = []
    for fam, pkg in FAMILIES.items():
        for w in (400, 500, 600):
            for st in ('normal', 'italic'):
                for subset, rng in (('latin', LATIN), ('latin-ext', LATIN_EXT)):
                    p = font_file(pkg, subset, w, st)
                    css.append(f"@font-face{{font-family:'{fam}';src:url('{p.as_uri()}') "
                               f"format('woff2');font-weight:{w};font-style:{st};unicode-range:{rng};}}")
    return '\n'.join(css)


def ttf_for_reportlab(style):
    """reportlab cannot read woff2: convert once to TTF."""
    ttf = FONT_DIR / f'eb-garamond-latin-400-{style}.ttf'
    if not ttf.exists():
        f = FTFont(str(font_file('eb-garamond', 'latin', 400, style)))
        f.flavor = None
        f.save(str(ttf))
    return str(ttf)

# ---------------------------------------------------------------- markdown -> html


def norm(s):
    return re.sub(r'\s+', ' ', s).strip()


def to_html(md_text):
    md_text = md_text.replace('2⁷', '2<sup>7</sup>')
    md_text = re.sub(r'(4QDeut)\^([a-z])\b', r'\1<sup>\2</sup>', md_text)
    # a list directly under a line of text needs a blank line in pandoc markdown
    md_text = re.sub(r'(?m)^([^\n|#-][^\n]*:)\n(- )', r'\1\n\n\2', md_text)
    html = subprocess.run(['pandoc', '-f', 'markdown+pipe_tables', '-t', 'html5'],
                          input=md_text, capture_output=True, text=True, check=True).stdout
    soup = BeautifulSoup(html, 'html.parser')

    h1 = soup.find('h1')  # "# Commentary"
    front = []
    for el in list(soup.children):
        if el is h1:
            break
        front.append(el)

    entries = []  # (num, name, book, id)
    book = None
    for el in soup.find_all(['h2', 'h3']):
        if el.name == 'h2':
            book = norm(el.get_text())
            el['class'] = 'book'
            continue
        m = re.match(r'(\d+) · (.+?) — (.+)', norm(el.get_text()))
        if not m:
            continue
        num, name, ref = m.groups()
        el['id'] = f'p{num}'
        el.clear()
        for cls, text in (('num', num), ('pname', name), ('ref', ref)):
            span = soup.new_tag('span', attrs={'class': cls})
            span.string = text
            el.append(span)
        entries.append((num, name, book, f'p{num}'))
        sib = el.find_next_sibling()
        if sib and sib.name == 'p' and sib.em and norm(sib.get_text()) == norm(sib.em.get_text()):
            sib['class'] = 'dateline'
            sib = sib.find_next_sibling()
        if sib and sib.name == 'p' and sib.get_text().startswith('Names (NOG)'):
            sib['class'] = 'names'

    for p in soup.find_all('p'):
        st = p.find('strong')
        if st and p.contents and p.contents[0] is st:
            label = st.get_text()
            if label.startswith('Science and archaeology'):
                p['class'] = 'science'
            elif label.startswith('Key to Golden Dawn'):
                p['class'] = 'key'
            elif label.startswith('KJV relevance'):
                level = label.split(':', 1)[1].strip(' .').lower()
                p['class'] = ['kjv', f'kjv-{level}']

    # link schedule rows to their commentary
    byname = {name: eid for _, name, _, eid in entries}
    table = soup.find('table')
    if table:
        for tr in table.find_all('tr'):
            tds = tr.find_all('td')
            if len(tds) < 2:
                continue
            cell, txt = tds[1], norm(tds[1].get_text())
            target = next((eid for name, eid in byname.items()
                           if txt == name or txt.endswith('— ' + name)), None)
            if target:
                a = soup.new_tag('a', href='#' + target)
                for c in list(cell.contents):
                    a.append(c.extract())
                cell.append(a)
            else:
                tr['class'] = 'festival'
            if len(tds) > 3 and norm(tds[3].get_text()):
                tds[3]['class'] = 'lvl lvl-' + norm(tds[3].get_text()).lower()
        for cell in table.find_all(['td', 'th']):
            cell.attrs.pop('style', None)
        if table.colgroup:
            table.colgroup.decompose()

    wrap = soup.new_tag('section', attrs={'class': 'front'})
    for el in front:
        wrap.append(el.extract())
    for p in wrap.find_all('p'):
        if norm(p.get_text()) == 'Schedule:':
            p.name, p['class'], p.string = 'h2', 'sched', 'Schedule'
    if h1:
        h1.insert_before(wrap)
        h1['class'] = 'commentary'
    else:
        soup.insert(0, wrap)
    return str(soup), entries

# ---------------------------------------------------------------- styling

CSS = f"""
@page {{ size: 148mm 210mm; margin: 19mm 17mm 21mm 17mm; }}
@page cover {{ margin: 0; }}
html {{ -webkit-print-color-adjust: exact; }}
body {{ font-family: 'EBG', serif; font-size: 10.4pt; line-height: 1.42; color: {INK}; margin: 0;
       hyphens: auto; font-variant-numeric: oldstyle-nums proportional-nums; font-kerning: normal; }}
p {{ margin: 0 0 0.62em; text-align: justify; orphans: 2; widows: 2; }}
strong {{ font-weight: 600; }}
a {{ color: inherit; text-decoration: none; }}
sup {{ font-size: 0.65em; vertical-align: 0.5em; line-height: 0; }}

.cover {{ page: cover; height: 210mm; width: 148mm; box-sizing: border-box; padding: 38mm 20mm 22mm;
         display: flex; flex-direction: column; align-items: center; text-align: center; break-after: page; }}
.cover .kicker {{ font-family: 'CG'; font-weight: 500; letter-spacing: 0.32em; text-transform: uppercase; font-size: 8.5pt; color: {MUTE}; }}
.cover h1 {{ font-family: 'CG'; font-weight: 500; font-size: 33pt; line-height: 1.02; margin: 9mm 0 2mm; letter-spacing: 0.01em; }}
.cover .year {{ font-family: 'CG'; font-size: 46pt; color: {ACC}; line-height: 1; margin-top: 1mm; font-variant-numeric: lining-nums; }}
.cover .dates {{ font-style: italic; font-size: 11pt; margin-top: 4mm; }}
.cover svg {{ margin: 13mm 0 11mm; }}
.cover .desc {{ font-size: 10.5pt; line-height: 1.5; max-width: 92mm; }}
.cover .versions {{ margin-top: auto; font-family: 'CG'; font-size: 9pt; letter-spacing: 0.22em; text-transform: uppercase; color: {MUTE}; }}

.front p {{ text-align: left; }}
.front ul {{ margin: 0 0 0.8em; padding-left: 1.1em; }}
.front li {{ margin-bottom: 0.25em; }}
h2.sched {{ font-family: 'CG'; font-weight: 600; font-size: 15pt; letter-spacing: 0.06em; margin: 1.2em 0 0.5em; }}

table {{ width: 100%; border-collapse: collapse; font-size: 8.6pt; line-height: 1.25; font-variant-numeric: lining-nums tabular-nums; }}
thead th {{ font-family: 'CG'; font-weight: 600; text-transform: uppercase; letter-spacing: 0.12em; font-size: 7.4pt; color: {MUTE};
           text-align: left; border-bottom: 0.8pt solid {INK}; padding: 0 4pt 3pt 0; }}
td {{ padding: 2.4pt 4pt 2.4pt 0; border-bottom: 0.35pt solid {RULE}; vertical-align: top; }}
td:first-child {{ white-space: nowrap; color: {MUTE}; }}
td:nth-child(2) a {{ color: {ACC}; }}
td.lvl {{ font-family: 'CG'; font-weight: 600; text-transform: uppercase; letter-spacing: 0.1em; font-size: 7.2pt; color: {MUTE}; padding-top: 3pt; }}
td.lvl-high {{ color: {ACC}; }}
td.lvl-low {{ color: #aaa298; }}
tr.festival td {{ color: {MUTE}; font-style: italic; }}
tr {{ break-inside: avoid; }}

h1.commentary {{ break-before: page; font-family: 'CG'; font-weight: 500; font-size: 26pt; text-align: center; letter-spacing: 0.04em; margin: 22mm 0 7mm; }}
h1.commentary + p, p.key {{ font-size: 9.6pt; }}
p.key {{ text-align: left; }}

h2.book {{ break-before: page; font-family: 'CG'; font-weight: 500; font-size: 13pt; text-transform: uppercase; letter-spacing: 0.42em;
          text-align: center; color: {ACC}; margin: 0 0 9mm; padding-bottom: 3mm; border-bottom: 0.5pt solid {RULE}; }}
h3 {{ break-before: page; break-after: avoid; margin: 0 0 1.5mm; font-weight: 400; display: flex; flex-direction: column; align-items: flex-start; }}
h2.book + h3 {{ break-before: avoid; }}
h3 .num {{ font-family: 'CG'; font-size: 9pt; letter-spacing: 0.25em; text-transform: uppercase; color: {ACC}; font-weight: 600; font-variant-numeric: lining-nums; }}
h3 .num::before {{ content: 'Portion '; }}
h3 .pname {{ font-family: 'CG'; font-weight: 600; font-size: 22pt; line-height: 1.1; margin-top: 0.5mm; }}
h3 .ref {{ font-style: italic; font-size: 10.5pt; margin-top: 0.6mm; }}
p.dateline {{ font-size: 9.2pt; color: {MUTE}; margin: 0 0 3.2mm; text-align: left; }}
p.dateline em {{ font-style: normal; font-family: 'CG'; font-weight: 600; letter-spacing: 0.08em; text-transform: uppercase; font-size: 7.8pt; }}
p.names {{ font-size: 8.8pt; line-height: 1.35; text-align: left; border-top: 0.5pt solid {RULE}; border-bottom: 0.5pt solid {RULE};
          padding: 1.6mm 0; margin: 0 0 4mm; font-variant-numeric: lining-nums; }}
p.names strong {{ font-family: 'CG'; font-weight: 600; text-transform: uppercase; letter-spacing: 0.12em; font-size: 7.4pt; color: {ACC}; margin-right: 1mm; }}
p.kjv {{ font-size: 8.8pt; line-height: 1.35; text-align: left; border-bottom: 0.5pt solid {RULE}; padding: 0 0 1.6mm; margin: -2.4mm 0 4mm; }}
p.kjv strong:first-child {{ font-family: 'CG'; font-weight: 600; text-transform: uppercase; letter-spacing: 0.12em; font-size: 7.4pt; color: {MUTE}; margin-right: 1mm; }}
p.kjv-high strong:first-child {{ color: {ACC}; }}
p.science {{ font-size: 9pt; line-height: 1.38; background: #f4efe6; padding: 2.6mm 3.2mm; margin: 1.2em 0 0.9em; }}
p.science strong {{ display: block; font-family: 'CG'; font-weight: 600; text-transform: uppercase; letter-spacing: 0.14em; font-size: 7.4pt; color: {ACC}; margin-bottom: 1mm; }}
hr {{ display: none; }}
"""

HEXAGRAM = (f'<svg width="44" height="50" viewBox="-15 -17 30 34"><g fill="none" stroke="{ACC}" '
            'stroke-width="0.9"><polygon points="0,-15 13,7.5 -13,7.5"/>'
            '<polygon points="0,15 13,-7.5 -13,-7.5"/></g></svg>')


def cover_html():
    c = COVER
    return (f'<section class="cover"><div class="kicker">{c["kicker"]}</div><h1>{c["title"]}</h1>'
            f'<div class="year">{c["year"]}</div><div class="dates">{c["dates"]}</div>{HEXAGRAM}'
            f'<div class="desc">{c["desc"]}</div><div class="versions">{c["versions"]}</div></section>')

# ---------------------------------------------------------------- pdf


def render(html_path, pdf_path):
    with sync_playwright() as p:
        browser = p.chromium.launch(channel='chromium')  # full Chromium, not headless-shell: layout differs
        page = browser.new_page()
        page.goto(html_path.as_uri())
        page.wait_for_load_state('networkidle')
        page.evaluate('document.fonts.ready')
        page.pdf(path=str(pdf_path), prefer_css_page_size=True, print_background=True,
                 outline=True, tagged=True)
        browser.close()


def squash(s):
    return re.sub(r'\s+', '', s).upper().replace('’', "'")


def stamp(raw_pdf, out_pdf, entries):
    """Add folios and running heads ("Book · Portion"); none on the cover or on
    pages where a portion opens."""
    pdfmetrics.registerFont(TTFont('EBG', ttf_for_reportlab('normal')))
    pdfmetrics.registerFont(TTFont('EBGi', ttf_for_reportlab('italic')))
    reader = PdfReader(str(raw_pdf))

    heads, starts, cur = [], set(), None
    for i, page in enumerate(reader.pages):
        flat = squash(page.extract_text() or '')
        for num, name, book, _ in entries:
            if 'PORTION' + num + squash(name) in flat:
                cur, _ = f'{book}  ·  {name}', starts.add(i)
        if i == 0 or flat.startswith('COMMENTARY'):
            heads.append(None)
        else:
            heads.append(cur or TITLE)

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(PAGE_W, PAGE_H))
    for i in range(len(reader.pages)):
        if i:
            c.setFillColorRGB(0.43, 0.41, 0.39)
            c.setFont('EBG', 8.5)
            c.drawCentredString(PAGE_W / 2, 11 * mm, str(i))
            if heads[i] and i not in starts:
                c.setFont('EBGi', 8.2)
                c.drawCentredString(PAGE_W / 2, PAGE_H - 11 * mm, heads[i])
                c.setStrokeColorRGB(0.81, 0.78, 0.72)
                c.setLineWidth(0.35)
                c.line(17 * mm, PAGE_H - 13 * mm, PAGE_W - 17 * mm, PAGE_H - 13 * mm)
        c.showPage()
    c.save()
    overlay = PdfReader(io.BytesIO(buf.getvalue()))

    writer = PdfWriter(clone_from=reader)
    for page, over in zip(writer.pages, overlay.pages):
        page.merge_page(over)
        page.compress_content_streams()
    writer.add_metadata({'/Title': TITLE})
    writer.compress_identical_objects()
    writer.write(str(out_pdf))
    return len(writer.pages), len(starts)


def main():
    src = Path(sys.argv[1] if len(sys.argv) > 1 else HERE / 'Torah_Reading_Cycle_5787.md').resolve()
    out = Path(sys.argv[2] if len(sys.argv) > 2 else src.with_suffix('.pdf')).resolve()
    print(f'Building {out.name} from {src.name}')
    body, entries = to_html(src.read_text(encoding='utf-8'))
    doc = (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{TITLE}</title>'
           f'<style>{font_faces()}{CSS}</style></head><body>{cover_html()}{body}</body></html>')
    with tempfile.TemporaryDirectory() as tmp:
        html_path, raw = Path(tmp) / 'book.html', Path(tmp) / 'raw.pdf'
        html_path.write_text(doc, encoding='utf-8')
        render(html_path, raw)
        pages, found = stamp(raw, out, entries)
    print(f'Wrote {out} ({pages} pages, {found}/{len(entries)} portions)')


if __name__ == '__main__':
    main()
