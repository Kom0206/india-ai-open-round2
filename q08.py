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

# Delivered night orders since launch
night = clean[
    (clean["status"] == "DELIVERED")
    & clean["ts_ist"].notna()
    & (clean["ts_ist"] >= pd.Timestamp("2026-09-28"))
    & (clean["ts_ist"].dt.hour < 4)
].drop_duplicates("order_id").copy()

# Count night orders per customer
counts = night.groupby("customer_id")["order_id"].nunique()

total_users = len(counts)
repeat_users = int((counts >= 2).sum())
single_users = int((counts == 1).sum())
repeat_rate = repeat_users / total_users * 100

print("Q8: Night repeat rate")
print("Total night customers:", total_users)
print("Repeat night customers:", repeat_users)
print("Single-order night customers:", single_users)
print(f"Night repeat rate: {repeat_rate:.2f}%")