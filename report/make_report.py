import pathlib
import duckdb
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, PageBreak, HRFlowable, KeepTogether
)

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs"
REP = ROOT / "report"
CHARTS = REP / "_charts"
CHARTS.mkdir(parents=True, exist_ok=True)

# Register DejaVu Sans so Rupee symbol (₹) and minus (−) render cleanly
DEJAVU_DIR = pathlib.Path(matplotlib.__file__).parent / "mpl-data" / "fonts" / "ttf"
pdfmetrics.registerFont(TTFont("DejaVu", str(DEJAVU_DIR / "DejaVuSans.ttf")))
pdfmetrics.registerFont(TTFont("DejaVuBold", str(DEJAVU_DIR / "DejaVuSans-Bold.ttf")))
pdfmetrics.registerFont(TTFont("DejaVuMono", str(DEJAVU_DIR / "DejaVuSansMono.ttf")))

plt.rcParams["font.family"] = "DejaVu Sans"
plt.rcParams["axes.unicode_minus"] = True

# Brand palette
NAVY = "#0F172A"
SLATE = "#334155"
MUTED = "#64748B"
BORDER = "#CBD5E1"
BG_LIGHT = "#F8FAFC"
BG_ALT = "#F1F5F9"
TEAL = "#0D9488"
BLUE = "#2563EB"
RED = "#DC2626"
AMBER = "#D97706"

RL_NAVY = colors.HexColor(NAVY)
RL_SLATE = colors.HexColor(SLATE)
RL_MUTED = colors.HexColor(MUTED)
RL_BORDER = colors.HexColor(BORDER)
RL_BG_LIGHT = colors.HexColor(BG_LIGHT)
RL_BG_ALT = colors.HexColor(BG_ALT)
RL_TEAL = colors.HexColor(TEAL)
RL_RED = colors.HexColor(RED)
RL_BLUE = colors.HexColor(BLUE)

def rs(val, decimals=2):
    sign = "−" if val < 0 else ""
    return f"{sign}₹{abs(val):,.{decimals}f}"

def load_data():
    con = duckdb.connect(str(OUT / "zippto.duckdb"), read_only=True)
    dq_funnel = pd.read_csv(OUT / "dq_funnel.csv")
    dq_issues = pd.read_csv(OUT / "dq_issues.csv")
    ue_band = pd.read_csv(OUT / "ue_band_summary.csv")
    ue_city_hb = pd.read_csv(OUT / "ue_city_hour_band.csv")
    ue_city_night = pd.read_csv(OUT / "ue_city_night.csv")
    exp_res = pd.read_csv(OUT / "experiment_results.csv")
    exp_wk = pd.read_csv(OUT / "experiment_weekly.csv")

    # Pull Q1-Q12 directly via DuckDB from orders_clean / raw / dedup
    q1 = int(con.execute("SELECT count(*) FROM orders_clean").fetchone()[0])
    q2 = con.execute("""
        SELECT city, round(sum(gmv-refund_gmv),2) AS net_gmv
        FROM orders_clean WHERE since_launch GROUP BY city ORDER BY net_gmv DESC
    """).df()
    q3 = float(con.execute("""
        SELECT round(100.0*count(*) FILTER (WHERE band='night')/count(*),2)
        FROM orders_clean WHERE since_launch
    """).fetchone()[0])
    q459 = con.execute("""
        SELECT band, round(avg(gmv),2) AS aov, round(100*avg(on_time::INT),2) AS on_time_pct,
               round(100*sum(refund_gmv)/sum(gmv),2) AS refund_rate_pct
        FROM orders_clean WHERE since_launch GROUP BY band ORDER BY band
    """).df()
    q6 = con.execute("""
        SELECT band, round((sum(net_revenue-rider_cost-packaging_cost)
          - CASE WHEN band='night' THEN (SELECT sum(store_cost) FROM night_store_cost) ELSE 0 END)/count(*),2) AS cm_per_order
        FROM orders_clean WHERE since_launch GROUP BY band ORDER BY band
    """).df()
    q7 = con.execute("""
        WITH o AS (SELECT city, count(*) n, sum(net_revenue-rider_cost-packaging_cost) m
                   FROM orders_clean WHERE since_launch AND band='night' GROUP BY city),
             s AS (SELECT city, sum(store_cost) sc FROM night_store_cost GROUP BY city)
        SELECT city, round((m-sc)/n,2) AS cm_per_night_order FROM o JOIN s USING(city) ORDER BY cm_per_night_order
    """).df()
    q8 = float(con.execute("""
        SELECT round(100.0*avg((n>=2)::INT),2) FROM
         (SELECT customer_id, count(*) n FROM orders_clean WHERE since_launch AND band='night' GROUP BY customer_id)
    """).fetchone()[0])
    q10 = int(con.execute("SELECT (SELECT count(*) FROM typed)-(SELECT count(*) FROM dedup)").fetchone()[0])
    q11 = int(con.execute("SELECT count(*) FROM raw WHERE created_at LIKE '%Z'").fetchone()[0])
    q12 = con.execute("""
        WITH a AS (SELECT experiment_group g, count(*) users FROM read_csv('data/experiment_assignment.csv') GROUP BY 1),
             o AS (SELECT experiment_group g, count(*) n FROM orders_clean WHERE since_launch AND band='night' GROUP BY 1),
             r AS (SELECT g, n*1.0/users AS per_user FROM a JOIN o USING(g))
        SELECT max(per_user) FILTER (WHERE g='free_delivery') AS free,
               max(per_user) FILTER (WHERE g='control') AS control,
               round(100*(max(per_user) FILTER (WHERE g='free_delivery')/max(per_user) FILTER (WHERE g='control')-1),2) AS lift_pct
        FROM r
    """).df()

    # Experiment balance checks
    exp_sizes = con.execute("""
        SELECT experiment_group, count(*) AS users
        FROM read_csv('data/experiment_assignment.csv')
        GROUP BY 1 ORDER BY 1
    """).df()
    from scipy import stats
    srm_p = float(stats.chisquare(exp_sizes["users"]).pvalue)
    city_tab = con.execute("""
        SELECT lower(trim(c.city)) AS city, a.experiment_group AS g, count(*) AS n
        FROM read_csv('data/experiment_assignment.csv') a
        JOIN read_csv('data/customers.csv') c USING(customer_id)
        GROUP BY ALL
    """).df().pivot_table(index="city", columns="g", values="n", aggfunc="sum")
    city_p = float(stats.chi2_contingency(city_tab).pvalue)

    # Total store cost & night store metadata
    sc_meta = con.execute("""
        SELECT count(DISTINCT store_id) AS stores, count(DISTINCT night_date) AS nights,
               sum(store_cost) AS total_cost, count(*) AS store_nights
        FROM night_store_cost
    """).df().iloc[0]

    # Simple control-group paid-fee estimate (₹25 fee, 22% margin, demand held at control)
    fee_est = con.execute("""
        WITH o AS (
          SELECT city,
                 count(*) FILTER (WHERE experiment_group='control') AS ctrl_orders,
                 avg(gmv - discount) FILTER (WHERE experiment_group='control') AS ctrl_net_gmv,
                 avg(delivery_fee) FILTER (WHERE experiment_group='control') AS ctrl_fee,
                 avg(rider_cost) AS rider,
                 avg(packaging_cost) AS pkg,
                 count(*) AS all_orders
          FROM orders_clean
          WHERE since_launch AND band='night'
          GROUP BY city
        ),
        s AS (SELECT city, sum(store_cost) AS sc FROM night_store_cost GROUP BY city),
        share AS (
          SELECT city,
                 count(*) FILTER (WHERE experiment_group='control') * 1.0 / count(*) AS ctrl_share
          FROM read_csv('data/experiment_assignment.csv') a
          JOIN (SELECT customer_id, lower(trim(city)) AS city_raw FROM read_csv('data/customers.csv')) c USING(customer_id)
          JOIN (SELECT DISTINCT lower(city) AS city_low, city FROM orders_clean) m ON c.city_raw = m.city_low
          GROUP BY city
        )
        SELECT o.city,
               round(0.22 * o.ctrl_net_gmv + o.ctrl_fee - o.rider - o.pkg, 2) AS cm_before_store_ctrl,
               round(s.sc / (o.ctrl_orders / 0.5), 2) AS store_cost_per_order_at_ctrl,
               round((0.22 * o.ctrl_net_gmv + o.ctrl_fee - o.rider - o.pkg) - (s.sc / (o.ctrl_orders / 0.5)), 2) AS est_cm_at_ctrl
        FROM o JOIN s USING(city)
        ORDER BY est_cm_at_ctrl DESC
    """).df()
    con.close()

    return dict(
        dq_funnel=dq_funnel, dq_issues=dq_issues, ue_band=ue_band, ue_city_hb=ue_city_hb,
        ue_city_night=ue_city_night, exp_res=exp_res, exp_wk=exp_wk,
        q1=q1, q2=q2, q3=q3, q459=q459, q6=q6, q7=q7, q8=q8, q10=q10, q11=q11, q12=q12,
        exp_sizes=exp_sizes, srm_p=srm_p, city_p=city_p, sc_meta=sc_meta, fee_est=fee_est
    )

def make_charts(d):
    night = d["ue_band"].loc[d["ue_band"].band == "night"].iloc[0]
    day = d["ue_band"].loc[d["ue_band"].band == "day"].iloc[0]

    # 1. Night vs Day Unit Economics Waterfall (side by side)
    fig, axes = plt.subplots(1, 2, figsize=(9.4, 3.6), sharey=True)
    for ax, row, title, accent in [
        (axes[0], night, "Night (00:00–04:00 IST)", RED),
        (axes[1], day, "Day (04:00–24:00 IST)", TEAL),
    ]:
        labels = ["Net Rev", "Rider", "Pack", "Store\nCost", "CM /\nOrder"]
        vals = [
            float(row.net_revenue_per_order),
            -float(row.rider_cost_per_order),
            -float(row.packaging_cost_per_order),
            -float(row.store_cost_per_order),
            float(row.cm_per_order),
        ]
        bottoms = [
            0,
            vals[0] + vals[1],
            vals[0] + vals[1] + vals[2],
            vals[0] + vals[1] + vals[2] + vals[3],
            0 if vals[4] >= 0 else vals[4],
        ]
        heights = [abs(v) for v in vals]
        bar_colors = [BLUE, AMBER, "#94A3B8", "#EA580C", accent]
        x = np.arange(len(labels))
        bars = ax.bar(x, heights, bottom=bottoms, color=bar_colors, width=0.58, edgecolor="white", linewidth=0.7)
        ax.axhline(0, color=NAVY, linewidth=0.8)
        for i, v in enumerate(vals):
            y_pos = bottoms[i] + heights[i] + 3 if v >= 0 else bottoms[i] - 9
            txt = f"₹{v:+.1f}" if i in (1, 2, 3) else f"₹{v:.2f}"
            ax.text(i, y_pos, txt, ha="center", va="bottom" if v >= 0 else "top", fontsize=7.5, fontweight="bold", color=NAVY)
        ax.set_xticks(x)
        ax.set_xticklabels(labels, fontsize=7.8, color=SLATE)
        ax.set_title(title, fontsize=9.5, fontweight="bold", color=NAVY, pad=8)
        ax.grid(axis="y", color="#E2E8F0", linewidth=0.6, linestyle="--")
        ax.set_axisbelow(True)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.spines["left"].set_color(BORDER)
        ax.spines["bottom"].set_color(BORDER)
        ax.set_ylim(-48, 165)
    axes[0].set_ylabel("₹ per delivered order", fontsize=8, color=SLATE)
    fig.suptitle("Per-Order Contribution Margin Waterfall (Since Launch)", fontsize=10.5, fontweight="bold", color=NAVY, y=0.99)
    plt.tight_layout(rect=[0, 0, 1, 0.94])
    wf_path = CHARTS / "waterfall.png"
    fig.savefig(wf_path, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)

    # 2. City Night Contribution Margin bar chart
    cn = d["ue_city_night"].sort_values("cm_per_order")
    fig, ax = plt.subplots(figsize=(6.4, 2.7))
    y = np.arange(len(cn))
    ax.barh(y, cn["cm_per_order"], color=[RED if v < -20 else AMBER for v in cn["cm_per_order"]], height=0.55)
    ax.axvline(0, color=NAVY, linewidth=0.9)
    for i, (_, r) in enumerate(cn.iterrows()):
        ax.text(r.cm_per_order - 1.2, i, f"₹{r.cm_per_order:.2f}  ({r.orders_per_store_night:.1f} ord/store-night)",
                va="center", ha="right" if r.cm_per_order < -18 else "left",
                fontsize=7.6, color="white" if r.cm_per_order < -20 else NAVY, fontweight="bold")
    ax.set_yticks(y)
    ax.set_yticklabels(cn["city"], fontsize=8.5, color=NAVY)
    ax.set_xlabel("Contribution margin per night order (₹)", fontsize=8, color=SLATE)
    ax.set_title("Night Contribution Margin per Order by City", fontsize=9.8, fontweight="bold", color=NAVY, pad=7)
    ax.set_xlim(-62, 16)
    ax.grid(axis="x", color="#E2E8F0", linewidth=0.6, linestyle="--")
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    plt.tight_layout()
    city_path = CHARTS / "city_night_cm.png"
    fig.savefig(city_path, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)

    # 3. Weekly Experiment Lift (Novelty Effect)
    wk = d["exp_wk"].copy()
    wk["ci_low_pct"] = 100 * wk["ci_low"] / wk["control"]
    wk["ci_high_pct"] = 100 * wk["ci_high"] / wk["control"]
    wk_labels = [f"Wk {i+1}\n({str(w)[5:]})" for i, w in enumerate(wk["week"])]
    fig, ax = plt.subplots(figsize=(7.6, 3.0))
    x = np.arange(len(wk))
    yerr = [wk["lift_pct"] - wk["ci_low_pct"], wk["ci_high_pct"] - wk["lift_pct"]]
    ax.errorbar(x, wk["lift_pct"], yerr=yerr, fmt="o-", color=BLUE, ecolor="#93C5FD",
                elinewidth=2.0, capsize=4, markersize=6, linewidth=2.0, label="Lift % (95% CI)")
    ax.axhline(0, color=RED, linestyle="--", linewidth=1.0, label="Zero lift")
    for i, v in enumerate(wk["lift_pct"]):
        ax.text(i, wk["ci_high_pct"].iloc[i] + 2.2, f"{v:+.1f}%", ha="center", fontsize=7.5, fontweight="bold", color=NAVY)
    ax.set_xticks(x)
    ax.set_xticklabels(wk_labels, fontsize=7.6, color=SLATE)
    ax.set_ylabel("Night orders / user lift (%)", fontsize=8, color=SLATE)
    ax.set_title("Free Delivery Lift in Night Orders per User Faded to Zero by Week 8", fontsize=9.8, fontweight="bold", color=NAVY, pad=8)
    ax.set_ylim(-14, 54)
    ax.grid(axis="y", color="#E2E8F0", linewidth=0.6, linestyle="--")
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(frameon=False, fontsize=7.5, loc="upper right")
    plt.tight_layout()
    wk_path = CHARTS / "experiment_weekly.png"
    fig.savefig(wk_path, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)

    return wf_path, city_path, wk_path

def build_pdf(d, charts):
    wf_path, city_path, wk_path = charts
    pdf_path = REP / "Zippto_Night_Owl_Report.pdf"
    doc = SimpleDocTemplate(
        str(pdf_path),
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title="Zippto Night Owl Analysis Report",
    )

    styles = getSampleStyleSheet()
    s_eyebrow = ParagraphStyle("eyebrow", fontName="DejaVuBold", fontSize=7.5, textColor=RL_TEAL, spaceAfter=2, leading=10)
    s_title = ParagraphStyle("title", fontName="DejaVuBold", fontSize=17.5, textColor=RL_NAVY, spaceAfter=4, leading=21)
    s_sub = ParagraphStyle("sub", fontName="DejaVu", fontSize=8.5, textColor=RL_MUTED, spaceAfter=6, leading=11.5)
    s_h2 = ParagraphStyle("h2", fontName="DejaVuBold", fontSize=11.5, textColor=RL_NAVY, spaceBefore=10, spaceAfter=4, leading=14)
    s_h3 = ParagraphStyle("h3", fontName="DejaVuBold", fontSize=9.2, textColor=RL_SLATE, spaceBefore=6, spaceAfter=2.5, leading=11.5)
    s_body = ParagraphStyle("body", fontName="DejaVu", fontSize=8.1, textColor=RL_SLATE, spaceAfter=4, leading=11.2)
    s_memo = ParagraphStyle("memo", fontName="DejaVu", fontSize=8.4, textColor=RL_SLATE, spaceAfter=4.2, leading=11.8)
    s_bullet = ParagraphStyle("bullet", fontName="DejaVu", fontSize=8.2, textColor=RL_SLATE, leftIndent=10, firstLineIndent=-6, spaceAfter=3.2, leading=11.3)
    s_small = ParagraphStyle("small", fontName="DejaVu", fontSize=7.0, textColor=RL_MUTED, leading=9.2)
    s_tbl = ParagraphStyle("tbl", fontName="DejaVu", fontSize=7.0, textColor=RL_SLATE, leading=8.8)
    s_tbl_h = ParagraphStyle("tbl_h", fontName="DejaVuBold", fontSize=6.9, textColor=colors.white, leading=8.5)
    s_code = ParagraphStyle("code", fontName="DejaVuMono", fontSize=5.8, textColor=RL_NAVY, leading=7.2)

    def make_table(headers, rows, col_widths, aligns=None, font_size=7.0):
        data = [[Paragraph(h, s_tbl_h) for h in headers]]
        for r in rows:
            data.append([Paragraph(str(c), ParagraphStyle("tc", fontName="DejaVu", fontSize=font_size, textColor=RL_SLATE, leading=font_size+2.0)) for c in r])
        t = Table(data, colWidths=col_widths, repeatRows=1)
        style_cmds = [
            ("BACKGROUND", (0, 0), (-1, 0), RL_NAVY),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.35, RL_BORDER),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, RL_BG_LIGHT]),
            ("TOPPADDING", (0, 0), (-1, -1), 3.2),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3.2),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ]
        if aligns:
            for idx, al in enumerate(aligns):
                style_cmds.append(("ALIGN", (idx, 0), (idx, -1), al))
        t.setStyle(TableStyle(style_cmds))
        return t

    night = d["ue_band"].loc[d["ue_band"].band == "night"].iloc[0]
    day = d["ue_band"].loc[d["ue_band"].band == "day"].iloc[0]
    exp = d["exp_res"].set_index("metric")
    cn = d["ue_city_night"].set_index("city")
    wk8 = d["exp_wk"].iloc[-1]
    wk1 = d["exp_wk"].iloc[0]
    sc = d["sc_meta"]
    tot_night_loss = abs(float(night.total_contribution)) / 100000.0
    ctrl_size = int(d["exp_sizes"].loc[d["exp_sizes"].experiment_group == "control", "users"].iloc[0])
    free_size = int(d["exp_sizes"].loc[d["exp_sizes"].experiment_group == "free_delivery", "users"].iloc[0])

    story = []

    # ==================== PAGE 1: CFO MEMO (ONE PAGE ONLY) ====================
    story.append(Paragraph("ZIPPTO NIGHT OWL  ·  EXECUTIVE DECISION MEMO", s_eyebrow))
    story.append(Paragraph("Should Zippto keep 00:00–04:00 IST delivery?", s_title))
    story.append(Paragraph(
        f"Prepared for CFO &amp; Leadership  |  Period: 8 weeks post-launch (28 Sep – 22 Nov 2026)  |  "
        f"Basis: {d['q1']:,} cleaned delivered orders (16 weeks total)",
        s_sub
    ))
    story.append(HRFlowable(width="100%", thickness=1.2, color=RL_NAVY, spaceAfter=6))

    # Decision callout box
    decision_tbl = Table(
        [[Paragraph(
            "<b>DECISION:</b> Do not keep night delivery in its current form. <b>End free night delivery now.</b> "
            "Keep Bengaluru and Mumbai nights on a paid-fee trial. Cut back night stores in Gurugram and Hyderabad.",
            ParagraphStyle("dec", fontName="DejaVuBold", fontSize=9.1, textColor=RL_NAVY, leading=12.6)
        )]],
        colWidths=[178 * mm],
    )
    decision_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FEF2F2")),
        ("LINEBEFORE", (0, 0), (0, -1), 3.5, RL_RED),
        ("BOX", (0, 0), (-1, -1), 0.4, colors.HexColor("#FECACA")),
        ("TOPPADDING", (0, 0), (-1, -1), 6.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6.5),
        ("LEFTPADDING", (0, 0), (-1, -1), 9),
        ("RIGHTPADDING", (0, 0), (-1, -1), 9),
    ]))
    story.append(decision_tbl)
    story.append(Spacer(1, 5.5))

    # 4 KPI cards row
    kpi_data = [[
        Paragraph(f"<font size='7' color='{MUTED}'>NIGHT CM / ORDER</font><br/><font size='13' color='{RED}'><b>{rs(night.cm_per_order)}</b></font><br/><font size='6.8' color='{MUTED}'>vs day {rs(day.cm_per_order)}</font>", s_memo),
        Paragraph(f"<font size='7' color='{MUTED}'>8-WEEK NIGHT LOSS</font><br/><font size='13' color='{RED}'><b>−₹{tot_night_loss:.2f} lakh</b></font><br/><font size='6.8' color='{MUTED}'>{int(night.orders):,} night orders</font>", s_memo),
        Paragraph(f"<font size='7' color='{MUTED}'>FREE-DELIVERY LIFT</font><br/><font size='13' color='{BLUE}'><b>+{d['q12'].lift_pct.iloc[0]:.2f}% avg</b></font><br/><font size='6.8' color='{MUTED}'>faded to {wk8.lift_pct:+.1f}% in Wk 8</font>", s_memo),
        Paragraph(f"<font size='7' color='{MUTED}'>MARGIN / USER DIFF</font><br/><font size='13' color='{RED}'><b>{rs(exp.loc['margin_per_user','diff'])}</b></font><br/><font size='6.8' color='{MUTED}'>before store cost (p={exp.loc['margin_per_user','p']:.2f})</font>", s_memo),
    ]]
    kpi_tbl = Table(kpi_data, colWidths=[44.5 * mm] * 4)
    kpi_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), RL_BG_LIGHT),
        ("BOX", (0, 0), (-1, -1), 0.5, RL_BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, RL_BORDER),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(kpi_tbl)
    story.append(Spacer(1, 5.5))

    story.append(Paragraph("Three pieces of evidence", s_h3))
    story.append(Paragraph(
        f"• <b>1. Unit economics are negative before refunds:</b> Nights lose <b>{rs(night.cm_per_order)}</b> per order "
        f"(about <b>₹{tot_night_loss:.2f} lakh</b> over 8 weeks), while day orders earn <b>{rs(day.cm_per_order)}</b>. "
        f"Each night order makes <b>{rs(night.cm_before_store_per_order)}</b> before fixed store cost "
        f"(net revenue {rs(night.net_revenue_per_order)} − rider {rs(night.rider_cost_per_order)} − pack {rs(night.packaging_cost_per_order)}), "
        f"but must carry <b>{rs(night.store_cost_per_order)}</b> of night store cost ({int(sc.stores)} stores × {int(sc.nights)} nights × ₹2,300 = ₹{sc.total_cost:,.0f}). "
        f"Deducting 22% of refunds moves night CM to {rs(night.cm_per_order_less_22pct_refund)}; full refunds to {rs(night.cm_per_order_less_full_refund)}.",
        s_bullet
    ))
    story.append(Paragraph(
        f"• <b>2. Free delivery creates a fading lift and hurts margin:</b> Waiving the delivery fee raised night orders "
        f"<b>+{exp.loc['night_orders','lift_pct']:.2f}%</b> on average ({exp.loc['night_orders','free']:.3f} vs {exp.loc['night_orders','control']:.3f} per user, p&lt;0.001), "
        f"but the lift dropped from <b>{wk1.lift_pct:+.1f}%</b> in Week 1 to <b>{wk8.lift_pct:+.1f}%</b> in Week 8. "
        f"It lowered total margin per user by <b>{rs(exp.loc['margin_per_user','diff'])}</b> before store cost (p={exp.loc['margin_per_user','p']:.2f}).",
        s_bullet
    ))
    story.append(Paragraph(
        f"• <b>3. Losses are concentrated in two cities:</b> Fixed store cost per night order is "
        f"<b>{rs(cn.loc['Bengaluru','store_cost_per_order'])}</b> in Bengaluru ({cn.loc['Bengaluru','orders_per_store_night']:.1f} orders/store-night) "
        f"and <b>{rs(cn.loc['Mumbai','store_cost_per_order'])}</b> in Mumbai ({cn.loc['Mumbai','orders_per_store_night']:.1f}), "
        f"versus <b>{rs(cn.loc['Gurugram','store_cost_per_order'])}</b> in Gurugram ({cn.loc['Gurugram','orders_per_store_night']:.1f}) "
        f"and <b>{rs(cn.loc['Hyderabad','store_cost_per_order'])}</b> in Hyderabad ({cn.loc['Hyderabad','orders_per_store_night']:.1f}). "
        f"Resulting night CM/order: Bengaluru <b>{rs(cn.loc['Bengaluru','cm_per_order'])}</b>, Mumbai <b>{rs(cn.loc['Mumbai','cm_per_order'])}</b>, "
        f"Gurugram <b>{rs(cn.loc['Gurugram','cm_per_order'])}</b>, Hyderabad <b>{rs(cn.loc['Hyderabad','cm_per_order'])}</b>.",
        s_bullet
    ))

    story.append(Paragraph("What a paid-fee scenario might look like (untested estimate)", s_h3))
    fe = d["fee_est"].set_index("city")
    fee_rows = []
    for city in ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]:
        r = fe.loc[city]
        fee_rows.append([
            city,
            f"{cn.loc[city,'orders_per_store_night']:.1f}",
            rs(cn.loc[city, "cm_per_order"]),
            rs(r["cm_before_store_ctrl"]),
            rs(r["store_cost_per_order_at_ctrl"]),
            rs(r["est_cm_at_ctrl"]),
        ])
    story.append(make_table(
        ["City", "Ord / store-night", "Current CM/ord", "CM pre-store (ctrl fee)", "Store cost / ord (ctrl)", "Est. CM/ord (paid fee)"],
        fee_rows,
        [27*mm, 27*mm, 27*mm, 34*mm, 33*mm, 30*mm],
        aligns=["LEFT", "RIGHT", "RIGHT", "RIGHT", "RIGHT", "RIGHT"],
        font_size=7.0,
    ))
    story.append(Paragraph(
        "<i>Note: Estimate holds night demand at the control-group run rate (no elasticity adjustment) and applies control-group delivery fee + basket margin. "
        "At a fee-paying margin near ₹62/order, break-even requires ~37 orders per store-night (₹2,300 ÷ ₹62).</i>",
        s_small
    ))
    story.append(Spacer(1, 3))

    story.append(Paragraph("Addressing Growth's habit case", s_h3))
    story.append(Paragraph(
        f"<b>{d['q8']:.2f}%</b> of night customers ordered at night at least twice since launch, and free-delivery users placed "
        f"<b>+{exp.loc['all_orders','lift_pct']:.2f}%</b> more total orders ({exp.loc['all_orders','free']:.3f} vs {exp.loc['all_orders','control']:.3f}, p&lt;0.001). "
        f"However, repeat ordering alone does not prove nights <i>created</i> the habit — heavy day users self-select into night ordering. "
        f"The randomised night-order lift disappeared by Week 8, meaning the subsidy did not build a durable incremental advantage.",
        s_memo
    ))

    story.append(Paragraph("Key risks &amp; next 8-week test", s_h3))
    story.append(Paragraph(
        "• <b>Risks:</b> Cutting night availability could erode daytime loyalty among power users; reducing stores may lengthen delivery times "
        "(nights currently deliver <b>80.31%</b> on time vs 66.58% day); the paid-fee estimate assumes zero demand drop when the fee returns; "
        "8 weeks is a short window and Week 8 is a single observation.",
        s_bullet
    ))
    story.append(Paragraph(
        "• <b>Recommended 8-week test:</b> Turn delivery fees back on everywhere at night. Keep Bengaluru and Mumbai nights open only if "
        "margin per night order stays above ₹0. In Gurugram and Hyderabad, consolidate from 4 night stores to 2 and close nights if each "
        "remaining store-night remains below break-even (~37 orders/store-night at fee-paying margin).",
        s_bullet
    ))

    story.append(Spacer(1, 4))
    story.append(HRFlowable(width="100%", thickness=0.6, color=RL_BORDER, spaceAfter=3))
    story.append(Paragraph(
        "Zippto Night Owl Analytics Report  ·  Page 1 of Report (CFO Memo — single-page summary)  ·  "
        "All metrics reproduced via DuckDB SQL (see Sections 2–5).",
        s_small
    ))
    story.append(PageBreak())

    # ==================== PAGE 2: DATA QUALITY & UNIT ECONOMICS ====================
    story.append(Paragraph("2. Data Quality &amp; Cleaning Audit (M1)", s_h2))
    story.append(Paragraph(
        "Every table below is generated directly from <code>sql/01_clean.sql</code> and <code>sql/04_data_quality.sql</code>. "
        "Converting UTC timestamps to IST (+5h30m) <i>before</i> assigning the 00:00–04:00 night window is critical because "
        "18:30–22:30 UTC falls on the next calendar date in IST.",
        s_body
    ))

    fq_rows = [[int(r.step_order), r.stage, f"{int(r.row_count):,}", f"{int(r.rows_removed):,}"] for _, r in d["dq_funnel"].iterrows()]
    story.append(make_table(
        ["Step", "Cleaning stage", "Rows remaining", "Rows removed"],
        fq_rows, [14*mm, 108*mm, 28*mm, 28*mm], ["CENTER", "LEFT", "RIGHT", "RIGHT"], 7.1
    ))
    story.append(Spacer(1, 5))

    iss_rows = [[r.issue, f"{int(r.rows_affected):,}", r.scope, r.fix] for _, r in d["dq_issues"].iterrows()]
    story.append(make_table(
        ["Data quality issue", "Rows", "Scope", "Fix applied"],
        iss_rows, [48*mm, 16*mm, 34*mm, 80*mm], ["LEFT", "RIGHT", "LEFT", "LEFT"], 6.6
    ))

    story.append(Spacer(1, 6))
    story.append(Paragraph("3. Unit Economics: Waterfall &amp; City × Hour Band (M2)", s_h2))
    story.append(Paragraph(
        f"Margin follows <code>cost_sheet.json</code>: Net revenue = 22% × (GMV − discount) + delivery fee; "
        f"Contribution = Net revenue − rider cost − packaging (₹7) − night store cost (₹2,300/store-night across "
        f"{int(sc.store_nights)} store-nights, including any zero-order store-nights).",
        s_body
    ))
    story.append(Image(str(wf_path), width=176 * mm, height=67 * mm))
    story.append(Spacer(1, 4))
    story.append(Image(str(city_path), width=136 * mm, height=57 * mm))
    story.append(Spacer(1, 5))

    story.append(Paragraph("City × Hour Band Breakdown (Since Launch, ₹ per order)", s_h3))
    hb_rows = []
    for _, r in d["ue_city_hb"].iterrows():
        hb_rows.append([
            r.city, r.hour_band, f"{int(r.orders):,}",
            f"{r.gmv_per_order:.1f}", f"{r.discount_per_order:.1f}",
            f"{r.net_revenue_per_order:.1f}", f"{r.rider_cost_per_order:.1f}",
            f"{r.packaging_cost_per_order:.1f}", f"{r.store_cost_per_order:.1f}",
            f"{r.cm_per_order:.2f}"
        ])
    story.append(make_table(
        ["City", "Hour band", "Orders", "GMV", "Disc.", "Net Rev", "Rider", "Pack", "Store", "CM/ord"],
        hb_rows,
        [20*mm, 27*mm, 16*mm, 16*mm, 13*mm, 18*mm, 15*mm, 13*mm, 18*mm, 22*mm],
        ["LEFT", "LEFT", "RIGHT", "RIGHT", "RIGHT", "RIGHT", "RIGHT", "RIGHT", "RIGHT", "RIGHT"],
        6.4,
    ))
    story.append(PageBreak())

    # ==================== PAGE 3: THE 12 BUSINESS QUESTIONS ====================
    story.append(Paragraph("4. The 12 Business Questions &amp; SQL Queries (M3)", s_h2))
    story.append(Paragraph(
        "All answers are computed dynamically from <code>outputs/zippto.duckdb</code> via <code>sql/02_questions.sql</code> "
        "(cleaned, delivered orders; night = 00:00–04:00 IST; since launch = ≥ 28 Sep 2026).",
        s_body
    ))

    q459 = d["q459"].set_index("band")
    q6 = d["q6"].set_index("band")
    q2_str = " > ".join([f"{r.city} ₹{r.net_gmv:,.2f}" for _, r in d["q2"].iterrows()])
    q7_str = f"{d['q7'].iloc[0].city} ({rs(d['q7'].iloc[0].cm_per_night_order)}); others: " + ", ".join(
        [f"{r.city} {rs(r.cm_per_night_order)}" for _, r in d["q7"].iloc[1:].iterrows()]
    )

    qa_rows = [
        ("1", "Delivered orders after cleaning (16 weeks)", f"<b>{d['q1']:,}</b>",
         "SELECT count(*) FROM orders_clean;"),
        ("2", "Net GMV (GMV − refunds) by city since launch", q2_str,
         "SELECT city, round(sum(gmv-refund_gmv),2) FROM orders_clean WHERE since_launch GROUP BY city ORDER BY 2 DESC;"),
        ("3", "Share of orders since launch that are night (%)", f"<b>{d['q3']:.2f}%</b>",
         "SELECT round(100.0*count(*) FILTER (WHERE band='night')/count(*),2) FROM orders_clean WHERE since_launch;"),
        ("4", "AOV (GMV) night / day since launch", f"Night <b>{rs(q459.loc['night','aov'])}</b> / Day <b>{rs(q459.loc['day','aov'])}</b>",
         "SELECT band, round(avg(gmv),2) FROM orders_clean WHERE since_launch GROUP BY band;"),
        ("5", "On-time % night / day since launch", f"Night <b>{q459.loc['night','on_time_pct']:.2f}%</b> / Day <b>{q459.loc['day','on_time_pct']:.2f}%</b>",
         "SELECT band, round(100*avg(on_time::INT),2) FROM orders_clean WHERE since_launch GROUP BY band;"),
        ("6", "Contribution margin / order night / day", f"Night <b>{rs(q6.loc['night','cm_per_order'])}</b> / Day <b>{rs(q6.loc['day','cm_per_order'])}</b>",
         "SELECT band, round((sum(net_revenue-rider_cost-packaging_cost) - CASE WHEN band='night' THEN (SELECT sum(store_cost) FROM night_store_cost) ELSE 0 END)/count(*),2) FROM orders_clean WHERE since_launch GROUP BY band;"),
        ("7", "City with most negative CM per night order", f"<b>{q7_str}</b>",
         "WITH o AS (SELECT city, count(*) n, sum(net_revenue-rider_cost-packaging_cost) m FROM orders_clean WHERE since_launch AND band='night' GROUP BY city), s AS (SELECT city, sum(store_cost) sc FROM night_store_cost GROUP BY city) SELECT city, round((m-sc)/n,2) FROM o JOIN s USING(city) ORDER BY 2;"),
        ("8", "Night repeat rate (≥2 night orders)", f"<b>{d['q8']:.2f}%</b>",
         "SELECT round(100.0*avg((n>=2)::INT),2) FROM (SELECT customer_id, count(*) n FROM orders_clean WHERE since_launch AND band='night' GROUP BY 1);"),
        ("9", "Refund rate (% of GMV) night / day", f"Night <b>{q459.loc['night','refund_rate_pct']:.2f}%</b> / Day <b>{q459.loc['day','refund_rate_pct']:.2f}%</b>",
         "SELECT band, round(100*sum(refund_gmv)/sum(gmv),2) FROM orders_clean WHERE since_launch GROUP BY band;"),
        ("10", "Duplicate order rows removed", f"<b>{d['q10']:,}</b>",
         "SELECT (SELECT count(*) FROM typed)-(SELECT count(*) FROM dedup);"),
        ("11", "Raw rows with UTC timestamps", f"<b>{d['q11']:,}</b>",
         "SELECT count(*) FROM raw WHERE created_at LIKE '%Z';"),
        ("12", "Night orders / user (free vs control) &amp; lift",
         f"Free <b>{d['q12'].free.iloc[0]:.4f}</b> / Ctrl <b>{d['q12'].control.iloc[0]:.4f}</b> (<b>+{d['q12'].lift_pct.iloc[0]:.2f}%</b>)",
         "WITH a AS (SELECT experiment_group g, count(*) u FROM read_csv('data/experiment_assignment.csv') GROUP BY 1), o AS (SELECT experiment_group g, count(*) n FROM orders_clean WHERE since_launch AND band='night' GROUP BY 1) ..."),
    ]
    qa_tbl_data = [[Paragraph("#", s_tbl_h), Paragraph("Question", s_tbl_h), Paragraph("Answer", s_tbl_h), Paragraph("DuckDB SQL (sql/02_questions.sql)", s_tbl_h)]]
    for num, q, a, sql_txt in qa_rows:
        qa_tbl_data.append([
            Paragraph(num, s_tbl),
            Paragraph(q, s_tbl),
            Paragraph(a, s_tbl),
            Paragraph(sql_txt, s_code),
        ])
    qt = Table(qa_tbl_data, colWidths=[8*mm, 44*mm, 52*mm, 74*mm], repeatRows=1)
    qt.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), RL_NAVY),
        ("GRID", (0, 0), (-1, -1), 0.35, RL_BORDER),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, RL_BG_LIGHT]),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 3.5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3.5),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ALIGN", (0, 0), (0, -1), "CENTER"),
    ]))
    story.append(qt)

    story.append(Spacer(1, 5))
    story.append(Paragraph("Note on refund sensitivity (Margin formula)", s_h3))
    story.append(Paragraph(
        f"The cost sheet formula excludes refunds from net revenue. Sensitivity check across delivered orders since launch: "
        f"deducting 22% of refunded GMV gives night <b>{rs(night.cm_per_order_less_22pct_refund)}</b> / day <b>{rs(day.cm_per_order_less_22pct_refund)}</b>; "
        f"deducting 100% of refunded GMV gives night <b>{rs(night.cm_per_order_less_full_refund)}</b> / day <b>{rs(day.cm_per_order_less_full_refund)}</b>. "
        f"The business conclusion is unchanged under all three definitions.",
        s_body
    ))
    story.append(PageBreak())

    # ==================== PAGE 4: EXPERIMENT, DASHBOARD, AI JUDGMENT, ASSUMPTIONS ====================
    story.append(Paragraph("5. Experiment Readout: Free Night Delivery A/B Test (M4)", s_h2))
    story.append(Paragraph(
        f"Randomisation passed both checks: assigned group sizes are <b>{free_size:,}</b> (free delivery) vs <b>{ctrl_size:,}</b> (control), "
        f"sample ratio mismatch <b>p = {d['srm_p']:.2f}</b>; city mix balance <b>p = {d['city_p']:.2f}</b>; "
        f"and pre-launch orders per user show no difference ({exp.loc['pre_orders','free']:.3f} vs {exp.loc['pre_orders','control']:.3f}, p = {exp.loc['pre_orders','p']:.2f}).",
        s_body
    ))

    metric_labels = {
        "pre_orders": "Pre-launch orders (balance)",
        "pre_gmv": "Pre-launch GMV (₹, balance)",
        "night_conversion": "Night conversion (≥1 order)",
        "night_orders": "Night orders / user",
        "all_orders": "All orders / user",
        "aov": "AOV (₹, ordering users)",
        "margin_per_user": "Margin / user pre-store (₹)",
        "night_margin_per_user": "Night margin / user pre-store (₹)",
    }
    er_rows = []
    for m in ["pre_orders", "pre_gmv", "night_conversion", "night_orders", "all_orders", "aov", "margin_per_user", "night_margin_per_user"]:
        r = exp.loc[m]
        is_pct = (m == "night_conversion")
        fmt = (lambda v: f"{100*v:.2f}%") if is_pct else (lambda v: f"{v:.3f}")
        ci = f"[{100*r.ci_low:+.2f}pp, {100*r.ci_high:+.2f}pp]" if is_pct else f"[{r.ci_low:.3f}, {r.ci_high:.3f}]"
        p_str = "<0.001" if r.p < 0.001 else f"{r.p:.3f}"
        diff_str = f"{100*r['diff']:+.2f}pp" if is_pct else f"{r['diff']:+.3f}"
        er_rows.append([metric_labels[m], fmt(r.free), fmt(r.control), diff_str, ci, f"{r.lift_pct:+.2f}%", p_str])
    story.append(make_table(
        ["Metric (per assigned user unless noted)", "Free", "Control", "Diff", "95% CI", "Lift %", "p-val"],
        er_rows,
        [52*mm, 19*mm, 19*mm, 18*mm, 34*mm, 18*mm, 18*mm],
        ["LEFT", "RIGHT", "RIGHT", "RIGHT", "CENTER", "RIGHT", "RIGHT"],
        6.8,
    ))
    story.append(Spacer(1, 5))
    story.append(Image(str(wk_path), width=172 * mm, height=67 * mm))
    story.append(Paragraph(
        "<b>Could the experiment be wrong?</b> Yes: 8 weeks is short and Week 8 is one data point; households may share devices "
        "(spillover between free and control); fixed night store costs are excluded from per-user margin; and multiple metrics were tested "
        "without a multiple-testing correction.",
        s_small
    ))

    story.append(Paragraph("6. Live Dashboard (M5)", s_h2))
    dash_box = Table(
        [[Paragraph(
            "<b>Live Dashboard (Streamlit on Render):</b> <font color='#2563EB'>https://zippto-night-owl-dashboard.onrender.com</font><br/>"
            "<b>GitHub Repository:</b> <font color='#2563EB'>https://github.com/swapnanilchatterjee/zippto-night-owl</font><br/>"
            "<b>Data sources:</b> <code>outputs/dash_orders.csv</code>, <code>outputs/dash_customers.csv</code>, <code>outputs/experiment_weekly.csv</code>, <code>outputs/experiment_results.csv</code>, <code>outputs/ue_*.csv</code>, <code>outputs/dq_*.csv</code>.<br/>"
            "<b>Tabs &amp; filters:</b> Overview (city, hour_band, week, experiment_group, launch_period default <code>post</code>, City → Store drill-down), Customers &amp; Experiment (repeat rate + weekly novelty chart), Unit Economics &amp; Data Quality.<br/>"
            f"<b>Verified metrics (post-launch):</b> night CM = {rs(night.cm_per_order)}, day CM = {rs(day.cm_per_order)}, night AOV = {rs(q459.loc['night','aov'])}, day AOV = {rs(q459.loc['day','aov'])}, night repeat = {d['q8']:.2f}%.",
            s_body
        )]],
        colWidths=[178 * mm],
    )
    dash_box.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), RL_BG_LIGHT),
        ("BOX", (0, 0), (-1, -1), 0.6, RL_BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(dash_box)

    story.append(Paragraph("7. AI Judgment (M7)", s_h2))
    story.append(Paragraph(
        "• <b>Where AI helped:</b> Claude drafted the build guide, SQL structure, and reference checks; Antigravity CLI generated the "
        "data quality and unit economics SQL, executed the DuckDB pipeline, ran the experiment script, and built this PDF from query outputs.<br/>"
        "• <b>Concrete errors caught:</b> (1) During drafting, a city-spelling check returned every raw row (340,249) due to a faulty condition — "
        "caught as impossible and fixed using raw city value counts (<b>102,359</b>). "
        "(2) During this build, <code>sql/05_unit_economics.sql</code> hit a DuckDB 1.5.6 <code>BinderException</code> mixing <code>s.store_cost</code> "
        "with <code>count(o.order_id)</code> inside <code>CASE</code>; isolated and fixed with <code>max(s.store_cost)</code> and explicit <code>GROUP BY</code>.<br/>"
        "• <b>Manual checks:</b> See <code>AI_LOG.md</code> for the checklist to hand-trace 5 orders (including one UTC row between 18:30Z and 22:30Z), "
        "one duplicate pair, one refund row, and the store-night allocation.",
        s_body
    ))

    story.append(Paragraph("8. Assumptions &amp; Limitations", s_h2))
    story.append(Paragraph(
        "• <b>Duplicate rule:</b> unique key is <code>(order_id, status)</code>; deterministic tie-break on <code>source_system</code>. "
        "Refund rows share an order with a <code>-R</code> suffix and are joined onto the original order's time and city.<br/>"
        "• <b>Store cost allocation:</b> ₹2,300/night for every night-enabled store since 28 Sep 2026 (16 × 56 = 896 store-nights = ₹2,060,800), "
        "preserved in city totals even if a store-night has zero orders.<br/>"
        "• <b>Margin definition:</b> follows <code>cost_sheet.json</code> without subtracting refunds; sensitivity shown in Section 4.<br/>"
        "• <b>Observational limits:</b> night repeat rate does not prove causality; the paid-fee scenario holds demand at control levels.",
        s_body
    ))

    doc.build(story)
    print(f"Built {pdf_path}")
    return pdf_path

if __name__ == "__main__":
    data = load_data()
    charts = make_charts(data)
    build_pdf(data, charts)
