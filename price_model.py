"""
Predict used-car selling price from used_cars_clean.csv.

What this script does, in order:
  1. Loads the cleaned used-car data and picks the input columns (features).
  2. Splits it 80% / 20% into a training set and a test set the model never sees.
  3. Measures two simple BASELINES (a model has to beat these to be worth anything).
  4. Trains two models: Ridge regression (simple) and Gradient Boosting (stronger).
  5. Compares them on the test set, then saves charts, a results table and the best model.

Run (in the folder that holds used_cars_clean.csv):
    pip install scikit-learn matplotlib joblib
    python price_model.py

Outputs go to a folder called model_output.
"""
import argparse
from pathlib import Path

import joblib
import matplotlib
matplotlib.use("Agg")                      # draw charts to files, no window needed
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, OrdinalEncoder, StandardScaler

RANDOM_STATE = 42
TARGET = "selling_price_inr"
NUMERIC = ["age_years", "km_driven", "engine_cc", "power_ps", "mileage_kmpl", "seats", "owner_rank"]
CATEGORICAL = ["make", "model_group", "segment", "fuel_type", "transmission", "seller_type"]
MIN_LISTINGS_PER_MODEL = 20                # rarer models are grouped as "Other"


# ----------------------------------------------------------------------------
# 1. Load and prepare
# ----------------------------------------------------------------------------
def load(path):
    df = pd.read_csv(path)
    # Drop the 5 "Test Drive Car" listings (priced like new cars, not typical used cars)
    df = df[df["owner"] != "Test Drive Car"].copy()
    # Group rare models so the model does not memorise one-off listings
    counts = df.groupby(["make", "model"])["listing_id"].transform("count")
    df["model_group"] = np.where(counts >= MIN_LISTINGS_PER_MODEL, df["make"] + " " + df["model"], "Other")
    return df


# ----------------------------------------------------------------------------
# 2. Metrics (all in rupees, on the original price scale)
# ----------------------------------------------------------------------------
def scores(y_true, y_pred):
    return {
        "MAE (Rs)": mean_absolute_error(y_true, y_pred),
        "Median abs % error": float(np.median(np.abs(y_pred - y_true) / y_true) * 100),
        "R2": r2_score(y_true, y_pred),
    }


# ----------------------------------------------------------------------------
# 3. Models
# ----------------------------------------------------------------------------
def ridge_pipeline():
    numeric = Pipeline([("fill", SimpleImputer(strategy="median")), ("scale", StandardScaler())])
    categorical = Pipeline([("fill", SimpleImputer(strategy="most_frequent")),
                            ("onehot", OneHotEncoder(handle_unknown="ignore"))])
    prep = ColumnTransformer([("num", numeric, NUMERIC), ("cat", categorical, CATEGORICAL)])
    return Pipeline([("prep", prep), ("model", Ridge(alpha=1.0))])


def boosting_pipeline():
    # Gradient boosting handles missing numbers by itself and can use categories directly.
    prep = ColumnTransformer(
        [("cat", OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1,
                                encoded_missing_value=-1), CATEGORICAL)],
        remainder="passthrough",
    )
    n_cat = len(CATEGORICAL)
    model = HistGradientBoostingRegressor(
        categorical_features=list(range(n_cat)),
        max_iter=400, learning_rate=0.06, max_leaf_nodes=31,
        early_stopping=True, validation_fraction=0.1, random_state=RANDOM_STATE,
    )
    return Pipeline([("prep", prep), ("model", model)])


class LogPriceModel:
    """Wraps a pipeline so it trains on log(price) but predicts in rupees.
    Prices are skewed; modelling the log makes errors proportional (a Rs 50k miss
    matters more on a Rs 2 lakh car than on a Rs 20 lakh car)."""

    def __init__(self, pipeline):
        self.pipeline = pipeline

    def fit(self, X, y):
        self.pipeline.fit(X, np.log(y))
        return self

    def predict(self, X):
        return np.exp(self.pipeline.predict(X))


# ----------------------------------------------------------------------------
# 4. Main
# ----------------------------------------------------------------------------
def main():
    here = Path(__file__).parent
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=str(here / "used_cars_clean.csv"))
    ap.add_argument("--outdir", default=str(here / "model_output"))
    args = ap.parse_args()
    out = Path(args.outdir)
    out.mkdir(parents=True, exist_ok=True)

    df = load(args.input)
    features = NUMERIC + CATEGORICAL
    X, y = df[features], df[TARGET]
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=RANDOM_STATE)
    print(f"Listings: {len(df)}  |  train: {len(X_train)}  |  test: {len(X_test)}")

    results = {}

    # Baseline 1: always guess the overall median price
    results["Baseline: overall median"] = scores(y_test, np.full(len(y_test), y_train.median()))

    # Baseline 2: median price for the same segment and age band (what a human would do)
    def band(a):
        return pd.cut(a, [-1, 3, 6, 10, 100], labels=False)
    key_train = X_train["segment"].astype(str) + "|" + band(X_train["age_years"]).astype(str)
    key_test = X_test["segment"].astype(str) + "|" + band(X_test["age_years"]).astype(str)
    lookup = y_train.groupby(key_train).median()
    base2 = key_test.map(lookup).fillna(y_train.median())
    results["Baseline: median by segment + age band"] = scores(y_test, base2)

    # Models
    models = {
        "Ridge regression": LogPriceModel(ridge_pipeline()),
        "Gradient boosting": LogPriceModel(boosting_pipeline()),
    }
    preds = {}
    for name, m in models.items():
        m.fit(X_train, y_train)
        preds[name] = m.predict(X_test)
        results[name] = scores(y_test, preds[name])

    table = pd.DataFrame(results).T
    table.to_csv(out / "results.csv")
    print("\n=== Test-set results (lower MAE and error is better; higher R2 is better) ===")
    print(table.round(2).to_string())

    best_name = "Gradient boosting"
    best = models[best_name]
    best_pred = preds[best_name]

    # Chart 1: actual vs predicted
    fig, ax = plt.subplots(figsize=(6, 6))
    ax.scatter(y_test / 1e5, best_pred / 1e5, s=6, alpha=0.35)
    lim = [0, float(np.percentile(y_test, 99)) / 1e5]
    ax.plot(lim, lim, color="red", lw=1)
    ax.set_xlim(lim); ax.set_ylim(lim)
    ax.set_xlabel("Actual price (Rs lakh)"); ax.set_ylabel("Predicted price (Rs lakh)")
    ax.set_title("Gradient boosting: actual vs predicted (test set)")
    fig.tight_layout(); fig.savefig(out / "actual_vs_predicted.png", dpi=150); plt.close(fig)

    # Chart 2: which inputs matter most (permutation importance on the test set)
    imp = permutation_importance(best.pipeline, X_test, np.log(y_test), n_repeats=5,
                                 random_state=RANDOM_STATE, scoring="neg_mean_absolute_error")
    importance = pd.Series(imp.importances_mean, index=features).sort_values()
    fig, ax = plt.subplots(figsize=(7, 4.5))
    ax.barh(importance.index, importance.values)
    ax.set_xlabel("Drop in accuracy when this input is scrambled")
    ax.set_title("What drives the price prediction?")
    fig.tight_layout(); fig.savefig(out / "feature_importance.png", dpi=150); plt.close(fig)
    importance.sort_values(ascending=False).to_csv(out / "feature_importance.csv", header=["importance"])

    # Chart 3: error by age band (is the model worse on some cars?)
    err = pd.DataFrame({"age": X_test["age_years"].values,
                        "pct_err": np.abs(best_pred - y_test.values) / y_test.values * 100})
    err["age_band"] = pd.cut(err["age"], [-1, 3, 6, 10, 100], labels=["0-3 yrs", "4-6 yrs", "7-10 yrs", "11+ yrs"])
    by_age = err.groupby("age_band", observed=True)["pct_err"].median()
    fig, ax = plt.subplots(figsize=(6, 4))
    ax.bar(by_age.index.astype(str), by_age.values)
    ax.set_ylabel("Median absolute % error"); ax.set_title("Prediction error by car age")
    fig.tight_layout(); fig.savefig(out / "error_by_age.png", dpi=150); plt.close(fig)
    print("\nMedian % error by age band:"); print(by_age.round(1).to_string())
    print("\nMost important inputs:"); print(importance.sort_values(ascending=False).round(4).head(6).to_string())

    # Save the model, then show how to use it on one new car
    joblib.dump(best, out / "price_model.joblib")
    example = pd.DataFrame([{
        "age_years": 5, "km_driven": 60000, "engine_cc": 1197, "power_ps": 83, "mileage_kmpl": 20.0,
        "seats": 5, "owner_rank": 1, "make": "Hyundai", "model_group": "Hyundai i20",
        "segment": "Hatchback", "fuel_type": "Petrol", "transmission": "Manual", "seller_type": "Individual",
    }])
    print(f"\nExample: 5-year-old Hyundai i20, 60,000 km -> predicted price Rs {best.predict(example)[0]:,.0f}")
    print(f"\nSaved results, charts and model to: {out}")


if __name__ == "__main__":
    main()
