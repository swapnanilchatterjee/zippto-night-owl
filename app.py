import pathlib
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(
    page_title="Zippto Night Owl Dashboard",
    page_icon="🦉",
    layout="wide",
    initial_sidebar_state="expanded",
)

ROOT = pathlib.Path(__file__).resolve().parent
OUT = ROOT / "outputs"

NAVY = "#0F172A"
TEAL = "#0D9488"
BLUE = "#2563EB"
RED = "#DC2626"
AMBER = "#D97706"
SLATE = "#64748B"


@st.cache_data
def load_csv(name: str) -> pd.DataFrame:
    df = pd.read_csv(OUT / name)
    if "order_date" in df.columns:
        df["order_date"] = pd.to_datetime(df["order_date"])
    return df


def rs(val: float, decimals: int = 2) -> str:
    sign = "−" if val < 0 else ""
    return f"{sign}₹{abs(val):,.{decimals}f}"


dash_orders = load_csv("dash_orders.csv")
dash_customers = load_csv("dash_customers.csv")
exp_weekly = load_csv("experiment_weekly.csv")
exp_results = load_csv("experiment_results.csv")
ue_band = load_csv("ue_band_summary.csv")
ue_city_hb = load_csv("ue_city_hour_band.csv")
dq_funnel = load_csv("dq_funnel.csv")
dq_issues = load_csv("dq_issues.csv")

# ---------- Sidebar Filters ----------
st.sidebar.title("🦉 Filters")
st.sidebar.caption("Applies to **Overview** & **Experiment Orders** table")

period_opt = st.sidebar.selectbox(
    "Launch period",
    options=["post", "pre", "all"],
    index=0,
    format_func=lambda x: {"post": "Post-launch (since 28 Sep)", "pre": "Pre-launch", "all": "All 16 weeks"}[x],
)

cities_all = sorted(dash_orders["city"].dropna().unique().tolist())
sel_cities = st.sidebar.multiselect("City", cities_all, default=cities_all)

hb_all = sorted(dash_orders["hour_band"].dropna().unique().tolist())
sel_hb = st.sidebar.multiselect("Hour band", hb_all, default=hb_all)

wk_all = sorted(dash_orders["week"].dropna().unique().tolist())
sel_wk = st.sidebar.multiselect("Week", wk_all, default=wk_all)

exp_all = sorted(dash_orders["experiment_group"].dropna().unique().tolist())
sel_exp = st.sidebar.multiselect("Experiment group", exp_all, default=exp_all)

# Filter dash_orders
f = dash_orders.copy()
if period_opt != "all":
    f = f[f["launch_period"] == period_opt]
if sel_cities:
    f = f[f["city"].isin(sel_cities)]
if sel_hb:
    f = f[f["hour_band"].isin(sel_hb)]
if sel_wk:
    f = f[f["week"].isin(sel_wk)]
if sel_exp:
    f = f[f["experiment_group"].isin(sel_exp)]

# Header
st.title("Zippto Night Owl: Late-Night Delivery Analytics")
st.markdown(
    "**Executive Decision:** Do not keep night delivery in its current form. "
    "**End free night delivery now.** Keep Bengaluru and Mumbai nights on a paid-fee trial; "
    "cut back night stores in Gurugram and Hyderabad."
)

tab1, tab2, tab3 = st.tabs([
    "Overview",
    "Customers & Experiment",
    "Unit Economics & Data Quality",
])

# ==================== TAB 1: OVERVIEW ====================
with tab1:
    if f.empty:
        st.warning("No orders match the current filter selection.")
    else:
        tot_orders = int(f["orders"].sum())
        tot_gmv = float(f["gmv"].sum())
        tot_refunds = float(f["refunds"].sum())
        tot_ontime = float(f["on_time_orders"].sum())
        tot_contrib = float(f["contribution"].sum())
        night_orders = int(f.loc[f["day_night"] == "night", "orders"].sum())

        aov = tot_gmv / tot_orders if tot_orders else 0.0
        cm_per_order = tot_contrib / tot_orders if tot_orders else 0.0
        ontime_pct = 100.0 * tot_ontime / tot_orders if tot_orders else 0.0
        refund_pct = 100.0 * tot_refunds / tot_gmv if tot_gmv else 0.0
        night_share = 100.0 * night_orders / tot_orders if tot_orders else 0.0

        c1, c2, c3, c4, c5, c6 = st.columns(6)
        c1.metric("Orders", f"{tot_orders:,}")
        c2.metric("GMV", f"₹{tot_gmv/1e6:,.2f}M")
        c3.metric("AOV", rs(aov))
        c4.metric("Margin / Order", rs(cm_per_order))
        c5.metric("On-Time %", f"{ontime_pct:.2f}%")
        c6.metric("Night Share", f"{night_share:.2f}%")

        # Day vs Night quick reference cards
        dn = f.groupby("day_night", as_index=False).agg(
            orders=("orders", "sum"),
            gmv=("gmv", "sum"),
            contribution=("contribution", "sum"),
            on_time=("on_time_orders", "sum"),
            refunds=("refunds", "sum"),
        )
        if not dn.empty:
            dn["AOV"] = dn["gmv"] / dn["orders"]
            dn["CM/order"] = dn["contribution"] / dn["orders"]
            dn["On-time %"] = 100.0 * dn["on_time"] / dn["orders"]
            dn["Refund %"] = 100.0 * dn["refunds"] / dn["gmv"]
            with st.expander(f"Day vs Night comparison (current filters)  ·  Refund rate overall: {refund_pct:.2f}%", expanded=True):
                cols = st.columns(len(dn))
                for col, (_, r) in zip(cols, dn.iterrows()):
                    label = "Night (00:00–04:00 IST)" if r["day_night"] == "night" else "Day (04:00–24:00 IST)"
                    col.markdown(
                        f"**{label}** — {int(r['orders']):,} orders | "
                        f"AOV **{rs(r['AOV'])}** | "
                        f"CM/order **{rs(r['CM/order'])}** | "
                        f"On-time **{r['On-time %']:.2f}%** | "
                        f"Refunds **{r['Refund %']:.2f}%**"
                    )

        st.divider()

        # Time series row
        daily = f.groupby(["order_date", "day_night"], as_index=False).agg(
            orders=("orders", "sum"),
            contribution=("contribution", "sum"),
        )
        daily["cm_per_order"] = daily["contribution"] / daily["orders"]

        t1, t2 = st.columns(2)
        with t1:
            fig_ord = px.line(
                daily,
                x="order_date",
                y="orders",
                color="day_night",
                color_discrete_map={"night": RED, "day": TEAL},
                title="Daily Orders (Night vs Day)",
                labels={"order_date": "Order date", "orders": "Orders", "day_night": "Band"},
            )
            fig_ord.update_layout(height=320, margin=dict(l=10, r=10, t=40, b=10), legend=dict(orientation="h", y=1.12))
            st.plotly_chart(fig_ord, use_container_width=True)

        with t2:
            fig_cm = px.line(
                daily,
                x="order_date",
                y="cm_per_order",
                color="day_night",
                color_discrete_map={"night": RED, "day": TEAL},
                title="Daily Contribution Margin per Order (₹)",
                labels={"order_date": "Order date", "cm_per_order": "Margin / order (₹)", "day_night": "Band"},
            )
            fig_cm.add_hline(y=0, line_dash="dash", line_color=NAVY, opacity=0.6)
            fig_cm.update_layout(height=320, margin=dict(l=10, r=10, t=40, b=10), legend=dict(orientation="h", y=1.12))
            st.plotly_chart(fig_cm, use_container_width=True)

        # Drill-down row + hour band table
        b1, b2 = st.columns([1.05, 1.15])
        with b1:
            drill_city = st.selectbox(
                "Drill down Margin per Order (City → Store)",
                options=["All cities (summary)"] + sorted(f["city"].unique().tolist()),
                index=0,
            )
            if drill_city == "All cities (summary)":
                bar_df = f.groupby("city", as_index=False).agg(orders=("orders", "sum"), contribution=("contribution", "sum"))
                bar_df["cm_per_order"] = bar_df["contribution"] / bar_df["orders"]
                bar_df = bar_df.sort_values("cm_per_order")
                x_col, title_txt = "city", "Margin per Order by City (₹)"
            else:
                sub = f[f["city"] == drill_city]
                bar_df = sub.groupby("store_id", as_index=False).agg(orders=("orders", "sum"), contribution=("contribution", "sum"))
                bar_df["cm_per_order"] = bar_df["contribution"] / bar_df["orders"]
                bar_df = bar_df.sort_values("cm_per_order")
                x_col, title_txt = "store_id", f"Margin per Order by Store — {drill_city} (₹)"

            bar_df["color"] = bar_df["cm_per_order"].apply(lambda v: "Negative" if v < 0 else "Positive")
            fig_bar = px.bar(
                bar_df,
                x=x_col,
                y="cm_per_order",
                color="color",
                color_discrete_map={"Negative": RED, "Positive": TEAL},
                hover_data={"orders": ":,", "cm_per_order": ":.2f", "color": False},
                title=title_txt,
                labels={x_col: "", "cm_per_order": "Margin / order (₹)"},
            )
            fig_bar.add_hline(y=0, line_color=NAVY, line_width=1)
            fig_bar.update_layout(height=320, showlegend=False, margin=dict(l=10, r=10, t=40, b=10))
            st.plotly_chart(fig_bar, use_container_width=True)

        with b2:
            st.markdown("#### Performance by Hour Band")
            hb = f.groupby("hour_band", as_index=False).agg(
                orders=("orders", "sum"),
                gmv=("gmv", "sum"),
                refunds=("refunds", "sum"),
                on_time=("on_time_orders", "sum"),
                contribution=("contribution", "sum"),
            ).sort_values("hour_band")
            hb["AOV (₹)"] = (hb["gmv"] / hb["orders"]).round(2)
            hb["Margin / ord (₹)"] = (hb["contribution"] / hb["orders"]).round(2)
            hb["On-time %"] = (100.0 * hb["on_time"] / hb["orders"]).round(2)
            hb["Refund %"] = (100.0 * hb["refunds"] / hb["gmv"]).round(2)
            st.dataframe(
                hb[["hour_band", "orders", "AOV (₹)", "Margin / ord (₹)", "On-time %", "Refund %"]].rename(
                    columns={"hour_band": "Hour band", "orders": "Orders"}
                ),
                use_container_width=True,
                hide_index=True,
                height=315,
            )


# ==================== TAB 2: CUSTOMERS & EXPERIMENT ====================
with tab2:
    st.subheader("Repeat Rate (Post-Launch Customers)")
    st.caption("Uses `dash_customers.csv` — covers the **full post-launch period** (not filtered by week or hour band).")

    cc1, cc2, cc3, cc4 = st.columns([1, 1, 1, 1.1])
    with cc1:
        cust_cities = st.multiselect(
            "Customer city",
            sorted(dash_customers["city"].unique().tolist()),
            default=sorted(dash_customers["city"].unique().tolist()),
            key="cust_city",
        )
    with cc2:
        cust_band = st.selectbox("Day / Night", options=["night", "day", "all"], index=0, key="cust_band")
    with cc3:
        cust_exp = st.multiselect(
            "Experiment group",
            sorted(dash_customers["experiment_group"].unique().tolist()),
            default=sorted(dash_customers["experiment_group"].unique().tolist()),
            key="cust_exp",
        )

    cf = dash_customers.copy()
    if cust_cities:
        cf = cf[cf["city"].isin(cust_cities)]
    if cust_band != "all":
        cf = cf[cf["day_night"] == cust_band]
    if cust_exp:
        cf = cf[cf["experiment_group"].isin(cust_exp)]

    repeat_rate = 100.0 * cf["repeat_flag"].sum() / len(cf) if len(cf) else 0.0
    with cc4:
        st.metric(
            f"Repeat Rate ({cust_band})",
            f"{repeat_rate:.2f}%",
            delta=f"{len(cf):,} customers",
            delta_color="off",
        )

    st.divider()

    # Weekly novelty effect chart
    st.subheader("Free Delivery Lift Faded to Zero by Week 8")
    wk = exp_weekly.copy()
    wk["week_label"] = [f"Wk {i+1} ({str(w)[5:]})" for i, w in enumerate(wk["week"])]
    wk["err_plus"] = 100.0 * (wk["ci_high"] - wk["diff"]) / wk["control"]
    wk["err_minus"] = 100.0 * (wk["diff"] - wk["ci_low"]) / wk["control"]

    fig_wk = go.Figure()
    fig_wk.add_trace(
        go.Scatter(
            x=wk["week_label"],
            y=wk["lift_pct"],
            mode="lines+markers+text",
            text=[f"{v:+.1f}%" for v in wk["lift_pct"]],
            textposition="top center",
            line=dict(color=BLUE, width=2.5),
            marker=dict(size=8, color=BLUE),
            error_y=dict(
                type="data",
                symmetric=False,
                array=wk["err_plus"],
                arrayminus=wk["err_minus"],
                color="#93C5FD",
                thickness=2,
            ),
            name="Lift % (95% CI)",
        )
    )
    fig_wk.add_hline(y=0, line_dash="dash", line_color=RED, annotation_text="Zero lift")
    fig_wk.update_layout(
        height=340,
        yaxis_title="Night orders per user lift (%)",
        xaxis_title="Post-launch week",
        margin=dict(l=10, r=10, t=20, b=10),
    )
    st.plotly_chart(fig_wk, use_container_width=True)

    e1, e2 = st.columns([1.3, 1])
    with e1:
        st.markdown("#### A/B Test Summary (per assigned user)")
        disp = exp_results.copy()
        for col in ["free", "control", "diff", "ci_low", "ci_high"]:
            disp[col] = disp[col].round(4)
        disp["lift_pct"] = disp["lift_pct"].round(2)
        disp["p"] = disp["p"].apply(lambda p: "<0.001" if p < 0.001 else f"{p:.4f}")
        st.dataframe(disp, use_container_width=True, hide_index=True)

    with e2:
        st.markdown("#### Orders by Experiment Group (current filters)")
        if not f.empty:
            eg = f.groupby("experiment_group", as_index=False).agg(
                orders=("orders", "sum"),
                gmv=("gmv", "sum"),
                contribution=("contribution", "sum"),
            )
            eg["AOV (₹)"] = (eg["gmv"] / eg["orders"]).round(2)
            eg["Margin / ord (₹)"] = (eg["contribution"] / eg["orders"]).round(2)
            st.dataframe(
                eg[["experiment_group", "orders", "AOV (₹)", "Margin / ord (₹)"]].rename(
                    columns={"experiment_group": "Group", "orders": "Orders"}
                ),
                use_container_width=True,
                hide_index=True,
            )


# ==================== TAB 3: UNIT ECONOMICS & DATA QUALITY ====================
with tab3:
    st.subheader("Per-Order Contribution Margin Waterfall (Since Launch)")
    wc1, wc2 = st.columns(2)
    for col, band_name, title, accent in [
        (wc1, "night", "Night (00:00–04:00 IST)", RED),
        (wc2, "day", "Day (04:00–24:00 IST)", TEAL),
    ]:
        row = ue_band[ue_band["band"] == band_name].iloc[0]
        fig_w = go.Figure(
            go.Waterfall(
                orientation="v",
                measure=["relative", "relative", "relative", "relative", "total"],
                x=["Net Rev", "Rider", "Packaging", "Store Cost", "CM / Order"],
                y=[
                    float(row["net_revenue_per_order"]),
                    -float(row["rider_cost_per_order"]),
                    -float(row["packaging_cost_per_order"]),
                    -float(row["store_cost_per_order"]),
                    0,
                ],
                text=[
                    f"₹{row['net_revenue_per_order']:.2f}",
                    f"−₹{row['rider_cost_per_order']:.2f}",
                    f"−₹{row['packaging_cost_per_order']:.2f}",
                    f"−₹{row['store_cost_per_order']:.2f}",
                    rs(float(row["cm_per_order"])),
                ],
                textposition="outside",
                increasing=dict(marker=dict(color=BLUE)),
                decreasing=dict(marker=dict(color=AMBER)),
                totals=dict(marker=dict(color=accent)),
            )
        )
        fig_w.update_layout(
            title=title,
            yaxis_title="₹ / delivered order",
            height=330,
            margin=dict(l=10, r=10, t=40, b=10),
        )
        col.plotly_chart(fig_w, use_container_width=True)

    st.markdown("#### City × Hour Band Unit Economics (₹ per order)")
    st.dataframe(ue_city_hb, use_container_width=True, hide_index=True)

    st.divider()
    dq1, dq2 = st.columns([0.9, 1.3])
    with dq1:
        st.markdown("#### Cleaning Row-Count Funnel")
        st.dataframe(dq_funnel, use_container_width=True, hide_index=True)
    with dq2:
        st.markdown("#### Data Quality Issues Fixed")
        st.dataframe(dq_issues, use_container_width=True, hide_index=True)

st.markdown("---")
st.caption(
    "Built with DuckDB SQL, Python & Streamlit  |  "
    "Data source: Zippto Night Owl (340,249 raw rows → 316,981 cleaned delivered orders; "
    "night = 00:00–04:00 IST; post-launch ≥ 28 Sep 2026)."
)
