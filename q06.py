import json
import pandas as pd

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
deliv = df[(df["status"] == "DELIVERED") & (ts >= launch_dt)].copy()
deliv["ts_ist"] = ts.loc[deliv.index]
deliv["hour"] = deliv["ts_ist"].dt.hour
deliv["period"] = deliv["hour"].between(0, 3).map({True: "night", False: "day"})

nights_since_launch = (deliv["ts_ist"].dt.date.max() - launch_dt.date()).days + 1
n_night_stores = int(stores["night_enabled"].sum())
night_store_cost = n_night_stores * nights_since_launch * cs["night_store_cost_per_store_per_night_inr"]

deliv = deliv.merge(rc, on="hour", how="left")
deliv["net_rev"] = (
    cs["gross_margin_on_goods"] * (deliv["gmv"] - deliv["discount"].fillna(0))
    + deliv["delivery_fee"].fillna(0)
)
deliv["cm_before_store"] = deliv["net_rev"] - deliv["rider_cost_per_order"] - cs["packaging_cost_per_order"]

summary = deliv.groupby("period").agg(
    orders=("order_id", "count"),
    net_rev=("net_rev", "sum"),
    rider_cost=("rider_cost_per_order", "sum"),
    pkg_cost=("order_id", lambda s: len(s) * cs["packaging_cost_per_order"]),
    cm_before_store=("cm_before_store", "sum"),
)
summary["night_store_cost"] = 0.0
summary.loc["night", "night_store_cost"] = night_store_cost
summary["total_cm"] = summary["cm_before_store"] - summary["night_store_cost"]
summary["cm_per_order"] = summary["total_cm"] / summary["orders"]

print(f"Night-enabled stores: {n_night_stores} | Nights since launch: {nights_since_launch} | Fixed night store cost: {night_store_cost:,.2f}")
print(summary.round(2))