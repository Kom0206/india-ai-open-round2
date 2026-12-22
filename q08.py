import pandas as pd

df = pd.read_csv("data/orders.csv")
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
repeat_users = int((counts >= 2).sum())
total_night_users = int(len(counts))
repeat_rate = repeat_users / total_night_users * 100

print(f"Total night customers (>=1 order): {total_night_users}")
print(f"Repeat night customers (>=2 orders): {repeat_users}")
print(f"Single-order night customers (1 order): {total_night_users - repeat_users}")
print(f"Night repeat rate: {repeat_rate:.2f}%")