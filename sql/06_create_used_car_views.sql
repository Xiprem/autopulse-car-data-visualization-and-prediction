/* ============================================================================
   Used cars, Step 3 - Views for Power BI.

   Run AFTER 05_build_used_car_schema.sql. Safe to re-run (CREATE OR ALTER).
   In SSMS: open this file, check the dropdown says "autopulse", press F5.

   Views created
     vw_used_car_detail        one row per listing + age/km bands (Power BI builds from this)
     vw_used_make_summary      one row per make: listings, median price, average age and km
     vw_segment_new_vs_used    one row per segment: new-car figures next to used-car figures
   ============================================================================ */

USE autopulse;
GO

/* ---- 1. Base view: one row per used-car listing -------------------------- */
CREATE OR ALTER VIEW dbo.vw_used_car_detail AS
SELECT
    v.listing_id,
    m.manufacturer_name,
    v.model,
    v.variant,
    g.segment_name,
    v.fuel_type,
    v.transmission,
    v.seller_type,
    v.owner,
    v.owner_rank,
    f.model_year,
    f.age_years,
    CASE WHEN f.age_years <= 3  THEN '0-3 yrs'
         WHEN f.age_years <= 6  THEN '4-6 yrs'
         WHEN f.age_years <= 10 THEN '7-10 yrs'
         ELSE '11+ yrs' END                                     AS age_band,
    CASE WHEN f.age_years <= 3  THEN 1
         WHEN f.age_years <= 6  THEN 2
         WHEN f.age_years <= 10 THEN 3
         ELSE 4 END                                             AS age_band_order,   -- use "Sort by column" in Power BI
    f.selling_price_inr,
    CAST(f.selling_price_inr / 100000.0 AS DECIMAL(10,2))       AS price_lakh,
    f.km_driven,
    CASE WHEN f.km_driven < 30000  THEN '<30k km'
         WHEN f.km_driven < 60000  THEN '30-60k km'
         WHEN f.km_driven < 100000 THEN '60-100k km'
         ELSE '100k+ km' END                                    AS km_band,
    CASE WHEN f.km_driven < 30000  THEN 1
         WHEN f.km_driven < 60000  THEN 2
         WHEN f.km_driven < 100000 THEN 3
         ELSE 4 END                                             AS km_band_order,
    CAST(f.km_driven * 1.0 / NULLIF(f.age_years, 0) AS DECIMAL(10,0)) AS km_per_year,
    f.engine_cc,
    f.power_ps,
    f.torque_nm,
    f.mileage_kmpl,
    f.seats,
    f.is_km_outlier,
    f.data_notes
FROM dbo.fact_used_listing AS f
JOIN dbo.dim_used_vehicle  AS v ON v.listing_id      = f.listing_id
JOIN dbo.dim_manufacturer  AS m ON m.manufacturer_id = v.manufacturer_id
JOIN dbo.dim_segment       AS g ON g.segment_id      = v.segment_id;
GO

/* ---- 2. Make summary (median price because prices are skewed) ------------ */
CREATE OR ALTER VIEW dbo.vw_used_make_summary AS
WITH medians AS (
    SELECT DISTINCT
        manufacturer_name,
        PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY selling_price_inr)
            OVER (PARTITION BY manufacturer_name) AS median_price_inr
    FROM dbo.vw_used_car_detail
),
agg AS (
    SELECT
        manufacturer_name,
        COUNT(*)                          AS listings,
        COUNT(DISTINCT model)             AS models,
        AVG(CAST(age_years AS FLOAT))     AS avg_age_years,
        AVG(CAST(km_driven AS FLOAT))     AS avg_km_driven
    FROM dbo.vw_used_car_detail
    GROUP BY manufacturer_name
)
SELECT
    a.manufacturer_name,
    a.listings,
    a.models,
    CAST(a.listings * 100.0 / SUM(a.listings) OVER () AS DECIMAL(5,2)) AS listing_share_pct,
    md.median_price_inr,
    a.avg_age_years,
    a.avg_km_driven
FROM agg AS a
JOIN medians AS md ON md.manufacturer_name = a.manufacturer_name;
GO

/* ---- 3. New vs used by segment (the link between the two halves) --------- */
CREATE OR ALTER VIEW dbo.vw_segment_new_vs_used AS
WITH new_med AS (
    SELECT DISTINCT segment_name,
        PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY price_inr)
            OVER (PARTITION BY segment_name) AS median_price_inr
    FROM dbo.vw_vehicle_performance
),
new_agg AS (
    SELECT segment_name, COUNT(*) AS variants, AVG(power_ps) AS avg_power_ps
    FROM dbo.vw_vehicle_performance
    GROUP BY segment_name
),
used_med AS (
    SELECT DISTINCT segment_name,
        PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY selling_price_inr)
            OVER (PARTITION BY segment_name) AS median_price_inr
    FROM dbo.vw_used_car_detail
),
used_agg AS (
    SELECT segment_name,
           COUNT(*)                        AS listings,
           AVG(CAST(age_years AS FLOAT))   AS avg_age_years,
           AVG(CAST(km_driven AS FLOAT))   AS avg_km_driven,
           AVG(power_ps)                   AS avg_power_ps
    FROM dbo.vw_used_car_detail
    GROUP BY segment_name
)
SELECT
    g.segment_name,
    na.variants          AS new_variants,
    nm.median_price_inr  AS new_median_price_inr,
    na.avg_power_ps      AS new_avg_power_ps,
    ua.listings          AS used_listings,
    um.median_price_inr  AS used_median_price_inr,
    ua.avg_age_years     AS used_avg_age_years,
    ua.avg_km_driven     AS used_avg_km_driven,
    ua.avg_power_ps      AS used_avg_power_ps
FROM dbo.dim_segment AS g
LEFT JOIN new_agg  AS na ON na.segment_name = g.segment_name
LEFT JOIN new_med  AS nm ON nm.segment_name = g.segment_name
LEFT JOIN used_agg AS ua ON ua.segment_name = g.segment_name
LEFT JOIN used_med AS um ON um.segment_name = g.segment_name;
GO

/* ---- Checks: compare with the expected numbers in the chat --------------- */
SELECT * FROM dbo.vw_segment_new_vs_used ORDER BY segment_name;
SELECT TOP 5 * FROM dbo.vw_used_make_summary ORDER BY listings DESC;
SELECT TOP 5 listing_id, manufacturer_name, model, segment_name, age_years, age_band, km_band, price_lakh
FROM dbo.vw_used_car_detail ORDER BY listing_id;
GO
