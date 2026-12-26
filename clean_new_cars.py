"""
Step 2 - Clean the new-car (factory specs) dataset.

Input : cars_ds_final.csv   (1,276 rows x 141 columns, messy text fields)
Output: new_cars_clean.csv  (one row per variant, ~28 tidy columns)

Run (from the folder that contains the CSV):
    python clean_new_cars.py
or with explicit paths:
    python clean_new_cars.py --input data/cars_ds_final.csv --output output/new_cars_clean.csv

Conventions chosen for the project (change them here if you disagree):
  * Power is stored in PS. bhp and hp are converted (1 bhp = 1.01387 PS), kW x 1.35962.
  * Torque is stored in Nm. kgm is converted (1 kgm = 9.80665 Nm).
  * Prices are ex-showroom, in INR (whole rupees).
  * Values with no unit or in the wrong field are set to NULL and noted, not guessed.
  * Nothing is silently dropped except exact duplicate rows.
"""
import argparse
import re
from pathlib import Path

import numpy as np
import pandas as pd

# ----------------------------------------------------------------------------
# Lookup tables (edit these to change how things are grouped)
# ----------------------------------------------------------------------------
MAKE_FIXES = {
    "Bmw": "BMW",
    "Mg": "MG",
    "Mini": "MINI",
    "Dc": "DC",
    "Icml": "ICML",
    "Land Rover Rover": "Land Rover",
    "Maruti Suzuki R": "Maruti Suzuki",
}
# Rows where Make is blank but the Model starts with the brand name
BRAND_PREFIXES = ["Mercedes-Benz", "Rolls-Royce"]

SEGMENT_MAP = {
    "Hatchback": "Hatchback",
    "Sedan": "Sedan",
    "SUV": "SUV",
    "Crossover": "SUV",              # merged: only ~20 rows, mostly SUV-like
    "MPV": "MPV/MUV",                # MPV and MUV are the same thing in India
    "MUV": "MPV/MUV",
    "Coupe": "Coupe/Convertible/Sports",
    "Convertible": "Coupe/Convertible/Sports",
    "Sports": "Coupe/Convertible/Sports",
    "Pick-up": "Other",
}
FUEL_MAP = {
    "Petrol": "Petrol", "Diesel": "Diesel", "CNG": "CNG", "CNG + Petrol": "CNG",
    "Hybrid": "Hybrid", "Electric": "Electric",
}
TRANSMISSION_MAP = {
    "Manual": "Manual", "Automatic": "Automatic",
    "AMT": "Automatic", "DCT": "Automatic", "CVT": "Automatic",
}
# Body type is blank in the source for these models; segment filled in by hand
SEGMENT_OVERRIDES = {
    "Alturas G4": "SUV",
    "Cayenne Coupe": "SUV",
    "Ghibli": "Sedan",
}
# Source tags some variants of these models with the wrong body type: force the right one
FORCE_SEGMENT = {
    ("Tata", "Harrier"): "SUV",          # 4 of 6 variants were tagged Hatchback
    ("Volkswagen", "Vento"): "Sedan",    # 2 of 12 variants were tagged Hatchback
}
MAX_PLAUSIBLE_KMPL = 50   # ARAI figures above this are source errors (e.g. 142, 1449 km/litre)

PS_PER_BHP = 1.01387      # 1 bhp (= 1 mechanical hp) in PS
PS_PER_KW = 1.35962
NM_PER_KGM = 9.80665

# Raw column -> clean column for the plain numeric fields
NUMERIC_COLS = {
    "Displacement": "displacement_cc",
    "Cylinders": "cylinders",
    "Seating_Capacity": "seating_capacity",
    "Gears": "gears",
    "Kerb_Weight": "kerb_weight_kg",
    "ARAI_Certified_Mileage": "mileage_kmpl",
    "Ground_Clearance": "ground_clearance_mm",
    "Length": "length_mm",
    "Width": "width_mm",
    "Height": "height_mm",
    "Wheelbase": "wheelbase_mm",
    "Fuel_Tank_Capacity": "fuel_tank_l",
}


# ----------------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------------
def to_number(value):
    """First number in a string; a range like '1016-1043' becomes its midpoint."""
    if pd.isna(value):
        return np.nan
    s = str(value).replace(",", "")
    rng = re.search(r"(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)", s)
    if rng:
        return (float(rng.group(1)) + float(rng.group(2))) / 2
    m = re.search(r"\d+(?:\.\d+)?", s)
    return float(m.group()) if m else np.nan


def parse_power(raw):
    """'38PS@5500rpm', '148 bhp @ 5100 rpm', '73.5kW@4000rpm' -> (PS, note)."""
    if pd.isna(raw):
        return np.nan, "power missing"
    head = str(raw).split("@")[0].strip().lower().replace(",", "")
    m = re.match(r"^([\d.]+)\s*(ps|bhp|hp|kw)?$", head)
    if not m or m.group(2) is None:
        return np.nan, f"power unusable ({raw})"
    value, unit = float(m.group(1)), m.group(2)
    if unit == "ps":
        return value, ""
    if unit in ("bhp", "hp"):
        return value * PS_PER_BHP, f"power converted from {unit}"
    return value * PS_PER_KW, "power converted from kW"


def parse_torque(raw):
    """'190Nm@2000rpm', '10.1kgm@4500RPM' -> (Nm, note)."""
    if pd.isna(raw):
        return np.nan, "torque missing"
    head = str(raw).split("@")[0].strip().lower().replace(",", "")
    m = re.match(r"^([\d.]+)\s*(nm|kgm)?$", head)
    if not m or m.group(2) is None:
        return np.nan, f"torque unusable ({raw})"
    value, unit = float(m.group(1)), m.group(2)
    if unit == "nm":
        return value, ""
    return value * NM_PER_KGM, "torque converted from kgm"


def clean_make_model(df):
    """Repair blank / misspelt makes and models that lost part of their name."""
    make = df["Make"].copy()
    model = df["Model"].copy()
    variant = df["Variant"].copy()

    # Blank make: take it from the brand prefix on the model (Mercedes-Benz, Rolls-Royce)
    for brand in BRAND_PREFIXES:
        mask = make.isna() & model.str.startswith(brand + " ")
        make[mask] = brand
        model[mask] = model[mask].str[len(brand) + 1:]

    # Datsun Go+ : make blank and the variant carries the brand ("Datsun D")
    mask = make.isna() & variant.str.startswith("Datsun ")
    make[mask] = "Datsun"
    variant[mask] = variant[mask].str[len("Datsun "):]

    # Names where the source split dropped a word
    wagon_r = df["Make"].eq("Maruti Suzuki R") & model.eq("Wagon")
    model[wagon_r] = "Wagon R"
    range_rover = df["Make"].eq("Land Rover Rover") & model.str.startswith("Range")
    model[range_rover] = model[range_rover].str.replace("Range", "Range Rover", n=1, regex=False)

    make = make.replace(MAKE_FIXES)
    return make, model, variant


def clean_emission(norm):
    """'BS 6' and 'BS VI' are the same norm; keep BS III / BS IV as they are."""
    if pd.isna(norm):
        return np.nan
    n = str(norm).upper().strip()
    return "BS VI" if n in ("BS 6", "BS VI") else n


# ----------------------------------------------------------------------------
# Main cleaning pipeline
# ----------------------------------------------------------------------------
def clean(raw: pd.DataFrame) -> pd.DataFrame:
    raw = raw.drop(columns=["Unnamed: 0"], errors="ignore")

    # 1. Exact duplicate rows
    before = len(raw)
    raw = raw.drop_duplicates().reset_index(drop=True)
    print(f"Dropped {before - len(raw)} exact duplicate rows -> {len(raw)} rows")

    out = pd.DataFrame(index=raw.index)

    # 2. Identity columns
    out["make"], out["model"], out["variant"] = clean_make_model(raw)

    # 3. Price: 'Rs. 5,06,000' -> 506000
    out["price_inr"] = raw["Ex-Showroom_Price"].map(to_number).astype("Int64")

    # 4. Plain numeric fields
    for src, dst in NUMERIC_COLS.items():
        out[dst] = raw[src].map(to_number)

    # 4b. A few body dimensions are in metres in the source (e.g. "4.64 mm"): convert to mm
    dim_cols = ["length_mm", "width_mm", "height_mm"]
    in_metres = (out[dim_cols] < 10).any(axis=1)
    for c in dim_cols:
        out.loc[out[c] < 10, c] = out.loc[out[c] < 10, c] * 1000
    dim_note = np.where(in_metres, "dimension was in metres in source (converted to mm)", "")

    # 5. Power (PS) and torque (Nm) with notes on anything converted or unusable
    power = raw["Power"].map(parse_power)
    torque = raw["Torque"].map(parse_torque)
    out["power_ps"] = power.map(lambda t: t[0]).round(1)
    out["torque_nm"] = torque.map(lambda t: t[0]).round(1)

    # 6. Categorical groupings (raw value kept next to the grouped one)
    out["fuel_type_raw"] = raw["Fuel_Type"]
    out["fuel_type"] = raw["Fuel_Type"].map(FUEL_MAP)
    out["body_type_raw"] = raw["Body_Type"]
    first_body = raw["Body_Type"].str.split(",").str[0].str.strip()
    out["segment"] = first_body.map(SEGMENT_MAP)
    out["segment"] = out["segment"].fillna(out["model"].map(SEGMENT_OVERRIDES)).fillna("Unknown")
    seg_note = np.full(len(out), "", dtype=object)
    for (mk, mo), seg in FORCE_SEGMENT.items():
        hit = (out["make"] == mk) & (out["model"] == mo) & (out["segment"] != seg)
        out.loc[hit, "segment"] = seg
        seg_note[hit.to_numpy()] = "segment corrected (source body type was wrong)"
    out["transmission_detail"] = raw["Type"]
    out["transmission"] = raw["Type"].map(TRANSMISSION_MAP)
    out["drivetrain"] = raw["Drivetrain"].str.extract(r"^(\w+)", expand=False)
    out["emission_norm"] = raw["Emission_Norm"].map(clean_emission)

    # 6a. Tata Harrier has a 1,080 kg kerb weight in one row (a hatchback figure; real SUV is ~1,700 kg)
    bad_weight = (out["model"] == "Harrier") & (out["kerb_weight_kg"] < 1400)
    weight_fix = np.where(bad_weight, "kerb weight implausible in source (set to NULL)", "")
    out.loc[bad_weight, "kerb_weight_kg"] = np.nan

    # 6b. Source-data errors: set to NULL and say so in data_notes
    bad_mileage = out["mileage_kmpl"] > MAX_PLAUSIBLE_KMPL
    mileage_note = np.where(bad_mileage, "mileage implausible in source (set to NULL)", "")
    out.loc[bad_mileage, "mileage_kmpl"] = np.nan
    ev_disp = (out["fuel_type"] == "Electric") & out["displacement_cc"].notna()
    disp_note = np.where(ev_disp, "displacement not applicable to EV (set to NULL)", "")
    out.loc[ev_disp, "displacement_cc"] = np.nan

    # 7. Flags and notes for Power BI / SQL
    out["is_over_1cr"] = out["price_inr"] >= 10_000_000
    notes = pd.DataFrame({
        "power": power.map(lambda t: t[1]),
        "torque": torque.map(lambda t: t[1]),
        "weight": np.where(out["kerb_weight_kg"].isna(), "kerb weight missing", ""),
        "mileage": mileage_note,
        "disp": disp_note,
        "dims": dim_note,
        "segment": seg_note,
        "weightfix": weight_fix,
    })
    out["data_notes"] = notes.apply(lambda r: "; ".join(x for x in r if x), axis=1)

    # 8. Stable id for the star schema
    out.insert(0, "vehicle_id", np.arange(1, len(out) + 1))
    return out


def report(df: pd.DataFrame) -> None:
    print("\n=== Cleaning report ===")
    print(f"Rows: {len(df)}   Makes: {df['make'].nunique()}   Models: {df.groupby(['make', 'model']).ngroups}")
    dupes = df.duplicated(["make", "model", "variant"]).sum()
    print(f"Duplicate make/model/variant keys remaining: {dupes}")
    print("\nSegment counts:")
    print(df["segment"].value_counts().to_string())
    print("\nFuel counts:")
    print(df["fuel_type"].value_counts(dropna=False).to_string())
    print("\nMissing values in key columns:")
    key = ["price_inr", "power_ps", "torque_nm", "displacement_cc",
           "kerb_weight_kg", "mileage_kmpl", "segment", "make"]
    miss = df[key].isna().sum()
    print(pd.DataFrame({"missing": miss, "pct": (miss / len(df) * 100).round(1)}).to_string())
    print("\nValue ranges (sanity check):")
    print(df[["price_inr", "power_ps", "torque_nm", "displacement_cc",
              "kerb_weight_kg", "mileage_kmpl"]].describe().loc[["min", "50%", "max"]].round(1).to_string())
    print(f"\nVariants priced at 1 crore or more: {int(df['is_over_1cr'].sum())}")


def main():
    here = Path(__file__).parent
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=str(here / "cars_ds_final.csv"))
    ap.add_argument("--output", default=str(here / "new_cars_clean.csv"))
    args = ap.parse_args()

    raw = pd.read_csv(args.input)
    df = clean(raw)
    report(df)
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(args.output, index=False)
    print(f"\nSaved {len(df)} rows x {df.shape[1]} columns -> {args.output}")


if __name__ == "__main__":
    main()
