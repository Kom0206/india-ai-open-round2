import pandas as pd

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

# Delivered orders since launch
launch = pd.Timestamp("2026-09-28")

deliv = clean[
    (clean["status"] == "DELIVERED")
    & clean["ts_ist"].notna()
    & (clean["ts_ist"] >= launch)
].drop_duplicates("order_id").copy()

# Night = 00:00 to before 04:00 IST
is_night = deliv["ts_ist"].dt.hour < 4

night_orders = int(is_night.sum())
total_orders = len(deliv)

print("Q3: Night order share since launch")
print("Night orders:", night_orders)
print("Total delivered orders:", total_orders)
print(f"Night order share: {night_orders / total_orders * 100:.2f}%")