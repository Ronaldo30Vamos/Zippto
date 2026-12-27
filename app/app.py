import streamlit as st
import pandas as pd
from pathlib import Path

st.set_page_config(page_title="Zippto Night Owl", layout="wide")

df["week_no"] = df["week_no"].astype(int)
df["hour_band"] = df["hour_band"].astype(str)
assignment = pd.read_csv(ROOT/"data/processed/experiment_cleaned.csv")
df = df.merge(assignment[["customer_id","experiment_group"]], on="customer_id", how="left")

st.title("Zippto Night Owl — Economics & Demand")
st.caption("Audited launch-period delivered orders | Night = 00:00–03:59 IST")

from pathlib import Path
import pandas as pd
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent.parent

DATA_PATH = PROJECT_ROOT / "data" / "processed" / "orders_dashboard.csv"

if not DATA_PATH.exists():
    st.error(f"Dataset not found: {DATA_PATH}")
    st.stop()

df = pd.read_csv(DATA_PATH, parse_dates=["created_at_ist"])

with st.sidebar:
    st.header("Filters")
    cities = sorted(df.city.dropna().unique())
    selected_cities = st.multiselect("City", cities, default=cities)
    bands = sorted(df.hour_band.dropna().unique())
    selected_bands = st.multiselect("Hour band", bands, default=bands)
    weeks = sorted(df.week_no.unique())
    selected_weeks = st.slider("Week number", min_value=int(min(weeks)), max_value=int(max(weeks)),
                               value=(int(min(weeks)),int(max(weeks))))
    groups = sorted(df.experiment_group.dropna().unique())
    selected_groups = st.multiselect("Experiment group", groups, default=groups)

f = df[df.city.isin(selected_cities) & df.hour_band.isin(selected_bands) &
       df.week_no.between(selected_weeks[0],selected_weeks[1]) &
       df.experiment_group.isin(selected_groups)].copy()
night = f[f.is_night]
day = f[~f.is_night]
c1,c2,c3,c4,c5 = st.columns(5)
c1.metric("Orders", f"{len(f):,}")
c2.metric("GMV", f"₹{f.gmv.sum():,.0f}")
c3.metric("AOV", f"₹{f.gmv.mean():,.2f}" if len(f) else "—")
c4.metric("Contribution / order", f"₹{f.margin_before_refund.mean():,.2f}" if len(f) else "—")
c5.metric("On-time", f"{f.on_time.mean()*100:.1f}%" if len(f) else "—")

st.subheader("Demand and economics by city")
left,right = st.columns(2)
with left:
    st.bar_chart(f.groupby("city").size().rename("orders"))
with right:
    st.bar_chart(f.groupby("city").margin_before_refund.mean().rename("contribution/order"))
st.subheader("Night vs day")
summary = f.groupby("is_night").agg(
    orders=("order_id","size"), GMV=("gmv","sum"), AOV=("gmv","mean"),
    contribution_per_order=("margin_before_refund","mean"),
    contribution_after_refunds=("margin_after_refund","mean"),
    on_time_pct=("on_time","mean"), refund_rate=("refund_amount","sum")
).reset_index()
summary["period"] = summary.is_night.map({True:"Night",False:"Day"})
summary["on_time_pct"] *= 100
st.dataframe(summary[["period","orders","GMV","AOV","contribution_per_order","contribution_after_refunds","on_time_pct","refund_rate"]], use_container_width=True)
st.subheader("Weekly demand")
weekly = f.groupby(["week_no","experiment_group","is_night"]).size().rename("orders").reset_index()
st.line_chart(weekly[weekly.is_night].pivot(index="week_no",columns="experiment_group",values="orders").fillna(0))
st.subheader("Order-level drill-down")
st.dataframe(f[["order_id","created_at_ist","city","store_id","hour_band","experiment_group","gmv","discount","delivery_fee","rider_cost","night_store_cost","margin_before_refund","refund_amount","margin_after_refund"]].sort_values("created_at_ist",ascending=False),use_container_width=True)

st.subheader("Ask the data")
question = st.text_input("Ask a question", placeholder="Which city has the worst night contribution?")
if question:
    q = question.lower()
    if "worst" in q and ("city" in q or "night" in q):
        ans = night.groupby("city").margin_before_refund.mean().sort_values()
        st.write("Worst night contribution per order:")
        st.dataframe(ans.rename("₹ contribution/order").reset_index())
    elif "night share" in q or "share of night" in q:
        st.write(f"Night share in the filtered data: {len(night)/len(f)*100:.2f}%" if len(f) else "No rows match the filters.")
    elif "aov" in q or "average order value" in q:
        st.write(f"Night AOV ₹{night.gmv.mean():.2f}; day AOV ₹{day.gmv.mean():.2f}")
    elif "margin" in q or "contribution" in q:
        st.write(f"Night contribution/order ₹{night.margin_before_refund.mean():.2f}; day ₹{day.margin_before_refund.mean():.2f}")
    elif "repeat" in q:
        counts = night.groupby("customer_id").size()
        st.write(f"Night repeat rate: {(counts.ge(2).mean()*100):.2f}%" if len(counts) else "No night orders.")
    elif "on time" in q or "on-time" in q:
        st.write(f"Night on-time {night.on_time.mean()*100:.2f}%; day on-time {day.on_time.mean()*100:.2f}%")
    else:
        st.info("This lightweight Ask the data demo supports questions about worst city, night share, AOV, contribution, repeat rate and on-time delivery. It is rule-based, not a generative AI analyst.")
