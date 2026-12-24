
import pandas as pd

df = pd.read_csv("data/orders.csv")
exp = pd.read_csv("data/experiment_assignment.csv")

# Remove test orders and exact duplicates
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

# Join experiment groups
data = clean.merge(
    exp[["customer_id", "experiment_group"]],
    on="customer_id",
    how="inner"
)

# Count delivered night orders since launch
night = data[
    (data["status"] == "DELIVERED")
    & data["ts_ist"].notna()
    & (data["ts_ist"] >= pd.Timestamp("2026-09-28"))
    & (data["ts_ist"].dt.hour < 4)
].copy()

# Count unique night orders per customer
counts = (
    night.groupby("customer_id")["order_id"]
    .nunique()
    .rename("night_orders")
)

# Include users with zero night orders
result = exp.copy()
result["night_orders"] = (
    result["customer_id"].map(counts).fillna(0)
)

summary = result.groupby("experiment_group").agg(
    assigned_users=("customer_id", "nunique"),
    total_night_orders=("night_orders", "sum"),
    mean_night_orders_per_user=("night_orders", "mean")
)

lift = (
    summary.loc["free_delivery", "mean_night_orders_per_user"]
    / summary.loc["control", "mean_night_orders_per_user"] - 1
) * 100

print("Q12: Delivered night order experiment results")
print(summary.round(4))
print(f"\nNight order lift: {lift:.2f}%")
