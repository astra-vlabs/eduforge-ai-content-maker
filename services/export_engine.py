import io
import os
import re
import logging
import tempfile
import markdown as md_lib
from html.parser import HTMLParser
from services.file_manager import save_bytes, save_text, sign_filename
from config import Config

logger = logging.getLogger(__name__)


# ── Public API ────────────────────────────────────────────────────────────────

def export_text_to_pdf(markdown_text: str, title: str = 'EduForge AI') -> dict:
    html_body = md_lib.markdown(markdown_text, extensions=['tables', 'fenced_code'])
    html = _wrap_html(html_body, title)
    pdf_bytes = _html_to_pdf(html, title)
    filename, _ = save_bytes(pdf_bytes, 'pdf')
    return {'filename': filename, 'token': sign_filename(filename)}


def export_svg_to_pdf(svg_string: str, title: str = 'Diagram') -> dict:
    pdf_bytes = _svg_to_pdf(svg_string, title)
    filename, _ = save_bytes(pdf_bytes, 'pdf')
    return {'filename': filename, 'token': sign_filename(filename)}


def export_svg_raw(svg_string: str) -> dict:
    filename, _ = save_text(svg_string, 'svg')
    return {'filename': filename, 'token': sign_filename(filename)}


def export_svg_to_png(svg_string: str) -> dict:
    png_bytes = _svg_to_png_bytes(svg_string)
    if not png_bytes:
        raise RuntimeError(
            'PNG export unavailable server-side (libcairo-2.dll missing on Windows). '
            'Use the PNG button in the diagram toolbar — it exports directly from your browser.'
        )
    filename, _ = save_bytes(png_bytes, 'png')
    return {'filename': filename, 'token': sign_filename(filename)}


def export_text_to_docx(markdown_text: str, title: str = 'EduForge AI') -> dict:
    from docx import Document
    from docx.shared import Pt
    from docx.enum.text import WD_ALIGN_PARAGRAPH

    doc = Document()
    _setup_docx_styles(doc)

    heading = doc.add_heading(title, level=0)
    heading.alignment = WD_ALIGN_PARAGRAPH.CENTER

    for line in markdown_text.splitlines():
        s = line.strip()
        if s.startswith('#### '): doc.add_heading(s[5:], level=4)
        elif s.startswith('### '): doc.add_heading(s[4:], level=3)
        elif s.startswith('## '):  doc.add_heading(s[3:], level=2)
        elif s.startswith('# '):   doc.add_heading(s[2:], level=1)
        elif s.startswith('- ') or s.startswith('* '):
            doc.add_paragraph(s[2:], style='List Bullet')
        elif s and s[0].isdigit() and '. ' in s[:4]:
            doc.add_paragraph(s, style='List Number')
        elif s in ('---', '___'):
            doc.add_paragraph('─' * 60)
        elif s:
            doc.add_paragraph(s)
        else:
            doc.add_paragraph('')

    buf = io.BytesIO()
    doc.save(buf)
    filename, _ = save_bytes(buf.getvalue(), 'docx')
    return {'filename': filename, 'token': sign_filename(filename)}


# ── SVG → PDF ─────────────────────────────────────────────────────────────────

def _svg_to_pdf(svg_string: str, title: str) -> bytes:
    # Priority 1: cairosvg → PNG → PDF
    png = _svg_to_png_bytes(svg_string)
    if png:
        return _png_to_pdf(png, title)

    # Priority 2: svglib → ReportLab Drawing → PDF (no C libs needed)
    drawing = _svg_to_drawing(svg_string)
    if drawing:
        return _drawing_to_pdf(drawing, title)

    # Priority 3: weasyprint
    try:
        import weasyprint
        return weasyprint.HTML(string=_wrap_html(svg_string, title)).write_pdf()
    except ImportError:
        pass

    # Fallback: plain text PDF with diagram title
    return _plain_pdf(title, '(Diagram could not be rendered in PDF. Download as SVG instead.)')


def _svg_to_drawing(svg_string: str):
    """Convert SVG string to a ReportLab Drawing via svglib."""
    try:
        from svglib.svglib import svg2rlg
        tmp = tempfile.NamedTemporaryFile(suffix='.svg', delete=False,
                                          mode='w', encoding='utf-8')
        try:
            tmp.write(svg_string)
            tmp.close()
            return svg2rlg(tmp.name)
        finally:
            try:
                os.unlink(tmp.name)
            except OSError:
                pass
    except ImportError:
        return None
    except Exception as e:
        logger.warning('svglib error: %s', e)
        return None


def _drawing_to_pdf(drawing, title: str) -> bytes:
    from reportlab.platypus import SimpleDocTemplate, Spacer, Paragraph
    from reportlab.graphics import renderPDF
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.graphics.shapes import Drawing

    page_w, page_h = A4
    margin = 20 * mm
    available_w = page_w - 2 * margin

    # Scale drawing to fit page width
    scale = min(available_w / drawing.width, 1.0)
    scaled_w = drawing.width * scale
    scaled_h = drawing.height * scale

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4,
                            leftMargin=margin, rightMargin=margin,
                            topMargin=margin, bottomMargin=margin)
    styles = getSampleStyleSheet()

    # Wrap drawing in a Flowable
    class DrawingFlowable:
        def __init__(self, d, w, h):
            self._d = d
            self.width = w
            self.height = h

        def wrap(self, *args): return self.width, self.height
        def draw(self): pass  # placeholder

    from reportlab.platypus import Flowable
    class SVGFlowable(Flowable):
        def __init__(self, d, w, h):
            super().__init__()
            self._drawing = d
            self.width = w
            self.height = h
        def draw(self):
            renderPDF.draw(self._drawing, self.canv, 0, 0,
                           showBoundary=False)
        def wrap(self, availW, availH):
            return self.width, self.height

    story = [
        Paragraph(title, styles['Title']),
        Spacer(1, 6 * mm),
        SVGFlowable(drawing, scaled_w, scaled_h),
    ]
    doc.build(story)
    return buf.getvalue()


# ── HTML → PDF ────────────────────────────────────────────────────────────────

def _html_to_pdf(html: str, title: str = '') -> bytes:
    try:
        import weasyprint
        return weasyprint.HTML(string=html).write_pdf()
    except ImportError:
        pass
    return _html_to_pdf_reportlab(html, title)


def _html_to_pdf_reportlab(html: str, title: str = '') -> bytes:
    """
    Parse HTML into a structured ReportLab story. Properly skips <head>/<style>
    blocks so CSS never appears as raw text.
    """
    from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer,
                                     HRFlowable, Preformatted)
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.lib.colors import HexColor
    from reportlab.lib.enums import TA_LEFT

    ORANGE = HexColor('#fa520f')
    DARK   = HexColor('#1f1f1f')

    base = getSampleStyleSheet()
    S = {
        'title': ParagraphStyle('DocTitle', fontSize=18, spaceAfter=10,
                                fontName='Helvetica-Bold', textColor=DARK,
                                leading=22),
        'h1':    ParagraphStyle('H1', fontSize=15, spaceBefore=12, spaceAfter=6,
                                fontName='Helvetica-Bold', textColor=DARK,
                                borderPadding=(0,0,4,0)),
        'h2':    ParagraphStyle('H2', fontSize=13, spaceBefore=10, spaceAfter=4,
                                fontName='Helvetica-Bold', textColor=ORANGE),
        'h3':    ParagraphStyle('H3', fontSize=12, spaceBefore=8, spaceAfter=4,
                                fontName='Helvetica-Bold', textColor=DARK),
        'h4':    ParagraphStyle('H4', fontSize=11, spaceBefore=6, spaceAfter=3,
                                fontName='Helvetica-Bold', textColor=DARK),
        'body':  ParagraphStyle('Body', fontSize=11, spaceAfter=5, leading=16,
                                textColor=DARK),
        'li':    ParagraphStyle('Li', fontSize=11, spaceAfter=3, leading=16,
                                leftIndent=15, bulletIndent=5, textColor=DARK),
        'code':  ParagraphStyle('Code', fontSize=9, fontName='Courier',
                                spaceAfter=6, leftIndent=12, backColor=HexColor('#f5f0e0'),
                                leading=13),
        'th':    ParagraphStyle('TH', fontSize=10, fontName='Helvetica-Bold',
                                textColor=DARK),
        'td':    ParagraphStyle('TD', fontSize=10, textColor=DARK),
    }

    story = []
    if title:
        story.append(Paragraph(_esc(title), S['title']))
        story.append(HRFlowable(width='100%', thickness=1.5, color=ORANGE,
                                spaceAfter=8))

    class _Parser(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self._stack  = []
            self._buf    = []
            self._skip   = 0   # depth inside head/style/script
            self._in_pre = False

        def _current(self):
            return self._stack[-1] if self._stack else ''

        def handle_starttag(self, tag, attrs):
            self._stack.append(tag)
            if tag in ('head', 'style', 'script'):
                self._skip += 1
            if tag == 'pre':
                self._in_pre = True
            if tag == 'br':
                self._buf.append('\n')

        def handle_endtag(self, tag):
            if tag in ('head', 'style', 'script'):
                self._skip = max(0, self._skip - 1)
                self._buf = []

            raw = ''.join(self._buf).strip()
            self._buf = []

            if self._stack and self._stack[-1] == tag:
                self._stack.pop()

            if self._skip or not raw:
                if tag == 'pre':
                    self._in_pre = False
                return

            tag_map = {
                'h1': 'h1', 'h2': 'h2', 'h3': 'h3', 'h4': 'h4',
                'p': 'body', 'div': 'body',
                'td': 'td', 'th': 'th',
            }

            if tag in tag_map:
                story.append(Paragraph(_esc(raw), S[tag_map[tag]]))
            elif tag == 'li':
                story.append(Paragraph(f'&#8226;  {_esc(raw)}', S['li']))
            elif tag in ('pre', 'code'):
                self._in_pre = False
                for line in raw.splitlines():
                    story.append(Paragraph(_esc(line) or '&nbsp;', S['code']))
                story.append(Spacer(1, 3))
            elif tag == 'blockquote':
                story.append(Paragraph(f'<i>{_esc(raw)}</i>', S['body']))
            elif tag in ('strong', 'b', 'em', 'i', 'a', 'span'):
                # inline — already handled by parent block; ignore orphan inline
                story.append(Paragraph(_esc(raw), S['body']))
            elif tag == 'hr':
                story.append(HRFlowable(width='100%', thickness=0.5,
                                        spaceAfter=6))
            elif tag == 'tr':
                if raw:
                    story.append(Paragraph(_esc(raw), S['body']))

        def handle_data(self, data):
            if not self._skip:
                self._buf.append(data)

    p = _Parser()
    p.feed(html)

    if not [x for x in story if not isinstance(x, HRFlowable)]:
        story.append(Paragraph('(No content)', S['body']))

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4,
                            leftMargin=25*mm, rightMargin=25*mm,
                            topMargin=25*mm, bottomMargin=25*mm)
    doc.build(story)
    return buf.getvalue()


# ── Helpers ───────────────────────────────────────────────────────────────────

def _esc(text: str) -> str:
    return (text.replace('&', '&amp;')
                .replace('<', '&lt;')
                .replace('>', '&gt;')
                .replace('"', '&quot;'))


def _wrap_html(body: str, title: str) -> str:
    return (f'<!DOCTYPE html><html><head><meta charset="utf-8">'
            f'<title>{title}</title>'
            f'<style>body{{font-family:Arial,sans-serif;font-size:13px;color:#1f1f1f;'
            f'margin:40px;line-height:1.6}}'
            f'h1{{font-size:22px;border-bottom:2px solid #fa520f}}'
            f'h2{{font-size:18px;color:#fa520f}}'
            f'table{{border-collapse:collapse;width:100%}}'
            f'td,th{{border:1px solid #ccc;padding:6px 10px}}'
            f'th{{background:#fff0c2}}'
            f'pre{{background:#f5f0e0;padding:12px;border-left:3px solid #fa520f}}'
            f'</style></head><body>{body}</body></html>')


def _svg_to_png_bytes(svg_string: str) -> bytes | None:
    try:
        import cairosvg
        return cairosvg.svg2png(bytestring=svg_string.encode('utf-8'), dpi=150)
    except ImportError:
        return None
    except Exception as e:
        logger.warning('cairosvg error: %s', e)
        return None


def _png_to_pdf(png_bytes: bytes, title: str) -> bytes:
    from reportlab.platypus import SimpleDocTemplate, Image, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm

    buf = io.BytesIO()
    page_w, page_h = A4
    margin = 20 * mm
    doc = SimpleDocTemplate(buf, pagesize=A4,
                            leftMargin=margin, rightMargin=margin,
                            topMargin=margin, bottomMargin=margin)
    styles = getSampleStyleSheet()
    img = Image(io.BytesIO(png_bytes), width=page_w - 2*margin, height=None)
    img.hAlign = 'CENTER'
    doc.build([Paragraph(title, styles['Title']), Spacer(1, 6*mm), img])
    return buf.getvalue()


def _plain_pdf(title: str, message: str) -> bytes:
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=25*mm, rightMargin=25*mm,
                            topMargin=25*mm, bottomMargin=25*mm)
    styles = getSampleStyleSheet()
    doc.build([Paragraph(title, styles['Title']),
               Spacer(1, 8*mm),
               Paragraph(message, styles['Normal'])])
    return buf.getvalue()


def _setup_docx_styles(doc):
    from docx.shared import Pt
    style = doc.styles['Normal']
    style.font.name = 'Arial'
    style.font.size = Pt(11)
