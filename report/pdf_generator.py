import os
from datetime import datetime
from typing import Dict, List

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.lib.colors import HexColor, black, white, Color
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    HRFlowable, KeepTogether,
)
from reportlab.graphics.shapes import Drawing, Rect, String
from reportlab.graphics.charts.piecharts import Pie

from agents.grading_agent import LEVEL_NAMES, grade_confidence_label, calculate_partial_scores

# ── Colours ───────────────────────────────────────────────────────────────────
C_PRIMARY = HexColor("#1a3c5e")
C_ACCENT  = HexColor("#27ae60")
C_WARN    = HexColor("#e67e22")
C_DANGER  = HexColor("#e74c3c")
C_LIGHT   = HexColor("#ecf0f1")
C_MID     = HexColor("#95a5a6")
C_WHITE   = white
C_BLACK   = black

LEVEL_COLOURS = {
    1: HexColor("#27ae60"),
    2: HexColor("#2ecc71"),
    3: HexColor("#f39c12"),
    4: HexColor("#e67e22"),
    5: HexColor("#e74c3c"),
    6: HexColor("#922b21"),
}

SCORE_COLOUR = {
    "HIGH":     HexColor("#27ae60"),
    "MODERATE": HexColor("#f39c12"),
    "LOW":      HexColor("#e67e22"),
    "VERY LOW": HexColor("#e74c3c"),
}

HYPE_COLOUR = {
    "HIGH":     HexColor("#8e44ad"),
    "MODERATE": HexColor("#2980b9"),
    "LOW":      HexColor("#7f8c8d"),
    "MINIMAL":  HexColor("#bdc3c7"),
    "NONE":     HexColor("#bdc3c7"),
}

# Full content width (A4 21cm - 2*2.2cm margins)
CARD_W  = 16.6 * cm
# Usable width inside card content cell (minus 10pt l/r padding each side)
INNER_W = 15.55 * cm


# ── Style helpers ─────────────────────────────────────────────────────────────
def _styles():
    custom = {}

    def add(name, **kw):
        custom[name] = ParagraphStyle(name, **kw)

    add("Title",           fontName="Helvetica-Bold", fontSize=22, textColor=C_PRIMARY,
        spaceAfter=4, leading=28)
    add("Subtitle",        fontName="Helvetica",      fontSize=11, textColor=C_MID,
        spaceAfter=2, leading=14)
    add("SectionHeadWhite",fontName="Helvetica-Bold", fontSize=11, textColor=C_WHITE,
        leading=14)
    add("Body",            fontName="Helvetica",      fontSize=9.5, textColor=black,
        spaceAfter=4, leading=14)
    add("Small",           fontName="Helvetica",      fontSize=8,   textColor=C_MID,
        spaceAfter=2, leading=11)
    add("BulletBody",      fontName="Helvetica",      fontSize=9.5, textColor=black,
        spaceAfter=3, leading=13, leftIndent=12, bulletIndent=0)
    add("WarnBody",        fontName="Helvetica",      fontSize=9.5, textColor=black,
        spaceAfter=3, leading=13, leftIndent=6, bulletIndent=0)
    add("TableHead",       fontName="Helvetica-Bold", fontSize=9,   textColor=C_WHITE,
        leading=12, alignment=1)
    add("TableCell",       fontName="Helvetica",      fontSize=8.5, textColor=black,
        leading=11, spaceAfter=0)
    return custom


# ── Split LLM report into keyed sections ─────────────────────────────────────
def _split_report_sections(content: str) -> Dict[str, str]:
    sections: Dict[str, str] = {}
    current_key = "__preamble__"
    current_lines: List[str] = []
    for line in content.split("\n"):
        if line.startswith("## "):
            sections[current_key] = "\n".join(current_lines)
            current_key = line[3:].strip().upper()
            current_lines = []
        else:
            current_lines.append(line)
    sections[current_key] = "\n".join(current_lines)
    return sections


# ── Render plain text into flowables ─────────────────────────────────────────
def _render_text(text: str, styles) -> List:
    elements = []
    for line in text.split("\n"):
        s = line.strip()
        if not s:
            elements.append(Spacer(1, 0.1 * cm))
        elif s.startswith(("• ", "- ")):
            elements.append(Paragraph(f"&bull; {s[2:]}", styles["BulletBody"]))
        elif s.startswith("**") and s.endswith("**"):
            elements.append(Paragraph(f"<b>{s[2:-2]}</b>", styles["Body"]))
        else:
            elements.append(Paragraph(s, styles["Body"]))
    return elements


# ── Section card: colored header bar + bordered content area ──────────────────
def _card_section(title: str, content: List, styles, color=None) -> List:
    bg = color if color is not None else C_PRIMARY
    tbl = Table(
        [[Paragraph(title, styles["SectionHeadWhite"])], [content]],
        colWidths=[CARD_W],
    )
    tbl.setStyle(TableStyle([
        ("BACKGROUND",    (0, 0), (0, 0), bg),
        ("TOPPADDING",    (0, 0), (0, 0), 8),
        ("BOTTOMPADDING", (0, 0), (0, 0), 8),
        ("LEFTPADDING",   (0, 0), (-1, -1), 10),
        ("RIGHTPADDING",  (0, 0), (-1, -1), 10),
        ("TOPPADDING",    (0, 1), (0, 1), 10),
        ("BOTTOMPADDING", (0, 1), (0, 1), 12),
        ("BOX",           (0, 0), (-1, -1), 0.5, HexColor("#cccccc")),
        ("VALIGN",        (0, 0), (-1, -1), "TOP"),
    ]))
    return [KeepTogether([Spacer(1, 0.4 * cm), tbl])]


# ── Score badge ───────────────────────────────────────────────────────────────
def _score_block(score: float, label: str) -> Drawing:
    colour = SCORE_COLOUR.get(label, C_MID)
    w, h = 120, 80
    d = Drawing(w, h)
    d.add(Rect(0, 0, w, h, fillColor=colour, strokeColor=None))
    d.add(String(w / 2, h - 34, f"{score:.0f}", fontName="Helvetica-Bold",
                 fontSize=36, fillColor=white, textAnchor="middle"))
    d.add(String(w / 2, h - 52, "/ 100", fontName="Helvetica", fontSize=12,
                 fillColor=white, textAnchor="middle"))
    d.add(String(w / 2, 10, label, fontName="Helvetica-Bold", fontSize=10,
                 fillColor=white, textAnchor="middle"))
    return d


# Short names that fit cleanly in the bar chart label column
_CHART_LABELS = {
    1: "Systematic Reviews",
    2: "Randomised Controlled",
    3: "Observational",
    4: "Animal Models",
    5: "In Vitro / Cell",
    6: "In Silico",
}


# ── Evidence bar chart ────────────────────────────────────────────────────────
def _evidence_chart(level_counts: Dict[int, int]) -> Drawing:
    total = max(sum(level_counts.values()), 1)
    label_w   = 90   # fits up to ~21 chars at font 7
    bar_area_w = 160
    bar_h     = 13
    row_h     = 20
    chart_h   = 7 * row_h + 10

    d = Drawing(label_w + bar_area_w + 32, chart_h)
    for i, lvl in enumerate(range(1, 7)):
        count = level_counts.get(lvl, 0)
        y = chart_h - (i + 1) * row_h
        bar_len = (count / total) * bar_area_w if count else 0
        colour = LEVEL_COLOURS[lvl]
        short_name = _CHART_LABELS.get(lvl, "")
        d.add(String(0, y + 3, short_name, fontName="Helvetica", fontSize=7,
                     fillColor=C_PRIMARY))
        if bar_len > 0:
            d.add(Rect(label_w, y, bar_len, bar_h, fillColor=colour, strokeColor=None))
        d.add(Rect(label_w, y, bar_area_w, bar_h, fillColor=None,
                   strokeColor=C_LIGHT, strokeWidth=0.5))
        d.add(String(label_w + bar_area_w + 5, y + 3, str(count),
                     fontName="Helvetica-Bold", fontSize=8, fillColor=C_PRIMARY))
    d.add(String(label_w, chart_h - 5, "Studies →", fontName="Helvetica-Oblique",
                 fontSize=7, fillColor=C_MID))
    return d


# ── Donut chart (pie only, no legend) ────────────────────────────────────────
def _donut_only(level_counts: Dict[int, int]) -> Drawing:
    data = [(lvl, level_counts.get(lvl, 0))
            for lvl in range(1, 7) if level_counts.get(lvl, 0) > 0]
    d = Drawing(130, 120)
    if not data:
        return d
    pie = Pie()
    pie.x = 15
    pie.y = 10
    pie.width = 100
    pie.height = 100
    pie.data = [count for _, count in data]
    pie.innerRadiusFraction = 0.45
    pie.startAngle = 90
    pie.direction = "clockwise"
    for i, (lvl, _) in enumerate(data):
        pie.slices[i].fillColor = LEVEL_COLOURS[lvl]
        pie.slices[i].strokeColor = white
        pie.slices[i].strokeWidth = 1.5
        pie.slices[i].popout = 0
    d.add(pie)
    cx, cy = 65, 60
    levels_used = len(data)
    d.add(String(cx, cy + 4, str(levels_used), fontName="Helvetica-Bold",
                 fontSize=11, fillColor=C_PRIMARY, textAnchor="middle"))
    d.add(String(cx, cy - 8, "/ 6 levels", fontName="Helvetica", fontSize=7,
                 fillColor=C_MID, textAnchor="middle"))
    return d


# ── Donut legend table ────────────────────────────────────────────────────────
def _donut_legend_table(level_counts: Dict[int, int], styles) -> Table:
    data = [(lvl, level_counts.get(lvl, 0))
            for lvl in range(1, 7) if level_counts.get(lvl, 0) > 0]
    if not data:
        return Table([[Paragraph("", styles["Small"])]])
    rows = []
    style_cmds = [
        ("VALIGN",       (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING",  (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING",   (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING",(0, 0), (-1, -1), 3),
    ]
    for i, (lvl, count) in enumerate(data):
        label = _CHART_LABELS.get(lvl, f"L{lvl}")
        rows.append([
            Paragraph(f"<b>L{lvl}</b>", styles["Small"]),
            Paragraph(f"{label} ({count})", styles["Small"]),
        ])
        style_cmds.append(("BACKGROUND", (0, i), (0, i), LEVEL_COLOURS[lvl]))
        style_cmds.append(("TEXTCOLOR",  (0, i), (0, i), white))
    t = Table(rows, colWidths=[0.8 * cm, 4.2 * cm])
    t.setStyle(TableStyle(style_cmds))
    return t


# ── Hype scale ────────────────────────────────────────────────────────────────
def _hype_scale(score: float, label: str) -> Drawing:
    w, h = 440, 40
    d = Drawing(w, h)
    track_y, track_h = 12, 14

    segments = [
        (0,  25, HexColor("#bdc3c7"), "NONE"),
        (25, 50, HexColor("#7f8c8d"), "LOW"),
        (50, 75, HexColor("#2980b9"), "MODERATE"),
        (75, 100, HexColor("#8e44ad"), "HIGH"),
    ]
    for start, end, color, lbl in segments:
        x = (start / 100) * w
        seg_w = ((end - start) / 100) * w
        d.add(Rect(x, track_y, seg_w, track_h, fillColor=color, strokeColor=None))
        if lbl == label:
            d.add(String(x + seg_w / 2, track_y + 3, lbl, fontName="Helvetica-Bold",
                         fontSize=6.5, fillColor=white, textAnchor="middle"))

    marker_x = max(4, min(w - 4, (score / 100) * w))
    d.add(Rect(marker_x - 4, track_y - 5, 8, track_h + 10,
               fillColor=C_BLACK, strokeColor=None))

    for pct in [0, 25, 50, 75, 100]:
        d.add(String((pct / 100) * w, track_y - 9, str(pct),
                     fontName="Helvetica", fontSize=6.5, fillColor=C_MID,
                     textAnchor="middle"))
    return d


# ── Warning icon ──────────────────────────────────────────────────────────────
def _warning_icon(size: float = 44) -> Drawing:
    d = Drawing(size, size)
    d.add(Rect(0, 0, size, size, fillColor=C_DANGER, strokeColor=None, rx=4, ry=4))
    d.add(String(size / 2, size * 0.17, "!", fontName="Helvetica-Bold",
                 fontSize=size * 0.55, fillColor=white, textAnchor="middle"))
    return d


# ── Critical Limitations inner box ────────────────────────────────────────────
def _critical_limitations_section(text: str, styles) -> List:
    content_elements: List = []
    for line in text.split("\n"):
        s = line.strip()
        if not s:
            continue
        if s.startswith(("• ", "- ")):
            s = s[2:].strip()
        content_elements.append(Paragraph(f"✓ {s}", styles["WarnBody"]))

    if not content_elements:
        content_elements = [Paragraph("No critical limitations identified.", styles["Body"])]

    tbl = Table(
        [[content_elements, _warning_icon(44)]],
        colWidths=[INNER_W - 1.7 * cm, 1.7 * cm],
    )
    tbl.setStyle(TableStyle([
        ("VALIGN",       (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING",  (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING",   (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING",(0, 0), (-1, -1), 6),
        ("BACKGROUND",   (0, 0), (-1, -1), HexColor("#fdf2f2")),
        ("BOX",          (0, 0), (-1, -1), 1, C_DANGER),
        ("LINEBEFORE",   (1, 0), (1, -1), 3, C_DANGER),
    ]))
    return [tbl]


# ── Social-hype section ───────────────────────────────────────────────────────
def _social_media_section(sm: Dict, styles) -> List:
    if not sm or sm.get("post_count", 0) == 0:
        return []

    hype_score    = sm.get("hype_score", 0.0)
    label         = sm.get("hype_label", "NONE")
    post_count    = sm.get("post_count", 0)
    total_upvotes = sm.get("total_upvotes", 0)
    sub_counts    = sm.get("subreddit_counts", {})
    top_posts     = sm.get("top_posts", [])
    colour        = HYPE_COLOUR.get(label, HYPE_COLOUR["NONE"])

    hype_label_style = ParagraphStyle(
        "HypeLabel", fontName="Helvetica-Bold", fontSize=13,
        textColor=colour, leading=16, alignment=1,
    )
    hype_para = Paragraph(
        f"Hype Score: {hype_score:.0f}/100 [{label}]", hype_label_style
    )
    meta = Paragraph(
        f"<b>{post_count}</b> Reddit posts &nbsp;|&nbsp; "
        f"<b>{total_upvotes}</b> total upvotes &nbsp;|&nbsp; "
        + "  ".join(f"r/{sub} ({n})" for sub, n in sub_counts.items()),
        styles["Body"],
    )

    elements: List = [
        hype_para,
        Spacer(1, 0.15 * cm),
        _hype_scale(hype_score, label),
        Spacer(1, 0.2 * cm),
        meta,
    ]

    if top_posts:
        rows = [[
            Paragraph("Upvotes",   styles["TableHead"]),
            Paragraph("Title",     styles["TableHead"]),
            Paragraph("Subreddit", styles["TableHead"]),
            Paragraph("Year",      styles["TableHead"]),
        ]]
        for p in top_posts:
            rows.append([
                Paragraph(str(p.get("upvotes", 0)), styles["TableCell"]),
                Paragraph((p.get("title") or "")[:80], styles["TableCell"]),
                Paragraph(f"r/{p.get('subreddit', '')}", styles["TableCell"]),
                Paragraph(str(p.get("year", "-")), styles["TableCell"]),
            ])
        t = Table(rows, colWidths=[1.8*cm, 10.0*cm, 2.8*cm, 1.0*cm], repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND",    (0, 0), (-1, 0), colour),
            ("TEXTCOLOR",     (0, 0), (-1, 0), white),
            ("FONTNAME",      (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE",      (0, 0), (-1, 0), 9),
            ("ROWBACKGROUND", (0, 1), (-1, -1), [C_LIGHT, white]),
            ("GRID",          (0, 0), (-1, -1), 0.4, C_MID),
            ("VALIGN",        (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING",    (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LEFTPADDING",   (0, 0), (-1, -1), 5),
        ]))
        elements.append(Spacer(1, 0.2 * cm))
        elements.append(t)

    return elements


# ── Page header/footer ────────────────────────────────────────────────────────
def _add_page_elements(canvas, doc):
    canvas.saveState()
    w, h = A4
    canvas.setFillColor(C_PRIMARY)
    canvas.rect(0, h - 1.2 * cm, w, 1.2 * cm, fill=1, stroke=0)
    canvas.setFont("Helvetica-Bold", 9)
    canvas.setFillColor(white)
    canvas.drawString(2 * cm, h - 0.85 * cm, "LONGEVITY EVIDENCE REPORT")
    canvas.drawRightString(w - 2 * cm, h - 0.85 * cm,
                           f"Generated: {datetime.now().strftime('%Y-%m-%d')}")
    canvas.setFillColor(C_LIGHT)
    canvas.rect(0, 0, w, 0.9 * cm, fill=1, stroke=0)
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(C_MID)
    canvas.drawCentredString(w / 2, 0.35 * cm, f"Page {doc.page}")
    canvas.drawString(2 * cm, 0.35 * cm,
                      "Agentic AI Evidence Grader — FU Berlin Softwarepraktikum 2026")
    canvas.restoreState()


# ── Main entry point ──────────────────────────────────────────────────────────
def generate_pdf(state: Dict, output_dir: str = "output") -> str:
    os.makedirs(output_dir, exist_ok=True)

    intervention = state.get("intervention", "Unknown")
    safe = "".join(c if c.isalnum() else "_" for c in intervention)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filepath = os.path.join(output_dir, f"evidence_report_{safe}_{timestamp}.pdf")

    doc = SimpleDocTemplate(
        filepath, pagesize=A4,
        rightMargin=2.2*cm, leftMargin=2.2*cm,
        topMargin=2.0*cm,   bottomMargin=1.8*cm,
    )

    styles               = _styles()
    story                = []
    level_counts         = state.get("level_counts", {i: 0 for i in range(1, 7)})
    score                = state.get("confidence_score", 0.0)
    label                = grade_confidence_label(score)
    classified           = state.get("classified_studies", [])
    gaps                 = state.get("gaps", [])
    social_media_summary = state.get("social_media_summary") or {}
    report_content       = state.get("report_content", "")
    report_secs          = _split_report_sections(report_content)

    # ── Cover ─────────────────────────────────────────────────────────────────
    story.append(Spacer(1, 0.4 * cm))
    story.append(Paragraph("Evidence Grading Report", styles["Subtitle"]))
    story.append(Paragraph(intervention.title(), styles["Title"]))
    story.append(Spacer(1, 0.2 * cm))
    story.append(Paragraph(
        f"Agentic AI Evidence Grader &bull; {datetime.now().strftime('%B %d, %Y')}",
        styles["Small"],
    ))
    story.append(HRFlowable(width="100%", thickness=2, color=C_ACCENT, spaceAfter=10))

    # ── 1. CONFIDENCE SCORE ───────────────────────────────────────────────────
    total = len(classified)
    stats_para = Paragraph(
        f"<b>Total studies analysed:</b> {total} &nbsp;|&nbsp; "
        f"<b>PubMed:</b> {sum(1 for s in classified if s.get('source') == 'pubmed')} &nbsp;|&nbsp; "
        f"<b>ClinicalTrials.gov:</b> {sum(1 for s in classified if s.get('source') == 'clinicaltrials')}",
        styles["Small"],
    )
    score_inner = Table(
        [[_score_block(score, label), Spacer(0.4 * cm, 1), _evidence_chart(level_counts)]],
        colWidths=[4.5 * cm, 0.4 * cm, INNER_W - 4.9 * cm],
    )
    score_inner.setStyle(TableStyle([
        ("VALIGN",       (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING",  (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING",   (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING",(0, 0), (-1, -1), 0),
    ]))
    story.extend(_card_section(
        "CONFIDENCE SCORE",
        [score_inner, Spacer(1, 0.15 * cm), stats_para],
        styles,
        color=SCORE_COLOUR.get(label, C_WARN),
    ))

    # ── INTERVENTION OVERVIEW ─────────────────────────────────────────────────
    overview_text = report_secs.get("INTERVENTION OVERVIEW", "").strip()
    if overview_text:
        story.extend(_card_section(
            "INTERVENTION OVERVIEW",
            _render_text(overview_text, styles),
            styles,
        ))

    # ── 2. CRITICAL LIMITATIONS (early — fills page 1 space) ─────────────────
    story.extend(_card_section(
        "CRITICAL LIMITATIONS",
        _critical_limitations_section(report_secs.get("CRITICAL LIMITATIONS", ""), styles),
        styles,
        color=C_DANGER,
    ))

    # ── 3. CLINICAL GAP ANALYSIS ──────────────────────────────────────────────
    gap_bullets: List = []
    for gap in gaps:
        gap_bullets.append(Paragraph(f"&bull; {gap}", styles["BulletBody"]))
    if not gap_bullets:
        gap_bullets = [Paragraph("No critical evidence gaps identified.", styles["Body"])]

    # Top row: donut LEFT | legend RIGHT — bullets + text below full width
    donut_legend_row = Table(
        [[_donut_only(level_counts), _donut_legend_table(level_counts, styles)]],
        colWidths=[4.6 * cm, INNER_W - 4.6 * cm],
    )
    donut_legend_row.setStyle(TableStyle([
        ("VALIGN",       (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING",  (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING",   (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING",(0, 0), (-1, -1), 0),
    ]))
    gap_content: List = [donut_legend_row, Spacer(1, 0.2 * cm)] + gap_bullets
    extra_gap = report_secs.get("CLINICAL GAP ANALYSIS", "").strip()
    if extra_gap:
        gap_content += [Spacer(1, 0.15 * cm)] + _render_text(extra_gap, styles)
    story.extend(_card_section("CLINICAL GAP ANALYSIS", gap_content, styles))

    # ── 4. SOCIAL-HYPE CONTEXT ────────────────────────────────────────────────
    if social_media_summary.get("post_count", 0) > 0:
        story.extend(_card_section(
            "SOCIAL-HYPE CONTEXT",
            _social_media_section(social_media_summary, styles),
            styles,
            color=C_PRIMARY,
        ))

    # ── Disclaimer ────────────────────────────────────────────────────────────
    story.append(Spacer(1, 0.4 * cm))
    story.append(HRFlowable(width="100%", thickness=0.5, color=C_MID))
    story.append(Spacer(1, 0.15 * cm))
    story.append(Paragraph(
        "<i>This report was automatically generated by an AI agentic pipeline. "
        "Intended for research and educational purposes only. Confidence score "
        "is based on study counts and EBM hierarchy weights. Always consult "
        "primary literature and clinical experts before drawing conclusions.</i>",
        styles["Small"],
    ))

    doc.build(story, onFirstPage=_add_page_elements, onLaterPages=_add_page_elements)
    return filepath
