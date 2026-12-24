
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats


# ============================================================
# CONFIGURATION
# ============================================================

DATA_DIR = Path("data")
OUT_DIR = Path("outputs")
OUT_DIR.mkdir(exist_ok=True)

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


# ============================================================
# HELPER FUNCTIONS
# ============================================================

def as_bool(series):
    """Safely convert CSV boolean values."""
    return (
        series.astype(str)
        .str.strip()
        .str.lower()
        .isin(["true", "1", "yes", "y"])
    )


def convert_to_ist(df):
    """
    app timestamps are already IST.
    legacy_pos timestamps are UTC and must be converted to IST.
    """
    result = pd.Series(
        pd.NaT,
        index=df.index,
        dtype="datetime64[ns]"
    )

    app_mask = df["source_system"].eq("app")
    legacy_mask = df["source_system"].eq("legacy_pos")

    result.loc[app_mask] = pd.to_datetime(
        df.loc[app_mask, "created_at"],
        errors="coerce"
    )

    result.loc[legacy_mask] = (
        pd.to_datetime(
            df.loc[legacy_mask, "created_at"],
            utc=True,
            errors="coerce"
        )
        .dt.tz_convert("Asia/Kolkata")
        .dt.tz_localize(None)
    )

    return result


def confidence_interval(a, b):
    """Welch-style 95% confidence interval for treatment minus control."""
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)

    if len(a) < 2 or len(b) < 2:
        return np.nan, np.nan, np.nan

    diff = b.mean() - a.mean()

    se = np.sqrt(
        a.var(ddof=1) / len(a)
        + b.var(ddof=1) / len(b)
    )

    if not np.isfinite(se):
        return diff, np.nan, np.nan

    return diff, diff - 1.96 * se, diff + 1.96 * se


def compare_metric(name, control, treatment):
    """Compare customer-level metrics between experiment groups."""
    a = np.asarray(control, dtype=float)
    b = np.asarray(treatment, dtype=float)

    a = a[np.isfinite(a)]
    b = b[np.isfinite(b)]

    if len(a) == 0 or len(b) == 0:
        return {
            "metric": name,
            "control": np.nan,
            "free_delivery": np.nan,
            "difference": np.nan,
            "ci95_low": np.nan,
            "ci95_high": np.nan,
            "p_value": np.nan,
            "n_control": len(a),
            "n_treatment": len(b),
        }

    diff, low, high = confidence_interval(a, b)

    if len(a) >= 2 and len(b) >= 2:
        _, p_value = stats.ttest_ind(
            b, a, equal_var=False
        )
    else:
        p_value = np.nan

    return {
        "metric": name,
        "control": a.mean(),
        "free_delivery": b.mean(),
        "difference": diff,
        "ci95_low": low,
        "ci95_high": high,
        "p_value": p_value,
        "n_control": len(a),
        "n_treatment": len(b),
    }


# ============================================================
# LOAD DATA
# ============================================================

orders = pd.read_csv(DATA_DIR / "orders.csv")
stores = pd.read_csv(DATA_DIR / "stores.csv")
rider_cost = pd.read_csv(DATA_DIR / "cost_rider_by_hour.csv")
exp = pd.read_csv(DATA_DIR / "experiment_assignment.csv")

cost_sheet = json.loads(
    (DATA_DIR / "cost_sheet.json").read_text(encoding="utf-8")
)

required_order_columns = {
    "order_id", "customer_id", "store_id", "city",
    "created_at", "source_system", "status", "gmv",
    "discount", "delivery_fee", "promised_minutes",
    "delivered_minutes", "is_test"
}

missing_columns = required_order_columns - set(orders.columns)

if missing_columns:
    raise ValueError(
        f"Missing columns in orders.csv: {sorted(missing_columns)}"
    )

if "hour" not in rider_cost.columns or "rider_cost_per_order" not in rider_cost.columns:
    raise ValueError(
        "cost_rider_by_hour.csv must contain hour and rider_cost_per_order."
    )


# ============================================================
# M1: DATA QUALITY AND CLEANING
# ============================================================

raw_n = len(orders)

orders["is_test_clean"] = as_bool(orders["is_test"])

test_n = int(orders["is_test_clean"].sum())

# Exclude test orders first.
no_test = orders.loc[~orders["is_test_clean"]].copy()

# Remove exact duplicate rows only.
exact_duplicate_n = int(no_test.duplicated().sum())
clean = no_test.drop_duplicates().copy()

# Keep distinct records with repeated IDs for review.
# Do not blindly delete refunds or other distinct transactions.
duplicate_id_mask = clean.duplicated("order_id", keep=False)

duplicate_id_extra_rows = int(
    clean["order_id"].duplicated(keep="first").sum()
)

duplicate_review = clean.loc[duplicate_id_mask].copy()

duplicate_review.to_csv(
    OUT_DIR / "m1_repeated_order_ids_review.csv",
    index=False
)

# Standardize city names.
clean["city_original"] = clean["city"].astype(str).str.strip()
clean["city_clean"] = (
    clean["city_original"]
    .str.lower()
    .map(CITY_MAP)
)

unknown_city_n = int(clean["city_clean"].isna().sum())

city_noncanonical_n = int(
    (clean["city_original"] != clean["city_clean"]).sum()
    - unknown_city_n
)

# Convert timestamps using the verified source-system rule.
clean["ts_ist"] = convert_to_ist(clean)

invalid_timestamp_n = int(clean["ts_ist"].isna().sum())

raw_utc_n = int(
    orders["created_at"]
    .astype(str)
    .str.strip()
    .str.endswith("Z")
    .sum()
)

# Refund rows are preserved.
refund_mask = (
    clean["status"].eq("REFUNDED")
    | pd.to_numeric(clean["gmv"], errors="coerce").lt(0)
)

refund_rows_n = int(refund_mask.sum())

audit = pd.DataFrame([
    {
        "issue": "raw_rows",
        "affected_rows": raw_n,
        "remaining_rows": raw_n,
    },
    {
        "issue": "test_orders",
        "affected_rows": test_n,
        "remaining_rows": len(no_test),
    },
    {
        "issue": "exact_duplicate_rows_removed",
        "affected_rows": exact_duplicate_n,
        "remaining_rows": len(clean),
    },
    {
        "issue": "additional_repeated_order_id_rows",
        "affected_rows": duplicate_id_extra_rows,
        "remaining_rows": len(clean),
    },
    {
        "issue": "utc_timestamp_rows",
        "affected_rows": raw_utc_n,
        "remaining_rows": len(clean),
    },
    {
        "issue": "noncanonical_city_rows",
        "affected_rows": city_noncanonical_n,
        "remaining_rows": len(clean),
    },
    {
        "issue": "unknown_city_rows",
        "affected_rows": unknown_city_n,
        "remaining_rows": len(clean),
    },
    {
        "issue": "refund_rows_preserved",
        "affected_rows": refund_rows_n,
        "remaining_rows": refund_rows_n,
    },
    {
        "issue": "invalid_timestamp_rows",
        "affected_rows": invalid_timestamp_n,
        "remaining_rows": len(clean) - invalid_timestamp_n,
    },
])

audit.to_csv(OUT_DIR / "m1_audit.csv", index=False)

# Save cleaned transaction-level data for downstream review.
clean.to_csv(
    OUT_DIR / "cleaned_orders.csv",
    index=False
)

# Unique delivered orders for order-level analysis.
delivered_all = clean.loc[
    clean["status"].eq("DELIVERED")
    & clean["ts_ist"].notna()
].copy()

# Repeated delivered IDs are counted once for order-level metrics.
# The full repeated-ID records remain available in the review file.
deliv = (
    delivered_all
    .drop_duplicates("order_id", keep="first")
    .copy()
)

# Keep refund transactions and link them to their original order ID.
refunds = clean.loc[refund_mask].copy()

refunds["gmv"] = pd.to_numeric(
    refunds["gmv"], errors="coerce"
).fillna(0)

refund_by_order = (
    refunds.groupby("order_id", as_index=False)
    .agg(refund_gmv=("gmv", "sum"))
)

deliv = deliv.merge(
    refund_by_order,
    on="order_id",
    how="left",
    validate="one_to_one"
)

deliv["refund_gmv"] = deliv["refund_gmv"].fillna(0)

# Refunds without a matching delivered order need separate review.
orphan_refunds = refunds.loc[
    ~refunds["order_id"].isin(deliv["order_id"])
].copy()

orphan_refunds.to_csv(
    OUT_DIR / "m1_unmatched_refunds_review.csv",
    index=False
)


# ============================================================
# M2: UNIT ECONOMICS
# ============================================================

deliv["hour"] = deliv["ts_ist"].dt.hour

# Night interval is [00:00, 04:00).
deliv["hour_band"] = np.where(
    deliv["hour"].between(0, 3),
    "Night (00-03)",
    "Day (04-23)"
)

deliv["order_date"] = deliv["ts_ist"].dt.normalize()

deliv["week"] = (
    "W"
    + (
        (deliv["order_date"] - LAUNCH.normalize()).dt.days // 7
        + 1
    ).astype(int).astype(str)
)

# Attach hourly rider cost.
deliv = deliv.merge(
    rider_cost[["hour", "rider_cost_per_order"]],
    on="hour",
    how="left",
    validate="many_to_one"
)

if deliv["rider_cost_per_order"].isna().any():
    missing_hours = sorted(
        deliv.loc[
            deliv["rider_cost_per_order"].isna(), "hour"
        ].unique().tolist()
    )
    raise ValueError(
        f"Rider cost missing for hours: {missing_hours}"
    )

gross_margin = float(cost_sheet["gross_margin_on_goods"])
packaging_rate = float(cost_sheet["packaging_cost_per_order"])
store_night_rate = float(
    cost_sheet["night_store_cost_per_store_per_night_inr"]
)

# Net GMV includes linked negative refund rows.
deliv["net_gmv"] = deliv["gmv"] + deliv["refund_gmv"]

deliv["net_revenue"] = (
    gross_margin
    * (deliv["net_gmv"] - deliv["discount"].fillna(0))
    + deliv["delivery_fee"].fillna(0)
)

deliv["packaging_cost"] = packaging_rate

deliv["cm_before_store"] = (
    deliv["net_revenue"]
    - deliv["rider_cost_per_order"]
    - deliv["packaging_cost"]
)

# Generate every night from launch through the last observed date.
last_date = clean["ts_ist"].dropna().max()

if pd.isna(last_date) or last_date < LAUNCH:
    raise ValueError("No valid order timestamps found on or after launch.")

night_dates = pd.date_range(
    start=LAUNCH.normalize(),
    end=last_date.normalize(),
    freq="D"
)

night_stores = stores.loc[
    as_bool(stores["night_enabled"])
].copy()

if night_stores["store_id"].duplicated().any():
    raise ValueError("Duplicate store_id values found in stores.csv.")

# One record for every enabled store on every calendar night.
store_nights = (
    night_stores.assign(_key=1)
    .merge(
        pd.DataFrame({
            "order_date": night_dates,
            "_key": 1
        }),
        on="_key"
    )
    .drop(columns="_key")
)

night_orders = deliv.loc[
    deliv["hour_band"].eq("Night (00-03)")
].copy()

orders_per_store_night = (
    night_orders.groupby(
        ["store_id", "order_date"]
    )
    .size()
    .rename("orders_in_store_night")
    .reset_index()
)

store_nights = store_nights.merge(
    orders_per_store_night,
    on=["store_id", "order_date"],
    how="left"
)

store_nights["orders_in_store_night"] = (
    store_nights["orders_in_store_night"]
    .fillna(0)
    .astype(int)
)

store_nights["store_cost"] = store_night_rate

store_nights["zero_order_night"] = (
    store_nights["orders_in_store_night"] == 0
)

store_nights["cost_allocated_per_order"] = np.where(
    store_nights["orders_in_store_night"] > 0,
    store_nights["store_cost"]
    / store_nights["orders_in_store_night"],
    0.0
)

store_nights.to_csv(
    OUT_DIR / "m2_store_night_costs.csv",
    index=False
)

# Allocate each store-night's cost across its orders.
allocation = store_nights.loc[
    store_nights["orders_in_store_night"] > 0,
    [
        "store_id",
        "order_date",
        "cost_allocated_per_order"
    ]
]

deliv = deliv.merge(
    allocation,
    on=["store_id", "order_date"],
    how="left",
    validate="many_to_one"
)

deliv["cost_allocated_per_order"] = (
    deliv["cost_allocated_per_order"].fillna(0)
)

deliv["cm_after_store"] = (
    deliv["cm_before_store"]
    - deliv["cost_allocated_per_order"]
)

# Total store cost includes zero-order store-nights.
store_cost_by_city = (
    store_nights.groupby("city")["store_cost"]
    .sum()
    .to_dict()
)

m2 = (
    deliv.groupby(
        ["city_clean", "hour_band"],
        as_index=False
    )
    .agg(
        orders=("order_id", "nunique"),
        gross_gmv=("gmv", "sum"),
        refunds_gmv=("refund_gmv", "sum"),
        net_gmv=("net_gmv", "sum"),
        net_revenue=("net_revenue", "sum"),
        rider_cost=("rider_cost_per_order", "sum"),
        packaging_cost=("packaging_cost", "sum"),
        cm_before_store=("cm_before_store", "sum"),
    )
)

m2["store_cost"] = np.where(
    m2["hour_band"].eq("Night (00-03)"),
    m2["city_clean"].map(store_cost_by_city).fillna(0),
    0.0
)

m2["cm_total"] = (
    m2["cm_before_store"] - m2["store_cost"]
)

m2["cm_per_order"] = (
    m2["cm_total"] / m2["orders"].replace(0, np.nan)
)

m2.to_csv(
    OUT_DIR / "m2_unit_economics.csv",
    index=False
)

# Overall night economics, including zero-order store-night costs.
night_store_cost_total = float(store_nights["store_cost"].sum())

night_cm_before_store = float(
    night_orders["cm_before_store"].sum()
)

night_cm_after_store = (
    night_cm_before_store - night_store_cost_total
)

pd.DataFrame([{
    "night_orders": night_orders["order_id"].nunique(),
    "night_store_nights": len(store_nights),
    "zero_order_store_nights": int(
        store_nights["zero_order_night"].sum()
    ),
    "night_store_cost_total": night_store_cost_total,
    "night_cm_before_store": night_cm_before_store,
    "night_cm_after_store": night_cm_after_store,
    "night_cm_per_order": (
        night_cm_after_store / len(night_orders)
        if len(night_orders) else np.nan
    )
}]).to_csv(
    OUT_DIR / "m2_night_overall_summary.csv",
    index=False
)


# ============================================================
# M4: EXPERIMENT ANALYSIS
# ============================================================

if exp["customer_id"].duplicated().any():
    raise ValueError(
        "experiment_assignment.csv has duplicate customer IDs."
    )

if exp["experiment_group"].isna().any():
    raise ValueError(
        "Missing experiment group assignments."
    )

valid_groups = {"control", "free_delivery"}

if not set(exp["experiment_group"].unique()).issubset(valid_groups):
    raise ValueError("Unexpected experiment_group values.")

# Randomization balance across observed customer cities.
user_city = (
    clean.groupby("customer_id")["city_clean"]
    .agg(lambda x: x.dropna().iloc[0] if x.notna().any() else "Unknown")
)

exp_df = exp.copy()
exp_df["city_clean"] = (
    exp_df["customer_id"].map(user_city).fillna("Unknown")
)

city_group_table = pd.crosstab(
    exp_df["city_clean"],
    exp_df["experiment_group"]
)

city_group_table.to_csv(
    OUT_DIR / "m4_randomization_city_counts.csv"
)

if city_group_table.shape[0] > 1 and city_group_table.shape[1] > 1:
    _, randomization_p, _, _ = stats.chi2_contingency(
        city_group_table
    )
else:
    randomization_p = np.nan

# Customer-level night outcomes, including assigned users with zero orders.
night_user_metrics = (
    night_orders.groupby("customer_id")
    .agg(
        orders=("order_id", "nunique"),
        gmv=("net_gmv", "sum"),
        cm_before_store=("cm_before_store", "sum"),
        allocated_store_cost=("cost_allocated_per_order", "sum"),
        cm_after_store=("cm_after_store", "sum"),
    )
)

night_user_metrics["aov"] = (
    night_user_metrics["gmv"]
    / night_user_metrics["orders"].replace(0, np.nan)
)

user_metrics = exp_df.merge(
    night_user_metrics,
    left_on="customer_id",
    right_index=True,
    how="left"
)

numeric_metrics = [
    "orders",
    "gmv",
    "cm_before_store",
    "allocated_store_cost",
    "cm_after_store",
]

user_metrics[numeric_metrics] = (
    user_metrics[numeric_metrics].fillna(0)
)

user_metrics["converted"] = (
    user_metrics["orders"] > 0
).astype(int)

user_metrics["aov"] = user_metrics["aov"].fillna(0)

control = user_metrics.loc[
    user_metrics["experiment_group"].eq("control")
]

treatment = user_metrics.loc[
    user_metrics["experiment_group"].eq("free_delivery")
]

experiment_rows = [
    compare_metric(
        "conversion_per_assigned_user",
        control["converted"],
        treatment["converted"]
    ),
    compare_metric(
        "night_orders_per_assigned_user",
        control["orders"],
        treatment["orders"]
    ),
    compare_metric(
        "aov_per_purchasing_user",
        control.loc[control["orders"] > 0, "aov"],
        treatment.loc[treatment["orders"] > 0, "aov"]
    ),
    compare_metric(
        "cm_per_assigned_user",
        control["cm_after_store"],
        treatment["cm_after_store"]
    ),
    compare_metric(
        "cm_per_order",
        control.loc[control["orders"] > 0, "cm_after_store"]
        / control.loc[control["orders"] > 0, "orders"],
        treatment.loc[treatment["orders"] > 0, "cm_after_store"]
        / treatment.loc[treatment["orders"] > 0, "orders"]
    ),
]

m4_summary = pd.DataFrame(experiment_rows)
m4_summary["randomization_city_chi_square_p"] = randomization_p

m4_summary.to_csv(
    OUT_DIR / "m4_experiment_summary.csv",
    index=False
)

user_metrics.to_csv(
    OUT_DIR / "m4_customer_level_metrics.csv",
    index=False
)

# Weekly novelty analysis: include zero-order weeks for both groups.
all_weeks = sorted(night_orders["week"].dropna().unique())

if all_weeks:
    group_sizes = (
        exp_df.groupby("experiment_group")["customer_id"]
        .nunique()
    )

    weekly_grid = pd.MultiIndex.from_product(
        [all_weeks, sorted(valid_groups)],
        names=["week", "experiment_group"]
    ).to_frame(index=False)

    weekly_observed = (
        night_orders.merge(
            exp[["customer_id", "experiment_group"]],
            on="customer_id",
            how="inner",
            validate="many_to_one"
        )
        .groupby(
            ["week", "experiment_group"],
            as_index=False
        )
        .agg(
            orders=("order_id", "nunique"),
            gmv=("net_gmv", "sum")
        )
    )

    weekly = weekly_grid.merge(
        weekly_observed,
        on=["week", "experiment_group"],
        how="left"
    )

    weekly[["orders", "gmv"]] = (
        weekly[["orders", "gmv"]].fillna(0)
    )

    weekly["assigned_users"] = (
        weekly["experiment_group"].map(group_sizes)
    )

    weekly["orders_per_assigned_user"] = (
        weekly["orders"] / weekly["assigned_users"]
    )

    weekly.to_csv(
        OUT_DIR / "m4_weekly_novelty.csv",
        index=False
    )


# ============================================================
# M5: DASHBOARD DATA
# ============================================================

dashboard_orders = deliv.merge(
    exp[["customer_id", "experiment_group"]],
    on="customer_id",
    how="left",
    validate="many_to_one"
)

dashboard_orders["experiment_group"] = (
    dashboard_orders["experiment_group"].fillna("Unassigned")
)

dashboard_orders["on_time"] = (
    dashboard_orders["delivered_minutes"]
    <= dashboard_orders["promised_minutes"]
)

dashboard = (
    dashboard_orders.groupby(
        [
            "city_clean",
            "hour_band",
            "week",
            "experiment_group"
        ],
        as_index=False
    )
    .agg(
        orders=("order_id", "nunique"),
        gmv=("net_gmv", "sum"),
        net_revenue=("net_revenue", "sum"),
        cm_before_store=("cm_before_store", "sum"),
        allocated_store_cost=("cost_allocated_per_order", "sum"),
        cm_after_store=("cm_after_store", "sum"),
        unique_customers=("customer_id", "nunique"),
        on_time_orders=("on_time", "sum"),
    )
)

dashboard["aov"] = (
    dashboard["gmv"]
    / dashboard["orders"].replace(0, np.nan)
)

dashboard["cm_per_order"] = (
    dashboard["cm_after_store"]
    / dashboard["orders"].replace(0, np.nan)
)

dashboard["on_time_pct"] = (
    dashboard["on_time_orders"]
    / dashboard["orders"].replace(0, np.nan)
    * 100
)

# Repeat rate within each dashboard segment:
# customers with 2+ orders / customers with at least 1 order.
repeat_counts = (
    dashboard_orders.groupby(
        [
            "city_clean",
            "hour_band",
            "week",
            "experiment_group",
            "customer_id"
        ])
        .size()
        .reset_index(name="customer_orders")
)

repeat_summary = (
    repeat_counts.groupby(
        [
            "city_clean",
            "hour_band",
            "week",
            "experiment_group"
        ],
        as_index=False
    )
    .agg(
        repeat_customers=(
            "customer_orders",
            lambda x: int((x >= 2).sum())
        ),
        purchasing_customers=("customer_id", "nunique")
    )
)

repeat_summary["repeat_rate_pct"] = (
    repeat_summary["repeat_customers"]
    / repeat_summary["purchasing_customers"].replace(0, np.nan)
    * 100
)

dashboard = dashboard.merge(
    repeat_summary,
    on=[
        "city_clean",
        "hour_band",
        "week",
        "experiment_group"
    ],
    how="left"
)

dashboard.to_csv(
    OUT_DIR / "dashboard_cube.csv",
    index=False
)

# Save detailed order-level economics for dashboard drill-down.
dashboard_orders.to_csv(
    OUT_DIR / "dashboard_order_details.csv",
    index=False
)


# ============================================================
# FINAL VALIDATION AND SUMMARY
# ============================================================

print("\n" + "=" * 55)
print("ZIPTTO NIGHT OWL - PIPELINE COMPLETED")
print("=" * 55)

print(f"Raw rows: {raw_n:,}")
print(f"Test rows removed: {test_n:,}")
print(f"Exact duplicate rows removed: {exact_duplicate_n:,}")
print(f"Remaining repeated order IDs: {duplicate_id_extra_rows:,}")
print(f"Unique delivered orders: {deliv['order_id'].nunique():,}")
print(f"Refund rows preserved: {refund_rows_n:,}")
print(f"Unmatched refund rows: {len(orphan_refunds):,}")
print(f"Invalid timestamps: {invalid_timestamp_n:,}")
print(f"Night orders since launch: {len(night_orders):,}")
print(f"Store-nights included: {len(store_nights):,}")
print(
    "Zero-order store-nights:",
    int(store_nights["zero_order_night"].sum())
)
print(
    "Night store costs:",
    f"₹{night_store_cost_total:,.2f}"
)
print(
    "Night contribution margin after store costs:",
    f"₹{night_cm_after_store:,.2f}"
)
print(
    "City randomization chi-square p-value:",
    randomization_p
)

print("\nGenerated output files:")
for path in sorted(OUT_DIR.glob("*.csv")):
    print(" -", path.name)

print("\nPipeline finished.")
