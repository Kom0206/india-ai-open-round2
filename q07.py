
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

# Clean data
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
    pd.to_datetime(clean.loc[legacy, "created_at"], utc=True, errors="coerce")
    .dt.tz_convert("Asia/Kolkata")
    .dt.tz_localize(None)
)
clean["ts_ist"] = ts

clean["gmv"] = pd.to_numeric(clean["gmv"], errors="coerce")
clean["discount"] = pd.to_numeric(clean["discount"], errors="coerce").fillna(0)
clean["delivery_fee"] = pd.to_numeric(
    clean["delivery_fee"], errors="coerce"
).fillna(0)

clean["city_clean"] = (
    clean["city"].astype(str).str.strip().str.lower().map(CITY_MAP)
)

# Match refunds to original orders
refunds = clean[
    clean["status"].eq("REFUNDED") | clean["gmv"].lt(0)
].copy()
refunds["original_id"] = refunds["order_id"].str.replace(
    r"-R$", "", regex=True
)
refund_map = refunds.groupby("original_id")["gmv"].sum()

# Delivered night orders since launch
launch = pd.Timestamp("2026-09-28")
night = clean[
    clean["status"].eq("DELIVERED")
    & clean["ts_ist"].notna()
    & (clean["ts_ist"] >= launch)
    & (clean["ts_ist"].dt.hour < 4)
].drop_duplicates("order_id").copy()

night["refund_gmv"] = night["order_id"].map(refund_map).fillna(0)
night["hour"] = night["ts_ist"].dt.hour
night = night.merge(rc, on="hour", how="left")

night["net_rev"] = (
    cs["gross_margin_on_goods"]
    * (night["gmv"] + night["refund_gmv"] - night["discount"])
    + night["delivery_fee"]
)

night["cm_before_store"] = (
    night["net_rev"]
    - night["rider_cost_per_order"]
    - cs["packaging_cost_per_order"]
)

# Calculate store cost separately for each city
stores["city_clean"] = (
    stores["city"].astype(str).str.strip().str.lower().map(CITY_MAP)
)
night_stores = stores[stores["night_enabled"].astype(str).str.lower().isin(
    ["true", "1", "yes", "y"]
)]

last_date = clean["ts_ist"].max().normalize()
nights = len(pd.date_range(launch, last_date, freq="D"))

store_cost = (
    night_stores.groupby("city_clean")["store_id"].nunique()
    * nights
    * cs["night_store_cost_per_store_per_night_inr"]
)

# City-wise contribution margin
summary = night.groupby("city_clean").agg(
    night_orders=("order_id", "nunique"),
    cm_before_store=("cm_before_store", "sum")
)

summary["night_store_cost"] = store_cost
summary["night_store_cost"] = summary["night_store_cost"].fillna(0)
summary["total_cm"] = (
    summary["cm_before_store"] - summary["night_store_cost"]
)
summary["cm_per_night_order"] = (
    summary["total_cm"] / summary["night_orders"]
)

summary = summary.sort_values("cm_per_night_order")

summary.to_csv("outputs/q07_city_night_margin.csv")

print(f"Nights counted: {nights}")
print("\nCorrected city-wise night economics:")
print(summary.round(2))
print(
    "\nMost negative city:",
    summary.index[0],
    f"(₹{summary['cm_per_night_order'].iloc[0]:.2f} per order)"
)
