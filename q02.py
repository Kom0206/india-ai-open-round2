
import pandas as pd

CITY_MAP = {
    "bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru",
    "mumbai": "Mumbai", "bombay": "Mumbai",
    "gurugram": "Gurugram", "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad", "hyd": "Hyderabad",
}

df = pd.read_csv("data/orders.csv")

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
    pd.to_datetime(clean.loc[legacy, "created_at"], utc=True, errors="coerce")
    .dt.tz_convert("Asia/Kolkata")
    .dt.tz_localize(None)
)

clean["ts_ist"] = ts
clean["gmv"] = pd.to_numeric(clean["gmv"], errors="coerce")

# Match refunds to original orders
refunds = clean[
    clean["status"].eq("REFUNDED") | clean["gmv"].lt(0)
].copy()

refunds["original_id"] = refunds["order_id"].str.replace(
    r"-R$", "", regex=True
)
refund_map = refunds.groupby("original_id")["gmv"].sum()

# Keep unique delivered orders since launch
launch = pd.Timestamp("2026-09-28")

delivered = clean[
    clean["status"].eq("DELIVERED")
    & clean["ts_ist"].notna()
    & (clean["ts_ist"] >= launch)
].drop_duplicates("order_id").copy()

delivered["refund_gmv"] = (
    delivered["order_id"].map(refund_map).fillna(0)
)

delivered["city_clean"] = (
    delivered["city"].astype(str).str.strip().str.lower().map(CITY_MAP)
)

delivered["net_gmv"] = (
    delivered["gmv"] + delivered["refund_gmv"]
)

result = (
    delivered.groupby("city_clean")["net_gmv"]
    .sum()
    .sort_values(ascending=False)
)

result.to_csv("outputs/q02_net_gmv_by_city.csv")

print("Q2: Net GMV by city since launch")
print(result.round(2))
