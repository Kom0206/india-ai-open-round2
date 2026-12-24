
from pathlib import Path
import pandas as pd
import streamlit as st

st.set_page_config(
    page_title="Zippto Night Owl",
    layout="wide"
)

st.title("Zippto Night Owl - Operations Dashboard")
st.caption("Operations, unit economics and experiment performance")

cube_path = Path("outputs/dashboard_cube.csv")
detail_path = Path("outputs/dashboard_order_details.csv")

if not cube_path.exists():
    st.error("Dashboard data not found. Run test_build.py first.")
    st.stop()

df = pd.read_csv(cube_path)

# Filters
st.sidebar.header("Filters")

def options(col):
    return ["All"] + sorted(df[col].dropna().unique().tolist())

city = st.sidebar.selectbox("City", options("city_clean"))
band = st.sidebar.selectbox("Hour Band", options("hour_band"))
week = st.sidebar.selectbox("Week", options("week"))
group = st.sidebar.selectbox("Experiment Group", options("experiment_group"))

f = df.copy()

for col, value in [
    ("city_clean", city),
    ("hour_band", band),
    ("week", week),
    ("experiment_group", group)
]:
    if value != "All":
        f = f[f[col] == value]

if f.empty:
    st.warning("No data available for these filters.")
    st.stop()

# KPIs
orders = f["orders"].sum()
gmv = f["gmv"].sum()
cm = f["cm_after_store"].sum()
aov = gmv / orders if orders else 0
cm_order = cm / orders if orders else 0

c1, c2, c3, c4 = st.columns(4)
c1.metric("Orders", f"{orders:,.0f}")
c2.metric("GMV (₹)", f"₹{gmv:,.0f}")
c3.metric("AOV (₹)", f"₹{aov:,.2f}")
c4.metric("CM / Order (₹)", f"₹{cm_order:,.2f}")

st.divider()

# Delivery and customer metrics
details = pd.read_csv(detail_path) if detail_path.exists() else pd.DataFrame()

if not details.empty:
    for col, value in [
        ("city_clean", city),
        ("hour_band", band),
        ("week", week),
        ("experiment_group", group)
    ]:
        if value != "All":
            details = details[details[col] == value]

        on_time = (
        details["on_time"].fillna(False).mean() * 100
        if len(details) else 0
    )

    customer_order_counts = (
        details.groupby("customer_id")["order_id"].nunique()
    )

    repeat_rate = (
        (customer_order_counts >= 2).sum()
        / len(customer_order_counts) * 100
        if len(customer_order_counts) else 0
    )

    c5, c6 = st.columns(2)
    c5.metric("On-time Delivery", f"{on_time:.2f}%")
    c6.metric("Repeat Customer Rate", f"{repeat_rate:.2f}%")

st.divider()

# Charts
st.subheader("Orders by City")
st.bar_chart(f.groupby("city_clean")["orders"].sum())

st.subheader("Orders by Hour Band")
st.bar_chart(f.groupby("hour_band")["orders"].sum())

st.subheader("Weekly Orders by Experiment Group")

weekly = (
    f.groupby(["week", "experiment_group"])["orders"]
    .sum()
    .unstack(fill_value=0)
)

st.line_chart(weekly)

st.subheader("Contribution Margin by City")
st.bar_chart(f.groupby("city_clean")["cm_after_store"].sum())

st.divider()

# Summary
st.subheader("Dashboard Summary")
st.dataframe(f, use_container_width=True)

# Order details
st.subheader("Order-Level Details")

if not details.empty:

    st.caption(f"Showing first 200 of {len(details):,} filtered orders.")

    st.dataframe(
        details.head(200),
        use_container_width=True
    )

    csv = details.to_csv(index=False).encode("utf-8")

    st.download_button(
        label="Download All Order Details (CSV)",
        data=csv,
        file_name="zippto_order_details.csv",
        mime="text/csv"
    )

else:
    st.info("Order-level details are not available.")
