
import json
import pandas as pd

# Load data
df = pd.read_csv("data/orders.csv")
stores = pd.read_csv("data/stores.csv")
rc = pd.read_csv("data/cost_rider_by_hour.csv")
cs = json.load(open("data/cost_sheet.json", encoding="utf-8"))

# Remove test orders and exact duplicate rows
is_test = df["is_test"].astype(str).str.strip().str.lower().isin(
    ["true", "1", "yes", "y"]
)
clean = df.loc[~is_test].drop_duplicates().copy()

# Convert timestamps to IST
ts = pd.Series(pd.NaT, index=clean.index, dtype="datetime64[ns]")

app = clean["source_system"].eq("app")
legacy = clean["source_system"].eq("legacy_pos")

ts.loc[app] = pd.to_datetime(
    clean.loc[app, "created_at"], errors="coerce"
)

ts.loc[legacy] = (
    pd.to_datetime(
        clean.loc[legacy, "created_at"], utc=True, errors="coerce"
    )
    .dt.tz_convert("Asia/Kolkata")
    .dt.tz_localize(None)
)

clean["ts_ist"] = ts
clean["gmv"] = pd.to_numeric(clean["gmv"], errors="coerce")
clean["discount"] = pd.to_numeric(clean["discount"], errors="coerce").fillna(0)
clean["delivery_fee"] = pd.to_numeric(
    clean["delivery_fee"], errors="coerce"
).fillna(0)

launch = pd.Timestamp("2026-09-28")

# Match refunds to original orders
refunds = clean[
    clean["status"].eq("REFUNDED") | clean["gmv"].lt(0)
].copy()

refunds["original_id"] = refunds["order_id"].str.replace(
    r"-R$", "", regex=True
)

refund_map = refunds.groupby("original_id")["gmv"].sum()

# Keep delivered orders since launch
deliv = clean[
    clean["status"].eq("DELIVERED")
    & clean["ts_ist"].notna()
    & (clean["ts_ist"] >= launch)
].drop_duplicates("order_id").copy()

deliv["refund_gmv"] = (
    deliv["order_id"].map(refund_map).fillna(0)
)

deliv["hour"] = deliv["ts_ist"].dt.hour
deliv["period"] = deliv["hour"].between(0, 3).map(
    {True: "night", False: "day"}
)

# Calculate revenue and variable costs
deliv = deliv.merge(rc, on="hour", how="left")

deliv["net_rev"] = (
    cs["gross_margin_on_goods"]
    * (deliv["gmv"] + deliv["refund_gmv"] - deliv["discount"])
    + deliv["delivery_fee"]
)

deliv["cm_before_store"] = (
    deliv["net_rev"]
    - deliv["rider_cost_per_order"]
    - cs["packaging_cost_per_order"]
)

# Include every night from launch through the last dataset date
last_date = clean["ts_ist"].max().normalize()
nights = len(pd.date_range(launch, last_date, freq="D"))

night_stores = int(stores["night_enabled"].sum())
store_cost = (
    night_stores * nights
    * cs["night_store_cost_per_store_per_night_inr"]
)

# Summarise day and night economics
summary = deliv.groupby("period").agg(
    orders=("order_id", "count"),
    net_revenue=("net_rev", "sum"),
    rider_cost=("rider_cost_per_order", "sum"),
    cm_before_store=("cm_before_store", "sum")
)

summary["packaging_cost"] = (
    summary["orders"] * cs["packaging_cost_per_order"]
)

summary["night_store_cost"] = 0.0
summary.loc["night", "night_store_cost"] = store_cost

summary["total_cm"] = (
    summary["cm_before_store"] - summary["night_store_cost"]
)

summary["cm_per_order"] = (
    summary["total_cm"] / summary["orders"]
)

print(
    f"Night-enabled stores: {night_stores} | "
    f"Nights: {nights} | "
    f"Night store cost: ₹{store_cost:,.2f}"
)
print("\nCorrected Q6 results:")
print(summary.round(2))
