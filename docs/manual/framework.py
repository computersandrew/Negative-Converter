"""Page furniture, styles and helpers for the Negative Converter user manual.

See README.md in this folder for how the manual is updated for each version."""
import os
import re
from pathlib import Path
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_LEFT, TA_CENTER
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.fonts import addMapping
from reportlab.platypus import (BaseDocTemplate, PageTemplate, Frame, Paragraph, Spacer, Image,
                                Table, TableStyle, KeepTogether, PageBreak, NextPageTemplate,
                                CondPageBreak, Flowable)
from reportlab.platypus.tableofcontents import TableOfContents
from PIL import Image as PILImage

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
IMG = str(HERE / "img") + os.sep
# the manual is always for the version in negconvert.py
VERSION = re.search(r'^APP_VERSION = "([^"]+)"', (REPO / "negconvert.py").read_text(encoding="utf-8"), re.M).group(1)
RED = colors.HexColor("#D6001C")
INK = colors.HexColor("#1A1A1A")
GREY = colors.HexColor("#6B6B6B")
LIGHT = colors.HexColor("#F2F2F2")
RULE = colors.HexColor("#D4D4D4")

# Liberation Sans / Mono (metric twins of Helvetica / Courier, full Unicode) where
# installed; otherwise the PDF's built-in Helvetica and Courier.
_FONT_DIRS = ["/usr/share/fonts/truetype/liberation", "/usr/share/fonts/liberation-sans",
              "/usr/share/fonts/liberation-mono", "/usr/share/fonts/liberation",
              "/Library/Fonts", os.path.expanduser("~/Library/Fonts"), "C:/Windows/Fonts"]


def _font(file):
    for d in _FONT_DIRS:
        if os.path.exists(os.path.join(d, file)):
            return os.path.join(d, file)
    return None


_ttf = {name: _font(file + ".ttf") for name, file in (
    ("Sans", "LiberationSans-Regular"), ("Sans-Bold", "LiberationSans-Bold"),
    ("Sans-Italic", "LiberationSans-Italic"), ("Sans-BoldItalic", "LiberationSans-BoldItalic"),
    ("Mono", "LiberationMono-Regular"), ("Mono-Bold", "LiberationMono-Bold"))}
_builtin = {"Sans": "Helvetica", "Sans-Bold": "Helvetica-Bold", "Sans-Italic": "Helvetica-Oblique",
            "Sans-BoldItalic": "Helvetica-BoldOblique", "Mono": "Courier", "Mono-Bold": "Courier-Bold"}
for name, path in _ttf.items():
    if path and all(_ttf.values()):
        pdfmetrics.registerFont(TTFont(name, path))
    else:
        from reportlab.pdfbase.pdfmetrics import getFont
        f = getFont(_builtin[name])
        pdfmetrics.registerFont(type(f)(name, f.face.name, f.encoding.name))
addMapping("Sans", 0, 0, "Sans"); addMapping("Sans", 1, 0, "Sans-Bold")
addMapping("Sans", 0, 1, "Sans-Italic"); addMapping("Sans", 1, 1, "Sans-BoldItalic")
addMapping("Mono", 0, 0, "Mono"); addMapping("Mono", 1, 0, "Mono-Bold")
addMapping("Mono", 0, 1, "Mono"); addMapping("Mono", 1, 1, "Mono-Bold")

PAGE_W, PAGE_H = letter
ML, MR, MT, MB = 0.9 * inch, 0.9 * inch, 0.95 * inch, 0.85 * inch
TEXT_W = PAGE_W - ML - MR

ST = {
    "body": ParagraphStyle("body", fontName="Sans", fontSize=10, leading=14.6, textColor=INK, spaceAfter=7),
    "lead": ParagraphStyle("lead", fontName="Sans", fontSize=11.5, leading=16.5, textColor=INK, spaceAfter=10),
    "H1": ParagraphStyle("H1", fontName="Sans-Bold", fontSize=24, leading=28, textColor=INK, spaceAfter=4),
    "H2": ParagraphStyle("H2", fontName="Sans-Bold", fontSize=13.5, leading=17, textColor=INK, spaceBefore=12, spaceAfter=5, keepWithNext=1),
    "H3": ParagraphStyle("H3", fontName="Sans-Bold", fontSize=10.5, leading=14, textColor=RED, spaceBefore=8, spaceAfter=3),
    "kicker": ParagraphStyle("kicker", fontName="Sans-Bold", fontSize=9, leading=11, textColor=RED, spaceAfter=2, keepWithNext=1),
    "bullet": ParagraphStyle("bullet", fontName="Sans", fontSize=10, leading=14.2, textColor=INK, leftIndent=14,
                             bulletIndent=2, spaceAfter=3.5, bulletColor=RED, bulletFontName="Sans-Bold"),
    "num": ParagraphStyle("num", fontName="Sans", fontSize=10, leading=14.2, textColor=INK, leftIndent=18,
                          bulletIndent=0, spaceAfter=4),
    "cell": ParagraphStyle("cell", fontName="Sans", fontSize=9, leading=12.2, textColor=INK),
    "cellb": ParagraphStyle("cellb", fontName="Sans-Bold", fontSize=9, leading=12.2, textColor=INK),
    "cellh": ParagraphStyle("cellh", fontName="Sans-Bold", fontSize=8.5, leading=11, textColor=colors.white),
    "caption": ParagraphStyle("caption", fontName="Sans-Italic", fontSize=8.5, leading=11.5, textColor=GREY,
                              spaceBefore=4, spaceAfter=10),
    "tip": ParagraphStyle("tip", fontName="Sans", fontSize=9.5, leading=13.6, textColor=INK),
    "code": ParagraphStyle("code", fontName="Mono", fontSize=8.8, leading=12, textColor=INK, leftIndent=8, rightIndent=8,
                           backColor=LIGHT, borderPadding=(6, 6, 6, 6), spaceBefore=4, spaceAfter=10),
    "toc1": ParagraphStyle("toc1", fontName="Sans-Bold", fontSize=11, leading=13, textColor=INK, spaceBefore=2),
    "toc2": ParagraphStyle("toc2", fontName="Sans", fontSize=8.5, leading=10.6, textColor=GREY, leftIndent=22),
}


for _st in ST.values():
    _st.allowWidows = 0
    _st.allowOrphans = 0


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def K(s):
    """A key cap."""
    return (f'<font name="Mono-Bold" size="8.6" backColor="#E9E9E9" color="#1A1A1A">'
            f'&nbsp;{esc(s)}&nbsp;</font>')


def B(s):
    """An on-screen button or control name."""
    return f'<b>{s}</b>'


def C(s, size=8.8):
    """A file name, path or command."""
    return f'<font name="Mono" size="{size}">{esc(s)}</font>'


def P(t, style="body"):
    return Paragraph(t, ST[style])


def bullets(items, style="bullet"):
    return [Paragraph(t, ST[style], bulletText="▪") for t in items]


def steps(items):
    return [Paragraph(t, ST["num"], bulletText=f"{i}.") for i, t in enumerate(items, 1)]


class ChapterHead(Flowable):
    """Big chapter number, title and a red rule."""

    def __init__(self, num, title):
        super().__init__()
        self.num, self.title = num, title
        self.width, self.height = TEXT_W, 78

    def wrap(self, aw, ah):
        return self.width, self.height

    def draw(self):
        c = self.canv
        c.setFillColor(RED)
        c.setFont("Sans-Bold", 11)
        c.drawString(0, self.height - 14, f"CHAPTER {self.num}" if self.num else "")
        c.setFillColor(INK)
        c.setFont("Sans-Bold", 26)
        c.drawString(0, self.height - 48, self.title)
        c.setFillColor(RED)
        c.rect(0, 8, TEXT_W, 4, stroke=0, fill=1)


class Heading(Paragraph):
    """A Paragraph that the TOC and PDF outline pick up."""

    def __init__(self, text, level, key=None, toc_text=None):
        super().__init__(text, ST["H2"] if level == 2 else ST["H1"])
        self.level, self.key, self.toc_text = level, key, toc_text or text


class Marker(Flowable):
    """Invisible: registers a chapter in the TOC / outline at this point."""

    def __init__(self, text, level, key):
        super().__init__()
        self.text, self.level, self.key = text, level, key
        self.width = self.height = 0

    def wrap(self, aw, ah):
        return 0, 0

    def draw(self):
        pass


def chapter(num, title, key):
    return [NextPageTemplate("body"), PageBreak(), Marker(f"{num}  {title}" if num else title, 0, key),
            ChapterHead(num, title), Spacer(1, 10)]


def h2(text, key):
    return Heading(text, 2, key)


def tip(text, label="TIP"):
    t = Table([[Paragraph(f'<font name="Sans-Bold" color="#D6001C">{label}</font>&nbsp;&nbsp;{text}', ST["tip"])]],
              colWidths=[TEXT_W])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), LIGHT),
        ("LINEBEFORE", (0, 0), (0, -1), 3, RED),
        ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    return [Spacer(1, 3), t, Spacer(1, 9)]


def table(rows, widths, header=True, first_bold=True, zebra=True, size=None, total=None):
    """rows: lists of strings (markup). widths: fractions of TEXT_W."""
    data = []
    for r, row in enumerate(rows):
        cells = []
        for c, txt in enumerate(row):
            if header and r == 0:
                cells.append(Paragraph(txt, ST["cellh"]))
            else:
                cells.append(Paragraph(txt, ST["cellb"] if (first_bold and c == 0) else ST["cell"]))
        data.append(cells)
    t = Table(data, colWidths=[w * (total or TEXT_W) for w in widths], repeatRows=1 if header else 0)
    style = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 4.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LINEBELOW", (0, 0), (-1, -1), 0.5, RULE),
    ]
    if header:
        style += [("BACKGROUND", (0, 0), (-1, 0), INK), ("LINEBELOW", (0, 0), (-1, 0), 2, RED)]
    if zebra:
        for r in range(1 if header else 0, len(rows)):
            if (r - (1 if header else 0)) % 2 == 1:
                style.append(("BACKGROUND", (0, r), (-1, r), colors.HexColor("#F7F7F7")))
    t.setStyle(TableStyle(style))
    return [t, Spacer(1, 10)]


def fig(path, caption=None, width=1.0, max_h=None):
    """An image `width` of the text width, with an optional caption."""
    w, h = PILImage.open(path).size
    dw = TEXT_W * width
    dh = dw * h / w
    if max_h and dh > max_h:
        dh = max_h
        dw = dh * w / h
    img = Image(path, width=dw, height=dh)
    img.hAlign = "CENTER"
    out = [Spacer(1, 4), img]
    if caption:
        cap = Paragraph(caption, ST["caption"])
        out.append(cap)
    else:
        out.append(Spacer(1, 10))
    return [KeepTogether(out)]


def side_by_side(left, right, split=0.5, gap=14):
    """Two flowable lists in columns."""
    lw = TEXT_W * split - gap / 2
    rw = TEXT_W - lw - gap
    t = Table([[left, right]], colWidths=[lw + gap, rw])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (0, -1), gap),
                           ("RIGHTPADDING", (1, 0), (1, -1), 0),
                           ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
    return [t, Spacer(1, 6)]


def img_flow(path, width_pt, max_h=None):
    w, h = PILImage.open(path).size
    dw, dh = width_pt, width_pt * h / w
    if max_h and dh > max_h:
        dh = max_h
        dw = dh * w / h
    im = Image(path, width=dw, height=dh)
    im.hAlign = "LEFT"
    return im


# ------------------------------------------------------------------ pages

def draw_cover(c, doc):
    c.saveState()
    c.setFillColor(RED)
    c.rect(0, 0, PAGE_W, PAGE_H, stroke=0, fill=1)
    s = 3.0 * inch
    c.drawImage(IMG + "logo_ring.png", (PAGE_W - s) / 2, PAGE_H - 1.25 * inch - s, s, s, mask="auto")
    c.setFillColor(colors.white)
    x = ML
    y = PAGE_H - 5.35 * inch
    c.setFont("Sans-Bold", 13)
    c.drawString(x, y, "RPI PHOTO CLUB")
    c.setFont("Sans-Bold", 44)
    c.drawString(x, y - 50, "Negative Converter")
    c.rect(x, y - 72, 60, 5, stroke=0, fill=1)
    c.setFont("Sans", 20)
    c.drawString(x, y - 104, "User Manual")
    c.setFont("Sans", 12.5)
    c.drawString(x, y - 128, f"Version {VERSION}  ·  macOS, Windows and Linux")
    c.setFont("Sans", 10.5)
    c.drawString(x, 1.25 * inch, "Design & development: Andrew Dieu, ECSE ’29")
    c.setFillColor(colors.Color(1, 1, 1, alpha=0.82))
    c.drawString(x, 1.25 * inch - 15, "with a little help from Claude by Anthropic")
    c.drawString(x, 1.25 * inch - 30, "github.com/computersandrew/Negative-Converter")
    c.restoreState()


def draw_body(c, doc):
    c.saveState()
    c.setFillColor(RED)
    c.rect(0, PAGE_H - 0.32 * inch, PAGE_W, 0.32 * inch, stroke=0, fill=1)
    c.setFillColor(colors.white)
    c.setFont("Sans-Bold", 7.5)
    c.drawString(ML, PAGE_H - 0.2 * inch, "RPI PHOTO CLUB  ·  NEGATIVE CONVERTER")
    c.setFont("Sans", 7.5)
    c.drawRightString(PAGE_W - MR, PAGE_H - 0.2 * inch, f"USER MANUAL  ·  VERSION {VERSION}")
    c.setStrokeColor(RULE)
    c.setLineWidth(0.5)
    c.line(ML, 0.62 * inch, PAGE_W - MR, 0.62 * inch)
    c.setFillColor(GREY)
    c.setFont("Sans", 8)
    c.drawString(ML, 0.45 * inch, getattr(doc, "current_chapter", ""))
    c.setFillColor(INK)
    c.setFont("Sans-Bold", 9)
    c.drawRightString(PAGE_W - MR, 0.45 * inch, str(c.getPageNumber()))
    c.restoreState()


class ManualDoc(BaseDocTemplate):
    def __init__(self, path, **kw):
        super().__init__(path, pagesize=letter, leftMargin=ML, rightMargin=MR, topMargin=MT,
                         bottomMargin=MB, **kw)
        frame = Frame(ML, MB, TEXT_W, PAGE_H - MT - MB, id="f", leftPadding=0, rightPadding=0,
                      topPadding=0, bottomPadding=0)
        cover = Frame(0, 0, PAGE_W, PAGE_H, id="c")
        self.addPageTemplates([PageTemplate("cover", [cover], onPage=draw_cover),
                               PageTemplate("body", [frame], onPageEnd=draw_body)])
        self.current_chapter = ""
        self._seen = set()

    def afterFlowable(self, fl):
        if isinstance(fl, Marker):
            self.current_chapter = fl.text.split("  ", 1)[-1]
            self.canv.bookmarkPage(fl.key)
            self.canv.addOutlineEntry(fl.text, fl.key, level=0, closed=True)
            self.notify("TOCEntry", (0, fl.text, self.page, fl.key))
        elif isinstance(fl, Heading):
            self.canv.bookmarkPage(fl.key)
            self.canv.addOutlineEntry(fl.toc_text, fl.key, level=1, closed=True)

    def beforeDocument(self):
        self.current_chapter = "Contents"


def toc():
    t = TableOfContents()
    t.levelStyles = [ST["toc1"], ST["toc2"]]
    t.dotsMinLevel = 0
    return t
