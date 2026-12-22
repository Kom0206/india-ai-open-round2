import json
import pandas as pd

CITY_MAP = {
    "bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru",
    "mumbai": "Mumbai", "bombay": "Mumbai",
    "gurugram": "Gurugram", "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad", "hyd": "Hyderabad",
}

df = pd.read_csv("data/orders.csv")
stores = pd.read_csv("data/stores.csv")
rc = pd.read_csv("data/cost_rider_by_hour.csv")
cs = json.load(open("data/cost_sheet.json", encoding="utf-8"))

df = df[~df["is_test"].astype(bool)].drop_duplicates(subset=["order_id"], keep="first").copy()
is_z = df["created_at"].astype(str).str.strip().str.endswith("Z")
ts = pd.Series(pd.NaT, index=df.index, dtype="datetime64[ns]")
ts.loc[is_z] = pd.to_datetime(df.loc[is_z, "created_at"], utc=True).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
ts.loc[~is_z] = pd.to_datetime(df.loc[~is_z, "created_at"])

launch_dt = pd.Timestamp("2026-09-28 00:00:00")
night = df[(df["status"] == "DELIVERED") & (ts >= launch_dt) & (ts.dt.hour.between(0, 3))].copy()
night["ts_ist"] = ts.loc[night.index]
night["hour"] = night["ts_ist"].dt.hour
night["city_clean"] = night["city"].astype(str).str.strip().str.lower().map(CITY_MAP)

nights_since_launch = (pd.Timestamp("2026-11-22").date() - launch_dt.date()).days + 1
night = night.merge(rc, on="hour", how="left")

net_rev = (
    cs["gross_margin_on_goods"] * (night["gmv"] - night["discount"].fillna(0))
    + night["delivery_fee"].fillna(0)
)
night["cm_before_store"] = net_rev - night["rider_cost_per_order"] - cs["packaging_cost_per_order"]

city_store_cost = (
    stores[stores["night_enabled"]].groupby("city")["store_id"].count()
    * nights_since_launch
    * cs["night_store_cost_per_store_per_night_inr"]
)
city_orders = night.groupby("city_clean")["order_id"].count()
city_cm = night.groupby("city_clean")["cm_before_store"].sum() - city_store_cost

summary = pd.DataFrame({
    "night_orders": city_orders,
    "cm_before_store": night.groupby("city_clean")["cm_before_store"].sum(),
    "night_store_cost": city_store_cost,
    "cm_per_night_order": city_cm / city_orders,
}).sort_values("cm_per_night_order")

print(summary.round(2))
print(f"\nMost negative city: {summary.index[0]} ({summary['cm_per_night_order'].iloc[0]:.2f})")