import pandas as pd

df = pd.read_csv("data/orders.csv")
raw_rows = len(df)

non_test = df[~df["is_test"].astype(bool)].copy()
test_rows = raw_rows - len(non_test)

dup_order_ids_removed = int(non_test["order_id"].duplicated(keep="first").sum())
exact_dups_removed = int(non_test.duplicated(keep="first").sum())
cleaned = non_test.drop_duplicates(subset=["order_id"], keep="first")

print(f"Raw rows: {raw_rows}")
print(f"Test rows excluded: {test_rows}")
print(f"Duplicate order_id rows removed (after test removal): {dup_order_ids_removed}")
print(f"Exact full-row duplicates (after test removal): {exact_dups_removed}")
print(f"Unique non-test rows remaining: {len(cleaned)}")