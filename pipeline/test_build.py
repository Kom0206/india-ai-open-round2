
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

# Project folders
DATA_DIR = Path("data")
OUT_DIR = Path("outputs")
OUT_DIR.mkdir(exist_ok=True)

# Business configuration
LAUNCH = pd.Timestamp("2026-09-28 00:00:00")

CITY_MAP = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "gurugram": "Gurugram",
    "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
}

# Load datasets
orders = pd.read_csv(DATA_DIR / "orders.csv")
stores = pd.read_csv(DATA_DIR / "stores.csv")
rider_cost = pd.read_csv(DATA_DIR / "cost_rider_by_hour.csv")
exp = pd.read_csv(DATA_DIR / "experiment_assignment.csv")

cost_sheet = json.loads(
    (DATA_DIR / "cost_sheet.json").read_text(encoding="utf-8")
)

print("Section 1 completed: All datasets loaded.")

print("Orders:", orders.shape)
print("Stores:", stores.shape)
print("Experiment:", exp.shape)
print("Rider costs:", rider_cost.shape)

# SECTION 2: HELPER FUNCTIONS

def as_bool(series):
    return series.astype(str).str.strip().str.lower().isin(
        ["true", "1", "yes", "y"]
    )


def convert_to_ist(df):
    result = pd.Series(pd.NaT, index=df.index, dtype="datetime64[ns]")

    app = df["source_system"].eq("app")
    legacy = df["source_system"].eq("legacy_pos")

    result.loc[app] = pd.to_datetime(
        df.loc[app, "created_at"], errors="coerce"
    )

    result.loc[legacy] = (
        pd.to_datetime(
            df.loc[legacy, "created_at"],
            utc=True,
            errors="coerce"
        )
        .dt.tz_convert("Asia/Kolkata")
        .dt.tz_localize(None)
    )

    return result


def compare_metric(name, control, treatment):
    a = np.asarray(control, dtype=float)
    b = np.asarray(treatment, dtype=float)

    a = a[np.isfinite(a)]
    b = b[np.isfinite(b)]

    if len(a) == 0 or len(b) == 0:
        return {"metric": name, "control": np.nan,
                "free_delivery": np.nan, "difference": np.nan,
                "p_value": np.nan}

    difference = b.mean() - a.mean()

    p = (
        stats.ttest_ind(b, a, equal_var=False).pvalue
        if len(a) > 1 and len(b) > 1 else np.nan
    )

    return {
        "metric": name,
        "control": a.mean(),
        "free_delivery": b.mean(),
        "difference": difference,
        "p_value": p
    }


print("Section 2 completed: Helper functions ready.")


# SECTION 3: M1 - DATA QUALITY AND CLEANING

raw_n = len(orders)

orders["is_test_clean"] = as_bool(orders["is_test"])
test_n = int(orders["is_test_clean"].sum())

clean = orders.loc[~orders["is_test_clean"]].copy()

exact_duplicates = int(clean.duplicated().sum())
clean = clean.drop_duplicates().copy()

clean["city_original"] = clean["city"].astype(str).str.strip()
clean["city_clean"] = clean["city_original"].str.lower().map(CITY_MAP)

clean["ts_ist"] = convert_to_ist(clean)

refund_mask = (
    clean["status"].eq("REFUNDED")
    | pd.to_numeric(clean["gmv"], errors="coerce").lt(0)
)

duplicate_ids = int(clean["order_id"].duplicated().sum())

audit = pd.DataFrame([
    ["Raw rows", raw_n],
    ["Test orders removed", test_n],
    ["Exact duplicates removed", exact_duplicates],
    ["Repeated order ID rows", duplicate_ids],
    ["Unknown city rows", int(clean["city_clean"].isna().sum())],
    ["Invalid timestamps", int(clean["ts_ist"].isna().sum())],
    ["Refund rows preserved", int(refund_mask.sum())]
], columns=["issue", "affected_rows"])

audit.to_csv(OUT_DIR / "m1_audit.csv", index=False)
clean.to_csv(OUT_DIR / "cleaned_orders.csv", index=False)

print("\nSection 3 completed: Data cleaning finished.")
print(audit.to_string(index=False))
print("Cleaned rows:", len(clean))



# SECTION 4: M2 - UNIT ECONOMICS

# 1. Prepare delivered orders
deliv = clean[
    (clean["status"] == "DELIVERED") &
    (clean["ts_ist"].notna()) &
    (clean["ts_ist"] >= LAUNCH)
].copy()

deliv = deliv.drop_duplicates("order_id").copy()

deliv["hour"] = deliv["ts_ist"].dt.hour
deliv["order_date"] = deliv["ts_ist"].dt.normalize()

deliv["hour_band"] = np.where(
    deliv["hour"].between(0, 3),
    "Night (00-03)",
    "Day (04-23)"
)

deliv["week"] = (
    "W" + (
        (deliv["order_date"] - LAUNCH.normalize()).dt.days // 7 + 1
    ).astype(int).astype(str)
)

# 2. Identify and link refund transactions
refunds = clean[
    (clean["status"] == "REFUNDED") |
    (pd.to_numeric(clean["gmv"], errors="coerce") < 0)
].copy()

refunds["gmv"] = pd.to_numeric(
    refunds["gmv"], errors="coerce"
).fillna(0)

# Remove -R suffix to identify original order
refunds["original_id"] = (
    refunds["order_id"].astype(str).str.replace(r"-R$", "", regex=True)
)

refund_totals = refunds.groupby("original_id")["gmv"].sum()

deliv["refund_gmv"] = (
    deliv["order_id"].map(refund_totals).fillna(0)
)

orphan_refunds = refunds[
    ~refunds["original_id"].isin(deliv["order_id"])
].copy()

orphan_refunds.to_csv(
    OUT_DIR / "m2_unmatched_refunds.csv",
    index=False
)

# 3. Calculate revenue and order costs
deliv = deliv.merge(
    rider_cost[["hour", "rider_cost_per_order"]],
    on="hour",
    how="left",
    validate="many_to_one"
)

if deliv["rider_cost_per_order"].isna().any():
    raise ValueError("Missing rider cost for some hours.")

deliv["net_revenue"] = (
    float(cost_sheet["gross_margin_on_goods"])
    * (
        deliv["gmv"] + deliv["refund_gmv"]
        - deliv["discount"]
    )
    + deliv["delivery_fee"]
)

deliv["packaging_cost"] = float(
    cost_sheet["packaging_cost_per_order"]
)

deliv["cm_before_store"] = (
    deliv["net_revenue"]
    - deliv["rider_cost_per_order"]
    - deliv["packaging_cost"]
)

# 4. Calculate every night-enabled store-night
night_orders = deliv[
    deliv["hour_band"] == "Night (00-03)"
].copy()

night_stores = stores[
    as_bool(stores["night_enabled"])
].copy()

night_stores["city_clean"] = (
    night_stores["city"].astype(str).str.strip().str.lower().map(CITY_MAP)
)


last_date = clean["ts_ist"].dropna().max()

night_dates = pd.date_range(
    LAUNCH.normalize(),
    last_date.normalize(),
    freq="D"
)

store_nights = (
    night_stores.assign(key=1)
    .merge(
        pd.DataFrame({
            "order_date": night_dates,
            "key": 1
        }),
        on="key"
    )
    .drop(columns="key")
)

store_nights["store_cost"] = float(
    cost_sheet["night_store_cost_per_store_per_night_inr"]
)

order_counts = (
    night_orders.groupby(["store_id", "order_date"])
    .size()
    .rename("night_orders")
    .reset_index()
)

store_nights = store_nights.merge(
    order_counts,
    on=["store_id", "order_date"],
    how="left"
)

store_nights["night_orders"] = (
    store_nights["night_orders"].fillna(0)
)

store_nights["zero_order_night"] = (
    store_nights["night_orders"] == 0
)

store_nights["cost_per_order"] = np.where(
    store_nights["night_orders"] > 0,
    store_nights["store_cost"] / store_nights["night_orders"],
    0
)

store_nights.to_csv(
    OUT_DIR / "m2_store_night_costs.csv",
    index=False
)

# 5. Allocate store costs to individual orders
allocation = store_nights[
    ["store_id", "order_date", "cost_per_order"]
]

deliv = deliv.merge(
    allocation,
    on=["store_id", "order_date"],
    how="left",
    validate="many_to_one"
)

deliv["cost_per_order"] = (
    deliv["cost_per_order"].fillna(0)
)

deliv["cm_after_store"] = (
    deliv["cm_before_store"] - deliv["cost_per_order"]
)

# 6. Prepare city and hour-band profitability
m2 = (
    deliv.groupby(
        ["city_clean", "hour_band"],
        as_index=False
    )
    .agg(
        orders=("order_id", "nunique"),
        net_revenue=("net_revenue", "sum"),
        rider_cost=("rider_cost_per_order", "sum"),
        packaging_cost=("packaging_cost", "sum"),
        cm_before_store=("cm_before_store", "sum")
    )
)

# Include full store costs, even for zero-order nights
city_store_cost = (
    store_nights.groupby("city_clean")["store_cost"].sum()
)

m2["city_clean"].map(city_store_cost).fillna(0)   #mapping line

m2["store_cost"] = np.where(
    m2["hour_band"] == "Night (00-03)",
    m2["city_clean"].map(city_store_cost).fillna(0),
    0
)

m2["cm_after_store"] = (
    m2["cm_before_store"] - m2["store_cost"]
)

m2["cm_per_order"] = (
    m2["cm_after_store"] / m2["orders"].replace(0, np.nan)
)

m2.to_csv(
    OUT_DIR / "m2_unit_economics.csv",
    index=False
)

# 7. Overall night profitability
night_store_cost = float(store_nights["store_cost"].sum())
night_cm_before = float(night_orders["cm_before_store"].sum())

night_summary = pd.DataFrame([{
    "night_orders": night_orders["order_id"].nunique(),
    "night_store_cost": night_store_cost,
    "zero_order_store_nights": int(
        store_nights["zero_order_night"].sum()
    ),
    "unmatched_refund_rows": len(orphan_refunds),
    "night_cm_before_store": night_cm_before,
    "night_cm_after_store": (
        night_cm_before - night_store_cost
    )
}])

night_summary.to_csv(
    OUT_DIR / "m2_night_overall_summary.csv",
    index=False
)

print("\nSection 4 completed: Unit economics calculated.")
print(m2.to_string(index=False))
print("\nNight summary:")
print(night_summary.to_string(index=False))


# SECTION 5: M4 - EXPERIMENT ANALYSIS

# Attach experiment groups to delivered orders
m4_deliv = deliv.merge(
    exp[["customer_id", "experiment_group"]],
    on="customer_id",
    how="inner"
)

# Customer-level metrics
customer_orders = (
    m4_deliv.groupby("customer_id")
    .agg(
        orders=("order_id", "nunique"),
        gmv=("gmv", "sum"),
        cm=("cm_after_store", "sum"),
        night_orders=("hour_band",
                      lambda x: (x == "Night (00-03)").sum())
    )
    .reset_index()
)

# Include users with zero delivered orders
customer_metrics = exp.merge(
    customer_orders,
    on="customer_id",
    how="left"
)

for col in ["orders", "gmv", "cm", "night_orders"]:
    customer_metrics[col] = customer_metrics[col].fillna(0)

customer_metrics["converted"] = (
    customer_metrics["orders"] > 0
).astype(int)

customer_metrics["cm_per_user"] = customer_metrics["cm"]

customer_metrics["aov"] = np.where(
    customer_metrics["orders"] > 0,
    customer_metrics["gmv"] / customer_metrics["orders"],
    np.nan
)

# Group-level summary
summary = customer_metrics.groupby("experiment_group").agg(
    assigned_users=("customer_id", "nunique"),
    converted_users=("converted", "sum"),
    delivered_orders=("orders", "sum"),
    total_gmv=("gmv", "sum"),
    total_cm=("cm", "sum"),
    orders_per_user=("orders", "mean"),
    cm_per_user=("cm_per_user", "mean"),
    night_orders_per_user=("night_orders", "mean")
)

summary["conversion_pct"] = (
    summary["converted_users"] /
    summary["assigned_users"] * 100
)

summary["aov"] = (
    summary["total_gmv"] /
    summary["delivered_orders"]
)

summary["cm_per_order"] = (
    summary["total_cm"] /
    summary["delivered_orders"]
)

summary.to_csv(
    OUT_DIR / "m4_experiment_summary.csv"
)

# Statistical comparisons
control = customer_metrics[
    customer_metrics["experiment_group"] == "control"
]

treatment = customer_metrics[
    customer_metrics["experiment_group"] == "free_delivery"
]

# Conversion significance test
table = [
    [int(treatment["converted"].sum()),
     int((treatment["converted"] == 0).sum())],
    [int(control["converted"].sum()),
     int((control["converted"] == 0).sum())]
]

conversion_p = stats.chi2_contingency(table)[1]

# Other per-user comparisons
def p_value(a, b):
    return stats.ttest_ind(
        a, b, equal_var=False, nan_policy="omit"
    ).pvalue

print("\nM4: Experiment comparison")
print(summary.round(4).to_string())

print("\nStatistical significance:")
print("Conversion p-value:",
      f"{conversion_p:.6g}")

print("Orders per user p-value:",
      f"{p_value(treatment['orders'], control['orders']):.6g}")

print("AOV p-value:",
      f"{p_value(treatment['aov'], control['aov']):.6g}")

print("CM per user p-value:",
      f"{p_value(treatment['cm_per_user'], control['cm_per_user']):.6g}")

print("Night orders per user p-value:",
      f"{p_value(treatment['night_orders'], control['night_orders']):.6g}")


# Night order lift and confidence interval
control_mean = control["night_orders"].mean()
treatment_mean = treatment["night_orders"].mean()

lift = (treatment_mean / control_mean - 1) * 100

difference = treatment_mean - control_mean

se = np.sqrt(
    treatment["night_orders"].var(ddof=1) / len(treatment)
    + control["night_orders"].var(ddof=1) / len(control)
)

df_welch = (
    treatment["night_orders"].var(ddof=1) / len(treatment)
    + control["night_orders"].var(ddof=1) / len(control)
) ** 2 / (
    (treatment["night_orders"].var(ddof=1) / len(treatment)) ** 2
    / (len(treatment) - 1)
    + (control["night_orders"].var(ddof=1) / len(control)) ** 2
    / (len(control) - 1)
)

margin = stats.t.ppf(0.975, df_welch) * se

print(f"\nNight order lift: {lift:.2f}%")
print(
    f"95% CI for difference: "
    f"{difference - margin:.4f} to {difference + margin:.4f}"
)


# Weekly night-order trend
m4_night = m4_deliv[
    m4_deliv["hour_band"] == "Night (00-03)"
].copy()

weekly = (
    m4_night.groupby(["week", "experiment_group"])["order_id"]
    .nunique()
    .reset_index(name="night_orders")
)

weekly_users = (
    exp.groupby("experiment_group")["customer_id"]
    .nunique()
    .rename("assigned_users")
)

weekly = weekly.join(
    weekly_users,
    on="experiment_group"
)

weekly["orders_per_user"] = (
    weekly["night_orders"] / weekly["assigned_users"]
)

weekly.to_csv(
    OUT_DIR / "m4_weekly_trend.csv",
    index=False
)

print("\nWeekly night-order trend:")
print(weekly.to_string(index=False))


# Pre-experiment baseline check
pre = clean[
    (clean["ts_ist"] < LAUNCH) &
    (clean["status"] == "DELIVERED")
].drop_duplicates("order_id")

pre_counts = (
    pre.groupby("customer_id")["order_id"]
    .nunique()
)

baseline = exp.copy()
baseline["pre_orders"] = (
    baseline["customer_id"]
    .map(pre_counts)
    .fillna(0)
)

print("\nPre-experiment average delivered orders per user:")
print(
    baseline.groupby("experiment_group")["pre_orders"]
    .mean()
)

print("\nSection 5 completed: Experiment analysis.")




# ============================================================
# SECTION 6: DASHBOARD DATA
# ============================================================

dashboard_orders = deliv.merge(
    exp[["customer_id", "experiment_group"]],
    on="customer_id",
    how="left"
)

dashboard_orders["experiment_group"] = (
    dashboard_orders["experiment_group"].fillna("Unassigned")
)

dashboard_orders["on_time"] = (
    pd.to_numeric(dashboard_orders["delivered_minutes"], errors="coerce")
    <= pd.to_numeric(dashboard_orders["promised_minutes"], errors="coerce")
)

customer_orders = (
    dashboard_orders.groupby("customer_id")["order_id"]
    .nunique()
)

repeat_customers = int((customer_orders >= 2).sum())
purchasing_customers = int(customer_orders.count())

dashboard_orders["repeat_customers"] = repeat_customers
dashboard_orders["purchasing_customers"] = purchasing_customers

dashboard = dashboard_orders.groupby(
    ["city_clean", "hour_band", "week", "experiment_group"],
    as_index=False
).agg(
    orders=("order_id", "nunique"),
    gmv=("gmv", "sum"),
    net_revenue=("net_revenue", "sum"),
    cm_before_store=("cm_before_store", "sum"),
    allocated_store_cost=("cost_per_order", "sum"),
    cm_after_store=("cm_after_store", "sum"),
    unique_customers=("customer_id", "nunique"),
    on_time_orders=("on_time", "sum")
)

dashboard["aov"] = (
    dashboard["gmv"] / dashboard["orders"].replace(0, np.nan)
)

dashboard["cm_per_order"] = (
    dashboard["cm_after_store"]
    / dashboard["orders"].replace(0, np.nan)
)

dashboard["repeat_customers"] = repeat_customers
dashboard["purchasing_customers"] = purchasing_customers

dashboard.to_csv(OUT_DIR / "dashboard_cube.csv", index=False)

dashboard_orders.to_csv(
    OUT_DIR / "dashboard_order_details.csv",
    index=False
)

print("\nSection 6 completed: Dashboard data generated.")
print("Dashboard rows:", len(dashboard))
print("Order detail rows:", len(dashboard_orders))
