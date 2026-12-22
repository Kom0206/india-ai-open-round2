import pandas as pd

CITY_MAP = {
    "bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru",
    "mumbai": "Mumbai", "bombay": "Mumbai",
    "gurugram": "Gurugram", "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad", "hyd": "Hyderabad",
}

df = pd.read_csv("data/orders.csv")
df = df[~df["is_test"].astype(bool)].drop_duplicates(subset=["order_id"], keep="first").copy()

is_z = df["created_at"].astype(str).str.strip().str.endswith("Z")
ts = pd.Series(pd.NaT, index=df.index, dtype="datetime64[ns]")
ts.loc[is_z] = pd.to_datetime(df.loc[is_z, "created_at"], utc=True).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
ts.loc[~is_z] = pd.to_datetime(df.loc[~is_z, "created_at"])

df["ts_ist"] = ts
df["city_clean"] = df["city"].astype(str).str.strip().str.lower().map(CITY_MAP)

launch = df[df["ts_ist"] >= pd.Timestamp("2026-09-28 00:00:00")].copy()
ranked = launch.groupby("city_clean")["gmv"].sum().sort_values(ascending=False)

print(ranked.round(2))