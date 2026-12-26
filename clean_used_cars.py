"""
Used cars, Step 1 - Clean the used-car dataset ("Car details v3.csv").

Input : Car details v3.csv     (8,128 listings; 1,202 are exact duplicates)
Output: used_cars_clean.csv    (one row per unique listing)

Run (from the folder that holds the CSV):
    python clean_used_cars.py
or with explicit paths:
    python clean_used_cars.py --input "Car details v3.csv" --output used_cars_clean.csv

Choices made (change them at the top of the script if you disagree):
  * Makes are renamed to match the new-car data ("Maruti" -> "Maruti Suzuki").
  * Power is converted from bhp to PS so it matches the new-car data.
  * Torque is converted to Nm. Unusable values become NULL and are noted.
  * The source has NO body type. Segment is assigned from the model name using the
    lookup table below (the same segments as the new-car data). Models not in the
    table get segment "Unknown" - nothing is guessed.
  * Age = REFERENCE_YEAR - year. The data stops at 2020, so 2020 is the reference.
"""
import argparse
import re
from pathlib import Path

import numpy as np
import pandas as pd

REFERENCE_YEAR = 2020
PS_PER_BHP = 1.01387
NM_PER_KGM = 9.80665
KM_OUTLIER = 500_000
MAX_TORQUE_PER_PS = 6      # Nm per PS; above this the torque figure is a source error

OWNER_RANK = {
    "Test Drive Car": 0, "First Owner": 1, "Second Owner": 2,
    "Third Owner": 3, "Fourth & Above Owner": 4,
}

# ----------------------------------------------------------------------------
# Segment lookup: segment -> make -> model phrases. The LONGEST matching phrase
# wins, so "Swift Dzire" (Sedan) beats "Swift" (Hatchback).
# ----------------------------------------------------------------------------
SEGMENT_LOOKUP = {
    "Hatchback": {
        "Maruti Suzuki": ["Swift", "Alto", "Wagon R", "800", "Baleno", "Ritz", "Zen", "Zen Estilo",
                          "Celerio", "Ignis", "A-Star", "Estilo", "S-Presso"],
        "Hyundai": ["i20", "Elite i20", "i10", "Grand i10", "Santro", "EON", "Getz"],
        "Toyota": ["Etios Liva", "Etios Cross", "Glanza"],
        "Mahindra": ["Verito Vibe"],
        "Honda": ["Jazz", "Brio"],
        "Ford": ["Figo"],
        "Tata": ["Indica", "Tiago", "Nano", "Bolt", "Altroz"],
        "Renault": ["KWID", "Pulse"],
        "Chevrolet": ["Beat", "Spark", "Sail Hatchback", "Sail UVA", "Aveo U-VA"],
        "Volkswagen": ["Polo", "CrossPolo"],
        "Skoda": ["Fabia"],
        "Nissan": ["Micra"],
        "Datsun": ["GO", "RediGO"],
        "Fiat": ["Grande Punto", "Punto", "Palio"],
        "BMW": ["1 Series"],
        "Mercedes-Benz": ["A-Class", "B Class", "B-Class"],
        "Volvo": ["V40"],
        "Opel": ["Corsa"],
    },
    "Sedan": {
        "Maruti Suzuki": ["Swift Dzire", "Dzire", "Ciaz", "SX4", "Esteem"],
        "Hyundai": ["Verna", "Xcent", "Accent", "Elantra", "Sonata", "Aura"],
        "Toyota": ["Etios", "Platinum Etios", "Corolla", "Corolla Altis", "Camry", "Yaris"],
        "Mahindra": ["Verito", "Renault", "Logan"],
        "Honda": ["City", "Amaze", "Civic", "Accord"],
        "Ford": ["Figo Aspire", "Aspire", "Fiesta", "Ikon", "Classic"],
        "Tata": ["Indigo", "Manza", "Zest", "Tigor"],
        "Renault": ["Fluence", "Scala", "Logan"],
        "Chevrolet": ["Cruze", "Optra", "Aveo", "Sail"],
        "Volkswagen": ["Vento", "Ameo", "Jetta", "Passat"],
        "Skoda": ["Rapid", "Octavia", "Superb", "Laura"],
        "Nissan": ["Sunny"],
        "Fiat": ["Linea", "Petra"],
        "BMW": ["3 Series", "5 Series", "7 Series"],
        "Mercedes-Benz": ["C-Class", "New C-Class", "E-Class", "S-Class", "CLA"],
        "Audi": ["A3", "A4", "A6", "A8"],
        "Jaguar": ["XF", "XJ", "XE"],
        "Volvo": ["S60", "S80", "S90"],
        "Lexus": ["ES"],
        "Mitsubishi": ["Lancer", "Cedia"],
        "Ambassador": ["Classic", "Grand"],
    },
    "SUV": {
        "Maruti Suzuki": ["Vitara", "Grand Vitara", "S-Cross", "Gypsy"],
        "Hyundai": ["Creta", "Santa Fe", "Tucson", "Venue", "Kona", "Terracan"],
        "Toyota": ["Fortuner", "Land Cruiser"],
        "Mahindra": ["Bolero", "Scorpio", "XUV500", "TUV 300", "TUV300", "XUV300", "KUV 100", "KUV100",
                     "KUV", "Thar", "Quanto", "Jeep", "Rexton", "Ssangyong", "NuvoSport"],
        "Honda": ["WR-V", "CR-V", "BR-V", "BRV"],
        "Ford": ["EcoSport", "Endeavour", "Freestyle"],
        "Tata": ["Safari", "New Safari", "Safari Storme", "Nexon", "Hexa", "Harrier"],
        "Renault": ["Duster", "Captur", "Koleos"],
        "Chevrolet": ["Captiva", "Trailblazer"],
        "Volkswagen": ["Tiguan", "Taigun"],
        "Skoda": ["Yeti", "Kodiaq"],
        "Nissan": ["Terrano", "Kicks", "Magnite"],
        "Jeep": ["Compass", "Wrangler"],
        "BMW": ["X1", "X3", "X4", "X5", "X6", "X7"],
        "Mercedes-Benz": ["GLA", "GLC", "GLE", "GLS", "GL-Class", "M-Class", "GLK"],
        "Audi": ["Q3", "Q5", "Q7"],
        "Jaguar": ["F-Pace"],
        "Volvo": ["XC90", "XC60", "XC40"],
        "Lexus": ["NX", "RX"],
        "Land Rover": ["Freelander", "Range", "Discovery"],
        "Mitsubishi": ["Pajero", "Outlander"],
        "Isuzu": ["MU-X", "MUX", "MU"],
        "Force": ["Gurkha"],
        "Kia": ["Seltos"],
        "MG": ["Hector"],
    },
    "MPV/MUV": {
        "Maruti Suzuki": ["Ertiga", "XL6", "Eeco", "Omni"],
        "Toyota": ["Innova", "Qualis"],
        "Mahindra": ["Xylo", "Marazzo", "Supro"],
        "Honda": ["Mobilio"],
        "Tata": ["Sumo", "Venture", "Spacio", "Winger"],
        "Renault": ["Lodgy", "Triber"],
        "Chevrolet": ["Tavera", "Enjoy"],
        "Nissan": ["Evalia"],
        "Datsun": ["GO+"],
        "Kia": ["Carnival"],
    },
    "Coupe/Convertible/Sports": {
        "Ford": ["Mustang"],
        "BMW": ["Z4"],
        "Audi": ["A5", "TT"],
    },
    "Other": {
        "Isuzu": ["D-Max"],
        "Tata": ["Xenon"],
    },
}

MAKE_RENAMES = {"Maruti": "Maruti Suzuki"}   # first word of name -> make used in the new-car data


# ----------------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------------
def build_lookup():
    """(make, token-tuple) -> (display phrase, segment), sorted longest phrase first."""
    rows = []
    for segment, makes in SEGMENT_LOOKUP.items():
        for make, phrases in makes.items():
            for phrase in phrases:
                rows.append((make, tuple(phrase.lower().split()), phrase, segment))
    rows.sort(key=lambda r: -len(r[1]))
    return rows


LOOKUP = build_lookup()


def split_name(name):
    """'Maruti Swift Dzire VDI' -> make, model, variant, segment."""
    tokens = name.split()
    if tokens[0] == "Land" and len(tokens) > 1 and tokens[1] == "Rover":
        make, rest = "Land Rover", tokens[2:]
    elif tokens[0] == "Ashok":
        make, rest = "Ashok Leyland", tokens[2:]
    else:
        make, rest = MAKE_RENAMES.get(tokens[0], tokens[0]), tokens[1:]
    # drop production-year ranges such as "2017-2020" from the name
    rest = [t for t in rest if not re.fullmatch(r"\d{4}-\d{4}", t)]
    lowered = [t.lower() for t in rest]
    for lk_make, phrase_tokens, phrase, segment in LOOKUP:
        if lk_make == make and lowered[: len(phrase_tokens)] == list(phrase_tokens):
            return make, phrase, " ".join(rest[len(phrase_tokens):]), segment
    model = rest[0] if rest else ""
    return make, model, " ".join(rest[1:]), "Unknown"


def first_number(text):
    m = re.search(r"\d+(?:\.\d+)?", str(text).replace(",", ""))
    return float(m.group()) if m else np.nan


def parse_power_ps(raw):
    if pd.isna(raw):
        return np.nan, ""
    value = first_number(raw)
    if np.isnan(value) or value == 0:
        return np.nan, "power unusable in source"
    return round(value * PS_PER_BHP, 1), ""


def parse_torque_nm(raw):
    """Handles '190Nm@ 2000rpm', '12.7@ 2,700(kgm@ rpm)', '22.4 kgm at 1750-2750rpm'."""
    if pd.isna(raw):
        return np.nan, ""
    s = str(raw).lower().replace(",", "")
    m = re.match(r"\s*(\d+(?:\.\d+)?)\s*(kgm|nm)?", s)
    if not m:
        return np.nan, "torque unusable in source"
    value, unit = float(m.group(1)), m.group(2)
    if unit is None:
        if "(kgm" in s:
            unit = "kgm"
        elif "(nm" in s:
            unit = "nm"
        else:
            return np.nan, "torque unit unclear in source"
    if unit == "kgm" and value > 50:
        # source labels some Nm figures as "(kgm@ rpm)"; no road car has 50+ kgm here
        return round(value, 1), "torque labelled kgm but value is Nm"
    if unit == "kgm":
        return round(value * NM_PER_KGM, 1), ""
    return round(value, 1), ""


# ----------------------------------------------------------------------------
# Pipeline
# ----------------------------------------------------------------------------
def clean(raw):
    before = len(raw)
    raw = raw.drop_duplicates().reset_index(drop=True)
    print(f"Dropped {before - len(raw)} exact duplicate listings -> {len(raw)} rows")

    out = pd.DataFrame(index=raw.index)
    parts = raw["name"].apply(split_name)
    out["name_raw"] = raw["name"]
    out["make"] = parts.str[0]
    out["model"] = parts.str[1]
    out["variant"] = parts.str[2]
    out["segment"] = parts.str[3]

    out["year"] = raw["year"]
    out["age_years"] = REFERENCE_YEAR - raw["year"]
    out["selling_price_inr"] = raw["selling_price"]
    out["km_driven"] = raw["km_driven"]
    out["fuel_type"] = raw["fuel"]
    out["transmission"] = raw["transmission"]
    out["seller_type"] = raw["seller_type"]
    out["owner"] = raw["owner"]
    out["owner_rank"] = raw["owner"].map(OWNER_RANK)

    out["engine_cc"] = raw["engine"].map(first_number)
    power = raw["max_power"].map(parse_power_ps)
    torque = raw["torque"].map(parse_torque_nm)
    out["power_ps"] = power.str[0]
    out["torque_nm"] = torque.str[0]
    bad_torque = (out["torque_nm"] / out["power_ps"]) > MAX_TORQUE_PER_PS
    out.loc[bad_torque, "torque_nm"] = np.nan
    torque_ratio_note = np.where(bad_torque, "torque implausible for this power (set to NULL)", "")

    # Mileage: kmpl for petrol/diesel. CNG/LPG are quoted in km/kg - a different unit, so NULL.
    mileage_value = raw["mileage"].map(first_number)
    is_kmpl = raw["mileage"].fillna("").str.contains("kmpl")
    mileage_ok = is_kmpl & (mileage_value > 0)
    out["mileage_kmpl"] = np.where(mileage_ok, mileage_value, np.nan)
    out["seats"] = raw["seats"].astype("Int64")

    out["is_km_outlier"] = out["km_driven"] > KM_OUTLIER

    notes = pd.DataFrame({
        "power": power.str[1],
        "torque": torque.str[1],
        "torque_ratio": torque_ratio_note,
        "mileage": np.where(raw["mileage"].fillna("").str.contains("km/kg"),
                            "mileage in km/kg (not comparable, set to NULL)",
                            np.where(raw["mileage"].notna() & ~mileage_ok, "mileage is 0 in source (set to NULL)", "")),
        "km": np.where(out["is_km_outlier"], "very high km driven (kept, flagged)", ""),
    })
    out["data_notes"] = notes.apply(lambda r: "; ".join(x for x in r if x), axis=1)

    out.insert(0, "listing_id", np.arange(1, len(out) + 1))
    return out


def report(df):
    print("\n=== Cleaning report ===")
    print(f"Rows: {len(df)}   Makes: {df['make'].nunique()}   Models: {df.groupby(['make', 'model']).ngroups}")
    print("\nSegment counts:")
    print(df["segment"].value_counts().to_string())
    print(f"\nSegment assigned for {(df['segment'] != 'Unknown').mean() * 100:.1f}% of listings")
    unknown = df[df["segment"] == "Unknown"].groupby(["make", "model"]).size().sort_values(ascending=False)
    print("\nTop models left as Unknown:")
    print(unknown.head(10).to_string())
    print("\nFuel counts:")
    print(df["fuel_type"].value_counts().to_string())
    miss = df[["engine_cc", "power_ps", "torque_nm", "mileage_kmpl", "seats"]].isna().sum()
    print("\nMissing values:")
    print(pd.DataFrame({"missing": miss, "pct": (miss / len(df) * 100).round(1)}).to_string())
    print("\nRanges:")
    print(df[["year", "selling_price_inr", "km_driven", "engine_cc", "power_ps", "torque_nm", "mileage_kmpl"]]
          .describe().loc[["min", "50%", "max"]].round(1).to_string())
    print(f"\nListings flagged with very high km: {int(df['is_km_outlier'].sum())}")


def main():
    here = Path(__file__).parent
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=str(here / "Car details v3.csv"))
    ap.add_argument("--output", default=str(here / "used_cars_clean.csv"))
    args = ap.parse_args()

    df = clean(pd.read_csv(args.input))
    report(df)
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(args.output, index=False)
    print(f"\nSaved {len(df)} rows x {df.shape[1]} columns -> {args.output}")


if __name__ == "__main__":
    main()
