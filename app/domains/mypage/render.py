from html import escape
from io import BytesIO
from xml.sax.saxutils import escape as xml_escape

from app.domains.mypage.schemas import ExportFormat, TimelineMemo


def _lines(title: str, memos: list[TimelineMemo]) -> list[str]:
    lines = [title, ""]
    for memo in memos:
        lines.append(f"{memo.created_at.isoformat()} · {memo.chapter}장")
        if memo.page is not None:
            lines.append(f"페이지 {memo.page}")
        if memo.quote:
            lines.extend(memo.quote.splitlines())
        lines.extend(memo.content.splitlines())
        lines.append("")
    return lines


def render_export(title: str, memos: list[TimelineMemo], format: ExportFormat) -> bytes:
    lines = _lines(title, memos)
    if format == "text":
        return "\n".join(lines).encode("utf-8")
    if format == "image":
        wrapped = [
            part
            for line in lines
            for part in ([line[i : i + 40] for i in range(0, len(line), 40)] or [""])
        ]
        height = 48 + len(wrapped) * 28
        rows = "".join(
            f'<text x="24" y="{40 + i * 28}">{escape(line)}</text>'
            for i, line in enumerate(wrapped)
        )
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="960" height="{height}" '
            f'viewBox="0 0 960 {height}"><rect width="100%" height="100%" fill="white"/>'
            f'<g fill="#222" font-family="sans-serif" font-size="20">{rows}</g></svg>'
        ).encode()

    from reportlab.lib.styles import ParagraphStyle
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    font = "HYSMyeongJo-Medium"
    if font not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(UnicodeCIDFont(font))
    style = ParagraphStyle("archive", fontName=font, fontSize=11, leading=17, wordWrap="CJK")
    buffer = BytesIO()
    story = [Paragraph(xml_escape(line), style) if line else Spacer(1, 12) for line in lines]
    SimpleDocTemplate(buffer).build(story)
    return buffer.getvalue()
