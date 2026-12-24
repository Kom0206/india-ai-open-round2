
import pandas as pd

df = pd.read_csv("data/orders.csv")

raw_rows = len(df)

# Remove test orders safely
is_test = df["is_test"].astype(str).str.strip().str.lower().isin(
    ["true", "1", "yes", "y"]
)

clean = df.loc[~is_test].copy()
test_removed = int(is_test.sum())

# Remove exact duplicate rows only
exact_duplicates = int(clean.duplicated().sum())
clean = clean.drop_duplicates().copy()

# Count repeated order IDs separately
repeated_ids = int(clean["order_id"].duplicated().sum())

delivered = int(clean["status"].eq("DELIVERED").sum())

print("Q1: Data cleaning summary")
print("Raw rows:", raw_rows)
print("Test orders removed:", test_removed)
print("Exact duplicate rows removed:", exact_duplicates)
print("Repeated order ID rows retained for review:", repeated_ids)
print("Cleaned rows:", len(clean))
print("Delivered orders (all 16 weeks):", delivered)
