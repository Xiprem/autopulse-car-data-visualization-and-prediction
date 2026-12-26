# AutoPulse: Indian Car Market Analytics

*Project write-up by Prem Prasad Dubay · Python, SQL Server, Power BI and scikit-learn*

[Back to the repository README](../README.md) · [Project page](https://xiprem.github.io/autopulse-car-data-visualization-and-prediction/) · [Live estimator](https://xiprem.github.io/autopulse-car-data-visualization-and-prediction/estimator.html)

## 1. Objective

The project builds a data analytics platform that studies how Indian cars compare in factory performance, how specifications relate to price, and how the used-car market behaves. The original plan also included the Indian aftermarket accessories market. No suitable accessories dataset was available, so the project was scoped to **new cars (factory specifications)** and **used cars (listings)**. Accessories are listed under future work.

Questions the project answers:

- How do Indian cars compare on power, torque, weight, mileage and price?
- How do specifications relate to price?
- Which manufacturers and segments dominate the data?
- How do used-car prices vary with age, kilometres driven, ownership, fuel and transmission?
- How does the used market compare with new cars, segment by segment?
- Can a model estimate a used car's listing price from its age, usage, specifications and make?

## 2. Data sources

| Part | Dataset | Rows used | Notes |
|---|---|---|---|
| New cars | [Indian Cars Dataset](https://www.kaggle.com/datasets/medhekarabhinav5/indian-cars-dataset), `cars_ds_final.csv` | 1,267 variants (1,276 raw, 9 duplicates removed) | 39 makes, around 2021, 141 raw columns reduced to 29 tidy columns |
| Used cars | [Vehicle dataset from CarDekho](https://www.kaggle.com/datasets/nehalbirla/vehicle-dataset-from-cardekho), `Car details v3.csv` | 6,926 listings (8,128 raw, 1,202 exact duplicates removed) | 32 makes, model years up to 2020 |

The other files that come with these datasets were not used. `cars_ds_final_2021.csv` is a near-subset of the main new-car file, and the remaining used-car files are smaller, overlap heavily, or lack specification columns. The datasets belong to their authors, and their licences are stated on the Kaggle pages.

## 3. Method

The project is a pipeline: raw CSV, Python (pandas) cleaning, a staging table in SQL Server (database `autopulse`), star-schema tables, SQL views, then Power BI and a scikit-learn model.

### 3.1 Cleaning the new-car data

- Removed exact duplicate rows and repaired blank or misspelt makes (Mercedes-Benz, Rolls-Royce, Datsun, BMW, MG and others).
- Parsed prices such as Rs. 5,06,000 into numbers.
- Standardised power to PS (bhp, hp and kW converted) and torque to Nm (kgm converted). Values with no unit or in the wrong field were set to NULL and noted rather than guessed.
- Grouped body types into six segments: Hatchback, Sedan, SUV, MPV/MUV, Coupe/Convertible/Sports and Other. Corrected body types that were wrong in the source (Tata Harrier and VW Vento variants).
- Set impossible values to NULL with a note (mileage of 142 and 1,449 km/l, an electric car with 72 cc, a hatchback-sized weight on an SUV). Converted three dimensions that were recorded in metres.
- Every change is recorded in a `data_notes` column, and variants priced at Rs 1 crore or more are flagged.

### 3.2 Cleaning the used-car data

- Removed 1,202 exact duplicate listings and renamed makes to match the new-car data (Maruti became Maruti Suzuki).
- Split each listing name into make, model and variant. The source has no body type, so segments were assigned from the model name using a lookup table (99.5% coverage, 36 listings left as Unknown).
- Converted power from bhp to PS. Fixed torque figures that were labelled kgm but were really Nm, and set three impossible values to NULL.
- Set mileage to NULL for CNG and LPG cars (quoted in km/kg, not comparable) and for rows where it was 0.
- Calculated age as 2020 minus model year, since the data stops at 2020. Flagged three listings with more than 500,000 km.

### 3.3 Data model (star schema in SQL Server)

- Shared dimensions: `dim_manufacturer` (45 makes) and `dim_segment` (7 segments). Sharing them is what lets one slicer filter new and used cars together.
- New cars: `dim_vehicle` and `fact_vehicle_specs`, one row per variant.
- Used cars: `dim_used_vehicle` and `fact_used_listing`, one row per listing.

### 3.4 SQL analysis layer

Views hold the logic so Power BI only reads results. Derived metrics are power-to-weight (PS per tonne of kerb weight), price per PS and cc per PS. Medians use `PERCENTILE_CONT` because prices are skewed, and in-segment rankings use `RANK() OVER (PARTITION BY segment)`. The views are `vw_vehicle_performance`, `vw_segment_performance`, `vw_manufacturer_share`, `vw_top_power_to_weight`, `vw_used_car_detail`, `vw_used_make_summary` and `vw_segment_new_vs_used`.

### 3.5 Power BI

Data is loaded in Import mode. Relationships run from the shared dimension tables to both detail views (one-to-many, single direction), and the calculations are DAX measures such as Variants, Median Price (Lakh), Avg Power to Weight, Used Listings and Used Median Price (Lakh).

### 3.6 Price model

The model predicts a used car's listing price from age, kilometres driven, engine size, power, mileage, seats, owner count, make, model, segment, fuel, transmission and seller type. Details:

- The target is log price, so errors are proportional to a car's value. Rare models (fewer than 20 listings) are grouped as "Other", and the 5 test-drive listings are excluded, leaving 6,921 listings.
- The data is split 80/20, and the model is scored on 1,385 cars it never saw.
- Two baselines set the bar: the overall median price, and the median for the same segment and age band.
- Two models are compared: Ridge regression and gradient boosting.
- The Ridge model's coefficients are embedded in the [live estimator](https://xiprem.github.io/autopulse-car-data-visualization-and-prediction/estimator.html), which runs in the browser with no server.

## 4. Dashboard pages

| Page | What it shows |
|---|---|
| Overview | KPI cards, variants by segment, top 10 makes, segment and fuel slicers |
| Performance | Power vs price scatter, power-to-weight ranking (excludes variants at Rs 1 crore and above) |
| Manufacturers | Treemap, manufacturer table with variants, models and share, fuel mix by segment |
| Used Overview | Listing counts by segment, make and fuel, with price, age and kilometre KPIs |
| Used Price Drivers | Median used price by age, kilometre band, owner, transmission and seller type |
| New vs Used | New and used median price by segment, with a make slicer that filters both |
| Notes | Sources, definitions and limitations |

Screenshots are in the [README](../README.md#dashboard-preview).

## 5. Key findings

1. **Maruti Suzuki leads both markets.** In new cars it has 163 variants (12.9% of the dataset). In used cars it has 2,165 listings (31.3%). Hyundai is second in both (130 variants and 1,267 listings). Counting variants favours makes with many trim levels, so the dashboard shows models as well.
2. **Power and price move together.** Among variants priced under Rs 1 crore, the correlation between log power and log price is about 0.9.
3. **Hatchbacks are the cheapest per unit of power.** Median price per PS is about Rs 7,900 for hatchbacks, against about Rs 10,300 for MPV/MUVs, Rs 10,700 for sedans and Rs 11,300 for SUVs (under Rs 1 crore).
4. **More power costs mileage.** Across 1,047 variants with both figures (under Rs 1 crore), the correlation between power and ARAI mileage is about -0.62.
5. **Fuel mix differs sharply by segment.** About 65% of SUV variants are diesel, while about 69% of hatchbacks are petrol. Across all new variants, petrol is 51% and diesel 45%.
6. **Power-to-weight is similar across mainstream segments.** Sedans have the highest median (about 95 PS per tonne), against 82 to 85 for hatchbacks, SUVs and MPV/MUVs. Only about 71% of variants have a kerb weight.
7. **Used prices fall steeply with age.** Median listing price is Rs 6.55 lakh at 0 to 3 years, Rs 5.0 lakh at 4 to 6 years, Rs 3.0 lakh at 7 to 10 years and Rs 1.4 lakh at 11 years or more. Hatchbacks alone show the same pattern (Rs 5.0, 3.7, 2.3 and 1.1 lakh).
8. **Higher kilometres and more owners go with lower prices.** Median price is Rs 5.65 lakh under 30,000 km and Rs 3.25 lakh above 100,000 km. First-owner cars have a median of Rs 5.0 lakh, second-owner Rs 3.05 lakh and third-owner about Rs 2.2 lakh. These effects overlap with age, so they should not be read as separate causes.
9. **Automatics carry a premium.** The median is Rs 8.5 lakh against Rs 3.85 lakh for manuals, but automatics are only about 8% of listings and are newer on average. Among sedans aged 4 to 6 years, automatics have a median of Rs 9.75 lakh against Rs 5.2 lakh for manuals.
10. **Diesel is more common among used listings than new variants.** Diesel is 54% of used listings (45% of new variants) and has a higher median price (Rs 5.2 lakh against Rs 3.1 lakh for petrol).
11. **Used listings sit at roughly 41% to 49% of the new-car median** in the four main segments (hatchback Rs 3.0 against Rs 6.2 lakh, sedan Rs 4.5 against Rs 11.1 lakh, SUV Rs 7.25 against Rs 14.7 lakh, MPV/MUV Rs 5.5 against Rs 11.3 lakh). This is a pattern, not a depreciation rate, because the datasets cover different years and model mixes.

## 6. Price model results

| Method | Median abs. error | R² |
|---|---|---|
| Overall median (baseline) | about 43% | -0.04 |
| Median by segment and age band (baseline) | about 27% | 0.34 |
| Ridge regression | about 12% | 0.84 |
| Gradient boosting | about 11% | 0.90 |

- The gradient boosting model typically lands within about 11% of the real listing price, and its average miss is about Rs 69,000. In testing, about 80% of cars fell between roughly 0.78 and 1.27 times the Ridge estimate.
- Age matters most, then the specific model, then power.
- The model is weakest on cars 11 or more years old and above Rs 12 lakh, where it tends to underpredict because there are fewer examples.
- The data itself is noisy: listings of the same car (same name, year, fuel and transmission) differ from their group median by about 6.7% at the median, before accounting for kilometres or condition. So some error cannot be removed.
- A quick test showed that adding trim names (such as VDI or ZXI) as inputs lowers the Ridge error from 12.1% to about 10.7%.
- The live estimator uses the Ridge model because it can run in a browser without a server. Gradient boosting is slightly more accurate but needs a server.

## 7. Limitations

- **Data age.** New-car data is from about 2021 and used-car data runs to 2020, so neither reflects current prices or models.
- **Listing prices are not sale prices,** and counts are variants or listings, not sales volumes.
- **Missing values.** Kerb weight is missing for about 29% of new variants, so power-to-weight covers about 71%. Mileage is blank for EVs, CNG and LPG cars.
- **Approximate used-car segments.** Segments were assigned from model names using a hand-built lookup table, since the source has no body type.
- **No model-level link between new and used data.** The two halves connect through make and segment only.
- **Small groups.** Segments such as Other (3 new variants, 4 used listings) are too small to compare, and some makes have few listings.
- **Optimistic test score.** A random split can place near-identical listings in both the training and test sets. Holding out whole models would be a fairer test.
- **The price model ignores condition, accident history and city,** so it gives a rough guide, not a valuation.
- Correlation is not causation, and age, kilometres and ownership overlap in the used data.
- Performance figures are manufacturer-specified factory data, not claims about gains from modifications.

## 8. Future work

- Add trim names and cross-validation to the price model, and test on whole held-out models.
- Add the aftermarket accessories dimension (appearance, interiors, infotainment and comfort) by collecting listings, parsing the car named in each title and linking it to segment and make.
- Use the small `car data.csv` file, which includes original price next to selling price, for a direct depreciation view.
- Match used and new cars at model level, and refresh both datasets with current data.

## 9. Project files

| File | Purpose |
|---|---|
| `clean_new_cars.py` | Cleans the new-car CSV |
| `clean_used_cars.py` | Cleans the used-car CSV |
| `load_to_sql.py` | Loads a cleaned CSV into a SQL Server staging table |
| `price_model.py` | Trains and evaluates the price models |
| `sql/03_build_star_schema.sql` | Builds the new-car tables |
| `sql/04_create_views.sql` | Creates the new-car views |
| `sql/05_build_used_car_schema.sql` | Builds the used-car tables |
| `sql/06_create_used_car_views.sql` | Creates the used-car and new-vs-used views |
| `powerbi/autopulse.pbix` | The Power BI dashboard |
| `docs/index.html`, `docs/estimator.html` | The project page and the live price estimator |
