import json
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats

DATA_DIR = Path("data")
OUT_DIR = Path("outputs")
OUT_DIR.mkdir(exist_ok=True)

CITY_MAP = {
    "bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru",
    "mumbai": "Mumbai", "bombay": "Mumbai",
    "gurugram": "Gurugram", "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad", "hyd": "Hyderabad",
}

orders = pd.read_csv(DATA_DIR / "orders.csv")
stores = pd.read_csv(DATA_DIR / "stores.csv")
rider_cost = pd.read_csv(DATA_DIR / "cost_rider_by_hour.csv")
cost_sheet = json.loads((DATA_DIR / "cost_sheet.json").read_text())
exp = pd.read_csv(DATA_DIR / "experiment_assignment.csv")

# M1: Data quality audit counts
raw_n = len(orders)
test_mask = orders["is_test"].fillna(False).astype(bool)
test_n = int(test_mask.sum())
no_test = orders[~test_mask].copy()
dup_n = int(no_test["order_id"].duplicated(keep="first").sum())
clean = no_test.drop_duplicates(subset=["order_id"], keep="first").copy()

raw_utc_n = int(orders["created_at"].astype(str).str.strip().str.endswith("Z").sum())
city_norm_raw = orders["city"].astype(str).str.strip().str.lower()
city_non_canon_n = int((~city_norm_raw.map(CITY_MAP).notna()).sum())
refund_raw_n = int(((orders["gmv"] < 0) | (orders["status"] == "REFUNDED")).sum())
refund_clean_n = int(((clean["gmv"] < 0) | (clean["status"] == "REFUNDED")).sum())

audit = pd.DataFrame([
    {"issue": "test_orders", "affected_rows": test_n, "before": raw_n, "after": raw_n - test_n},
    {"issue": "duplicate_order_id", "affected_rows": dup_n, "before": raw_n - test_n, "after": len(clean)},
    {"issue": "utc_to_ist_rows", "affected_rows": raw_utc_n, "before": raw_n, "after": raw_n},
    {"issue": "city_spelling_non_canonical", "affected_rows": city_non_canon_n, "before": raw_n, "after": raw_n},
    {"issue": "refund_or_negative_rows", "affected_rows": refund_raw_n, "before": refund_raw_n, "after": refund_clean_n},
])
audit.to_csv(OUT_DIR / "m1_audit.csv", index=False)

is_utc = clean["created_at"].astype(str).str.strip().str.endswith("Z")
ts = pd.Series(pd.NaT, index=clean.index, dtype="datetime64[ns]")
ts.loc[is_utc] = pd.to_datetime(clean.loc[is_utc, "created_at"], utc=True).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
ts.loc[~is_utc] = pd.to_datetime(clean.loc[~is_utc, "created_at"])
clean["ts_ist"] = ts
clean["city_clean"] = clean["city"].astype(str).str.strip().str.lower().map(CITY_MAP)

# M2: Unit economics waterfall
launch = pd.Timestamp("2026-09-28 00:00:00")
deliv = clean[(clean["status"] == "DELIVERED") & (clean["ts_ist"] >= launch)].copy()
deliv["hour"] = deliv["ts_ist"].dt.hour
deliv["hour_band"] = np.where(deliv["hour"].between(0, 3), "Night (00-03)", "Day (04-23)")
deliv["week"] = "W" + (((deliv["ts_ist"] - launch).dt.days // 7) + 1).astype(str)
deliv = deliv.merge(rider_cost, on="hour", how="left")

gm = float(cost_sheet["gross_margin_on_goods"])
pkg = float(cost_sheet["packaging_cost_per_order"])
store_night_rate = float(cost_sheet["night_store_cost_per_store_per_night_inr"])

deliv["net_revenue"] = gm * (deliv["gmv"] - deliv["discount"].fillna(0)) + deliv["delivery_fee"].fillna(0)
deliv["packaging_cost"] = pkg
deliv["cm_before_store"] = deliv["net_revenue"] - deliv["rider_cost_per_order"] - deliv["packaging_cost"]

nights_active = deliv[deliv["hour_band"] == "Night (00-03)"]["ts_ist"].dt.date.nunique()
night_stores_by_city = stores[stores["night_enabled"]].groupby("city")["store_id"].nunique()
store_cost_by_city = (night_stores_by_city * nights_active * store_night_rate).to_dict()

m2 = deliv.groupby(["city_clean", "hour_band"], as_index=False).agg(
    orders=("order_id", "count"),
    gmv=("gmv", "sum"),
    net_revenue=("net_revenue", "sum"),
    rider_cost=("rider_cost_per_order", "sum"),
    packaging_cost=("packaging_cost", "sum"),
    cm_before_store=("cm_before_store", "sum"),
)
m2["store_cost"] = np.where(m2["hour_band"] == "Night (00-03)", m2["city_clean"].map(store_cost_by_city).fillna(0.0), 0.0)
m2["cm_total"] = m2["cm_before_store"] - m2["store_cost"]
m2["cm_per_order"] = m2["cm_total"] / m2["orders"]
m2.to_csv(OUT_DIR / "m2_unit_economics.csv", index=False)

# M4: Experiment summary & weekly novelty
night_deliv = deliv[deliv["hour_band"] == "Night (00-03)"].copy()
user_city = clean.groupby("customer_id")["city_clean"].first()
exp_df = exp.copy()
exp_df["city_clean"] = exp_df["customer_id"].map(user_city).fillna("Unknown")
ct = pd.crosstab(exp_df["city_clean"], exp_df["experiment_group"])
_, p_rand, _, _ = stats.chi2_contingency(ct)

u_agg = night_deliv.groupby("customer_id").agg(orders=("order_id", "count"), gmv=("gmv", "sum"), cm_before_store=("cm_before_store", "sum"))
u = exp_df.merge(u_agg, on="customer_id", how="left").fillna({"orders": 0, "gmv": 0.0, "cm_before_store": 0.0})
u["converted"] = (u["orders"] > 0).astype(float)
ctrl = u[u["experiment_group"] == "control"]
trt = u[u["experiment_group"] == "free_delivery"]

def row_stat(name, a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    _, p = stats.ttest_ind(b, a, equal_var=False)
    diff = b.mean() - a.mean()
    se = np.sqrt(a.var(ddof=1)/len(a) + b.var(ddof=1)/len(b))
    return {"metric": name, "control": a.mean(), "free_delivery": b.mean(), "diff": diff, "ci95_lo": diff - 1.96*se, "ci95_hi": diff + 1.96*se, "p_value": p}

m4_summary = pd.DataFrame([
    row_stat("conversion", ctrl["converted"], trt["converted"]),
    row_stat("frequency_orders_per_user", ctrl["orders"], trt["orders"]),
])
m4_summary["randomization_p"] = p_rand
m4_summary.to_csv(OUT_DIR / "m4_experiment_summary.csv", index=False)

grp_sizes = exp_df.groupby("experiment_group")["customer_id"].nunique().to_dict()
wk = (
    night_deliv.merge(exp[["customer_id", "experiment_group"]], on="customer_id", how="inner")
    .groupby(["week", "experiment_group"], as_index=False)
    .agg(orders=("order_id", "count"), gmv=("gmv", "sum"))
)
wk["orders_per_assigned_user"] = wk["orders"] / wk["experiment_group"].map(grp_sizes)
wk.to_csv(OUT_DIR / "m4_weekly_novelty.csv", index=False)

# M5: Dashboard cube
dash = deliv.groupby(["city_clean", "hour_band", "week"], as_index=False).agg(
    orders=("order_id", "count"),
    gmv=("gmv", "sum"),
    cm_before_store=("cm_before_store", "sum"),
    unique_customers=("customer_id", "nunique"),
)
dash["aov"] = dash["gmv"] / dash["orders"]
dash["cm_per_order"] = dash["cm_before_store"] / dash["orders"]
dash.to_csv(OUT_DIR / "dashboard_cube.csv", index=False)

print(f"Done. Nights counted: {nights_active} | Randomization p: {p_rand:.4f}")
