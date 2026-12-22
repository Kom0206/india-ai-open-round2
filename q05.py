import pandas as pd

df = pd.read_csv("data/orders.csv")
df = df[~df["is_test"].astype(bool)].drop_duplicates(subset=["order_id"], keep="first").copy()

is_z = df["created_at"].astype(str).str.strip().str.endswith("Z")
ts = pd.Series(pd.NaT, index=df.index, dtype="datetime64[ns]")
ts.loc[is_z] = pd.to_datetime(df.loc[is_z, "created_at"], utc=True).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
ts.loc[~is_z] = pd.to_datetime(df.loc[~is_z, "created_at"])

deliv = df[(df["status"] == "DELIVERED") & (ts >= pd.Timestamp("2026-09-28 00:00:00"))].copy()
deliv["period"] = ts.loc[deliv.index].dt.hour.between(0, 3).map({True: "night", False: "day"})
deliv["on_time"] = deliv["delivered_minutes"] <= deliv["promised_minutes"]

summary = deliv.groupby("period").agg(
    orders=("on_time", "count"),
    on_time_orders=("on_time", "sum"),
    on_time_pct=("on_time", lambda s: round(s.mean() * 100, 2)),
)
print(summary)