
import pandas as pd

df = pd.read_csv("data/orders.csv")

raw_rows = len(df)

# Identify and exclude test orders
is_test = df["is_test"].astype(str).str.strip().str.lower().isin(
    ["true", "1", "yes", "y"]
)
clean = df.loc[~is_test].copy()

# Count exact duplicate records
exact_duplicates = int(clean.duplicated().sum())

# Remove exact duplicates only
clean = clean.drop_duplicates().copy()

# Identify repeated order IDs separately
repeated_ids = int(clean["order_id"].duplicated().sum())

print("Q10: Duplicate audit")
print("Raw rows:", raw_rows)
print("Test rows excluded:", int(is_test.sum()))
print("Exact duplicate rows:", exact_duplicates)
print("Repeated order ID rows retained for review:", repeated_ids)
print("Rows after exact duplicate removal:", len(clean))
print("Unique order IDs:", clean["order_id"].nunique())
