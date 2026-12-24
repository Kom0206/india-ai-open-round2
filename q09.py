import pandas as pd

df = pd.read_csv("data/orders.csv")

# Cleaning
is_test = df["is_test"].astype(str).str.strip().str.lower().isin(
    ["true", "1", "yes", "y"]
)
clean = df.loc[~is_test].drop_duplicates().copy()

clean["gmv"] = pd.to_numeric(clean["gmv"], errors="coerce")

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

# Match refunds to original orders
refunds = clean[
    clean["status"].eq("REFUNDED") | clean["gmv"].lt(0)
].copy()

refunds["original_id"] = refunds["order_id"].str.replace(
    r"-R$", "", regex=True
)
refund_map = refunds.groupby("original_id")["gmv"].sum()

# Delivered orders since launch
deliv = clean[
    (clean["status"] == "DELIVERED")
    & clean["ts_ist"].notna()
    & (clean["ts_ist"] >= pd.Timestamp("2026-09-28"))
].drop_duplicates("order_id").copy()

# Attach refunds to original orders
deliv["refund_gmv"] = (
    deliv["order_id"].map(refund_map).fillna(0)
)

# Classify using original order time
deliv["period"] = "day"
deliv.loc[deliv["ts_ist"].dt.hour < 4, "period"] = "night"

summary = deliv.groupby("period").agg(
    gross_gmv=("gmv", "sum"),
    refunded_gmv=("refund_gmv", "sum")
)

summary["refunded_gmv_abs"] = summary["refunded_gmv"].abs()
summary["refund_rate_pct"] = (
    summary["refunded_gmv_abs"] / summary["gross_gmv"] * 100
)

print("Q9: Refund rate by day and night")
print(summary[["gross_gmv", "refunded_gmv_abs", "refund_rate_pct"]].round(2))