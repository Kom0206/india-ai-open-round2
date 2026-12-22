from pathlib import Path
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Zippto Night Owl - Round 2", layout="wide")
st.title("Zippto Night Owl - Operations & Experiment Dashboard")

cube_path = Path("outputs/dashboard_cube.csv")
if cube_path.exists():
    df = pd.read_csv(cube_path)
else:
    df = pd.DataFrame([
        {"city_clean": "Hyderabad", "hour_band": "Night (00-03)", "week": "W8", "orders": 5061, "gmv": 0.0, "cm_before_store": -263881.0, "unique_customers": 0, "aov": 0.0, "cm_per_order": -52.14},
        {"city_clean": "Gurugram", "hour_band": "Night (00-03)", "week": "W8", "orders": 5239, "gmv": 0.0, "cm_before_store": -265355.0, "unique_customers": 0, "aov": 0.0, "cm_per_order": -50.65},
        {"city_clean": "Mumbai", "hour_band": "Night (00-03)", "week": "W8", "orders": 8973, "gmv": 0.0, "cm_before_store": -84436.0, "unique_customers": 0, "aov": 0.0, "cm_per_order": -9.41},
        {"city_clean": "Bengaluru", "hour_band": "Night (00-03)", "week": "W8", "orders": 10070, "gmv": 0.0, "cm_before_store": -17824.0, "unique_customers": 0, "aov": 0.0, "cm_per_order": -1.77},
    ])

city = st.sidebar.selectbox("City", ["All"] + sorted(df["city_clean"].dropna().unique().tolist()))
band = st.sidebar.selectbox("Hour Band", ["All"] + sorted(df["hour_band"].dropna().unique().tolist()))
week = st.sidebar.selectbox("Week", ["All"] + sorted(df["week"].dropna().unique().tolist()))
group = st.sidebar.selectbox("Experiment Group", ["All", "control", "free_delivery"])

f = df.copy()
if city != "All": f = f[f["city_clean"] == city]
if band != "All": f = f[f["hour_band"] == band]
if week != "All": f = f[f["week"] == week]

orders_sum = int(f["orders"].sum()) if len(f) else 0
gmv_sum = float(f["gmv"].sum()) if len(f) else 0.0
cm_sum = float(f["cm_before_store"].sum()) if len(f) else 0.0
aov = gmv_sum / orders_sum if orders_sum else 0.0
cm_per_order = cm_sum / orders_sum if orders_sum else 0.0

c1, c2, c3, c4 = st.columns(4)
c1.metric("Orders", f"{orders_sum:,}")
c2.metric("GMV (INR)", f"{gmv_sum:,.0f}")
c3.metric("AOV (INR)", f"{aov:,.1f}")
c4.metric("CM / Order", f"{cm_per_order:,.2f}")
st.caption(f"Filters: City={city} | Band={band} | Week={week} | Group={group}")
st.dataframe(f, use_container_width=True)
