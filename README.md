# AutoPulse: Indian Car Market Analytics

An end-to-end data project on Indian **new-car specifications** and the **used-car market**. Raw CSVs are cleaned in Python, modelled in a SQL Server star schema, explored in a seven-page Power BI dashboard, and used to train a used-car price model with a live in-browser estimator.

**[Project page](https://xiprem.github.io/autopulse-car-data-visualization-and-prediction/)** · **[Live price estimator](https://xiprem.github.io/autopulse-car-data-visualization-and-prediction/estimator.html)** · **[Full write-up](docs/PROJECT_WRITEUP.md)**

![Live price estimator](docs/images/estimator.jpg)

## Highlights

- **1,267 new-car variants** (39 makes) and **6,926 used-car listings** (32 makes) after cleaning, with every change logged in a `data_notes` column.
- **Star schema in SQL Server** with shared make and segment tables, so one slicer filters both new and used cars.
- **Seven-page Power BI dashboard** built from SQL views and DAX measures.
- **Price model with about 11% median error** on unseen cars, against 27% for a segment-and-age baseline, plus a **live estimator** that runs in the browser.

## Questions it answers

- How do Indian cars compare on power, torque, weight, mileage and price?
- How do specifications relate to price, and which makes and segments dominate?
- How do used prices vary with age, kilometres, ownership, fuel and transmission?
- How does the used market compare with new cars, segment by segment?

## Dashboard preview

| | |
|---|---|
| **Overview**<br>![Overview](docs/images/overview.png) | **Performance**<br>![Performance](docs/images/performance.png) |
| **Manufacturers**<br>![Manufacturers](docs/images/manufacturers.png) | **Used Overview**<br>![Used Overview](docs/images/used-overview.png) |
| **Used Price Drivers**<br>![Used Price Drivers](docs/images/used-price-drivers.png) | **New vs Used**<br>![New vs Used](docs/images/new-vs-used.png) |

A seventh page, **Notes**, lists sources, definitions and limitations ([screenshot](docs/images/notes.png)).

## Architecture

```mermaid
flowchart LR
    A[Raw CSVs] --> B[Python cleaning]
    B --> C[(SQL Server staging)]
    C --> D[Star schema and views]
    D --> E[Power BI dashboard]
    B --> F[scikit-learn model]
    F --> G[Browser estimator]
```

**Data model** (database `autopulse`)

| Table | Purpose |
|---|---|
| `dim_manufacturer`, `dim_segment` | Shared dimensions linking new and used cars |
| `dim_vehicle`, `fact_vehicle_specs` | New cars, one row per variant |
| `dim_used_vehicle`, `fact_used_listing` | Used cars, one row per listing |

**SQL views** read by Power BI: `vw_vehicle_performance`, `vw_segment_performance`, `vw_manufacturer_share`, `vw_top_power_to_weight`, `vw_used_car_detail`, `vw_used_make_summary`, `vw_segment_new_vs_used`. They use derived metrics (power-to-weight, price per PS), medians via `PERCENTILE_CONT`, and `RANK() OVER (PARTITION BY ...)` for rankings.

## Selected findings

- Maruti Suzuki leads both markets: 12.9% of new variants and 31.3% of used listings.
- Among variants under ₹1 crore, power and price are strongly related (correlation of log power and log price about 0.9), and more power costs mileage (about -0.62).
- Hatchbacks are cheapest per unit of power (about ₹7,900 per PS, against about ₹11,300 for SUVs).
- Median used price falls from ₹6.55 lakh at 0 to 3 years to ₹1.4 lakh at 11 years or more.
- Used listings sit at roughly 41% to 49% of the new-car median in the four main segments. This is a pattern, not a depreciation rate, because the two datasets cover different years and model mixes.

## Price model

Trained on log price and evaluated on 1,385 held-out cars (80/20 split).

| Method | Median abs. error | R² |
|---|---|---|
| Overall median (baseline) | about 43% | -0.04 |
| Median by segment and age band (baseline) | about 27% | 0.34 |
| Ridge regression | about 12% | 0.84 |
| Gradient boosting | about 11% | 0.90 |

The [live estimator](https://xiprem.github.io/autopulse-car-data-visualization-and-prediction/estimator.html) runs the Ridge model in the browser, so it needs no server. Its coefficients were exported from the Ridge pipeline in `price_model.py` and embedded in the page. Age matters most, then the specific model, then power. A quick test showed that adding trim names as inputs lowers the Ridge error to about 10.7%.

## Repository structure

```
autopulse-car-data-visualization-and-prediction/
├── README.md
├── LICENSE
├── clean_new_cars.py            # cleans the new-car CSV
├── clean_used_cars.py           # cleans the used-car CSV
├── load_to_sql.py               # loads a cleaned CSV into a SQL Server staging table
├── price_model.py               # trains and evaluates the price models
├── sql/
│   ├── 03_build_star_schema.sql
│   ├── 04_create_views.sql
│   ├── 05_build_used_car_schema.sql
│   └── 06_create_used_car_views.sql
├── powerbi/
│   └── autopulse.pbix
├── docs/                        # GitHub Pages site and write-up
│   ├── index.html               # project page
│   ├── estimator.html           # live price estimator
│   ├── PROJECT_WRITEUP.md
│   └── images/
└── data/                        # raw CSVs go here (not committed)
```

## Data

The raw datasets are public and are **not included** in this repository. Download them and place them in `data/`:

- **New cars:** [Indian Cars Dataset](https://www.kaggle.com/datasets/medhekarabhinav5/indian-cars-dataset) on Kaggle, file `cars_ds_final.csv`
- **Used cars:** [Vehicle dataset from CarDekho](https://www.kaggle.com/datasets/nehalbirla/vehicle-dataset-from-cardekho) on Kaggle, file `Car details v3.csv`

The datasets belong to their authors. Check the licence on each Kaggle page before reusing or redistributing them.

## How to run

**Requirements:** Python 3.10 or later, SQL Server Express and SSMS, the ODBC Driver for SQL Server, and Power BI Desktop (Windows only).

```
pip install pandas sqlalchemy pyodbc scikit-learn matplotlib joblib
```

1. Create an empty database named `autopulse` in SSMS.
2. Check the `SERVER` and `ODBC_DRIVER` settings at the top of `load_to_sql.py`.
3. New cars:
   ```
   python clean_new_cars.py --input data/cars_ds_final.csv --output new_cars_clean.csv
   python load_to_sql.py
   ```
   Then run `sql/03_build_star_schema.sql` and `sql/04_create_views.sql` in SSMS.
4. Used cars:
   ```
   python clean_used_cars.py --input "data/Car details v3.csv" --output used_cars_clean.csv
   python load_to_sql.py used
   ```
   Then run `sql/05_build_used_car_schema.sql` and `sql/06_create_used_car_views.sql`.
5. Open `powerbi/autopulse.pbix` and point its data source at your server.
6. Train the model:
   ```
   python price_model.py
   ```
   Charts and results are written to `model_output/`.

The web pages in `docs/` are static files. Open `docs/index.html` in a browser to view them locally.

## Limitations

- **Old data.** New-car data is from about 2021 and used-car data runs to 2020. Prices are not current.
- **Listing prices are asking prices,** not confirmed sales, and counts are variants or listings, not sales volumes.
- **Missing values.** Kerb weight is missing for about 29% of new variants, so power-to-weight covers about 71%.
- **Approximate used-car segments.** The used-car file has no body type, so segments come from a model-name lookup table in `clean_used_cars.py`.
- **Optimistic test score.** A random split can put near-identical listings in both the training and test sets.
- **The model ignores condition, accident history and city,** so it is a rough guide, not a valuation.
- Performance figures are manufacturer-specified factory data, not claims about gains from modifications.

## Future work

- Add trim names and cross-validation, and test on whole held-out models.
- Add aftermarket accessory listings and link them to segment and make.
- Match used and new cars at model level, and refresh both datasets.

## License

Released under the [MIT License](LICENSE). The datasets keep their own licences.

## Author

**Prem Prasad Dubay** · [GitHub](https://github.com/Xiprem) · dubayprem24@gmail.com
