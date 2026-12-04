"""Shared look for the PDFs: fonts, colours, text styles, small drawing helpers."""
from reportlab.graphics.shapes import Drawing, Rect, String
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

FONTS = "C:/Windows/Fonts"
try:
    pdfmetrics.registerFont(TTFont("Sans", f"{FONTS}/segoeui.ttf"))
    pdfmetrics.registerFont(TTFont("Sans-B", f"{FONTS}/segoeuib.ttf"))
    pdfmetrics.registerFont(TTFont("Sans-I", f"{FONTS}/segoeuii.ttf"))
    pdfmetrics.registerFont(TTFont("Sans-BI", f"{FONTS}/segoeuiz.ttf"))
    pdfmetrics.registerFont(TTFont("Mono", f"{FONTS}/consola.ttf"))
    pdfmetrics.registerFont(TTFont("Mono-B", f"{FONTS}/consolab.ttf"))
    pdfmetrics.registerFontFamily("Sans", normal="Sans", bold="Sans-B", italic="Sans-I", boldItalic="Sans-BI")
    pdfmetrics.registerFontFamily("Mono", normal="Mono", bold="Mono-B", italic="Mono", boldItalic="Mono-B")
    SANS, BOLD, MONO = "Sans", "Sans-B", "Mono"
except Exception:                                   # not on Windows: built-in fonts
    SANS, BOLD, MONO = "Helvetica", "Helvetica-Bold", "Courier"

INK = colors.HexColor("#1f2933")
MUTED = colors.HexColor("#5b6b7b")
FAINT = colors.HexColor("#e4e9ef")
ACCENT = colors.HexColor("#1f6feb")
GREEN = colors.HexColor("#1f9d55")
RED = colors.HexColor("#d64545")
GOLD = colors.HexColor("#c99a06")
PURPLE = colors.HexColor("#7c3aed")
LIGHT = colors.HexColor("#eef2f7")
ZEBRA = colors.HexColor("#f8fafc")
RULE = colors.HexColor("#cbd2d9")
RANGE = colors.HexColor("#dbe9fb")
PANEL = colors.HexColor("#fbfcfe")

W = 6.5 * inch                                       # text width on letter with 1" margins

TITLE = ParagraphStyle("T", fontName=BOLD, fontSize=26, leading=31, textColor=INK, spaceAfter=4)
SUB = ParagraphStyle("ST", fontName=SANS, fontSize=11.5, leading=15, textColor=MUTED, spaceAfter=12)
H1 = ParagraphStyle("H1", fontName=BOLD, fontSize=16, leading=21, textColor=INK, spaceBefore=12, spaceAfter=6)
H2 = ParagraphStyle("H2", fontName=BOLD, fontSize=12.5, leading=16, textColor=ACCENT, spaceBefore=10, spaceAfter=4)
H3 = ParagraphStyle("H3", fontName=BOLD, fontSize=10.5, leading=14, textColor=INK, spaceBefore=8, spaceAfter=3)
BODY = ParagraphStyle("B", fontName=SANS, fontSize=9.8, leading=14, textColor=INK, spaceAfter=5)
BUL = ParagraphStyle("BL", parent=BODY, leftIndent=16, bulletIndent=5, spaceAfter=2.5)
BUL2 = ParagraphStyle("BL2", parent=BUL, leftIndent=30, bulletIndent=19)
CODE = ParagraphStyle("C", fontName=MONO, fontSize=8.3, leading=11, textColor=INK)
SMALL = ParagraphStyle("S", parent=BODY, fontSize=8.3, leading=11.5, textColor=MUTED)


def s(d, x, y, text, color=INK, size=7.8, bold=False, anchor="start"):
    d.add(String(x, y, text, fontName=BOLD if bold else SANS, fontSize=size, fillColor=color, textAnchor=anchor))


def panel(h, caption, w=W):
    d = Drawing(w, h)
    d.add(Rect(0, 0, w, h, fillColor=PANEL, strokeColor=RULE, strokeWidth=0.6))
    if caption:
        s(d, 8, h - 13, caption, INK, 8.2, True)
    return d
