
from pathlib import Path
import getpass
import psycopg2

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"

DB_CONFIG = {
    "host": "localhost",
    "port": 5432,
    "database": "india_ai_open",
    "user": "postgres",
    "password": getpass.getpass("Enter PostgreSQL password: ")
}

FILES = {
    "orders": "orders.csv",
    "stores": "stores.csv",
    "cost_rider_by_hour": "cost_rider_by_hour.csv",
    "experiment_assignment": "experiment_assignment.csv"
}

conn = None

try:
    conn = psycopg2.connect(**DB_CONFIG)
    conn.autocommit = False

    with conn.cursor() as cur:
        for table, filename in FILES.items():
            file_path = DATA_DIR / filename

            if not file_path.exists():
                raise FileNotFoundError(f"Missing file: {file_path}")

            cur.execute(f'TRUNCATE TABLE public."{table}"')

            with open(file_path, "r", encoding="utf-8-sig", newline="") as f:
                cur.copy_expert(
                    f'COPY public."{table}" FROM STDIN '
                    'WITH (FORMAT CSV, HEADER TRUE)',
                    f
                )

            cur.execute(f'SELECT COUNT(*) FROM public."{table}"')
            count = cur.fetchone()[0]

            print(f"{table}: {count:,} rows imported")

    conn.commit()
    print("\nAll four CSV files imported successfully!")

except Exception as e:
    if conn:
        conn.rollback()
    print("\nImport failed:", e)

finally:
    if conn:
        conn.close()
