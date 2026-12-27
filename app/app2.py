from pathlib import Path
import pandas as pd
import streamlit as st

# ------------------------------------------------------------
# Zippto Night Owl dashboard
# Repository layout expected:
# Zippto/
# ├── app/
# │   └── app.py
# └── Data/
#     └── processed/
#         ├── orders_dashboard.csv   (preferred, if available)
#         ├── orders_cleaned.csv     (fallback)
#         └── experiment_cleaned.csv (optional)
# ------------------------------------------------------------

st.set_page_config(
    page_title="Zippto Night Owl",
    page_icon="🌙",
    layout="wide",
)

APP_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = APP_DIR.parent if APP_DIR.name.lower() == "app" else APP_DIR

# IMPORTANT: The repository folder is named "Data" with a capital D.
DATA_DIR = PROJECT_ROOT / "Data" / "processed"

ORDERS_CANDIDATES = [
    DATA_DIR / "orders_dashboard.csv",
    DATA_DIR / "orders_cleaned.csv",
]
EXPERIMENT_CANDIDATES = [
    DATA_DIR / "experiment_cleaned.csv",
    DATA_DIR / "experiment_assignment.csv",
]


def first_existing(paths):
    for path in paths:
        if path.exists():
            return path
    return None


@st.cache_data(show_spinner="Loading Zippto data...")
def read_csv_file(path_string):
    return pd.read_csv(path_string, low_memory=False)


def normalise_boolean(series):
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


def prepare_data(orders, assignment=None):
    df = orders.copy()
    df.columns = [str(c).strip() for c in df.columns]

    # Convert known numeric columns when present.
    numeric_columns = [
        "gmv", "discount", "delivery_fee", "rider_cost",
        "night_store_cost", "packaging_cost", "refund_amount",
        "margin_before_refund", "margin_after_refund", "on_time",
        "promised_minutes", "delivery_minutes", "week_no",
    ]
    for col in numeric_columns:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    # Parse the timestamp if present.
    timestamp_col = next(
        (c for c in ["created_at_ist", "created_at", "order_created_at"] if c in df.columns),
        None,
    )
    if timestamp_col:
        df[timestamp_col] = pd.to_datetime(df[timestamp_col], errors="coerce")
        if timestamp_col != "created_at_ist":
            df["created_at_ist"] = df[timestamp_col]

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
                df["week_no"] = (
                    ((df["created_at_ist"] - start).dt.days // 7) + 1
                )

    elif "is_night" in df.columns:
        df["is_night"] = normalise_boolean(df["is_night"])

    # Attach experiment group if a separate assignment file is available.
    if assignment is not None and "customer_id" in df.columns:
        assignment = assignment.copy()
        assignment.columns = [str(c).strip() for c in assignment.columns]
        if {"customer_id", "experiment_group"}.issubset(assignment.columns):
            assignment = assignment[["customer_id", "experiment_group"]].drop_duplicates(
                subset=["customer_id"]
            )
            if "experiment_group" in df.columns:
                df = df.drop(columns=["experiment_group"])
            df = df.merge(assignment, on="customer_id", how="left", validate="many_to_one")

    if "experiment_group" not in df.columns:
        df["experiment_group"] = "All customers"

    # Build contribution only when the necessary inputs exist.
    if "margin_before_refund" not in df.columns:
        required_for_margin = {"gmv", "discount", "delivery_fee", "rider_cost"}
        if required_for_margin.issubset(df.columns):
            packaging = (
                pd.to_numeric(df["packaging_cost"], errors="coerce")
                if "packaging_cost" in df.columns
                else 7.0
            )
            store_cost = (
                pd.to_numeric(df["night_store_cost"], errors="coerce")
                if "night_store_cost" in df.columns
                else 0.0
            )
            df["margin_before_refund"] = (
                0.22 * (df["gmv"] - df["discount"])
                + df["delivery_fee"]
                - df["rider_cost"]
                - packaging
                - store_cost
            )

    if "margin_after_refund" not in df.columns and "margin_before_refund" in df.columns:
        refund = df["refund_amount"] if "refund_amount" in df.columns else 0
        df["margin_after_refund"] = df["margin_before_refund"] - refund

    if "on_time" not in df.columns:
        if {"delivery_minutes", "promised_minutes"}.issubset(df.columns):
            df["on_time"] = (
                pd.to_numeric(df["delivery_minutes"], errors="coerce")
                <= pd.to_numeric(df["promised_minutes"], errors="coerce")
            ).astype(float)

    if "city" in df.columns:
        df["city"] = df["city"].astype("string").str.strip()
    if "hour_band" in df.columns:
        df["hour_band"] = df["hour_band"].astype("string")

    return df


st.title("🌙 Zippto Night Owl — Demand & Unit Economics")
st.caption("Night window: 00:00–03:59 IST | Data source: repository Data/processed folder")

orders_file = first_existing(ORDERS_CANDIDATES)
assignment_file = first_existing(EXPERIMENT_CANDIDATES)

if orders_file is None:
    st.error("Could not find the orders dataset.")
    st.markdown("The app checked these locations:")
    for candidate in ORDERS_CANDIDATES:
        st.code(str(candidate.relative_to(PROJECT_ROOT)))
    st.info(
        "Push either Data/processed/orders_dashboard.csv or "
        "Data/processed/orders_cleaned.csv to the same GitHub repository "
        "and branch selected in Streamlit Community Cloud."
    )
    st.stop()

try:
    orders_raw = read_csv_file(str(orders_file))
    assignment_raw = read_csv_file(str(assignment_file)) if assignment_file else None
    df = prepare_data(orders_raw, assignment_raw)
except Exception as exc:
    st.error("The dashboard could not read or prepare the CSV files.")
    st.exception(exc)
    st.stop()

with st.expander("Data loading diagnostics"):
    st.write("Project root:", str(PROJECT_ROOT))
    st.write("Orders file:", str(orders_file.relative_to(PROJECT_ROOT)))
    st.write(
        "Experiment assignment:",
        str(assignment_file.relative_to(PROJECT_ROOT)) if assignment_file else "Not found",
    )
    st.write("Rows loaded:", f"{len(df):,}")
    st.write("Columns detected:", df.columns.tolist())

if df.empty:
    st.warning("The orders dataset is empty.")
    st.stop()

# Filter to delivered orders when a status field exists.
if "status" in df.columns:
    delivered = df["status"].astype("string").str.upper().eq("DELIVERED")
    if delivered.any():
        df = df.loc[delivered].copy()

st.sidebar.header("Dashboard filters")

if "city" in df.columns:
    cities = sorted(df["city"].dropna().astype(str).unique().tolist())
    chosen_cities = st.sidebar.multiselect("City", cities, default=cities)
    df = df[df["city"].astype(str).isin(chosen_cities)]

if "is_night" in df.columns:
    period = st.sidebar.radio("Period", ["All", "Night", "Day"], horizontal=True)
    if period == "Night":
        df = df[df["is_night"] == True]
    elif period == "Day":
        df = df[df["is_night"] == False]

if "week_no" in df.columns and df["week_no"].notna().any():
    valid_weeks = sorted(df["week_no"].dropna().astype(int).unique().tolist())
    if len(valid_weeks) > 1:
        week_range = st.sidebar.slider(
            "Week range",
            min_value=int(min(valid_weeks)),
            max_value=int(max(valid_weeks)),
            value=(int(min(valid_weeks)), int(max(valid_weeks))),
        )
        df = df[df["week_no"].between(week_range[0], week_range[1])]

if df.empty:
    st.warning("No records match the selected filters.")
    st.stop()

# KPI row
st.subheader("Performance overview")
k1, k2, k3, k4, k5 = st.columns(5)

order_count = len(df)
gmv_total = df["gmv"].sum() if "gmv" in df.columns else None
aov = df["gmv"].mean() if "gmv" in df.columns else None
contribution = df["margin_before_refund"].mean() if "margin_before_refund" in df.columns else None
on_time_rate = df["on_time"].mean() if "on_time" in df.columns else None

k1.metric("Orders", f"{order_count:,}")
k2.metric("GMV", f"₹{gmv_total:,.0f}" if gmv_total is not None else "Not available")
k3.metric("AOV", f"₹{aov:,.2f}" if aov is not None and pd.notna(aov) else "Not available")
k4.metric(
    "Contribution / order",
    f"₹{contribution:,.2f}" if contribution is not None and pd.notna(contribution) else "Not available",
)
k5.metric(
    "On-time delivery",
    f"{on_time_rate * 100:.1f}%" if on_time_rate is not None and pd.notna(on_time_rate) else "Not available",
)

# Charts
if "city" in df.columns:
    st.subheader("City performance")
    left, right = st.columns(2)
    with left:
        st.markdown("**Orders by city**")
        st.bar_chart(df.groupby("city").size().sort_values(ascending=False).rename("Orders"))
    if "margin_before_refund" in df.columns:
        with right:
            st.markdown("**Average contribution per order by city**")
            city_margin = df.groupby("city")["margin_before_refund"].mean().sort_values()
            st.bar_chart(city_margin.rename("₹ / order"))

if {"is_night", "gmv"}.issubset(df.columns):
    st.subheader("Night versus day")
    comparison = df.groupby("is_night").agg(
        orders=("gmv", "size"),
        gmv=("gmv", "sum"),
        aov=("gmv", "mean"),
    )
    if "margin_before_refund" in df.columns:
        comparison["contribution_per_order"] = df.groupby("is_night")["margin_before_refund"].mean()
    if "margin_after_refund" in df.columns:
        comparison["contribution_after_refunds"] = df.groupby("is_night")["margin_after_refund"].mean()
    if "on_time" in df.columns:
        comparison["on_time_pct"] = df.groupby("is_night")["on_time"].mean() * 100
    comparison.index = comparison.index.map({True: "Night", False: "Day"})
    st.dataframe(comparison.reset_index(names="Period"), use_container_width=True, hide_index=True)

if {"week_no", "is_night"}.issubset(df.columns):
    st.subheader("Weekly order trend")
    weekly = df.groupby(["week_no", "is_night"]).size().unstack(fill_value=0)
    weekly = weekly.rename(columns={True: "Night", False: "Day"})
    st.line_chart(weekly)

# Experiment view
if "experiment_group" in df.columns and "is_night" in df.columns:
    st.subheader("Experiment group overview")
    exp = (
        df[df["is_night"] == True]
        .groupby("experiment_group")
        .agg(
            night_orders=("experiment_group", "size"),
            customers=("customer_id", "nunique") if "customer_id" in df.columns else ("experiment_group", "size"),
        )
        .reset_index()
    )
    st.dataframe(exp, use_container_width=True, hide_index=True)

# Data table
st.subheader("Order-level data")
display_cols = [
    col for col in [
        "order_id", "customer_id", "created_at_ist", "city", "store_id",
        "hour_band", "week_no", "is_night", "experiment_group", "gmv",
        "discount", "delivery_fee", "rider_cost", "night_store_cost",
        "margin_before_refund", "refund_amount", "margin_after_refund", "on_time",
    ]
    if col in df.columns
]
st.dataframe(
    df[display_cols].head(5000),
    use_container_width=True,
    hide_index=True,
)
st.caption("The table is limited to the first 5,000 matching rows for dashboard performance.")

# Ask the data: simple deterministic questions over the filtered data.
st.subheader("Ask the data")
question = st.text_input(
    "Ask a question about the filtered data",
    placeholder="Which city has the lowest contribution?",
)
if question:
    q = question.lower()
    if "worst" in q or "lowest" in q:
        if {"city", "margin_before_refund"}.issubset(df.columns):
            answer = df.groupby("city")["margin_before_refund"].mean().sort_values()
            st.write("Average contribution per order, lowest first:")
            st.dataframe(answer.rename("₹ / order").reset_index(), use_container_width=True, hide_index=True)
        else:
            st.info("City and contribution columns are required for this answer.")
    elif "night share" in q or "night percentage" in q:
        if "is_night" in df.columns and len(df):
            pct = df["is_night"].mean() * 100
            st.write(f"Night-order share in the filtered data: **{pct:.2f}%**")
        else:
            st.info("The dataset needs an is_night field or a parseable timestamp.")
    elif "aov" in q or "average order value" in q:
        if "gmv" in df.columns:
            st.write(f"Average order value: **₹{df['gmv'].mean():,.2f}**")
        else:
            st.info("The dataset does not contain a GMV column.")
    elif "refund" in q:
        if "refund_amount" in df.columns:
            st.write(f"Total refund amount in the filtered data: **₹{df['refund_amount'].sum():,.2f}**")
        else:
            st.info("The dataset does not contain a refund_amount column.")
    else:
        st.info("Try asking about lowest/worst city, night share, AOV, or refunds.")
