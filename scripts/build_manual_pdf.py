"""Gera PDFs da documentação Markdown; por padrão, o manual do usuário."""

import re
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import CondPageBreak, Image, Paragraph, SimpleDocTemplate, Spacer


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs" / "Manual_Usuario.md"
OUTPUT = ROOT / "docs" / "Manual_Usuario.pdf"
IMAGE_PATTERN = re.compile(r"^!\[(?P<alt>[^]]*)\]\(<(?P<angle>[^>]+)>\)$|^!\[(?P<plain_alt>[^]]*)\]\((?P<plain>[^)]+)\)$")
LINK_PATTERN = re.compile(r"\[(?P<label>[^]]+)\]\((?P<url>https?://[^\s)]+)\)")


def _markdown_inline(line: str) -> str:
    """Render basic Markdown links as clickable ReportLab link annotations."""
    parts = []
    offset = 0
    for match in LINK_PATTERN.finditer(line):
        parts.append(escape(line[offset:match.start()]))
        href = escape(match.group("url"), {"\"": "&quot;"})
        label = escape(match.group("label"))
        parts.append(f'<link href="{href}" color="#166534">{label}</link>')
        offset = match.end()
    parts.append(escape(line[offset:]))
    return "".join(parts).replace("**", "").replace("`", "")


def _manual_image(line: str, source: Path = SOURCE):
    match = IMAGE_PATTERN.match(line)
    if match is None:
        return None
    relative = match.group("angle") or match.group("plain")
    alt = match.group("alt") or match.group("plain_alt") or "Captura de tela"
    path = (source.parent / relative).resolve()
    try:
        path.relative_to(ROOT)
    except ValueError:
        return None
    if not path.is_file():
        return None
    picture = Image(str(path))
    max_width, max_height = 150 * mm, 105 * mm
    scale = min(max_width / picture.imageWidth, max_height / picture.imageHeight, 1)
    picture.drawWidth = picture.imageWidth * scale
    picture.drawHeight = picture.imageHeight * scale
    return picture, alt


def build(source: Path = SOURCE, output: Path = OUTPUT) -> None:
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        "ManualCode", parent=styles["BodyText"], fontName="Courier", fontSize=8,
        leading=10, backColor=colors.HexColor("#eef2f7"), leftIndent=6, rightIndent=6,
        spaceBefore=3, spaceAfter=3,
    ))
    styles.add(ParagraphStyle(
        "ManualCaption", parent=styles["BodyText"], fontSize=8,
        leading=10, textColor=colors.HexColor("#475569"), alignment=1,
        spaceBefore=2, spaceAfter=5,
    ))
    styles["Title"].textColor = colors.HexColor("#15803d")
    styles["Heading1"].textColor = colors.HexColor("#0f172a")
    styles["Heading2"].textColor = colors.HexColor("#166534")
    styles["BodyText"].fontSize = 12
    styles["BodyText"].leading = 18
    story = []
    figure_number = 0
    in_code = False
    code_lines: list[str] = []
    for raw in source.read_text(encoding="utf-8").splitlines():
        line = raw.rstrip()
        if line.startswith("```"):
            if in_code and code_lines:
                story.append(Paragraph("<br/>".join(escape(item) for item in code_lines), styles["ManualCode"]))
                code_lines.clear()
            in_code = not in_code
            continue
        if in_code:
            code_lines.append(line or " ")
            continue
        manual_image = _manual_image(line, source)
        if manual_image is not None:
            picture, alt = manual_image
            figure_number += 1
            story.append(CondPageBreak(picture.drawHeight + 12 * mm))
            story.append(Paragraph(f"Figura {figure_number} — {escape(alt)}", styles["ManualCaption"]))
            story.append(picture)
            story.append(Paragraph("Fonte: interface SmartFile; dados de demonstração.", styles["ManualCaption"]))
            story.append(Spacer(1, 4 * mm))
        elif not line:
            story.append(Spacer(1, 2.5 * mm))
        elif line.startswith("# "):
            story.append(Paragraph(escape(line[2:]), styles["Title"]))
        elif line.startswith("## "):
            story.append(Paragraph(escape(line[3:]), styles["Heading1"]))
        elif line.startswith("### "):
            story.append(Paragraph(escape(line[4:]), styles["Heading2"]))
        elif line.startswith("- "):
            story.append(Paragraph("• " + _markdown_inline(line[2:]), styles["BodyText"]))
        else:
            story.append(Paragraph(_markdown_inline(line), styles["BodyText"]))
    document = SimpleDocTemplate(
        str(output), pagesize=A4, rightMargin=20 * mm, leftMargin=30 * mm,
        topMargin=30 * mm, bottomMargin=20 * mm,
        title=source.read_text(encoding="utf-8").splitlines()[0].lstrip("# "), author="SmartFile",
        pageCompression=1,
    )
    def page_number(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 9)
        canvas.drawRightString(A4[0] - 20 * mm, A4[1] - 15 * mm, str(doc.page))
        canvas.restoreState()

    document.build(story, onFirstPage=page_number, onLaterPages=page_number)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    build(args.source.resolve(), args.output.resolve())
