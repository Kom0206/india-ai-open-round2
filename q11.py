import pandas as pd

df = pd.read_csv("data/orders.csv")
raw_rows = len(df)

ends_z = df["created_at"].astype(str).str.strip().str.endswith("Z")
utc_rows = int(ends_z.sum())
by_source = df.groupby("source_system")["created_at"].apply(
    lambda s: int(s.astype(str).str.strip().str.endswith("Z").sum())
)

print(f"Raw rows: {raw_rows}")
print(f"UTC rows (Z suffix): {utc_rows} ({utc_rows / raw_rows * 100:.2f}%)")
print(by_source.to_string()) 