"""Build a human-crafted, editorial 12-slide SWIGGY TRACE CEO Presentation (.pptx) + data charts."""

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.oxml import parse_xml
from pptx.util import Inches, Pt

ROOT = Path(r"d:\reducate.ai")
DELIV = ROOT / "deliverables"
CHARTS = DELIV / "charts"
CHARTS.mkdir(parents=True, exist_ok=True)

# Editorial Palette
IVORY = RGBColor(0xF5, 0xF0, 0xE8)       # #F5F0E8
PORCELAIN = RGBColor(0xFB, 0xF9, 0xF5)   # #FBF9F5
SAGE = RGBColor(0xB9, 0xCF, 0xC1)        # #B9CFC1
EUCALYPTUS = RGBColor(0x8F, 0xAF, 0xA0)  # #8FAFA0
POWDER = RGBColor(0xB9, 0xD5, 0xDF)      # #B9D5DF
CHARCOAL = RGBColor(0x28, 0x31, 0x2F)    # #28312F
MUTED = RGBColor(0x5E, 0x69, 0x66)
HAIRLINE = RGBColor(0xCD, 0xC7, 0xBC)
RED_INK = RGBColor(0x8B, 0x2E, 0x2E)
GREEN_INK = RGBColor(0x24, 0x52, 0x3E)
AMBER_INK = RGBColor(0x8A, 0x50, 0x10)

FONT_HEAD = "Georgia"
FONT_BODY = "Calibri"
FONT_MONO = "Consolas"


def generate_charts() -> tuple[Path, Path]:
    """Generate clean editorial charts directly from real & synthetic evaluation JSONs."""
    real_rep = json.loads((ROOT / "ml_artifacts" / "real_evaluation_report.json").read_text(encoding="utf-8"))
    synth_rep = json.loads((ROOT / "ml_artifacts" / "evaluation_report.json").read_text(encoding="utf-8"))

    plt.rcParams["font.family"] = "sans-serif"
    plt.rcParams["axes.edgecolor"] = "#B6C2BC"
    plt.rcParams["axes.linewidth"] = 0.7

    loro = real_rep["leave_one_repo_out_metrics"]
    methods = [
        ("Deterministic AST Core", loro["baseline_deterministic_dependency"]["recall"], loro["baseline_deterministic_dependency"]["pr_auc"]),
        ("Changed-File Only", loro["baseline_changed_file_only"]["recall"], loro["baseline_changed_file_only"]["pr_auc"]),
        ("Historical Fail Rate", loro["baseline_historical_behavior"]["recall"], loro["baseline_historical_behavior"]["pr_auc"]),
        ("Logistic Reg. (Exp)", loro["ml_logistic_regression"]["recall"], loro["ml_logistic_regression"]["pr_auc"]),
        ("Random Forest (Exp)", loro["ml_random_forest"]["recall"], loro["ml_random_forest"]["pr_auc"]),
        ("HistGradBoost (Exp)", loro["ml_hist_gradient_boosting"]["recall"], loro["ml_hist_gradient_boosting"]["pr_auc"]),
    ]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.6, 3.3), dpi=240)
    fig.patch.set_facecolor("#F5F0E8")

    labels = [m[0] for m in methods]
    recalls = [m[1] * 100 for m in methods]
    praucs = [m[2] for m in methods]
    bar_colors = ["#28312F", "#8FAFA0", "#B9D5DF", "#B9CFC1", "#D4CFC5", "#D4CFC5"]

    for ax in (ax1, ax2):
        ax.set_facecolor("#F5F0E8")
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.grid(axis="x", linestyle=":", linewidth=0.5, color="#CDC7BC", alpha=0.8)
        ax.set_axisbelow(True)

    b1 = ax1.barh(labels[::-1], recalls[::-1], color=bar_colors[::-1], height=0.58)
    ax1.set_title("Leave-One-Repo-Out Recall (%)", fontsize=9.5, fontweight="bold", color="#28312F", loc="left", pad=8)
    ax1.set_xlim(0, 58)
    ax1.tick_params(colors="#28312F", labelsize=8)
    for bar, val in zip(b1, recalls[::-1]):
        ax1.text(val + 1.2, bar.get_y() + bar.get_height() / 2, f"{val:.1f}%", va="center", fontsize=7.8, color="#28312F")

    b2 = ax2.barh(labels[::-1], praucs[::-1], color=bar_colors[::-1], height=0.58)
    ax2.set_title("Leave-One-Repo-Out PR-AUC", fontsize=9.5, fontweight="bold", color="#28312F", loc="left", pad=8)
    ax2.set_xlim(0, 0.0165)
    ax2.axvline(0.00191, color="#8B2E2E", linestyle="--", linewidth=0.9, label="Chance (0.0019)")
    ax2.legend(fontsize=7.2, frameon=False, loc="lower right")
    ax2.tick_params(colors="#28312F", labelsize=8)
    for bar, val in zip(b2, praucs[::-1]):
        ax2.text(val + 0.0004, bar.get_y() + bar.get_height() / 2, f"{val:.4f}", va="center", fontsize=7.8, color="#28312F")

    plt.tight_layout(pad=1.1)
    chart_real = CHARTS / "real_loro_editorial.png"
    fig.savefig(chart_real, facecolor="#F5F0E8")
    plt.close(fig)

    # Chart 2: Synthetic vs Real Contrast (Base rate & RF PR-AUC gap)
    stemp = synth_rep["temporal_holdout_metrics"]
    fig2, ax = plt.subplots(figsize=(5.1, 2.05), dpi=240)
    fig2.patch.set_facecolor("#FBF9F5")
    ax.set_facecolor("#FBF9F5")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(axis="y", linestyle=":", linewidth=0.5, color="#CDC7BC", alpha=0.8)
    ax.set_axisbelow(True)

    s_labels = ["Changed\nFile", "Det.\nAST", "LogReg", "Random\nForest", "Hybrid\nRF+AST"]
    s_vals = [
        stemp["baseline_changed_file_only"]["pr_auc"],
        stemp["baseline_deterministic_dependency"]["pr_auc"],
        stemp["logistic_regression"]["pr_auc"],
        stemp["random_forest"]["pr_auc"],
        stemp["baseline_hybrid_rf_graph"]["pr_auc"],
    ]
    bars = ax.bar(s_labels, s_vals, color=["#B9D5DF", "#B9CFC1", "#8FAFA0", "#8FAFA0", "#28312F"], width=0.48)
    ax.set_title("Separated Synthetic Benchmark (Temporal PR-AUC)", fontsize=8.8, fontweight="bold", color="#28312F", loc="left", pad=6)
    ax.set_ylim(0, 0.85)
    ax.tick_params(axis="both", labelsize=7.5, colors="#28312F")
    for b, v in zip(bars, s_vals):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.025, f"{v:.3f}", ha="center", fontsize=7.5, color="#28312F")
    plt.tight_layout(pad=0.7)
    chart_synth = CHARTS / "synth_prauc_editorial.png"
    fig2.savefig(chart_synth, facecolor="#FBF9F5")
    plt.close(fig2)

    return chart_real, chart_synth


def set_bg(slide, color=IVORY):
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def rect(slide, left, top, width, height, fill_color=PORCELAIN, line_color=None, line_pt=0.6):
    sh = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(left), Inches(top), Inches(width), Inches(height))
    sh.shadow.inherit = False
    if fill_color is not None:
        sh.fill.solid()
        sh.fill.fore_color.rgb = fill_color
    else:
        sh.fill.background()
    if line_color is not None:
        sh.line.color.rgb = line_color
        sh.line.width = Pt(line_pt)
    else:
        sh.line.fill.background()
    return sh


def hline(slide, left, top, width, color=HAIRLINE, pt=0.75):
    return rect(slide, left, top, width, 0.012, fill_color=color, line_color=None)


def vline(slide, left, top, height, color=HAIRLINE):
    return rect(slide, left, top, 0.012, height, fill_color=color, line_color=None)


def txt(slide, left, top, width, height, text, font=FONT_BODY, size=11.5, color=CHARCOAL, bold=False, italic=False, align=PP_ALIGN.LEFT):
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(0.02)
    tf.margin_right = Inches(0.02)
    tf.margin_top = Inches(0.01)
    tf.margin_bottom = Inches(0.01)
    p = tf.paragraphs[0]
    p.alignment = align
    r = p.add_run()
    r.text = text
    r.font.name = font
    r.font.size = Pt(size)
    r.font.color.rgb = color
    r.font.bold = bold
    r.font.italic = italic
    return tb


def rich_lines(slide, left, top, width, height, items, size=11, space_after=8):
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(0.02)
    tf.margin_right = Inches(0.02)
    for i, item in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(space_after)
        if isinstance(item, tuple):
            lead, body = item
            r1 = p.add_run()
            r1.text = lead + "  "
            r1.font.name = FONT_BODY
            r1.font.size = Pt(size)
            r1.font.bold = True
            r1.font.color.rgb = CHARCOAL
            r2 = p.add_run()
            r2.text = body
            r2.font.name = FONT_BODY
            r2.font.size = Pt(size)
            r2.font.color.rgb = CHARCOAL
        else:
            r = p.add_run()
            r.text = item
            r.font.name = FONT_BODY
            r.font.size = Pt(size)
            r.font.color.rgb = CHARCOAL
    return tb


def set_cell_border(cell, border_color="CDC7BC", border_width="6350"):
    tcPr = cell._tc.get_or_add_tcPr()
    for edge in ("lnT", "lnB"):
        ln = parse_xml(
            f'<a:{edge} xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" w="{border_width}" cap="flat" cmpd="sng" algn="ctr">'
            f'<a:solidFill><a:srgbClr val="{border_color}"/></a:solidFill>'
            f'</a:{edge}>'
        )
        tcPr.append(ln)
    for edge in ("lnL", "lnR"):
        ln = parse_xml(
            f'<a:{edge} xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" w="0">'
            f'<a:noFill/>'
            f'</a:{edge}>'
        )
        tcPr.append(ln)


def add_editorial_table(slide, left, top, width, height, headers, rows, col_widths, font_size=10, header_bg=SAGE):
    shape = slide.shapes.add_table(len(rows) + 1, len(headers), Inches(left), Inches(top), Inches(width), Inches(height))
    table = shape.table
    for idx, cw in enumerate(col_widths):
        table.columns[idx].width = Inches(cw)

    # Header
    for c_idx, h_text in enumerate(headers):
        cell = table.cell(0, c_idx)
        cell.fill.solid()
        cell.fill.fore_color.rgb = header_bg
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        cell.margin_left = Inches(0.08)
        cell.margin_right = Inches(0.08)
        cell.margin_top = Inches(0.05)
        cell.margin_bottom = Inches(0.05)
        set_cell_border(cell, "28312F", "9525")
        p = cell.text_frame.paragraphs[0]
        r = p.add_run()
        r.text = h_text
        r.font.name = FONT_MONO
        r.font.size = Pt(font_size - 0.5)
        r.font.bold = True
        r.font.color.rgb = CHARCOAL

    # Body rows
    for r_idx, row_vals in enumerate(rows):
        row_bg = PORCELAIN if r_idx % 2 == 0 else IVORY
        for c_idx, val in enumerate(row_vals):
            cell = table.cell(r_idx + 1, c_idx)
            cell.fill.solid()
            cell.fill.fore_color.rgb = row_bg
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.margin_left = Inches(0.08)
            cell.margin_right = Inches(0.08)
            cell.margin_top = Inches(0.05)
            cell.margin_bottom = Inches(0.05)
            set_cell_border(cell, "CDC7BC", "6350")
            p = cell.text_frame.paragraphs[0]
            r = p.add_run()
            r.text = val
            r.font.name = FONT_BODY if c_idx > 0 else FONT_BODY
            r.font.size = Pt(font_size)
            r.font.bold = (c_idx == 0)
            r.font.color.rgb = CHARCOAL
    return shape


def header(slide, section, title, slide_no, evidence_note=""):
    txt(slide, 0.72, 0.36, 9.0, 0.24, section.upper(), font=FONT_MONO, size=9, color=MUTED, bold=True)
    txt(slide, 0.72, 0.60, 11.9, 0.48, title, font=FONT_HEAD, size=20, color=CHARCOAL, bold=True)
    hline(slide, 0.72, 1.16, 11.88, color=HAIRLINE)
    foot_left = "SWIGGY TRACE · Executive Architecture & Validation Review"
    if evidence_note:
        foot_left += f"  |  {evidence_note}"
    txt(slide, 0.72, 7.12, 10.8, 0.24, foot_left, font=FONT_BODY, size=8.5, color=MUTED)
    txt(slide, 11.8, 7.12, 0.8, 0.24, f"{slide_no:02d} / 12", font=FONT_MONO, size=8.5, color=MUTED, align=PP_ALIGN.RIGHT)


def build_deck() -> Path:
    chart_real, chart_synth = generate_charts()
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # ---------------------------------------------------------
    # SLIDE 1: Minimal Editorial Cover (No Boxes)
    # ---------------------------------------------------------
    s1 = prs.slides.add_slide(blank)
    set_bg(s1, IVORY)
    rect(s1, 0.72, 0.85, 0.08, 4.7, fill_color=EUCALYPTUS)
    txt(s1, 1.05, 0.88, 7.0, 0.28, "ENGINEERING STRATEGY & TECHNICAL VALIDATION", font=FONT_MONO, size=9.5, color=MUTED, bold=True)
    txt(s1, 1.05, 1.32, 9.5, 0.85, "SWIGGY TRACE", font=FONT_HEAD, size=44, color=CHARCOAL, bold=True)
    txt(s1, 1.05, 2.22, 9.8, 0.65, "Understand the impact before shipping a code change.", font=FONT_HEAD, size=22, color=MUTED, italic=True)

    hline(s1, 1.05, 3.15, 11.55, color=CHARCOAL)
    txt(
        s1,
        1.05,
        3.42,
        7.3,
        1.8,
        "An evidence-grounded code-change impact workbench that traces Python AST dependencies from a diff to affected tests, cites exact source lines, requires explicit human approval, and runs bounded verification inside an isolated sandbox.",
        font=FONT_BODY,
        size=13.5,
        color=CHARCOAL,
    )

    vline(s1, 8.75, 3.42, 2.0, color=HAIRLINE)
    rich_lines(
        s1,
        9.05,
        3.42,
        3.6,
        2.1,
        [
            ("Real Validation:", "77 commits across 3 public OSS repos (12,588 pairs)"),
            ("Demo Repo:", "Synthetic 6-service food-delivery sandbox"),
            ("Disclosure:", "Zero Swiggy internal data or integration"),
        ],
        size=10.5,
        space_after=10,
    )
    txt(s1, 1.05, 6.85, 11.5, 0.3, "Prepared for CEO, CTO & VP Engineering  ·  December 2026", font=FONT_BODY, size=10, color=MUTED)

    # ---------------------------------------------------------
    # SLIDE 2: Engineering Problem (Asymmetric Stat Left + Flow Right)
    # ---------------------------------------------------------
    s2 = prs.slides.add_slide(blank)
    set_bg(s2)
    header(s2, "01 · The Problem", "Hidden cross-service ripples turn routine edits into slow or blind releases", 2, "Metrics: Real OSS benchmark & click pytest run")

    # Left column: Large typographic stats directly on canvas
    stats = [
        ("14 of 24", "Real OSS regressions missed when selecting tests by changed file alone (Measured)."),
        ("2,597", "Tests in pallets/click executed per full-suite run (~5.8s locally; scales to minutes in multi-service CI)."),
        ("0 citations", "Provided by black-box ML scores without AST paths or source line evidence."),
    ]
    yy = 1.55
    for big, desc in stats:
        txt(s2, 0.72, yy, 4.7, 0.55, big, font=FONT_HEAD, size=30, color=CHARCOAL, bold=True)
        txt(s2, 0.72, yy + 0.58, 4.7, 0.65, desc, font=FONT_BODY, size=11, color=MUTED)
        if yy < 4.5:
            hline(s2, 0.72, yy + 1.38, 4.7, color=HAIRLINE)
        yy += 1.68

    vline(s2, 5.8, 1.5, 5.1, color=HAIRLINE)

    # Right column: Clean propagation path without heavy card outlines
    txt(s2, 6.2, 1.55, 6.4, 0.35, "How a single threshold edit breaks downstream checkout", font=FONT_HEAD, size=15, bold=True)
    steps = [
        ("01  Edited Constant", "services/restaurants/catalog.py · SURGE_LOAD_THRESHOLD", POWDER),
        ("02  Upstream Caller", "services/pricing/calculator.py · compute_surge_fee_paise()", SAGE),
        ("03  Order Orchestrator", "services/orders/orchestrator.py · place_order()", SAGE),
        ("04  Downstream Failure", "tests/test_restaurants.py & test_integration_checkout.py", EUCALYPTUS),
    ]
    sy = 2.15
    for idx, (st_h, st_c, col) in enumerate(steps):
        rect(s2, 6.2, sy, 0.12, 0.72, fill_color=col, line_color=CHARCOAL, line_pt=0.5)
        txt(s2, 6.48, sy + 0.02, 6.0, 0.28, st_h, font=FONT_BODY, size=11.5, bold=True)
        txt(s2, 6.48, sy + 0.32, 6.0, 0.32, st_c, font=FONT_MONO, size=9.8, color=MUTED)
        if idx < 3:
            txt(s2, 6.21, sy + 0.74, 0.3, 0.28, "↓", font=FONT_MONO, size=12, color=MUTED)
        sy += 1.12

    txt(s2, 6.2, 6.52, 6.3, 0.3, "Analogous cross-module ripple observed on real-pluggy commit f75132c (Measured).", font=FONT_BODY, size=9.5, color=MUTED, italic=True)

    # ---------------------------------------------------------
    # SLIDE 3: Realistic Synthetic Scenario (Diff Left + Impact Table Right)
    # ---------------------------------------------------------
    s3 = prs.slides.add_slide(blank)
    set_bg(s3)
    header(s3, "02 · Synthetic Scenario", "Surge threshold change in restaurants ripples across delivery and pricing", 3, "Synthetic 6-service demo repository (not real Swiggy code)")

    # Left: Porcelain diff block with subtle left Eucalyptus accent
    txt(s3, 0.72, 1.42, 5.6, 0.3, "Scenario diff: restaurants-surge-threshold (+2 / -2 lines)", font=FONT_MONO, size=10.5, bold=True)
    rect(s3, 0.72, 1.82, 5.7, 3.05, fill_color=PORCELAIN, line_color=HAIRLINE, line_pt=0.75)
    rect(s3, 0.72, 1.82, 0.07, 3.05, fill_color=EUCALYPTUS)

    diff_tb = s3.shapes.add_textbox(Inches(0.92), Inches(1.94), Inches(5.35), Inches(2.8))
    dtf = diff_tb.text_frame
    dtf.word_wrap = True
    diff_lines = [
        ("--- a/services/restaurants/catalog.py", MUTED),
        ("+++ b/services/restaurants/catalog.py", MUTED),
        ("@@ -4,1 +4,1 @@", AMBER_INK),
        ("-SURGE_LOAD_THRESHOLD = 0.80", RED_INK),
        ("+SURGE_LOAD_THRESHOLD = 0.70", GREEN_INK),
        ("@@ -33,2 +33,2 @@", AMBER_INK),
        ("-    if load_ratio >= SURGE_LOAD_THRESHOLD: prep += 8", RED_INK),
        ("+    if load_ratio >= SURGE_LOAD_THRESHOLD: prep += 12", GREEN_INK),
    ]
    for i, (ln, lcol) in enumerate(diff_lines):
        p = dtf.paragraphs[0] if i == 0 else dtf.add_paragraph()
        p.space_after = Pt(3)
        r = p.add_run()
        r.text = ln
        r.font.name = FONT_MONO
        r.font.size = Pt(9.5)
        r.font.color.rgb = lcol

    rich_lines(
        s3,
        0.72,
        5.08,
        5.7,
        1.7,
        [
            ("AST Mapping:", "Identified SURGE_LOAD_THRESHOLD & estimate_prep_time_minutes."),
            ("Triage Output:", "Flagged 10 of 31 tests (3 HIGH, 7 MEDIUM); skipped 21 disconnected."),
            ("Sandbox Result:", "Caught AssertionError: assert 26 == 22 in test_prep_time_adds_surge_penalty."),
        ],
        size=10.8,
        space_after=7,
    )

    # Right: Clean native service-blast table
    txt(s3, 6.72, 1.42, 5.8, 0.3, "Cross-service blast radius across synthetic microservices", font=FONT_HEAD, size=13.5, bold=True)
    add_editorial_table(
        s3,
        6.72,
        1.82,
        5.88,
        4.65,
        ["Service", "Relationship", "Tests Flagged", "Observed Effect"],
        [
            ["restaurants", "Direct edit (catalog.py)", "5 tests", "1 failed (assert 26 == 22)"],
            ["delivery", "Calls estimate_prep_time_minutes", "1 test", "ETA shifts +4 mins under surge"],
            ["pricing", "Reads SURGE_LOAD_THRESHOLD", "1 test", "Surge triggers earlier at 0.70"],
            ["orders", "Calls pricing + delivery + catalog", "1 test", "Checkout breakdown updates"],
            ["integration", "End-to-end monsoon checkout", "2 tests", "Verified in sandbox run"],
            ["payments / notif", "No static AST path to threshold", "0 flagged", "Safely deprioritised"],
        ],
        [1.15, 1.85, 1.05, 1.83],
        font_size=9.8,
        header_bg=POWDER,
    )

    # ---------------------------------------------------------
    # SLIDE 4: End-to-End Product Workflow (Clean 2-row Rail, No 9-card Grid)
    # ---------------------------------------------------------
    s4 = prs.slides.add_slide(blank)
    set_bg(s4)
    header(s4, "03 · Product Workflow", "Nine-stage state machine pauses at human approval before any test runs", 4)

    # Row 1: Read-only analysis stages 01 -> 06
    txt(s4, 0.72, 1.45, 11.8, 0.28, "READ-ONLY ANALYSIS & EVIDENCE GATHERING", font=FONT_MONO, size=9.5, color=MUTED, bold=True)
    hline(s4, 0.72, 2.25, 11.88, color=EUCALYPTUS)
    row1 = [
        ("01", "INSPECT", "Validate diff & redact secrets"),
        ("02", "PARSE", "Extract Python AST & hunks"),
        ("03", "TRACE", "Build graph & BFS hops"),
        ("04", "RETRIEVE", "Cite exact source & test lines"),
        ("05", "SCORE", "Run AST core + exp. ML"),
        ("06", "EXPLAIN", "List drivers & uncertainty"),
    ]
    for i, (num, nm, desc) in enumerate(row1):
        x = 0.72 + i * 2.01
        rect(s4, x, 2.08, 0.36, 0.36, fill_color=POWDER, line_color=CHARCOAL, line_pt=0.7)
        txt(s4, x, 2.13, 0.36, 0.26, num, font=FONT_MONO, size=9, bold=True, align=PP_ALIGN.CENTER)
        txt(s4, x, 2.55, 1.85, 0.28, nm, font=FONT_MONO, size=10.5, bold=True)
        txt(s4, x, 2.86, 1.85, 0.65, desc, font=FONT_BODY, size=10, color=MUTED)

    # Row 2: Governance & Execution 07 -> 09
    txt(s4, 0.72, 4.05, 11.8, 0.28, "GOVERNANCE BOUNDARY & BOUNDED EXECUTION", font=FONT_MONO, size=9.5, color=MUTED, bold=True)
    hline(s4, 0.72, 4.88, 11.88, color=CHARCOAL)
    row2 = [
        ("07", "APPROVE (Human Gate)", "Engineer selects allowlisted nodeids or rejects execution; rejected runs lock permanently.", CHARCOAL, PORCELAIN),
        ("08", "EXECUTE (Sandbox)", "Applies patch inside ephemeral temp directory from git archive; runs pytest with scrubbed env.", SAGE, CHARCOAL),
        ("09", "REPORT (Audit Log)", "Records pass/fail outcomes, failure recall, console logs, and immutable stage transitions.", PORCELAIN, CHARCOAL),
    ]
    for i, (num, nm, desc, bgc, fgc) in enumerate(row2):
        x = 0.72 + i * 4.05
        rect(s4, x, 4.7, 0.44, 0.38, fill_color=bgc, line_color=CHARCOAL, line_pt=0.8)
        txt(s4, x, 4.76, 0.44, 0.26, num, font=FONT_MONO, size=9.5, color=fgc, bold=True, align=PP_ALIGN.CENTER)
        txt(s4, x, 5.2, 3.8, 0.3, nm, font=FONT_HEAD, size=13, bold=True)
        txt(s4, x, 5.55, 3.8, 1.0, desc, font=FONT_BODY, size=10.8, color=CHARCOAL)

    # ---------------------------------------------------------
    # SLIDE 5: Technical Architecture (Clean Native Table)
    # ---------------------------------------------------------
    s5 = prs.slides.add_slide(blank)
    set_bg(s5)
    header(s5, "04 · Technical Architecture", "Modular stack keeping deterministic evidence independent from ML", 5)

    add_editorial_table(
        s5,
        0.72,
        1.5,
        11.88,
        4.95,
        ["Layer", "Key Modules", "Core Responsibility", "Boundary / Separation"],
        [
            ["Workspace UI", "frontend/src/ (React + TS)", "Split-pane diff, SVG graph, test triage, approval bar, ML report views", "Static Vercel snapshot fallback included"],
            ["API & State Machine", "api.py, orchestrator.py", "Enforces INSPECT → REPORT transitions and persists audit JSONs", "Blocks execution unless APPROVE is PENDING"],
            ["AST & Graph Core", "ast_analyzer.py, dependency_graph.py", "Parses Python AST, resolves calls/constants, runs O(|C|·|E|) BFS", "Deterministic provenance (file:line)"],
            ["Evidence & Explainer", "evidence_retriever.py, explainer.py", "Fetches verbatim slices and formats citation-backed explanations", "No external LLM connected; never invents edges"],
            ["ML & Benchmark Pipeline", "real_data_extractor.py, real_experiments.py", "Collects differential pytest labels; runs LORO, temporal & GKF splits", "Real OSS & synthetic stored separately"],
            ["Security & Sandbox", "security.py, sandbox_executor.py", "Path/nodeid allowlists, secret masking, env scrubbing, timeout", "Ephemeral dir via git archive; shell=False"],
        ],
        [2.05, 2.75, 4.08, 3.0],
        font_size=10,
        header_bg=SAGE,
    )
    txt(s5, 0.72, 6.6, 11.8, 0.3, "All components above are implemented and covered by 16 platform tests + 31 synthetic repo tests (Measured).", font=FONT_BODY, size=9.5, color=MUTED, italic=True)

    # ---------------------------------------------------------
    # SLIDE 6: Actual App Demonstration (Real Screenshots, Clean Frames)
    # ---------------------------------------------------------
    s6 = prs.slides.add_slide(blank)
    set_bg(s6)
    header(s6, "05 · Live Demonstration", "Real trace on pytest-dev/pluggy (f75132c) flagged 14 tests and caught 7 failures", 6, "Measured on local live app + real-pluggy commit f75132c")

    rect(s6, 0.72, 1.45, 5.8, 3.72, fill_color=PORCELAIN, line_color=HAIRLINE, line_pt=0.8)
    s6.shapes.add_picture(str(ROOT / "screenshots" / "01-overview-graph-and-diff.png"), Inches(0.78), Inches(1.51), width=Inches(5.68))
    txt(s6, 0.72, 5.26, 5.8, 0.28, "Overview: AST Dependency Graph & Unified Diff", font=FONT_MONO, size=9.5, bold=True)

    rect(s6, 6.8, 1.45, 5.8, 3.72, fill_color=PORCELAIN, line_color=HAIRLINE, line_pt=0.8)
    s6.shapes.add_picture(str(ROOT / "screenshots" / "05-reports-and-audit.png"), Inches(6.86), Inches(1.51), width=Inches(5.68))
    txt(s6, 6.8, 5.26, 5.8, 0.28, "Reports: Isolated Sandbox Pytest Outcomes", font=FONT_MONO, size=9.5, bold=True)

    hline(s6, 0.72, 5.68, 11.88, color=EUCALYPTUS)
    rich_lines(
        s6,
        0.72,
        5.82,
        11.88,
        1.15,
        [
            ("What happened:", "Commit f75132c altered hook tracing output formatting in src/pluggy/_manager.py and _tracing.py."),
            ("Deterministic triage:", "AST graph traced 14 HIGH-risk tests across test_tracer.py and test_pluginmanager.py with verbatim citations (src/pluggy/_tracing.py:L64-L79)."),
            ("Sandbox verification:", "Running the 14 approved tests against parent snapshot 1b23f2e1 executed 16 testcases in 3.76s and caught 7 real regressions (71.4% failure recall)."),
        ],
        size=10.5,
        space_after=4,
    )

    # ---------------------------------------------------------
    # SLIDE 7: Data Science Experiment & Actual Measured Results
    # ---------------------------------------------------------
    s7 = prs.slides.add_slide(blank)
    set_bg(s7)
    header(s7, "06 · Empirical Validation", "Real OSS validation exposed synthetic optimism; deterministic AST wins", 7, "Measured on 12,588 real pairs & 744 synthetic pairs (strictly separated)")

    # Left top: Real LORO chart directly on Ivory
    s7.shapes.add_picture(str(chart_real), Inches(0.65), Inches(1.36), width=Inches(7.3))

    # Left bottom: Separated Synthetic chart in subtle Porcelain frame
    rect(s7, 0.72, 4.78, 5.2, 2.15, fill_color=PORCELAIN, line_color=HAIRLINE)
    s7.shapes.add_picture(str(chart_synth), Inches(0.8), Inches(4.83), height=Inches(2.04))

    vline(s7, 8.08, 1.4, 5.5, color=HAIRLINE)

    # Right column: Crisp prose & Phase 8 Gate conclusion
    txt(s7, 8.32, 1.42, 4.25, 0.3, "Dataset & Attribution (Real OSS)", font=FONT_HEAD, size=13.5, bold=True)
    rich_lines(
        s7,
        8.32,
        1.78,
        4.25,
        1.7,
        [
            ("Scope:", "77 commits across pluggy (35), itsdangerous (30), and click (12) = 12,588 pairs."),
            ("Label hygiene:", "24 confirmed change failures (0.191%); infra, flaky & skipped tests excluded; 0 missing, 0 duplicates."),
            ("Leakage checks:", "5/5 passed (pre-exec features, causal history < t, repo & commit disjoint splits)."),
        ],
        size=10.2,
        space_after=6,
    )

    hline(s7, 8.32, 3.62, 4.25, color=CHARCOAL)
    txt(s7, 8.32, 3.78, 4.25, 0.3, "Phase 8 Decision Gate Verdict", font=FONT_HEAD, size=13.5, color=AMBER_INK, bold=True)
    rich_lines(
        s7,
        8.32,
        4.15,
        4.25,
        2.75,
        [
            ("Outcome:", "EXPERIMENTAL_RETAIN_DETERMINISTIC_CORE."),
            ("Why ML paused:", "On real commits, LORO RF had 0/24 TP at p>=0.5 (PR-AUC 0.0015) and LogReg reached 0.0020 vs. AST Core 0.0080 (45.8% recall)."),
            ("Lesson:", "Synthetic edits (2.82% base rate) inflated RF PR-AUC to 0.585, proving why real-repo testing is mandatory."),
        ],
        size=10.2,
        space_after=6,
    )

    # ---------------------------------------------------------
    # SLIDE 8: Company-Relevant Use Cases (Clean 4-Row Table)
    # ---------------------------------------------------------
    s8 = prs.slides.add_slide(blank)
    set_bg(s8)
    header(s8, "07 · Use Cases", "Four engineering workflows enabled by AST tracing and sandbox verification", 8)

    add_editorial_table(
        s8,
        0.72,
        1.52,
        11.88,
        5.05,
        ["Workflow", "Code Change Pattern", "Evidence Provided", "Current Verification Status"],
        [
            ["1. Pricing, Tax & Promo Rule Changes", "Constant/threshold edits in pricing, discounts, or settlement caps", "Constant-to-caller AST path + checkout assertions", "Demonstrated on synthetic_repo (pricing & restaurants scenarios)"],
            ["2. Shared SDK & Hook Contract Upgrades", "Signature, return-format, or error-handling changes in core modules", "Direct & multi-hop caller links across downstream test files", "Verified on real-pluggy (f75132c) & real-click (af64958)"],
            ["3. Safe-Refactor Fast Path", "Docstring, comment, or local-variable renames without behavior shifts", "diff_is_comment_or_docstring_only signal lowers false risk", "Tested via delivery-safe-refactor & unit test suite"],
            ["4. Release Sign-off & Audit Trail", "Pre-merge check requiring traceable reason for running or skipping tests", "Immutable 9-stage JSON audit log + line-cited snippets", "Implemented & verified in live FastAPI + UI workflow"],
        ],
        [2.55, 3.15, 3.18, 3.0],
        font_size=10.5,
        header_bg=POWDER,
    )

    # ---------------------------------------------------------
    # SLIDE 9: Proposed Planto.ai + HP Z Architecture (CTO Memo + Table)
    # ---------------------------------------------------------
    s9 = prs.slides.add_slide(blank)
    set_bg(s9)
    header(s9, "08 · Proposed Infrastructure", "Proposed Planto.ai + HP Z architecture: documented specs vs. build gaps", 9, "No live Planto.ai or HP Z integration exists today")

    # Top concise two-column summary separated by vertical hairline
    txt(s9, 0.72, 1.38, 5.7, 0.28, "Planto.ai (Publicly Documented · planto.ai)", font=FONT_HEAD, size=13, bold=True)
    txt(
        s9,
        0.72,
        1.68,
        5.7,
        0.9,
        "PlantoOS runtime & Medhara substrate offer unified agent orchestration, typed persistent memory with TTL, a 6-layer policy governance stack, replayable DAG lineage, and local/edge execution.",
        font=FONT_BODY,
        size=10.3,
    )
    vline(s9, 6.65, 1.4, 1.15, color=HAIRLINE)
    txt(s9, 6.9, 1.38, 5.7, 0.28, "HP Z Workstations (Publicly Documented · hp.com)", font=FONT_HEAD, size=13, bold=True)
    txt(
        s9,
        6.9,
        1.68,
        5.7,
        0.9,
        "HP Z6 G5: up to 3x RTX 6000 Ada (144 GB ECC VRAM), 1 TB DDR5, Xeon w9 (36c). HP Z8 Fury G5: up to 4x RTX 6000 Ada (192 GB ECC VRAM), 2 TB DDR5, Xeon W (56-60c).",
        font=FONT_BODY,
        size=10.3,
    )

    # Bottom structured 4-row table separating Proposed, Gaps, Assumptions
    add_editorial_table(
        s9,
        0.72,
        2.78,
        11.88,
        4.05,
        ["Dimension", "Classification", "Specification / Architectural Role"],
        [
            ["PlantoOS Governance Layer", "Proposed Integration", "Enforces 6-layer policy checks before APPROVE/EXECUTE and mirrors SWIGGY TRACE audit logs into PlantoOS DAG lineage."],
            ["Required Engineering Build", "Not Built (Gap)", "Custom PlantoOS tool connectors, local vLLM/llama.cpp serving for explanation synthesis, CI webhooks, Docker sandboxes, and SSO."],
            ["7B-14B Q4_K_M Local Model", "Assumed / Estimated", "~6-10 GB weights + KV cache fits comfortably on 1x RTX 6000 Ada (48 GB VRAM), leaving >30 GB headroom for 4-8 concurrent users."],
            ["70B INT4 + Parallel CI", "Assumed / Estimated", "~40 GB weights + long-context KV cache requires multi-GPU Z6/Z8 (144-192 GB VRAM) + 36-60 CPU cores for parallel sandbox pytest runs."],
        ],
        [2.5, 2.05, 7.33],
        font_size=10,
        header_bg=SAGE,
    )

    # ---------------------------------------------------------
    # SLIDE 10: Security, Governance & Limitations (Clean 2-Col Comparison Table)
    # ---------------------------------------------------------
    s10 = prs.slides.add_slide(blank)
    set_bg(s10)
    header(s10, "09 · Security & Governance", "Implemented safety controls alongside honest production gaps", 10)

    add_editorial_table(
        s10,
        0.72,
        1.5,
        11.88,
        4.85,
        ["Control Area", "Implemented & Tested Today", "Current Limitation / Required for Production"],
        [
            ["Human Approval Gate", "Execution paused at APPROVE; rejected runs lock permanently.", "No multi-reviewer quorum or GitHub PR check-run integration yet."],
            ["Execution Sandbox", "Ephemeral temp dir via git archive; shell=False; 15-30s timeout.", "Shares host OS user privileges; add Docker or gVisor containers."],
            ["Command & Path Safety", "Strict nodeid regex allowlist (<=50 tests) & root path containment.", "Only supports pytest targets under tests/ and testing/."],
            ["Secrets & Prompt Hygiene", "Masks API keys/JWTs in diffs; strips KEY/SECRET/TOKEN env vars; flags injection strings.", "FastAPI endpoints lack SSO/RBAC authentication for multi-tenant use."],
            ["Analysis Scope", "Python AST + static call/constant graph + 5/5 ML leakage guards.", "Blind to dynamic hooks/reflection; Python-only; ML remains experimental."],
        ],
        [2.25, 4.75, 4.88],
        font_size=10.2,
        header_bg=SAGE,
    )
    txt(s10, 0.72, 6.52, 11.8, 0.3, "Verified by unit & API tests in tests/test_security_and_diff.py and tests/test_sandbox_and_orchestrator.py (Measured).", font=FONT_BODY, size=9.5, color=MUTED, italic=True)

    # ---------------------------------------------------------
    # SLIDE 11: Pilot Design, Success Criteria & Stop Conditions (Gantt + Table)
    # ---------------------------------------------------------
    s11 = prs.slides.add_slide(blank)
    set_bg(s11)
    header(s11, "10 · Proposed Pilot", "Six-week shadow-to-gated pilot on 2-3 internal Python services", 11, "All pilot timelines and targets are Proposed Pilot Targets (not measured)")

    # Horizontal 6-week Gantt Strip
    txt(s11, 0.72, 1.38, 11.8, 0.25, "PROPOSED 6-WEEK ROLLOUT SCHEDULE", font=FONT_MONO, size=9.5, color=MUTED, bold=True)
    phases = [
        (0.72, 3.85, "Weeks 1-2 · Shadow Ingestion", "Run AST triage silently on PRs; collect pytest-cov traces", POWDER),
        (4.72, 3.85, "Weeks 3-4 · Assisted PR Review", "Surface citations & graphs to devs; full CI stays active", SAGE),
        (8.72, 3.88, "Weeks 5-6 · Decision Gate Re-eval", "Re-test ML if >=100 confirmed failures are collected", EUCALYPTUS),
    ]
    for px, pw, pt, pd, pcol in phases:
        rect(s11, px, 1.72, pw, 0.92, fill_color=pcol, line_color=CHARCOAL, line_pt=0.7)
        txt(s11, px + 0.14, 1.8, pw - 0.25, 0.28, pt, font=FONT_BODY, size=11, bold=True)
        txt(s11, px + 0.14, 2.12, pw - 0.25, 0.45, pd, font=FONT_BODY, size=9.8)

    # Bottom clean comparison: Success Criteria vs Stop Conditions separated by vertical hairline
    txt(s11, 0.72, 3.0, 5.7, 0.32, "Measurable Success Criteria [Proposed Pilot Target]", font=FONT_HEAD, size=14, bold=True)
    rich_lines(
        s11,
        0.72,
        3.42,
        5.7,
        3.3,
        [
            ("Failure Recall >= 90%:", "AST-flagged test subset catches >=90% of regressions detected by full CI."),
            ("CI Compute Reduction >= 40%:", "Calculation note: 1 - (mean approved tests / total suite tests), verified during shadow runs."),
            ("Triage Latency < 10s:", "AST parse, reachability trace, and evidence retrieval complete in <10 seconds per PR."),
            ("Zero Leakage Incidents:", "Zero unredacted secrets or sandbox escapes across audit logs."),
        ],
        size=10.8,
        space_after=8,
    )

    vline(s11, 6.65, 3.0, 3.6, color=HAIRLINE)

    txt(s11, 6.9, 3.0, 5.7, 0.32, "Mandatory Stop Conditions", font=FONT_HEAD, size=14, color=RED_INK, bold=True)
    rich_lines(
        s11,
        6.9,
        3.42,
        5.7,
        3.3,
        [
            ("Missed Escape Rate > 5%:", "Halt selective test skipping immediately if shadow triage misses >5% of failing PRs."),
            ("Flakiness Distortion > 25%:", "Pause ML attribution if >25% of failures are nondeterministic; stabilize tests first."),
            ("Dynamic Coverage Gap:", "Defer rollout if target services rely on runtime reflection or non-Python code without coverage hooks."),
        ],
        size=10.8,
        space_after=10,
    )

    # ---------------------------------------------------------
    # SLIDE 12: Executive Recommendation & Next Steps (Editorial Memo)
    # ---------------------------------------------------------
    s12 = prs.slides.add_slide(blank)
    set_bg(s12)
    header(s12, "11 · Recommendation", "Ship deterministic AST triage into shadow mode; earn ML with real failure data", 12)

    rect(s12, 0.72, 1.48, 0.08, 1.32, fill_color=CHARCOAL)
    txt(
        s12,
        1.0,
        1.52,
        11.5,
        1.25,
        "Approve a 6-week shadow pilot anchored on SWIGGY TRACE's deterministic AST core, line-cited evidence, and human-gated sandbox execution. Keep supervised ML strictly experimental until dynamic per-test coverage and >=100 confirmed real regression failures across >=10 repositories prove cross-service lift.",
        font=FONT_HEAD,
        size=15,
        color=CHARCOAL,
    )

    hline(s12, 0.72, 3.15, 11.88, color=HAIRLINE)
    txt(s12, 0.72, 3.35, 11.8, 0.3, "FOUR IMMEDIATE NEXT STEPS", font=FONT_MONO, size=10, color=MUTED, bold=True)

    actions = [
        ("01", "Instrument Dynamic Coverage", "Capture per-test pytest-cov contexts during shadow CI runs to resolve hooks, decorators, and reflection missed by static AST."),
        ("02", "Expand Real Failure Corpus", "Log >=100 reproducibly attributed change failures across >=10 repositories, then re-run the Phase 8 Decision Gate."),
        ("03", "Harden Sandbox & Auth", "Wrap pytest sandboxes in Docker/gVisor containers and add SSO/RBAC before connecting internal repositories."),
        ("04", "Prototype PlantoOS + HP Z", "Once shadow recall >=90% is confirmed, build the PlantoOS policy adapter and benchmark a local 7B-14B model on HP Z."),
    ]
    for i, (num, atitle, adesc) in enumerate(actions):
        x = 0.72 + i * 3.05
        txt(s12, x, 3.85, 2.8, 0.42, num, font=FONT_HEAD, size=24, color=EUCALYPTUS, bold=True)
        hline(s12, x, 4.35, 2.75, color=CHARCOAL)
        txt(s12, x, 4.5, 2.8, 0.42, atitle, font=FONT_HEAD, size=12.5, bold=True)
        txt(s12, x, 4.98, 2.8, 1.75, adesc, font=FONT_BODY, size=10.5, color=CHARCOAL)

    pptx_path = DELIV / "SWIGGY_TRACE_CEO_Deck.pptx"
    speaker_notes = [
        "Slide 1: Introduce SWIGGY TRACE as an evidence-grounded code-change impact prototype. Be transparent upfront: food-delivery examples come from a synthetic demo repo, while empirical validation uses 77 real commits across 3 open-source Python projects.",
        "Slide 2: Frame the engineering trade-off clearly—file-only selection missed 14 of 24 real failures, while full-suite runs waste developer time and raw ML scores lack line-level trust.",
        "Slide 3: Walk through the synthetic restaurants-surge-threshold edit showing how a single constant change propagates across delivery, pricing, and orders, failing a real sandboxed test.",
        "Slide 4: Walk through the 9-stage pipeline, emphasizing that Stages 1-6 are strictly read-only and Stage 7 requires explicit human approval before any test executes.",
        "Slide 5: Present the modular architecture and highlight strict separation between the deterministic AST core, experimental ML pipeline, and ephemeral sandbox.",
        "Slide 6: Show actual live screenshots of real-pluggy commit f75132c where deterministic AST flagged 14 tests and sandbox execution caught 7 real regressions.",
        "Slide 7: Share the most important scientific result—synthetic edits looked great (0.585 PR-AUC), but real OSS commits have a 0.191% failure rate, so cross-repo ML failed to beat the deterministic AST core. Phase 8 kept ML experimental.",
        "Slide 8: Review four concrete workflows grounded in what works today.",
        "Slide 9: Walk through the proposed Planto.ai + HP Z architecture, cleanly separating verified public capabilities from proposed integration, engineering gaps, and VRAM sizing estimates.",
        "Slide 10: Summarize implemented security controls alongside honest production gaps (containers, SSO/RBAC, Python-only).",
        "Slide 11: Propose a 6-week shadow-to-gated pilot with explicit success criteria and mandatory stop conditions.",
        "Slide 12: Close with the recommendation: deploy deterministic AST triage in shadow mode now, instrument coverage, and let real failure volume earn supervised ML.",
    ]
    for slide, note_text in zip(prs.slides, speaker_notes):
        slide.notes_slide.notes_text_frame.text = note_text

    prs.save(pptx_path)
    print(f"Saved human-editorial deck: {pptx_path}")
    return pptx_path


if __name__ == "__main__":
    build_deck()
