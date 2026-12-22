import pandas as pd

df = pd.read_csv("data/orders.csv")
exp = pd.read_csv("data/experiment_assignment.csv")

df = df[~df["is_test"].astype(bool)].drop_duplicates(subset=["order_id"], keep="first").copy()

is_z = df["created_at"].astype(str).str.strip().str.endswith("Z")
ts = pd.Series(pd.NaT, index=df.index, dtype="datetime64[ns]")
ts.loc[is_z] = pd.to_datetime(df.loc[is_z, "created_at"], utc=True).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
ts.loc[~is_z] = pd.to_datetime(df.loc[~is_z, "created_at"])

night = df[
    (df["status"] == "DELIVERED")
    & (ts >= pd.Timestamp("2026-09-28 00:00:00"))
    & (ts.dt.hour.between(0, 3))
]

counts = night.groupby("customer_id")["order_id"].count()
merged = exp.assign(night_orders=exp["customer_id"].map(counts).fillna(0))

summary = merged.groupby("experiment_group")["night_orders"].agg(
    assigned_users="count",
    total_night_orders="sum",
    mean_night_orders_per_user="mean",
)
lift_pct = (
    summary.loc["free_delivery", "mean_night_orders_per_user"]
    / summary.loc["control", "mean_night_orders_per_user"]
    - 1
) * 100

print(summary.round(4))
print(f"Lift: {lift_pct:.2f}%")