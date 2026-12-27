from pathlib import Path

import pandas as pd
import streamlit as st

st.set_page_config(page_title="Zippto Night Owl", page_icon="🌙", layout="wide")

# Expected repository layout:
# Zippto/
# ├── app/app.py
# └── data/processed/
#     ├── orders_dashboard.csv
#     └── experiment_cleaned.csv
APP_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = APP_DIR.parent if APP_DIR.name.lower() == "app" else APP_DIR
DATA_DIR = PROJECT_ROOT / "data" / "processed"
ORDERS_FILE = DATA_DIR / "orders_dashboard.csv"
ASSIGNMENT_FILE = DATA_DIR / "experiment_cleaned.csv"


@st.cache_data
def load_data(orders_path: str, assignment_path: str) -> pd.DataFrame:
    orders = pd.read_csv(orders_path, parse_dates=["created_at_ist"])
    assignment = pd.read_csv(assignment_path)

    required_assignment_columns = {"customer_id", "experiment_group"}
    missing = required_assignment_columns - set(assignment.columns)
    if missing:
        raise ValueError(
            "Experiment file is missing columns: " + ", ".join(sorted(missing))
        )

    assignment = assignment[["customer_id", "experiment_group"]].drop_duplicates(
        subset=["customer_id"]
    )
    orders = orders.merge(
        assignment,
        on="customer_id",
        how="left",
        validate="many_to_one",
    )

    orders["week_no"] = pd.to_numeric(orders["week_no"], errors="coerce")
    orders["hour_band"] = orders["hour_band"].astype("string")

    if orders["is_night"].dtype != bool:
        orders["is_night"] = (
            orders["is_night"].astype(str).str.strip().str.lower()
            .map({"true": True, "1": True, "yes": True,
                  "false": False, "0": False, "no": False})
        )

    for column in [
        "gmv", "discount", "delivery_fee", "rider_cost",
        "night_store_cost", "margin_before_refund",
        "refund_amount", "margin_after_refund", "on_time",
    ]:
        if column in orders.columns:
            orders[column] = pd.to_numeric(orders[column], errors="coerce")

    for column in ["city", "experiment_group"]:
        orders[column] = orders[column].astype("string")

    return orders


st.title("Zippto Night Owl — Economics & Demand")
st.caption("Launch-period delivered orders | Night = 00:00–03:59 IST")

missing_files = [
    str(path.relative_to(PROJECT_ROOT))
    for path in [ORDERS_FILE, ASSIGNMENT_FILE]
    if not path.exists()
]
if missing_files:
    st.error("Required data file(s) not found:")
    for file_name in missing_files:
        st.code(file_name)
    st.info(
        "Commit and push these files to the same GitHub repository and branch "
        "selected in Streamlit Community Cloud."
    )
    st.stop()

try:
    df = load_data(str(ORDERS_FILE), str(ASSIGNMENT_FILE))
except Exception as error:
    st.error("The dashboard could not load or prepare its data.")
    st.exception(error)
    st.stop()

required_columns = {
    "order_id", "customer_id", "created_at_ist", "city", "store_id",
    "hour_band", "week_no", "is_night", "experiment_group", "gmv",
    "discount", "delivery_fee", "rider_cost", "night_store_cost",
    "margin_before_refund", "refund_amount", "margin_after_refund", "on_time",
}
missing_columns = required_columns - set(df.columns)
if missing_columns:
    st.error("The orders CSV is missing: " + ", ".join(sorted(missing_columns)))
    st.write("Columns found:", df.columns.tolist())
    st.stop()

if df.empty:
    st.warning("The orders dataset contains no rows.")
    st.stop()

# Sidebar filters
with st.sidebar:
    st.header("Filters")

    cities = sorted(df["city"].dropna().unique().tolist())
    selected_cities = st.multiselect("City", cities, default=cities)

    bands = sorted(df["hour_band"].dropna().unique().tolist())
    selected_bands = st.multiselect("Hour band", bands, default=bands)

    weeks = sorted(df["week_no"].dropna().astype(int).unique().tolist())
    if weeks:
        selected_weeks = st.slider(
            "Week number",
            min_value=int(min(weeks)),
            max_value=int(max(weeks)),
            value=(int(min(weeks)), int(max(weeks))),
        )
    else:
        selected_weeks = None
        st.warning("No valid week numbers are available.")

    groups = sorted(df["experiment_group"].dropna().unique().tolist())
    selected_groups = st.multiselect(
        "Experiment group", groups, default=groups
    )

mask = (
    df["city"].isin(selected_cities)
    & df["hour_band"].isin(selected_bands)
    & df["experiment_group"].isin(selected_groups)
)
if selected_weeks is not None:
    mask &= df["week_no"].between(selected_weeks[0], selected_weeks[1])
else:
    mask &= False

filtered = df.loc[mask].copy()
night = filtered[filtered["is_night"] == True].copy()
day = filtered[filtered["is_night"] == False].copy()

if filtered.empty:
    st.warning("No orders match the selected filters. Change the filters in the sidebar.")
    st.stop()

# KPI cards
st.subheader("Performance overview")
c1, c2, c3, c4, c5 = st.columns(5)

aov = filtered["gmv"].mean()
contribution = filtered["margin_before_refund"].mean()
on_time_rate = filtered["on_time"].mean()

c1.metric("Orders", f"{len(filtered):,}")
c2.metric("GMV", f"₹{filtered['gmv'].sum():,.0f}")
c3.metric("AOV", f"₹{aov:,.2f}" if pd.notna(aov) else "—")
c4.metric(
    "Contribution / order",
    f"₹{contribution:,.2f}" if pd.notna(contribution) else "—",
)
c5.metric(
    "On-time",
    f"{on_time_rate * 100:.1f}%" if pd.notna(on_time_rate) else "—",
)

# City demand and contribution
st.subheader("Demand and economics by city")
left, right = st.columns(2)
with left:
    st.markdown("**Orders by city**")
    st.bar_chart(
        filtered.groupby("city").size().sort_values(ascending=False).rename("orders")
    )
with right:
    st.markdown("**Average contribution per order by city**")
    city_margin = filtered.groupby("city")["margin_before_refund"].mean().sort_values()
    st.bar_chart(city_margin.rename("contribution/order"))

# Night versus day summary
st.subheader("Night vs day")
summary = (
    filtered.groupby("is_night")
    .agg(
        orders=("order_id", "size"),
        GMV=("gmv", "sum"),
        AOV=("gmv", "mean"),
        contribution_per_order=("margin_before_refund", "mean"),
        contribution_after_refunds=("margin_after_refund", "mean"),
        on_time_pct=("on_time", "mean"),
        refund_amount=("refund_amount", "sum"),
    )
    .reset_index()
)
summary["period"] = summary["is_night"].map({True: "Night", False: "Day"})
summary["on_time_pct"] *= 100
st.dataframe(
    summary[
        [
            "period", "orders", "GMV", "AOV", "contribution_per_order",
            "contribution_after_refunds", "on_time_pct", "refund_amount",
        ]
    ],
    use_container_width=True,
    hide_index=True,
)

# Weekly demand
st.subheader("Weekly demand")
weekly = (
    filtered.groupby(["week_no", "experiment_group", "is_night"])
    .size()
    .rename("orders")
    .reset_index()
)
weekly_night = weekly[weekly["is_night"] == True]
if not weekly_night.empty:
    weekly_pivot = weekly_night.pivot(
        index="week_no", columns="experiment_group", values="orders"
    ).fillna(0).sort_index()
    st.line_chart(weekly_pivot)
else:
    st.info("No night orders match the selected filters.")

# Order-level drill-down
st.subheader("Order-level drill-down")
detail_columns = [
    "order_id", "created_at_ist", "city", "store_id", "hour_band",
    "experiment_group", "gmv", "discount", "delivery_fee", "rider_cost",
    "night_store_cost", "margin_before_refund", "refund_amount",
    "margin_after_refund",
]
st.dataframe(
    filtered[detail_columns].sort_values("created_at_ist", ascending=False),
    use_container_width=True,
    hide_index=True,
)

# Simple rule-based Ask the Data helper
st.subheader("Ask the data")
question = st.text_input(
    "Ask a question",
    placeholder="Which city has the worst night contribution?",
)

if question:
    q = question.lower().strip()

    if "worst" in q and ("city" in q or "night" in q):
        answer = night.groupby("city")["margin_before_refund"].mean().sort_values()
        if answer.empty:
            st.info("No night orders match the selected filters.")
        else:
            st.write("**Average night contribution per order, lowest to highest:**")
            st.dataframe(
                answer.rename("₹ contribution/order").reset_index(),
                use_container_width=True,
                hide_index=True,
            )

    elif "night share" in q or "share of night" in q:
        night_share = len(night) / len(filtered) * 100
        st.write(f"Night share in the filtered data: **{night_share:.2f}%**")

    elif "aov" in q or "average order value" in q:
        night_aov, day_aov = night["gmv"].mean(), day["gmv"].mean()
        if pd.notna(night_aov) and pd.notna(day_aov):
            st.write(f"Night AOV: **₹{night_aov:,.2f}** | Day AOV: **₹{day_aov:,.2f}**")
        else:
            st.info("Not enough data to calculate both night and day AOV.")

    elif "margin" in q or "contribution" in q:
        night_margin = night["margin_before_refund"].mean()
        day_margin = day["margin_before_refund"].mean()
        if pd.notna(night_margin) and pd.notna(day_margin):
            st.write(
                f"Night contribution/order: **₹{night_margin:,.2f}** | "
                f"Day contribution/order: **₹{day_margin:,.2f}**"
            )
        else:
            st.info("Not enough data to calculate both night and day contribution.")

    elif "repeat" in q:
        customer_orders = night.groupby("customer_id").size()
        if len(customer_orders):
            repeat_rate = customer_orders.ge(2).mean() * 100
            st.write(f"Night repeat rate: **{repeat_rate:.2f}%**")
        else:
            st.info("No night orders match the selected filters.")

    elif "on time" in q or "on-time" in q:
        night_rate, day_rate = night["on_time"].mean(), day["on_time"].mean()
        if pd.notna(night_rate) and pd.notna(day_rate):
            st.write(
                f"Night on-time: **{night_rate * 100:.2f}%** | "
                f"Day on-time: **{day_rate * 100:.2f}%**"
            )
        else:
            st.info("Not enough data to calculate both night and day on-time rates.")

    else:
        st.info(
            "This rule-based helper supports questions about worst city, night "
            "share, AOV, contribution, repeat rate, and on-time delivery. "
            "It is not a generative-AI analyst."
        )

st.caption(
    "Dashboard results respond to the sidebar filters. Contribution figures "
    "use the definitions in the prepared dataset."
)
