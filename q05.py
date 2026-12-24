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
clean["delivered_minutes"] = pd.to_numeric(
    clean["delivered_minutes"], errors="coerce"
)
clean["promised_minutes"] = pd.to_numeric(
    clean["promised_minutes"], errors="coerce"
)

# Delivered orders since launch
deliv = clean[
    (clean["status"] == "DELIVERED")
    & clean["ts_ist"].notna()
    & (clean["ts_ist"] >= pd.Timestamp("2026-09-28"))
].drop_duplicates("order_id").copy()

# Day and night
deliv["period"] = "day"
deliv.loc[deliv["ts_ist"].dt.hour < 4, "period"] = "night"

# On-time means delivered within promised minutes
deliv["on_time"] = (
    deliv["delivered_minutes"] <= deliv["promised_minutes"]
)

summary = deliv.groupby("period").agg(
    orders=("on_time", "count"),
    on_time_orders=("on_time", "sum"),
    on_time_pct=("on_time", lambda s: round(s.mean() * 100, 2))
)

print("Q5: On-time delivery percentage")
print(summary)