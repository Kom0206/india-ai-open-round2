import pandas as pd

df = pd.read_csv("data/orders.csv")
raw_rows = len(df)

non_test = df[~df["is_test"].astype(bool)].copy()
test_removed = raw_rows - len(non_test)

cleaned = non_test.drop_duplicates(subset=["order_id"], keep="first")
dup_order_ids_removed = len(non_test) - len(cleaned)

delivered_orders = int((cleaned["status"] == "DELIVERED").sum())

print(f"Raw rows: {raw_rows}")
print(f"Test rows removed: {test_removed}")
print(f"Duplicate order_id rows removed (non-test): {dup_order_ids_removed}")
print(f"Unique non-test rows: {len(cleaned)}")
print(f"Delivered orders (all 16 weeks): {delivered_orders}")