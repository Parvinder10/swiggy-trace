"""Build a human-crafted, editorial 12-slide SWIGGY TRACE CEO Presentation (.pptx) + charts."""

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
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
HAIRLINE = RGBColor(0xD2, 0xCC, 0xC1)
LIGHT_RULE = RGBColor(0x4A, 0x56, 0x53)
RED_INK = RGBColor(0x8B, 0x2E, 0x2E)
GREEN_INK = RGBColor(0x24, 0x52, 0x3E)
AMBER_INK = RGBColor(0x8A, 0x50, 0x10)

FONT_HEAD = "Georgia"
FONT_BODY = "Segoe UI"
FONT_MONO = "Consolas"


def generate_charts() -> tuple[Path, Path]:
    """Generate clean, low-ink editorial matplotlib charts from real & synthetic artifacts."""
    real_rep = json.loads((ROOT / "ml_artifacts" / "real_evaluation_report.json").read_text(encoding="utf-8"))
    synth_rep = json.loads((ROOT / "ml_artifacts" / "evaluation_report.json").read_text(encoding="utf-8"))

    plt.rcParams["font.family"] = "sans-serif"
    plt.rcParams["axes.edgecolor"] = "#C8C2B7"
    plt.rcParams["axes.linewidth"] = 0.7

    # Chart 1: Clean single-panel Recall & PR-AUC comparison on Real OSS (LORO)
    loro = real_rep["leave_one_repo_out_metrics"]
    methods = [
        ("AST Dependency Graph", loro["baseline_deterministic_dependency"]["recall"], loro["baseline_deterministic_dependency"]["pr_auc"]),
        ("Changed-File Heuristic", loro["baseline_changed_file_only"]["recall"], loro["baseline_changed_file_only"]["pr_auc"]),
        ("Historical Fail Rate", loro["baseline_historical_behavior"]["recall"], loro["baseline_historical_behavior"]["pr_auc"]),
        ("Logistic Regression", loro["ml_logistic_regression"]["recall"], loro["ml_logistic_regression"]["pr_auc"]),
        ("Random Forest", loro["ml_random_forest"]["recall"], loro["ml_random_forest"]["pr_auc"]),
        ("Gradient Boosting", loro["ml_hist_gradient_boosting"]["recall"], loro["ml_hist_gradient_boosting"]["pr_auc"]),
    ]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.1, 3.2), dpi=240)
    fig.patch.set_facecolor("#F5F0E8")

    labels = [m[0] for m in methods]
    recalls = [m[1] * 100 for m in methods]
    praucs = [m[2] for m in methods]
    colors = ["#28312F", "#8FAFA0", "#B9D5DF", "#B9CFC1", "#D8D3C9", "#D8D3C9"]

    for ax in (ax1, ax2):
        ax.set_facecolor("#F5F0E8")
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.grid(axis="x", linestyle=":", linewidth=0.5, color="#D2CCC1", alpha=0.8)
        ax.set_axisbelow(True)

    b1 = ax1.barh(labels[::-1], recalls[::-1], color=colors[::-1], height=0.54)
    ax1.set_title("Regressions caught (% Recall)", fontsize=9.5, fontweight="bold", color="#28312F", loc="left", pad=8)
    ax1.set_xlim(0, 58)
    ax1.tick_params(colors="#28312F", labelsize=8)
    for bar, val in zip(b1, recalls[::-1]):
        ax1.text(val + 1.2, bar.get_y() + bar.get_height() / 2, f"{val:.1f}%", va="center", fontsize=7.8, color="#28312F")

    b2 = ax2.barh(labels[::-1], praucs[::-1], color=colors[::-1], height=0.54)
    ax2.set_title("Ranking quality (PR-AUC)", fontsize=9.5, fontweight="bold", color="#28312F", loc="left", pad=8)
    ax2.set_xlim(0, 0.0165)
    ax2.axvline(0.00191, color="#8B2E2E", linestyle="--", linewidth=0.9, label="Random guess (0.0019)")
    ax2.legend(fontsize=7.2, frameon=False, loc="lower right")
    ax2.tick_params(colors="#28312F", labelsize=8)
    for bar, val in zip(b2, praucs[::-1]):
        ax2.text(val + 0.0004, bar.get_y() + bar.get_height() / 2, f"{val:.4f}", va="center", fontsize=7.8, color="#28312F")

    plt.tight_layout(pad=1.0)
    chart_real = CHARTS / "real_human_chart.png"
    fig.savefig(chart_real, facecolor="#F5F0E8")
    plt.close(fig)

    # Chart 2: Compact Synthetic vs Real Failure Density & RF PR-AUC Gap
    stemp = synth_rep["temporal_holdout_metrics"]
    fig2, ax = plt.subplots(figsize=(5.0, 2.0), dpi=240)
    fig2.patch.set_facecolor("#FBF9F5")
    ax.set_facecolor("#FBF9F5")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(axis="y", linestyle=":", linewidth=0.5, color="#D2CCC1", alpha=0.8)
    ax.set_axisbelow(True)

    s_labels = ["File\nOnly", "AST\nGraph", "Log\nReg", "Random\nForest", "Hybrid\nRF+AST"]
    s_vals = [
        stemp["baseline_changed_file_only"]["pr_auc"],
        stemp["baseline_deterministic_dependency"]["pr_auc"],
        stemp["logistic_regression"]["pr_auc"],
        stemp["random_forest"]["pr_auc"],
        stemp["baseline_hybrid_rf_graph"]["pr_auc"],
    ]
    bars = ax.bar(s_labels, s_vals, color=["#B9D5DF", "#B9CFC1", "#8FAFA0", "#8FAFA0", "#28312F"], width=0.45)
    ax.set_title("Synthetic Demo Only — Temporal PR-AUC (2.82% failure rate)", fontsize=8.5, fontweight="bold", color="#28312F", loc="left", pad=6)
    ax.set_ylim(0, 0.85)
    ax.tick_params(axis="both", labelsize=7.5, colors="#28312F")
    for b, v in zip(bars, s_vals):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.025, f"{v:.3f}", ha="center", fontsize=7.5, color="#28312F")
    plt.tight_layout(pad=0.65)
    chart_synth = CHARTS / "synth_human_chart.png"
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


def hline(slide, left, top, width, color=HAIRLINE):
    return rect(slide, left, top, width, 0.012, fill_color=color)


def vline(slide, left, top, height, color=HAIRLINE):
    return rect(slide, left, top, 0.012, height, fill_color=color)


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


def paras(slide, left, top, width, height, items, size=11, color=CHARCOAL, space_after=8):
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
            r1.font.color.rgb = color
            r2 = p.add_run()
            r2.text = body
            r2.font.name = FONT_BODY
            r2.font.size = Pt(size)
            r2.font.color.rgb = color
        else:
            r = p.add_run()
            r.text = item
            r.font.name = FONT_BODY
            r.font.size = Pt(size)
            r.font.color.rgb = color
    return tb


def set_cell_border(cell, border_color="D2CCC1", border_width="6350"):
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


def add_table(slide, left, top, width, height, headers, rows, col_widths, font_size=10.2, header_bg=SAGE):
    shape = slide.shapes.add_table(len(rows) + 1, len(headers), Inches(left), Inches(top), Inches(width), Inches(height))
    table = shape.table
    for idx, cw in enumerate(col_widths):
        table.columns[idx].width = Inches(cw)

    for c_idx, h_text in enumerate(headers):
        cell = table.cell(0, c_idx)
        cell.fill.solid()
        cell.fill.fore_color.rgb = header_bg
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        cell.margin_left = Inches(0.09)
        cell.margin_right = Inches(0.09)
        cell.margin_top = Inches(0.06)
        cell.margin_bottom = Inches(0.06)
        set_cell_border(cell, "28312F", "9525")
        p = cell.text_frame.paragraphs[0]
        r = p.add_run()
        r.text = h_text
        r.font.name = FONT_BODY
        r.font.size = Pt(font_size)
        r.font.bold = True
        r.font.color.rgb = CHARCOAL

    for r_idx, row_vals in enumerate(rows):
        row_bg = PORCELAIN if r_idx % 2 == 0 else IVORY
        for c_idx, val in enumerate(row_vals):
            cell = table.cell(r_idx + 1, c_idx)
            cell.fill.solid()
            cell.fill.fore_color.rgb = row_bg
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.margin_left = Inches(0.09)
            cell.margin_right = Inches(0.09)
            cell.margin_top = Inches(0.06)
            cell.margin_bottom = Inches(0.06)
            set_cell_border(cell, "D2CCC1", "6350")
            p = cell.text_frame.paragraphs[0]
            r = p.add_run()
            r.text = val
            r.font.name = FONT_BODY
            r.font.size = Pt(font_size)
            r.font.bold = (c_idx == 0)
            r.font.color.rgb = CHARCOAL
    return shape


def slide_chrome(slide, title, sub_line, slide_no, basis_note=""):
    """Clean, natural headline + subtle bottom note without repetitive top kickers."""
    txt(slide, 0.78, 0.42, 11.4, 0.52, title, font=FONT_HEAD, size=21, color=CHARCOAL, bold=True)
    txt(slide, 0.78, 0.96, 11.4, 0.30, sub_line, font=FONT_BODY, size=11, color=MUTED)
    hline(slide, 0.78, 1.32, 11.77, color=HAIRLINE)

    foot = "SWIGGY TRACE"
    if basis_note:
        foot += f"  ·  {basis_note}"
    txt(slide, 0.78, 7.10, 10.6, 0.24, foot, font=FONT_BODY, size=8.5, color=MUTED)
    txt(slide, 11.8, 7.10, 0.75, 0.24, f"{slide_no} / 12", font=FONT_BODY, size=8.5, color=MUTED, align=PP_ALIGN.RIGHT)


def build_deck() -> Path:
    chart_real, chart_synth = generate_charts()
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # ---------------------------------------------------------
    # SLIDE 1: Dark Charcoal Editorial Cover (Warm Ivory Ink)
    # ---------------------------------------------------------
    s1 = prs.slides.add_slide(blank)
    set_bg(s1, CHARCOAL)
    rect(s1, 0.85, 1.05, 0.65, 0.05, fill_color=EUCALYPTUS)
    txt(s1, 0.85, 1.32, 10.0, 0.85, "SWIGGY TRACE", font=FONT_HEAD, size=46, color=IVORY, bold=True)
    txt(s1, 0.85, 2.25, 10.2, 0.65, "Understand what a code change will break before we release it.", font=FONT_HEAD, size=21, color=SAGE, italic=True)

    hline(s1, 0.85, 3.25, 11.6, color=LIGHT_RULE)
    txt(
        s1,
        0.85,
        3.55,
        7.5,
        1.5,
        "A working prototype that traces Python dependencies from any diff to the tests it touches, shows the exact lines of code behind each warning, and waits for an engineer's approval before running a single test.",
        font=FONT_BODY,
        size=13.5,
        color=PORCELAIN,
    )

    txt(s1, 8.95, 3.55, 3.5, 0.28, "How this was built & tested", font=FONT_BODY, size=10.5, color=EUCALYPTUS, bold=True)
    paras(
        s1,
        8.95,
        3.92,
        3.5,
        1.9,
        [
            "77 real open-source commits tested across pluggy, itsdangerous, and click (12,588 change-test pairs).",
            "Synthetic 6-service food-delivery repo used only for controlled demos and unit tests.",
            "No access to Swiggy internal systems or production data.",
        ],
        size=10,
        color=SAGE,
        space_after=7,
    )
    txt(s1, 0.85, 6.85, 11.6, 0.28, "Leadership Review  ·  CEO, CTO & VP Engineering  ·  December 2026", font=FONT_BODY, size=9.5, color=EUCALYPTUS)

    # ---------------------------------------------------------
    # SLIDE 2: The Problem (Conversational Narrative + Big Numbers)
    # ---------------------------------------------------------
    s2 = prs.slides.add_slide(blank)
    set_bg(s2)
    slide_chrome(
        s2,
        "Teams either test blindly by file name or pay to run everything",
        "Changing one shared constant or helper quietly breaks callers in other services that never touched that file.",
        2,
        "Measured on 12,588 real OSS pairs and click's 2,597-test suite",
    )

    # Left: natural narrative
    txt(s2, 0.78, 1.62, 5.6, 0.35, "Why existing CI workflows struggle", font=FONT_HEAD, size=15, bold=True)
    paras(
        s2,
        0.78,
        2.10,
        5.6,
        4.4,
        [
            ("File-only checks miss ripple effects.", "When a pricing threshold or shared formatter changes, unit tests in untouched downstream modules are the first to break."),
            ("Running the whole suite slows every edit.", "Even a medium CLI package like click has 2,597 test cases (~5.8s locally); across production microservices, full CI runs take tens of minutes."),
            ("Black-box scores don't get trusted.", "If a tool flags a test without showing which line of code links them, engineers ignore it and run everything anyway."),
            ("Unchecked scripts are risky.", "Running unreviewed code changes directly against shared trees risks leaking credentials or corrupting state."),
        ],
        size=11.2,
        space_after=11,
    )

    vline(s2, 6.72, 1.62, 5.0, color=HAIRLINE)

    # Right: clean open stats (no boxes!)
    kpis = [
        ("14 of 24", "Real regressions missed when selecting tests only by changed file (measured)."),
        ("2,597 tests", "Executed per full run in click — even for a 1-line edit (measured)."),
        ("Zero", "Source-line citations provided by standard pass/fail CI logs."),
    ]
    ky = 1.65
    for big, cap in kpis:
        txt(s2, 7.12, ky, 5.4, 0.52, big, font=FONT_HEAD, size=31, color=CHARCOAL, bold=True)
        txt(s2, 7.12, ky + 0.56, 5.4, 0.55, cap, font=FONT_BODY, size=11, color=MUTED)
        if ky < 4.5:
            hline(s2, 7.12, ky + 1.28, 5.4, color=HAIRLINE)
        ky += 1.65

    # ---------------------------------------------------------
    # SLIDE 3: Realistic Order/Pricing/Delivery Scenario (Diff + Ripple Table)
    # ---------------------------------------------------------
    s3 = prs.slides.add_slide(blank)
    set_bg(s3)
    slide_chrome(
        s3,
        "What happens when one threshold changes from 0.80 to 0.70?",
        "A synthetic 2-line edit in the restaurants service ripples through delivery ETAs, pricing surge fees, and order checkout.",
        3,
        "Measured on synthetic 6-service demonstration repository (not Swiggy code)",
    )

    # Left: clean diff on Porcelain with thin Eucalyptus accent
    txt(s3, 0.78, 1.55, 5.5, 0.28, "The change (services/restaurants/catalog.py)", font=FONT_BODY, size=11.5, bold=True)
    rect(s3, 0.78, 1.90, 5.65, 2.75, fill_color=PORCELAIN, line_color=HAIRLINE, line_pt=0.7)
    rect(s3, 0.78, 1.90, 0.06, 2.75, fill_color=EUCALYPTUS)

    diff_tb = s3.shapes.add_textbox(Inches(0.98), Inches(2.02), Inches(5.3), Inches(2.5))
    dtf = diff_tb.text_frame
    dtf.word_wrap = True
    for i, (ln, lcol) in enumerate([
        ("@@ -4,1 +4,1 @@", AMBER_INK),
        ("-SURGE_LOAD_THRESHOLD = 0.80", RED_INK),
        ("+SURGE_LOAD_THRESHOLD = 0.70", GREEN_INK),
        ("@@ -33,2 +33,2 @@", AMBER_INK),
        ("-    if load_ratio >= SURGE_LOAD_THRESHOLD: prep += 8", RED_INK),
        ("+    if load_ratio >= SURGE_LOAD_THRESHOLD: prep += 12", GREEN_INK),
    ]):
        p = dtf.paragraphs[0] if i == 0 else dtf.add_paragraph()
        p.space_after = Pt(4)
        r = p.add_run()
        r.text = ln
        r.font.name = FONT_MONO
        r.font.size = Pt(9.8)
        r.font.color.rgb = lcol

    paras(
        s3,
        0.78,
        4.92,
        5.65,
        1.8,
        [
            ("What the graph saw:", "10 of 31 tests across 5 service groups trace back to this threshold."),
            ("What sandbox execution caught:", "test_prep_time_adds_surge_penalty failed immediately (expected 22 mins, got 26)."),
        ],
        size=11,
        space_after=8,
    )

    # Right: clean impact table
    txt(s3, 6.75, 1.55, 5.8, 0.28, "Downstream impact across the six services", font=FONT_BODY, size=11.5, bold=True)
    add_table(
        s3,
        6.75,
        1.90,
        5.8,
        4.6,
        ["Service", "Why it's linked", "Flagged", "Impact"],
        [
            ["restaurants", "Defines SURGE_LOAD_THRESHOLD", "5 tests", "1 failure caught in sandbox"],
            ["delivery", "Calls estimate_prep_time_minutes", "1 test", "ETA shifts +4 mins under surge"],
            ["pricing", "Imports SURGE_LOAD_THRESHOLD", "1 test", "Surge fee triggers earlier"],
            ["orders", "Orchestrates pricing + delivery", "1 test", "Final checkout quote changes"],
            ["integration", "End-to-end rainy checkout tests", "2 tests", "Verified in sandbox run"],
            ["payments / notif", "No static link to threshold", "0 tests", "Safely skipped in triage"],
        ],
        [1.15, 2.15, 0.85, 1.65],
        font_size=9.8,
        header_bg=POWDER,
    )

    # ---------------------------------------------------------
    # SLIDE 4: How It Works (Clean 3-Phase Human Flow + 9-Stage Strip)
    # ---------------------------------------------------------
    s4 = prs.slides.add_slide(blank)
    set_bg(s4)
    slide_chrome(
        s4,
        "How it works: trace first, ask a human, then run in a sandbox",
        "Every step before human sign-off is strictly read-only. Nothing executes without explicit approval.",
        4,
        "Implemented in TraceOrchestrator (tested end-to-end)",
    )

    phases = [
        ("Phase 1 · Read & Trace", "Stages 1 – 6 (Read-Only)", "Reads the diff, parses Python ASTs, maps call paths to tests, pulls exact line citations, and ranks risk.", POWDER),
        ("Phase 2 · Human Review", "Stage 7 (Mandatory Gate)", "Shows the dependency path and code snippets. An engineer picks which tests to run—or rejects execution.", CHARCOAL),
        ("Phase 3 · Sandbox Run", "Stages 8 – 9 (Isolated)", "Applies the patch in a temporary copy from git archive, runs allowlisted pytest with secrets stripped, and logs results.", SAGE),
    ]
    for i, (ptitle, psub, pbody, pcol) in enumerate(phases):
        x = 0.78 + i * 4.05
        fg = PORCELAIN if pcol == CHARCOAL else CHARCOAL
        rect(s4, x, 1.68, 3.82, 0.08, fill_color=pcol if pcol != CHARCOAL else CHARCOAL)
        if pcol == CHARCOAL:
            rect(s4, x, 1.68, 3.82, 2.75, fill_color=CHARCOAL)
        else:
            rect(s4, x, 1.68, 3.82, 2.75, fill_color=PORCELAIN, line_color=HAIRLINE, line_pt=0.7)
            rect(s4, x, 1.68, 3.82, 0.08, fill_color=pcol)
        txt(s4, x + 0.22, 1.92, 3.4, 0.35, ptitle, font=FONT_HEAD, size=14.5, color=fg, bold=True)
        txt(s4, x + 0.22, 2.28, 3.4, 0.25, psub, font=FONT_MONO, size=9.5, color=SAGE if pcol == CHARCOAL else MUTED, bold=True)
        txt(s4, x + 0.22, 2.68, 3.4, 1.5, pbody, font=FONT_BODY, size=11, color=fg)

    # Bottom clean 9-stage horizontal reference line
    txt(s4, 0.78, 4.92, 11.7, 0.28, "Nine internal state-machine stages persisted to audit logs", font=FONT_BODY, size=10.5, bold=True)
    hline(s4, 0.78, 5.60, 11.77, color=EUCALYPTUS)
    stage_names = ["1 INSPECT", "2 PARSE", "3 TRACE", "4 RETRIEVE", "5 SCORE", "6 EXPLAIN", "7 APPROVE", "8 EXECUTE", "9 REPORT"]
    for i, sname in enumerate(stage_names):
        sx = 0.78 + i * 1.32
        dot_col = CHARCOAL if i == 6 else (SAGE if i > 6 else POWDER)
        txt_col = PORCELAIN if i == 6 else CHARCOAL
        rect(s4, sx, 5.42, 1.18, 0.36, fill_color=dot_col, line_color=CHARCOAL, line_pt=0.6)
        txt(s4, sx, 5.47, 1.18, 0.26, sname, font=FONT_MONO, size=8.3, color=txt_col, bold=True, align=PP_ALIGN.CENTER)

    txt(s4, 0.78, 6.08, 11.7, 0.35, "If an engineer clicks Reject at Stage 7, the run locks permanently and zero test code executes.", font=FONT_BODY, size=10.5, color=MUTED, italic=True)

    # ---------------------------------------------------------
    # SLIDE 5: Under the Hood (Architecture Table + Design Rules)
    # ---------------------------------------------------------
    s5 = prs.slides.add_slide(blank)
    set_bg(s5)
    slide_chrome(
        s5,
        "Under the hood: why the graph never trusts the ML model blindly",
        "Deterministic static analysis and experimental ML sit in separate layers behind clear safety boundaries.",
        5,
        "Implemented across backend/swiggy_trace/ and frontend/src/",
    )

    add_table(
        s5,
        0.78,
        1.55,
        7.55,
        4.95,
        ["Layer", "What it does", "Key safeguard"],
        [
            ["Workspace UI", "React split-pane diff, SVG graph, SHAP & EDA/MLOps", "Live on Vercel (static) & local FastAPI"],
            ["API & Orchestrator", "Drives 9-stage workflow & saves audit JSONs", "Blocks EXECUTE unless APPROVE is pending"],
            ["AST & Coverage Core", "Python AST graph + pytest-cov per-test fusion", "Every edge cites exact file + line number"],
            ["SHAP & AI Agent", "Tree/Linear SHAP + Ollama/OpenAI/fallback agent", "Citation validator & injection quarantine"],
            ["ML & MLOps", "19 signals, LORO splits, SHA-256 & drift checks", "Real OSS & synthetic stored separately"],
            ["Sandbox Runner", "Copies repo via git archive & runs pytest", "Scrubs secrets; shell=False; 15-30s cap"],
        ],
        [1.65, 3.15, 2.75],
        font_size=9.8,
        header_bg=SAGE,
    )

    vline(s5, 8.62, 1.55, 4.95, color=HAIRLINE)
    txt(s5, 8.92, 1.55, 3.6, 0.35, "Three non-negotiable rules", font=FONT_HEAD, size=14, bold=True)
    paras(
        s5,
        8.92,
        2.05,
        3.6,
        4.4,
        [
            ("1. Evidence before scores.", "Every risk warning links to an AST path and source snippet—never a bare number."),
            ("2. Pre-execution features only.", "Historical failure stats at commit t only look at commits before t."),
            ("3. Real data stays separate.", "Synthetic mutations are quarantined from real open-source evaluations."),
        ],
        size=10.8,
        space_after=14,
    )

    # ---------------------------------------------------------
    # SLIDE 6: Live Proof on Real Code (Annotated Dual Screenshots)
    # ---------------------------------------------------------
    s6 = prs.slides.add_slide(blank)
    set_bg(s6)
    slide_chrome(
        s6,
        "Live proof on pytest-dev/pluggy: 14 tests flagged, 7 real regressions caught",
        "Commit f75132c changed hook tracing string formatting; SWIGGY TRACE traced the impact and verified it in the sandbox.",
        6,
        "Measured on local live app against real-pluggy commit f75132c (parent 1b23f2e1)",
    )

    rect(s6, 0.78, 1.52, 5.75, 3.68, fill_color=PORCELAIN, line_color=HAIRLINE, line_pt=0.8)
    s6.shapes.add_picture(str(ROOT / "screenshots" / "01-overview-graph-and-diff.png"), Inches(0.84), Inches(1.58), width=Inches(5.63))
    txt(s6, 0.78, 5.28, 5.75, 0.28, "Overview — AST dependency graph + modified lines in _manager.py & _tracing.py", font=FONT_BODY, size=9.8, bold=True)

    rect(s6, 6.80, 1.52, 5.75, 3.68, fill_color=PORCELAIN, line_color=HAIRLINE, line_pt=0.8)
    s6.shapes.add_picture(str(ROOT / "screenshots" / "05-reports-and-audit.png"), Inches(6.86), Inches(1.58), width=Inches(5.63))
    txt(s6, 6.80, 5.28, 5.75, 0.28, "Reports — Isolated sandbox pytest run (16 testcases in 3.76s, 7 failures caught)", font=FONT_BODY, size=9.8, bold=True)

    hline(s6, 0.78, 5.72, 11.77, color=HAIRLINE)
    txt(
        s6,
        0.78,
        5.88,
        11.77,
        0.95,
        "The deterministic AST graph flagged 14 high-risk tests across test_tracer.py and test_pluginmanager.py with direct line citations (such as src/pluggy/_tracing.py:L64-L79). After clicking Run tests, the isolated sandbox executed 16 parametrized cases against parent commit 1b23f2e1 and caught 7 real AssertionErrors (71.4% recall of failures).",
        font=FONT_BODY,
        size=10.8,
        color=CHARCOAL,
    )

    # ---------------------------------------------------------
    # SLIDE 7: Testing on Real Code Changed Our Mind (Data Science)
    # ---------------------------------------------------------
    s7 = prs.slides.add_slide(blank)
    set_bg(s7)
    slide_chrome(
        s7,
        "Testing on real code changed our mind: the AST graph beat ML",
        "Machine learning looked strong on synthetic mutations, but failed to generalize across real open-source repositories.",
        7,
        "Measured on 12,588 real OSS pairs (77 commits) vs. 744 separated synthetic pairs",
    )

    s7.shapes.add_picture(str(chart_real), Inches(0.68), Inches(1.42), width=Inches(7.05))
    rect(s7, 0.78, 4.78, 5.1, 2.1, fill_color=PORCELAIN, line_color=HAIRLINE)
    s7.shapes.add_picture(str(chart_synth), Inches(0.85), Inches(4.82), height=Inches(2.0))

    vline(s7, 7.98, 1.48, 5.38, color=HAIRLINE)

    txt(s7, 8.22, 1.48, 4.35, 0.32, "Why ML is still marked Experimental", font=FONT_HEAD, size=14, bold=True)
    paras(
        s7,
        8.22,
        1.90,
        4.35,
        4.9,
        [
            ("Real failures are rare.", "Across 77 commits in pluggy, itsdangerous, and click, only 24 of 12,588 pairs were confirmed failures (523.5:1 imbalance)."),
            ("Cross-repo ML stayed weak.", "Even with balanced class weights and SHAP, HistGB reached 0.0027 LORO PR-AUC (RF 0.0015)."),
            ("Deterministic AST + cov won.", "The static AST graph caught 11 of 24 real failures (45.8% recall, PR-AUC 0.0080), now fused with pytest-cov."),
            ("Our engineering call:", "Retain AST + pytest-cov core and track live drift until >=100 real failures are collected."),
        ],
        size=10.2,
        space_after=9,
    )

    # ---------------------------------------------------------
    # SLIDE 8: Where Teams Use It Day to Day (Unboxed 2x2 Editorial Grid)
    # ---------------------------------------------------------
    s8 = prs.slides.add_slide(blank)
    set_bg(s8)
    slide_chrome(
        s8,
        "Where engineering teams actually use this day to day",
        "Four practical workflows supported by the current build—clearly separating real OSS proof from synthetic demos.",
        8,
    )

    # Clean crosshair dividers (no boxes!)
    hline(s8, 0.78, 4.18, 11.77, color=HAIRLINE)
    vline(s8, 6.65, 1.62, 5.15, color=HAIRLINE)

    cases = [
        (0.78, 1.65, "01", "Pricing, tax & promo rule edits", "See which checkout and billing tests depend on a modified fee constant before merging to staging.", "Demonstrated on synthetic_repo (pricing & restaurants)"),
        (6.95, 1.65, "02", "Shared library & hook upgrades", "Spot downstream consumer breakages when a core helper alters its return type or warning behavior.", "Verified on real pluggy (f75132c) & click (af64958)"),
        (0.78, 4.42, "03", "Fast-pathing safe refactors", "Confirm docstring, comment, or local variable cleanups carry minimal execution risk without guessing.", "Tested via delivery-safe-refactor & unit suite"),
        (6.95, 4.42, "04", "Traceable release sign-off", "Give release leads a line-cited audit record of which tests were flagged, approved, and run.", "Implemented in 9-stage FastAPI + UI workflow"),
    ]
    for cx, cy, num, ctitle, cbody, cstatus in cases:
        txt(s8, cx, cy, 0.6, 0.35, num, font=FONT_HEAD, size=18, color=EUCALYPTUS, bold=True)
        txt(s8, cx + 0.55, cy + 0.02, 5.0, 0.35, ctitle, font=FONT_HEAD, size=14, bold=True)
        txt(s8, cx + 0.55, cy + 0.45, 5.0, 1.1, cbody, font=FONT_BODY, size=11, color=CHARCOAL)
        txt(s8, cx + 0.55, cy + 1.65, 5.0, 0.3, cstatus, font=FONT_BODY, size=9.5, color=MUTED, italic=True)

    # ---------------------------------------------------------
    # SLIDE 9: Proposed Planto.ai + HP Z Deployment (CTO Architecture Brief)
    # ---------------------------------------------------------
    s9 = prs.slides.add_slide(blank)
    set_bg(s9)
    slide_chrome(
        s9,
        "How Planto.ai + HP Z workstations fit as an on-prem deployment path",
        "No live Planto.ai or HP Z integration exists today; below we separate documented specs from required build work.",
        9,
        "Public specs: planto.ai & hp.com  |  Sizing & integration: proposed / assumed",
    )

    # Top simple 3-step horizontal flow
    flow = [
        (0.78, "Developer PR / Diff", "Private Git repo inside corporate VPC", POWDER),
        (4.85, "PlantoOS Governance (Proposed)", "6-layer policy checks, TTL memory, DAG lineage", SAGE),
        (8.92, "HP Z Local Node (Proposed)", "AST tracer, sandbox pytest, optional local LLM", EUCALYPTUS),
    ]
    for fx, ft, fd, fcol in flow:
        rect(s9, fx, 1.52, 3.62, 0.85, fill_color=PORCELAIN, line_color=HAIRLINE)
        rect(s9, fx, 1.52, 0.08, 0.85, fill_color=fcol)
        txt(s9, fx + 0.2, 1.60, 3.3, 0.28, ft, font=FONT_BODY, size=11, bold=True)
        txt(s9, fx + 0.2, 1.92, 3.3, 0.38, fd, font=FONT_BODY, size=9.8, color=MUTED)
    txt(s9, 4.46, 1.78, 0.35, 0.3, "→", font=FONT_BODY, size=16, color=MUTED, align=PP_ALIGN.CENTER)
    txt(s9, 8.53, 1.78, 0.35, 0.3, "→", font=FONT_BODY, size=16, color=MUTED, align=PP_ALIGN.CENTER)

    add_table(
        s9,
        0.78,
        2.62,
        11.77,
        4.15,
        ["Category", "Status", "Details & Hardware Sizing Math"],
        [
            ["Planto.ai (PlantoOS + Medhara)", "Publicly documented", "Unified agent orchestration, typed persistent memory with TTL, 6-layer policy stack, replayable DAG lineage, local/edge support."],
            ["HP Z6 G5 / Z8 Fury G5", "Publicly documented", "Z6 G5: up to 3x RTX 6000 Ada (144 GB ECC VRAM), 1 TB DDR5, 36c Xeon. Z8 Fury G5: up to 4x RTX 6000 Ada (192 GB VRAM), 2 TB DDR5, 56-60c Xeon."],
            ["Integration build required", "Not built (Gap)", "Custom PlantoOS tool hooks around TraceOrchestrator, local vLLM/llama.cpp server for explanations, Docker sandboxes, Git webhooks, SSO."],
            ["Local model sizing math", "Assumed / Estimated", "7B-14B Q4_K_M (~6-10 GB + KV cache) fits on 1x 48 GB RTX 6000 Ada for 4-8 concurrent users; 70B INT4 (~40 GB weights) + higher concurrency needs 2-4 GPUs."],
        ],
        [2.4, 1.85, 7.52],
        font_size=9.8,
        header_bg=POWDER,
    )

    # ---------------------------------------------------------
    # SLIDE 10: Safety Controls & Honest Gaps
    # ---------------------------------------------------------
    s10 = prs.slides.add_slide(blank)
    set_bg(s10)
    slide_chrome(
        s10,
        "What protects us today—and what is still missing for production",
        "Core input, secret, and execution guardrails are tested; container isolation and authentication remain future work.",
        10,
        "Security controls verified in tests/test_security_and_diff.py & test_sandbox_and_orchestrator.py",
    )

    add_table(
        s10,
        0.78,
        1.55,
        11.77,
        5.05,
        ["Area", "Working & tested today", "What we still need before production"],
        [
            ["Human Sign-Off", "Pauses at APPROVE; rejected runs lock permanently with zero execution.", "Add multi-reviewer quorum and GitHub PR check-run status hooks."],
            ["Sandbox Isolation", "Runs in temp folders from git archive with shell=False and 15-30s timeout.", "Wrap pytest inside Docker or gVisor containers to isolate OS privileges."],
            ["Input & Command Safety", "Regex allowlist on test nodeids (<=50 tests) and root path containment.", "Expand beyond tests/ and testing/ conventions if multi-language grows."],
            ["Secrets & Prompt Defense", "Masks API keys/JWTs in diffs, strips secret env vars, flags injection comments.", "Add enterprise SSO/RBAC authentication on FastAPI endpoints."],
            ["Code Visibility", "Python AST + pytest-cov per-test fusion + SHAP explainability.", "Expand beyond Python-only AST & static-preview Vercel."],
            ["Test & Demo Proof", "24/24 backend & 31/31 demo tests pass; P5 remediation verified.", "Live Ollama/OpenAI daemon optional; fallback active offline."],
        ],
        [2.15, 4.85, 4.77],
        font_size=10.2,
        header_bg=SAGE,
    )

    # ---------------------------------------------------------
    # SLIDE 11: 6-Week Shadow Pilot & Stop Conditions
    # ---------------------------------------------------------
    s11 = prs.slides.add_slide(blank)
    set_bg(s11)
    slide_chrome(
        s11,
        "Proposed 6-week shadow pilot on two or three Python services",
        "Validate recall and time savings silently alongside existing CI before trusting selective test runs.",
        11,
        "All timelines, recall thresholds, and compute savings below are proposed pilot targets (not measured)",
    )

    # Clean 3-phase bar
    bars = [
        (0.78, 3.78, "Weeks 1–2 · Watch Silently", "Log AST predictions vs. real CI results; capture per-test coverage", POWDER),
        (4.76, 3.78, "Weeks 3–4 · Assist Reviewers", "Show impact graphs & line citations on PRs while full CI still runs", SAGE),
        (8.74, 3.81, "Weeks 5–6 · Re-Check ML", "Re-run Decision Gate once >=100 confirmed failures are recorded", EUCALYPTUS),
    ]
    for bx, bw, bt, bd, bcol in bars:
        rect(s11, bx, 1.58, bw, 0.92, fill_color=bcol)
        txt(s11, bx + 0.16, 1.66, bw - 0.3, 0.28, bt, font=FONT_BODY, size=11, bold=True)
        txt(s11, bx + 0.16, 1.98, bw - 0.3, 0.44, bd, font=FONT_BODY, size=9.6)

    txt(s11, 0.78, 2.75, 5.6, 0.30, "What success looks like (Proposed targets)", font=FONT_HEAD, size=13.5, bold=True)
    paras(
        s11,
        0.78,
        3.12,
        5.6,
        2.75,
        [
            ("Catch >=90% of regressions:", "Flagged tests catch at least 9 of 10 failing PRs caught by full CI."),
            ("Save >=40% test volume:", "Measured as 1 - (approved tests run / total suite tests) across shadow PRs."),
            ("Under 10 seconds per PR:", "AST + coverage trace and evidence ready before reviewer opens diff."),
            ("Zero security leaks:", "All sandbox runs isolated with zero unredacted secret findings."),
        ],
        size=10.3,
        space_after=7,
    )

    vline(s11, 6.65, 2.75, 3.05, color=HAIRLINE)

    txt(s11, 6.95, 2.75, 5.6, 0.30, "When we stop the pilot", font=FONT_HEAD, size=13.5, color=RED_INK, bold=True)
    paras(
        s11,
        6.95,
        3.12,
        5.6,
        2.75,
        [
            ("Missed failures exceed 5%:", "If AST+cov triage misses >5% of failing PRs in shadow mode, halt selective skipping."),
            ("Flaky suites above 25%:", "If over a quarter of failures are nondeterministic, fix test stability first."),
            ("Heavy non-Python code:", "Defer services written in Go/JS/Java until multi-language parsers exist."),
        ],
        size=10.3,
        space_after=8,
    )

    rect(s11, 0.78, 5.95, 11.77, 0.92, fill_color=PORCELAIN, line_color=HAIRLINE, line_pt=0.8)
    rect(s11, 0.78, 5.95, 0.08, 0.92, fill_color=EUCALYPTUS)
    txt(
        s11,
        1.02,
        6.03,
        11.3,
        0.25,
        "Illustrative Business Impact (Assumed · 20-engineer pilot squad, ~300 PRs/month)",
        font=FONT_BODY,
        size=10.2,
        bold=True,
        color=CHARCOAL,
    )
    txt(
        s11,
        1.02,
        6.32,
        11.3,
        0.48,
        "Hours saved: ~100 eng hrs/mo (~20 min saved/PR on triage & debug)  ·  Cost & IP control: Fixed HP Z workstation CapEx vs. recurring cloud token spend, zero code leaves VPC  ·  Time to ship: >=40% smaller CI test runs cut pre-merge wait cycles.",
        font=FONT_BODY,
        size=9.6,
        color=MUTED,
    )

    # ---------------------------------------------------------
    # SLIDE 12: Closing Recommendation (Dark Charcoal Bookend)
    # ---------------------------------------------------------
    s12 = prs.slides.add_slide(blank)
    set_bg(s12, CHARCOAL)
    txt(s12, 0.85, 0.65, 9.0, 0.28, "EXECUTIVE RECOMMENDATION", font=FONT_MONO, size=9.5, color=EUCALYPTUS, bold=True)
    txt(
        s12,
        0.85,
        1.05,
        11.6,
        1.25,
        "Start in shadow mode with the AST graph.\nEarn machine learning with real failure data.",
        font=FONT_HEAD,
        size=28,
        color=IVORY,
        bold=True,
    )
    hline(s12, 0.85, 2.55, 11.6, color=LIGHT_RULE)
    txt(
        s12,
        0.85,
        2.78,
        11.2,
        0.75,
        "The deterministic dependency graph, line-cited evidence, and human-approved sandbox already deliver practical value on real Python repositories. Supervised ML should stay off the critical path until shadow runs gather >=100 real failures and per-test runtime coverage.",
        font=FONT_BODY,
        size=12.5,
        color=SAGE,
    )

    steps = [
        ("01", "Run shadow pilot", "Deploy AST + pytest-cov + SHAP triage across 2-3 pilot services in CI."),
        ("02", "Grow the failure set", "Log >=100 real attributed failures across 10+ repos before promoting ML."),
        ("03", "Containerize & auth", "Wrap sandbox execution in Docker/gVisor and add enterprise SSO/RBAC."),
        ("04", "Trial PlantoOS + HP Z", "Test policy hooks and a local 7B-14B model once shadow recall >=90%."),
    ]
    for i, (num, st, sd) in enumerate(steps):
        x = 0.85 + i * 2.98
        txt(s12, x, 4.0, 2.7, 0.4, num, font=FONT_HEAD, size=22, color=EUCALYPTUS, bold=True)
        hline(s12, x, 4.48, 2.65, color=LIGHT_RULE)
        txt(s12, x, 4.65, 2.7, 0.35, st, font=FONT_HEAD, size=13, color=IVORY, bold=True)
        txt(s12, x, 5.10, 2.7, 1.4, sd, font=FONT_BODY, size=10.5, color=PORCELAIN)

    txt(s12, 0.85, 7.05, 11.6, 0.25, "SWIGGY TRACE  ·  12 / 12  ·  December 2026", font=FONT_BODY, size=8.5, color=EUCALYPTUS)

    pptx_path = DELIV / "SWIGGY_TRACE_CEO_Deck.pptx"
    speaker_notes = [
        "Slide 1: Open plainly—SWIGGY TRACE helps engineers see what a code change will break before merging. Be upfront that the food-delivery microservices are synthetic, while empirical validation comes from 77 real commits across 3 public Python repositories.",
        "Slide 2: Contrast the two bad options teams face today: file-only heuristics missed 14 of 24 real regressions, while running all 2,597 tests in click slows iteration and raw pass/fail logs give no code links.",
        "Slide 3: Walk through the synthetic restaurants-surge-threshold example: changing one threshold ripples into delivery ETAs, pricing surge fees, and order checkout, catching a real AssertionError in the sandbox while leaving payments and notifications untouched.",
        "Slide 4: Walk through the three phases. Highlight that everything before Stage 7 APPROVE is read-only—no tests run until a human reviews the evidence and approves the subset.",
        "Slide 5: Explain why the architecture keeps deterministic AST evidence separate from experimental ML and isolates test execution inside temporary git-archive sandboxes.",
        "Slide 6: Point to the live screenshots from pytest-dev/pluggy commit f75132c: 14 tests flagged with exact line citations, and 7 real regressions caught in 3.76 seconds.",
        "Slide 7: Be candid about what testing on real code taught us. Synthetic edits inflated Random Forest PR-AUC to 0.585, but on real commits (0.191% failure rate) cross-repo ML missed all 24 failures while the AST graph caught 11 of 24. That is why we kept ML experimental.",
        "Slide 8: Highlight four concrete engineering workflows supported today, noting which were verified on real OSS commits vs. the synthetic demo.",
        "Slide 9: Walk through how Planto.ai (PlantoOS + Medhara) and HP Z6/Z8 Fury workstations could host this on-prem, clearly separating public vendor specs from proposed integration, missing engineering work, and VRAM sizing math.",
        "Slide 10: Summarize tested security guardrails alongside the production gaps (Docker/gVisor containers, SSO/RBAC, dynamic coverage, non-Python languages).",
        "Slide 11: Propose a low-risk 6-week shadow pilot on 2-3 Python services with clear success metrics and hard stop conditions.",
        "Slide 12: Close with a clear ask: approve the shadow pilot using the deterministic AST core now, collect coverage and >=100 real failures, and earn supervised ML with real data.",
    ]
    for slide, note_text in zip(prs.slides, speaker_notes):
        slide.notes_slide.notes_text_frame.text = note_text

    prs.save(pptx_path)
    print(f"Saved human-crafted deck: {pptx_path}")
    return pptx_path


if __name__ == "__main__":
    build_deck()
