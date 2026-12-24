import pandas as pd

df = pd.read_csv("data/orders.csv")

# Cleaning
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

# Delivered orders since launch
deliv = clean[
    (clean["status"] == "DELIVERED")
    & clean["ts_ist"].notna()
    & (clean["ts_ist"] >= pd.Timestamp("2026-09-28"))
].drop_duplicates("order_id").copy()

# Day and night classification
deliv["period"] = "day"
deliv.loc[deliv["ts_ist"].dt.hour < 4, "period"] = "night"

# Average order value
summary = deliv.groupby("period")["gmv"].agg(
    orders="count",
    average_gmv="mean"
).round(2)

print("Q4: Average order value (GMV)")
print(summary)