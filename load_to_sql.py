"""
Load a cleaned CSV into the 'autopulse' database in SQL Server as a staging table
("staging" = a raw landing table; a later SQL script copies it into the star schema).

    python load_to_sql.py         -> new_cars_clean.csv  into stg_new_cars
    python load_to_sql.py used    -> used_cars_clean.csv into stg_used_cars

Before running, check the settings below. First time only:
    pip install pandas sqlalchemy pyodbc
"""
import sys
import urllib.parse
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy import types as T

# ---- CHANGE THESE IF NEEDED -------------------------------------------------
SERVER = r"localhost\SQLEXPRESS"   # the "Server name" shown when you connect in SSMS
DATABASE = "autopulse"
ODBC_DRIVER = "ODBC Driver 18 for SQL Server"   # use "ODBC Driver 17 for SQL Server" if 18 is not installed
# -----------------------------------------------------------------------------

if len(sys.argv) > 1 and sys.argv[1].lower() == "used":
    CSV_FILE = Path(__file__).parent / "used_cars_clean.csv"
    TABLE = "stg_used_cars"
else:
    CSV_FILE = Path(__file__).parent / "new_cars_clean.csv"
    TABLE = "stg_new_cars"

# Text column sizes (numbers/booleans are left for pandas to pick)
TEXT_TYPES = {
    "make": T.NVARCHAR(50),
    "model": T.NVARCHAR(80),
    "variant": T.NVARCHAR(120),
    "fuel_type_raw": T.NVARCHAR(30),
    "fuel_type": T.NVARCHAR(20),
    "body_type_raw": T.NVARCHAR(40),
    "segment": T.NVARCHAR(50),
    "transmission_detail": T.NVARCHAR(20),
    "transmission": T.NVARCHAR(20),
    "drivetrain": T.NVARCHAR(10),
    "emission_norm": T.NVARCHAR(10),
    "data_notes": T.NVARCHAR(400),
    # used-car columns
    "name_raw": T.NVARCHAR(150),
    "seller_type": T.NVARCHAR(30),
    "owner": T.NVARCHAR(30),
}


def make_engine():
    odbc = (
        f"DRIVER={{{ODBC_DRIVER}}};SERVER={SERVER};DATABASE={DATABASE};"
        "Trusted_Connection=yes;TrustServerCertificate=yes;"
    )
    url = "mssql+pyodbc:///?odbc_connect=" + urllib.parse.quote_plus(odbc)
    return create_engine(url, fast_executemany=True)


def load(df, engine):
    dtypes = {col: typ for col, typ in TEXT_TYPES.items() if col in df.columns}
    df.to_sql(TABLE, engine, if_exists="replace", index=False, dtype=dtypes)
    with engine.connect() as conn:
        n = conn.execute(text(f"SELECT COUNT(*) FROM {TABLE}")).scalar()
    return n


def main():
    df = pd.read_csv(CSV_FILE)
    print(f"Read {len(df)} rows from {CSV_FILE.name}")
    n = load(df, make_engine())
    print(f"Done. {TABLE} now has {n} rows in database '{DATABASE}'.")


if __name__ == "__main__":
    main()
