from pathlib import Path
import numpy as np
import pandas as pd
import streamlit as st

# ------------------------------------------------------------
# Zippto Night Owl dashboard (v2 — Decision & Governance Edition)
# Expected layout:
# Zippto/
# ├── app/app.py
# └── Data/processed/
#     ├── orders_dashboard.csv | orders_cleaned.csv
#     └── experiment_cleaned.csv | experiment_assignment.csv
# ------------------------------------------------------------

st.set_page_config(
    page_title="Zippto Night Owl — Decision Dashboard",
    page_icon="🌙",
    layout="wide",
)

APP_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = APP_DIR.parent if APP_DIR.name.lower() == "app" else APP_DIR
DATA_DIR = PROJECT_ROOT / "Data" / "processed"

ORDERS_CANDIDATES = [
    DATA_DIR / "orders_dashboard.csv",
    DATA_DIR / "orders_cleaned.csv",
]
EXPERIMENT_CANDIDATES = [
    DATA_DIR / "experiment_cleaned.csv",
    DATA_DIR / "experiment_assignment.csv",
]

BENCHMARKS = {
    "night_margin_pre_refund": -21.52,
    "night_margin_post_refund": -34.44,
    "day_margin_pre_refund": 97.17,
    "day_margin_post_refund": 86.76,
    "night_refund_rate_pct": 2.72,
    "day_refund_rate_pct": 1.81,
    "experiment_lift_pct": 14.85,
    "required_lift_pre_refund_pct": 66.37,
    "required_lift_post_refund_pct": 100.88,
    "city_night_margin": {
        "Hyderabad": -52.14,
        "Gurugram": -50.65,
        "Mumbai": -9.41,
        "Bengaluru": -1.77,
    },
}


def first_existing(paths):
    for p in paths:
        if p.exists():
            return p
    return None


@st.cache_data(show_spinner="Loading Zippto datasets...")
def read_csv_file(path_string: str) -> pd.DataFrame:
    return pd.read_csv(path_string, low_memory=False)


def normalise_boolean(series: pd.Series) -> pd.Series:
    if pd.api.types.is_bool_dtype(series):
        return series
    return (
        series.astype("string")
        .str.strip()
        .str.lower()
        .map({
            "true": True, "1": True, "yes": True, "y": True,
            "false": False, "0": False, "no": False, "n": False,
        })
    )


def normalise_group(series: pd.Series) -> pd.Series:
    cleaned = series.astype("string").str.strip().str.lower()
    return cleaned.map({
        "treatment": "Treatment (Free ₹0)",
        "free": "Treatment (Free ₹0)",
        "treatment_free": "Treatment (Free ₹0)",
        "control": "Control (₹25 Fee)",
        "paid": "Control (₹25 Fee)",
        "control_25": "Control (₹25 Fee)",
    }).fillna(series.astype("string").str.strip())


def prepare_data(orders: pd.DataFrame, assignment: pd.DataFrame | None = None):
    df = orders.copy()
    df.columns = [str(c).strip() for c in df.columns]

    numeric_cols = [
        "gmv", "discount", "delivery_fee", "rider_cost",
        "night_store_cost", "packaging_cost", "refund_amount",
        "margin_before_refund", "margin_after_refund", "on_time",
        "promised_minutes", "delivery_minutes", "week_no",
    ]
    for col in numeric_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    ts_col = next(
        (c for c in ["created_at_ist", "created_at", "order_created_at"] if c in df.columns),
        None,
    )
    if ts_col:
        df[ts_col] = pd.to_datetime(df[ts_col], errors="coerce")
        if ts_col != "created_at_ist":
            df["created_at_ist"] = df[ts_col]

    if "created_at_ist" in df.columns:
        if "hour" not in df.columns:
            df["hour"] = df["created_at_ist"].dt.hour
        else:
            df["hour"] = pd.to_numeric(df["hour"], errors="coerce")

        if "is_night" not in df.columns:
            df["is_night"] = df["hour"].between(0, 3)
        else:
            df["is_night"] = normalise_boolean(df["is_night"])

        if "hour_band" not in df.columns:
            df["hour_band"] = df["hour"].apply(
                lambda h: f"{int(h):02d}:00–{int(h):02d}:59" if pd.notna(h) else "Unknown"
            )

        if "week_no" not in df.columns or df["week_no"].isna().all():
            start = df["created_at_ist"].min()
            if pd.notna(start):
                df["week_no"] = ((df["created_at_ist"] - start).dt.days // 7) + 1
    elif "is_night" in df.columns:
        df["is_night"] = normalise_boolean(df["is_night"])

    assignment_df = None
    if assignment is not None:
        assignment_df = assignment.copy()
        assignment_df.columns = [str(c).strip() for c in assignment_df.columns]
        group_col = next(
            (c for c in ["experiment_group", "arm", "group", "variant"] if c in assignment_df.columns),
            None,
        )
        if {"customer_id", group_col}.issubset(assignment_df.columns) and group_col:
            assignment_df = assignment_df[["customer_id", group_col]].drop_duplicates(subset=["customer_id"])
            assignment_df["experiment_group"] = normalise_group(assignment_df[group_col])
            if "customer_id" in df.columns:
                if "experiment_group" in df.columns:
                    df = df.drop(columns=["experiment_group"])
                df = df.merge(
                    assignment_df[["customer_id", "experiment_group"]],
                    on="customer_id",
                    how="left",
                    validate="many_to_one",
                )

    if "experiment_group" in df.columns:
        df["experiment_group"] = normalise_group(df["experiment_group"]).fillna("Unassigned")
    else:
        df["experiment_group"] = "All customers"

    margin_is_estimated = "margin_before_refund" not in df.columns
    if margin_is_estimated:
        req = {"gmv", "discount", "delivery_fee", "rider_cost"}
        if req.issubset(df.columns):
            packaging = df["packaging_cost"] if "packaging_cost" in df.columns else 7.0
            store_cost = df["night_store_cost"] if "night_store_cost" in df.columns else 0.0
            df["margin_before_refund"] = (
                0.22 * (df["gmv"] - df["discount"])
                + df["delivery_fee"]
                - df["rider_cost"]
                - packaging
                - store_cost
            )
    df["margin_basis"] = "Estimated (reconstructed)" if margin_is_estimated else "Reported / precomputed"

    if "margin_after_refund" not in df.columns and "margin_before_refund" in df.columns:
        refund = df["refund_amount"] if "refund_amount" in df.columns else 0.0
        df["margin_after_refund"] = df["margin_before_refund"] - refund

    if "on_time" not in df.columns and {"delivery_minutes", "promised_minutes"}.issubset(df.columns):
        df["on_time"] = (df["delivery_minutes"] <= df["promised_minutes"]).astype(float)

    if "city" in df.columns:
        df["city"] = df["city"].astype("string").str.strip()

    return df, assignment_df, margin_is_estimated


def answer_business_question(question: str, df: pd.DataFrame, assignment_df: pd.DataFrame | None):
    q = question.strip().lower()
    if not q:
        return None

    has_city_margin = {"city", "margin_before_refund"}.issubset(df.columns)
    has_night = "is_night" in df.columns
    has_refund = {"refund_amount", "gmv"}.issubset(df.columns)

    if any(k in q for k in ["losing the most", "worst city", "lowest contribution"]):
        if has_city_margin:
            tbl = df.groupby("city")["margin_before_refund"].mean().sort_values()
            worst_city, worst_val = tbl.index[0], tbl.iloc[0]
            return (
                f"**{worst_city}** has the lowest average contribution per order in the filtered data "
                f"(**₹{worst_val:,.2f}**). Repo benchmark (night, pre-refund): Hyderabad -₹52.14, Gurugram -₹50.65.",
                tbl.rename("Avg Contribution / Order (₹)").reset_index(),
            )
        return ("City/margin columns are unavailable in the current slice.", None)

    if "more profitable than daytime" in q or ("night" in q and "day" in q and "profit" in q):
        if has_night and "margin_before_refund" in df.columns:
            night_m = df.loc[df["is_night"] == True, "margin_before_refund"].mean()
            day_m = df.loc[df["is_night"] == False, "margin_before_refund"].mean()
            return (
                f"**No.** Night contribution is **₹{night_m:,.2f}** vs. Day **₹{day_m:,.2f}** "
                f"(spread: **₹{night_m - day_m:,.2f}**). Note: these are contribution margins, not audited net profit.",
                None,
            )
        return ("Night flag and margin columns are required.", None)

    if "lose per night order" in q or "how much does zippto lose" in q:
        if has_night and "margin_before_refund" in df.columns:
            pre = df.loc[df["is_night"] == True, "margin_before_refund"].mean()
            post = (
                df.loc[df["is_night"] == True, "margin_after_refund"].mean()
                if "margin_after_refund" in df.columns
                else np.nan
            )
            post_txt = f" (after refunds: **₹{post:,.2f}**)" if pd.notna(post) else ""
            return (
                f"Average night contribution before refunds is **₹{pre:,.2f}**{post_txt}. "
                f"Repo reference: -₹21.52 pre-refund / -₹34.44 post-refund.",
                None,
            )
        return ("Night margin columns are required.", None)

    if "free delivery improve profitability" in q or ("experiment" in q and "profit" in q):
        return (
            "In the repo's 42,000-user experiment, free delivery lifted night orders by **+14.85%** "
            "(vs. **66.37%** pre-refund / **100.88%** post-refund break-even) and faded to **-0.03%** by week 16. "
            "Waiving ₹25 across inframarginal orders deteriorated variable margin rather than improving profitability.",
            None,
        )

    if "prioritise" in q or "prioritize" in q or "which city should" in q:
        if has_city_margin:
            city_summary = df.groupby("city").agg(
                orders=("city", "size"),
                margin_pre=("margin_before_refund", "mean"),
            ).sort_values("margin_pre", ascending=False)
            top_city = city_summary.index[0]
            return (
                f"Prioritise **{top_city}** for a gated paid-delivery pilot first (highest current contribution at "
                f"**₹{city_summary.iloc[0]['margin_pre']:,.2f}**), and pause/consolidate weaker cities only after checking "
                "post-refund contribution and 10-minute SLA transfer capacity.",
                city_summary.reset_index(),
            )
        return ("City margin data is not available.", None)

    if "repeat orders" in q or "returning" in q:
        if "customer_id" in df.columns:
            counts = df.groupby("customer_id").size()
            repeat_rate = (counts >= 2).mean() * 100 if len(counts) else 0.0
            return (
                f"Repeat-customer rate in the filtered slice: **{repeat_rate:.2f}%** "
                f"({int((counts >= 2).sum()):,} of {len(counts):,} active customers). "
                "Repo benchmark: 85.72% actual vs. 85.68% random-baseline expected (verify loyalty vs. frequency).",
                None,
            )
        return ("`customer_id` is required to compute repeat rate.", None)

    if "refund rate at night" in q or "refund" in q:
        if has_refund and has_night:
            n_df = df[df["is_night"] == True]
            d_df = df[df["is_night"] == False]
            n_rate = (n_df["refund_amount"].sum() / n_df["gmv"].sum() * 100) if n_df["gmv"].sum() else 0.0
            d_rate = (d_df["refund_amount"].sum() / d_df["gmv"].sum() * 100) if d_df["gmv"].sum() else 0.0
            return (
                f"Night refund rate: **{n_rate:.2f}%** vs. Day: **{d_rate:.2f}%** "
                "(repo benchmarks: 2.72% night vs. 1.81% day).",
                None,
            )
        return ("`refund_amount`, `gmv`, and `is_night` are required.", None)

    if "stop free delivery" in q or "what happens if we stop" in q:
        return (
            "Restoring the ₹25 fee lowers break-even volume (e.g., 47.2 → 37.0 pre-refund in the repo forecast), "
            "but forecast volumes (~30.5 orders/store-night) still miss post-refund break-even in all four cities. "
            "Treat Bengaluru & Mumbai as a 4-week gated test, not guaranteed profit.",
            None,
        )

    return (
        "Matched no preset business rule. Try one of the 8 decision prompts above (city losses, night vs. day, "
        "refund rate, repeat orders, free-delivery impact, or fee restoration).",
        None,
    )


st.title("🌙 Zippto Night Owl — Business Decision Dashboard")
st.caption("Night window: 00:00–03:59 IST | Reconstructed margins are **ESTIMATED** unless precomputed by finance.")

orders_file = first_existing(ORDERS_CANDIDATES)
assignment_file = first_existing(EXPERIMENT_CANDIDATES)

if orders_file is None:
    st.error("Could not find `orders_dashboard.csv` or `orders_cleaned.csv` under `Data/processed/`.")
    st.stop()

orders_raw = read_csv_file(str(orders_file))
assignment_raw = read_csv_file(str(assignment_file)) if assignment_file else None
df, assignment_df, margin_is_estimated = prepare_data(orders_raw, assignment_raw)

if margin_is_estimated:
    st.warning(
        "**Methodology Disclosure:** `margin_before_refund` was reconstructed using estimated parameters "
        "(22% goods margin, ₹7 packaging fallback). Do **not** present these figures as audited financial results."
    )

if "status" in df.columns:
    delivered_mask = df["status"].astype("string").str.upper().eq("DELIVERED")
    if delivered_mask.any():
        df = df.loc[delivered_mask].copy()

# Sidebar filters
st.sidebar.header("Filters & Explorer")
if "city" in df.columns:
    cities = sorted(df["city"].dropna().astype(str).unique().tolist())
    chosen_cities = st.sidebar.multiselect("City", cities, default=cities)
    df = df[df["city"].astype(str).isin(chosen_cities)]

period = st.sidebar.radio("Period", ["All", "Night", "Day"], horizontal=True)
if "is_night" in df.columns:
    if period == "Night":
        df = df[df["is_night"] == True]
    elif period == "Day":
        df = df[df["is_night"] == False]

if "experiment_group" in df.columns:
    groups = sorted(df["experiment_group"].dropna().astype(str).unique().tolist())
    chosen_groups = st.sidebar.multiselect("Experiment group", groups, default=groups)
    df = df[df["experiment_group"].astype(str).isin(chosen_groups)]

if "week_no" in df.columns and df["week_no"].notna().any():
    weeks = sorted(df["week_no"].dropna().astype(int).unique().tolist())
    if len(weeks) > 1:
        wk_min, wk_max = st.sidebar.slider("Week range", min(weeks), max(weeks), (min(weeks), max(weeks)))
        df = df[df["week_no"].between(wk_min, wk_max)]

search_term = st.sidebar.text_input("Search order / customer / store ID", placeholder="e.g. O000123")
if search_term:
    s = search_term.strip().lower()
    mask = pd.Series(False, index=df.index)
    for col in ["order_id", "customer_id", "store_id"]:
        if col in df.columns:
            mask = mask | df[col].astype("string").str.lower().str.contains(s, na=False)
    df = df[mask]

if df.empty:
    st.warning("No records match the current filters.")
    st.stop()

tabs = st.tabs([
    "Executive Overview",
    "Night vs Day",
    "City Analysis",
    "Refunds",
    "Customer Behaviour",
    "Experiment",
    "Weekly Trends",
    "Data Explorer",
    "Ask Questions",
])

# 1. Executive Overview
with tabs[0]:
    k1, k2, k3, k4, k5, k6 = st.columns(6)
    gmv_sum = df["gmv"].sum() if "gmv" in df.columns else np.nan
    aov_val = df["gmv"].mean() if "gmv" in df.columns else np.nan
    cm_pre = df["margin_before_refund"].mean() if "margin_before_refund" in df.columns else np.nan
    cm_post = df["margin_after_refund"].mean() if "margin_after_refund" in df.columns else np.nan
    ot_val = df["on_time"].mean() * 100 if "on_time" in df.columns else np.nan

    k1.metric("Delivered orders", f"{len(df):,}")
    k2.metric("GMV", f"₹{gmv_sum:,.0f}" if pd.notna(gmv_sum) else "N/A")
    k3.metric("AOV", f"₹{aov_val:,.2f}" if pd.notna(aov_val) else "N/A")
    k4.metric("Est. CM / order (pre)", f"₹{cm_pre:,.2f}" if pd.notna(cm_pre) else "N/A")
    k5.metric("Est. CM / order (post)", f"₹{cm_post:,.2f}" if pd.notna(cm_post) else "N/A")
    k6.metric("On-time rate", f"{ot_val:.1f}%" if pd.notna(ot_val) else "N/A")

# 2. Night vs Day
with tabs[1]:
    if {"is_night", "gmv"}.issubset(df.columns):
        comp = df.groupby("is_night").agg(
            orders=("gmv", "size"),
            gmv=("gmv", "sum"),
            aov=("gmv", "mean"),
            refunds=("refund_amount", "sum") if "refund_amount" in df.columns else ("gmv", "size"),
            cm_pre=("margin_before_refund", "mean") if "margin_before_refund" in df.columns else ("gmv", "size"),
            cm_post=("margin_after_refund", "mean") if "margin_after_refund" in df.columns else ("gmv", "size"),
            on_time_pct=("on_time", lambda s: s.mean() * 100) if "on_time" in df.columns else ("gmv", "size"),
        )
        if "refund_amount" in df.columns:
            comp["refund_rate_pct"] = (comp["refunds"] / comp["gmv"].replace(0, np.nan)) * 100
        comp.index = comp.index.map({True: "Night (00–04)", False: "Day"})
        st.dataframe(comp.reset_index(names="Period"), use_container_width=True, hide_index=True)

# 3. City Analysis
with tabs[2]:
    if "city" in df.columns:
        c_left, c_right = st.columns(2)
        c_left.markdown("**Orders by city**")
        c_left.bar_chart(df.groupby("city").size().sort_values(ascending=False))
        if "margin_before_refund" in df.columns:
            c_right.markdown("**Avg estimated contribution / order (pre-refund)**")
            c_right.bar_chart(df.groupby("city")["margin_before_refund"].mean().sort_values())
        st.caption("Benchmarks (night pre-refund): Hyderabad -₹52.14, Gurugram -₹50.65, Mumbai -₹9.41, Bengaluru -₹1.77.")

# 4. Refunds
with tabs[3]:
    if {"refund_amount", "gmv", "is_night"}.issubset(df.columns):
        ref = df.groupby("is_night").agg(
            gmv=("gmv", "sum"),
            refund_amount=("refund_amount", "sum"),
            refunded_orders=("refund_amount", lambda s: (s > 0).sum()),
        )
        ref["refund_rate_pct"] = (ref["refund_amount"] / ref["gmv"].replace(0, np.nan)) * 100
        ref.index = ref.index.map({True: "Night", False: "Day"})
        st.dataframe(ref.reset_index(names="Period"), use_container_width=True, hide_index=True)
        st.bar_chart(ref["refund_rate_pct"])

# 5. Customer Behaviour
with tabs[4]:
    if "customer_id" in df.columns:
        cust_orders = df.groupby("customer_id").size()
        repeat_rate = (cust_orders >= 2).mean() * 100 if len(cust_orders) else 0.0
        m1, m2, m3 = st.columns(3)
        m1.metric("Active customers", f"{len(cust_orders):,}")
        m2.metric("Repeat rate (2+ orders)", f"{repeat_rate:.2f}%")
        m3.metric("Orders / active customer", f"{cust_orders.mean():.2f}" if len(cust_orders) else "0.00")
        st.caption("Always compare repeat rate against a Poisson/random-frequency baseline before claiming loyalty.")

# 6. Experiment
with tabs[5]:
    if "experiment_group" in df.columns and "is_night" in df.columns:
        night_exp = df[df["is_night"] == True]
        exp_tbl = night_exp.groupby("experiment_group").agg(
            night_orders=("experiment_group", "size"),
            ordering_users=("customer_id", "nunique") if "customer_id" in df.columns else ("experiment_group", "size"),
            avg_cm_pre=("margin_before_refund", "mean") if "margin_before_refund" in df.columns else ("experiment_group", "size"),
        )
        if assignment_df is not None and "experiment_group" in assignment_df.columns:
            assigned = assignment_df.groupby("experiment_group")["customer_id"].nunique()
            exp_tbl["assigned_users"] = assigned
            exp_tbl["zero_order_users"] = (exp_tbl["assigned_users"] - exp_tbl["ordering_users"]).clip(lower=0)
            exp_tbl["orders_per_assigned_user"] = exp_tbl["night_orders"] / exp_tbl["assigned_users"].replace(0, np.nan)
        st.dataframe(exp_tbl.reset_index(), use_container_width=True, hide_index=True)

# 7. Weekly Trends
with tabs[6]:
    if {"week_no", "is_night"}.issubset(df.columns):
        wk = df.groupby(["week_no", "is_night"]).size().unstack(fill_value=0).rename(columns={True: "Night", False: "Day"})
        st.line_chart(wk)

# 8. Data Explorer
with tabs[7]:
    cols = [c for c in [
        "order_id", "customer_id", "created_at_ist", "city", "store_id", "week_no",
        "is_night", "experiment_group", "gmv", "discount", "delivery_fee", "rider_cost",
        "night_store_cost", "refund_amount", "margin_before_refund", "margin_after_refund",
        "margin_basis", "on_time",
    ] if c in df.columns]
    st.dataframe(df[cols].head(5000), use_container_width=True, hide_index=True)
    st.download_button(
        "Download filtered orders (CSV)",
        data=df[cols].head(5000).to_csv(index=False).encode("utf-8"),
        file_name="zippto_filtered_orders.csv",
        mime="text/csv",
    )

# 9. Ask Questions (deterministic business Q&A)
with tabs[8]:
    presets = [
        "Which city is losing the most money?",
        "Is night delivery more profitable than daytime delivery?",
        "How much does Zippto lose per night order?",
        "Did free delivery improve profitability?",
        "Which city should management prioritise?",
        "Are customers returning for repeat orders?",
        "What is the refund rate at night?",
        "What happens if we stop free delivery?",
    ]
    selected_preset = st.selectbox("Quick business questions", [""] + presets)
    typed_q = st.text_input("Or type your own question", value=selected_preset)
    if typed_q:
        text_ans, tbl_ans = answer_business_question(typed_q, df, assignment_df)
        st.markdown(text_ans)
        if tbl_ans is not None:
            st.dataframe(tbl_ans, use_container_width=True, hide_index=True)