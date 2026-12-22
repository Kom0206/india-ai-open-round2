import pandas as pd

df = pd.read_csv("data/orders.csv")
df = df[~df["is_test"].astype(bool)].drop_duplicates(subset=["order_id"], keep="first").copy()

is_z = df["created_at"].astype(str).str.strip().str.endswith("Z")
ts = pd.Series(pd.NaT, index=df.index, dtype="datetime64[ns]")
ts.loc[is_z] = pd.to_datetime(df.loc[is_z, "created_at"], utc=True).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
ts.loc[~is_z] = pd.to_datetime(df.loc[~is_z, "created_at"])

launch = df[ts >= pd.Timestamp("2026-09-28 00:00:00")].copy()
launch["period"] = ts.loc[launch.index].dt.hour.between(0, 3).map({True: "night", False: "day"})

gross = launch.loc[launch["gmv"] > 0].groupby("period")["gmv"].sum()
refunded = (
    launch.loc[(launch["status"] == "REFUNDED") | (launch["gmv"] < 0)]
    .groupby("period")["gmv"]
    .sum()
    .abs()
)

summary = pd.DataFrame({
    "gross_gmv": gross,
    "refunded_gmv_abs": refunded,
    "refund_rate_pct": (refunded / gross) * 100,
})
print(summary.round(2))