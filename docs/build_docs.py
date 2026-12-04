"""Build the readable PDFs in docs/pdf/  ->  python docs/build_docs.py

    MoneyPrinter2_Guide.pdf     docs/GUIDE.md             how it works, with real trade charts
    MoneyPrinter2_Manual.pdf    docs/MANUAL.md            running it day to day
    MoneyPrinter2_Research.pdf  docs/RESEARCH_SUMMARY.md  what was tested and kept

A small Markdown renderer on reportlab. `<!-- chart:NAME -->` inserts a chart from charts.py
(real candles and trades from data/cache and results/), `<!-- diagram:NAME -->` a drawing.
Headings become PDF bookmarks. The full research log stays as Markdown (docs/RESEARCH_LOG.md).
"""
import math
import os
import re
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from reportlab.graphics.shapes import Line, Polygon, Rect                     # noqa: E402
from reportlab.lib import colors                                               # noqa: E402
from reportlab.lib.pagesizes import letter                                     # noqa: E402
from reportlab.lib.units import inch                                           # noqa: E402
from reportlab.platypus import (BaseDocTemplate, Frame, KeepTogether, PageTemplate,  # noqa: E402
                                Paragraph, Preformatted, Spacer, Table, TableStyle)
from reportlab.platypus.flowables import HRFlowable                           # noqa: E402

import charts                                                                  # noqa: E402
from docstyle import (ACCENT, BODY, BOLD, BUL, BUL2, CODE, GOLD, GREEN, H1, H2, H3, INK,  # noqa: E402
                      LIGHT, MONO, MUTED, RED, RULE, SANS, SUB, TITLE, W, ZEBRA, panel, s)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUTDIR = os.path.join(ROOT, "docs", "pdf")


def cell_style(ncols):
    from reportlab.lib.styles import ParagraphStyle
    fs = 8.8 if ncols <= 4 else 8.0 if ncols <= 6 else 7.0
    return (ParagraphStyle(f"c{ncols}", fontName=SANS, fontSize=fs, leading=fs * 1.3, textColor=INK),
            ParagraphStyle(f"cb{ncols}", fontName=BOLD, fontSize=fs, leading=fs * 1.3, textColor=INK))


# ----------------------------------------------------------------------------- inline markdown
def inline(t):
    t = t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    codes = []

    def keep(m):
        codes.append(m.group(1))
        return f"\x00{len(codes) - 1}\x00"
    t = re.sub(r"`([^`]+)`", keep, t)
    t = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<link href="\2" color="#1f6feb">\1</link>', t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<i>\1</i>", t)
    t = re.sub(r"\x00(\d+)\x00",
               lambda m: f'<font face="{MONO}" size="8.6" color="#9a3412">{codes[int(m.group(1))]}</font>', t)
    return t


# ----------------------------------------------------------------------------- diagrams
def flow_diagram():
    h = 175
    d = panel(h, "How a bot decides, on every new candle")

    def box(x, y_, w, h_, text, color, sub=None):
        d.add(Rect(x, y_, w, h_, fillColor=colors.white, strokeColor=color, strokeWidth=1.1, rx=5, ry=5))
        s(d, x + w / 2, y_ + h_ / 2 + (3 if sub else -3), text, color, 8.3, True, "middle")
        if sub:
            s(d, x + w / 2, y_ + h_ / 2 - 9, sub, MUTED, 7.2, anchor="middle")

    def arrow(x1, y1, x2, y2):
        d.add(Line(x1, y1, x2, y2, strokeColor=MUTED, strokeWidth=0.9))
        a = math.atan2(y2 - y1, x2 - x1)
        d.add(Polygon([x2, y2, x2 - 6 * math.cos(a - 0.4), y2 - 6 * math.sin(a - 0.4),
                       x2 - 6 * math.cos(a + 0.4), y2 - 6 * math.sin(a + 0.4)], fillColor=MUTED, strokeColor=MUTED))
    bw, bh = 128, 32
    box(12, 112, bw, bh, "London Sweep", ACCENT, "scores 100-130")
    box(12, 66, bw, bh, "London Breakout", ACCENT, "scores 60-77")
    box(12, 16, bw, bh, "Dip-buy / gold / USDJPY", GOLD, "own slots, run side by side")
    box(178, 89, 110, bh, "Highest score wins", ACCENT, "1 London trade a day")
    box(326, 56, 130, 44, "Safety checks", RED, "news, costs, risk + margin caps")
    arrow(12 + bw, 128, 178, 112)
    arrow(12 + bw, 82, 178, 100)
    arrow(288, 105, 326, 86)
    arrow(12 + bw, 32, 326, 66)
    box(326, 10, 60, 28, "Trade", GREEN)
    box(396, 10, 60, 28, "Skip + log", MUTED)
    arrow(370, 56, 356, 38)
    arrow(412, 56, 426, 38)
    return d


DIAGRAMS = {"flow": flow_diagram}


# ----------------------------------------------------------------------------- blocks
def make_table(rows):
    n = max(len(r) for r in rows)
    rows = [r + [""] * (n - len(r)) for r in rows]
    cs, cb = cell_style(n)
    plain = [[re.sub(r"[*`]", "", c) for c in r] for r in rows]
    lens = [max(min(len(r[i]), 60) for r in plain) + 4 for i in range(n)]
    widths = [max(W * L / sum(lens), 0.55 * inch) for L in lens]
    k = W / sum(widths)
    widths = [w_ * k for w_ in widths]
    data = [[Paragraph(inline(c), cb if r == 0 else cs) for c in row] for r, row in enumerate(rows)]
    t = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
    st = [("GRID", (0, 0), (-1, -1), 0.4, RULE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
          ("BACKGROUND", (0, 0), (-1, 0), LIGHT),
          ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
          ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
    st += [("BACKGROUND", (0, r), (-1, r), ZEBRA) for r in range(2, len(rows), 2)]
    t.setStyle(TableStyle(st))
    return t


def callout(paras, color=ACCENT):
    t = Table([[paras]], colWidths=[W])
    t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.6, color), ("LINEBEFORE", (0, 0), (0, -1), 4, color),
                           ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f5f8fd")),
                           ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                           ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    return t


def code_block(text):
    t = Table([[Preformatted(text, CODE)]], colWidths=[W])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), LIGHT), ("BOX", (0, 0), (-1, -1), 0.4, RULE),
                           ("LEFTPADDING", (0, 0), (-1, -1), 7), ("TOPPADDING", (0, 0), (-1, -1), 5),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    return t


def markdown(md):
    """Markdown -> flowables. '# ' is the cover title, the next line of text its subtitle."""
    out, lines, i = [], md.splitlines(), 0
    para, title_done, sub_done = [], False, False

    def flush():
        nonlocal sub_done
        if para:
            text = inline(" ".join(x.strip() for x in para))
            out.append(Paragraph(text, SUB if title_done and not sub_done else BODY))
            sub_done = True
            para.clear()
    while i < len(lines):
        ln = lines[i]
        st = ln.strip()
        m = re.match(r"<!--\s*(chart|diagram):(\w+)\s*-->", st)
        if m:
            flush()
            d = (charts.CHARTS if m.group(1) == "chart" else DIAGRAMS)[m.group(2)]()
            if d is not None:
                out += [Spacer(1, 3), d, Spacer(1, 7)]
            i += 1
            continue
        if st.startswith("```"):
            flush()
            j = i + 1
            while j < len(lines) and not lines[j].strip().startswith("```"):
                j += 1
            out += [code_block("\n".join(lines[i + 1:j])), Spacer(1, 6)]
            i = j + 1
            continue
        h = re.match(r"^(#{1,4})\s+(.*)", st)
        if h:
            flush()
            lvl, text = len(h.group(1)), h.group(2)
            if lvl == 1 and not title_done:
                out.append(Paragraph(inline(text), TITLE))
                title_done = True
            else:
                style = {1: H1, 2: H2, 3: H3, 4: H3}[lvl]
                sub_done = True
                p = Paragraph(inline(text), style)
                p._outline = (re.sub(r"[*`]", "", text), 0 if lvl <= 2 else 1)
                out.append(p)
            i += 1
            continue
        if st.startswith("|") and i + 1 < len(lines) and re.match(r"^\|?\s*:?-{2,}", lines[i + 1].strip()):
            flush()
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                r = lines[i].strip().strip("|")
                if not re.match(r"^\s*:?-{2,}", r):
                    rows.append([c.strip() for c in re.split(r"(?<!\\)\|", r)])
                i += 1
            out += [make_table(rows), Spacer(1, 7)]
            continue
        if st.startswith(">"):
            flush()
            q = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                q.append(lines[i].strip()[1:].strip())
                i += 1
            out += [callout([Paragraph(inline(" ".join(q)), BODY)]), Spacer(1, 8)]
            continue
        b = re.match(r"^(\s*)([-*]|\d+\.)\s+(.*)", ln)
        if b and not re.match(r"^\s*[-*]{3,}\s*$", ln):
            flush()
            ind, mark, text = len(b.group(1)), b.group(2), [b.group(3)]
            i += 1
            while i < len(lines) and lines[i].strip() and not re.match(r"^\s*([-*]|\d+\.)\s+", lines[i]) \
                    and lines[i].startswith(" ") and not lines[i].strip().startswith(("|", "```")):
                text.append(lines[i].strip())
                i += 1
            bullet = mark if mark[0].isdigit() else ("•" if ind < 2 else "–")
            out.append(Paragraph(inline(" ".join(text)), BUL if ind < 2 else BUL2, bulletText=bullet))
            continue
        if re.match(r"^[-*_]{3,}$", st):
            flush()
            out.append(HRFlowable(width="100%", thickness=0.5, color=RULE, spaceBefore=2, spaceAfter=6))
            i += 1
            continue
        if not st:
            flush()
            i += 1
            continue
        para.append(st)
        i += 1
    flush()
    return out


def keep_sections(story):
    """Keep each sub-section (### heading to the next heading) on one page, and every heading
    with what follows it."""
    out, k = [], 0
    while k < len(story):
        f = story[k]
        o = getattr(f, "_outline", None)
        if o:
            j = k + 1
            while j < len(story) and not getattr(story[j], "_outline", None):
                j += 1
            if o[1] == 0 and j == k + 1 and j < len(story):  # section heading right before a sub-section
                story[j]._lead = f
                k += 1
                continue
            block = story[k:j] if o[1] == 1 else story[k:min(k + 3, j)]
            lead = getattr(f, "_lead", None)
            out.append(KeepTogether(([lead] if lead else []) + block))
            k += len(block)
            continue
        out.append(f)
        k += 1
    return out


# ----------------------------------------------------------------------------- document
class Doc(BaseDocTemplate):
    def __init__(self, path, title, footer, **kw):
        super().__init__(path, pagesize=letter, leftMargin=inch, rightMargin=inch, topMargin=0.75 * inch,
                         bottomMargin=0.75 * inch, title=title, author="MoneyPrinter2", **kw)
        self.footer = footer
        frame = Frame(self.leftMargin, self.bottomMargin, self.width, self.height, id="f")
        self.addPageTemplates([PageTemplate("p", [frame], onPage=self._page)])
        self._n, self._lvl, self._seen = 0, -1, set()

    def _page(self, c, doc):
        c.saveState()
        if doc.page == 1:
            c.setFillColor(ACCENT)
            c.rect(0, 10.6 * inch, 8.5 * inch, 0.4 * inch, fill=1, stroke=0)
        c.setFont(SANS, 7.5)
        c.setFillColor(MUTED)
        c.drawString(inch, 0.45 * inch, self.footer)
        c.drawRightString(7.5 * inch, 0.45 * inch, f"Page {doc.page}")
        c.restoreState()

    def afterFlowable(self, f):
        for g in getattr(f, "_content", [f]):          # look inside KeepTogether
            o = getattr(g, "_outline", None)
            if o and id(g) not in self._seen:
                self._seen.add(id(g))
                self._n += 1
                key = f"h{self._n}"
                self.canv.bookmarkPage(key)
                lvl = min(o[1], self._lvl + 1)
                self._lvl = lvl
                self.canv.addOutlineEntry(o[0], key, level=lvl, closed=False)


def build(name, title, story):
    os.makedirs(OUTDIR, exist_ok=True)
    path = os.path.join(OUTDIR, name)
    doc = Doc(path, title, f"{title}  |  {date.today():%b %d %Y}")
    doc.build(story)
    print("wrote", os.path.relpath(path, ROOT))


def read(p):
    with open(os.path.join(ROOT, p), encoding="utf-8") as f:
        return f.read()


def main():
    for src, name, title in [("docs/GUIDE.md", "MoneyPrinter2_Guide.pdf", "MoneyPrinter2 Guide"),
                             ("docs/MANUAL.md", "MoneyPrinter2_Manual.pdf", "MoneyPrinter2 Manual"),
                             ("docs/RESEARCH_SUMMARY.md", "MoneyPrinter2_Research.pdf", "MoneyPrinter2 Research")]:
        build(name, title, keep_sections(markdown(read(src))))


if __name__ == "__main__":
    main()
