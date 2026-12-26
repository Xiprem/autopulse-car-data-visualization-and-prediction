/* ============================================================================
   Step 4 - Analysis views for NEW CARS (Power BI will read these).

   Run AFTER 03_build_star_schema.sql. Safe to re-run (CREATE OR ALTER).
   In SSMS: open this file, make sure the dropdown says "autopulse", press F5.

   Views created
     vw_vehicle_performance      one row per variant, all tables joined + derived metrics
     vw_segment_performance      one row per segment: counts, averages, medians
     vw_manufacturer_share       one row per make: variants, models, share of dataset
     vw_top_power_to_weight      top 10 variants per segment by power-to-weight
   ============================================================================ */

USE autopulse;
GO

/* ---- 1. Base view: everything about a variant in one place ---------------- */
CREATE OR ALTER VIEW dbo.vw_vehicle_performance AS
SELECT
    v.vehicle_id,
    m.manufacturer_name,
    v.model,
    v.variant,
    g.segment_name,
    v.fuel_type,
    v.transmission,
    v.drivetrain,
    v.emission_norm,
    v.seating_capacity,
    f.price_inr,
    CAST(f.price_inr / 100000.0 AS DECIMAL(10,2))                  AS price_lakh,
    f.power_ps,
    f.torque_nm,
    f.displacement_cc,
    f.kerb_weight_kg,
    f.mileage_kmpl,
    f.ground_clearance_mm,
    f.is_over_1cr,
    -- Derived metrics (NULL when an input is missing, never a divide-by-zero)
    CAST(f.power_ps * 1000.0 / NULLIF(f.kerb_weight_kg, 0) AS DECIMAL(7,1))   AS power_to_weight_ps_per_tonne,
    CAST(f.price_inr * 1.0   / NULLIF(f.power_ps, 0)       AS DECIMAL(12,0))  AS price_per_ps,
    CAST(f.displacement_cc * 1.0 / NULLIF(f.power_ps, 0)   AS DECIMAL(7,2))   AS cc_per_ps,
    f.data_notes
FROM dbo.fact_vehicle_specs AS f
JOIN dbo.dim_vehicle      AS v ON v.vehicle_id      = f.vehicle_id
JOIN dbo.dim_manufacturer AS m ON m.manufacturer_id = v.manufacturer_id
JOIN dbo.dim_segment      AS g ON g.segment_id      = v.segment_id;
GO

/* ---- 2. Segment benchmarks (averages AND medians; prices are skewed) ------ */
CREATE OR ALTER VIEW dbo.vw_segment_performance AS
WITH medians AS (
    SELECT DISTINCT
        segment_name,
        PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY price_inr)
            OVER (PARTITION BY segment_name)                       AS median_price_inr,
        PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY power_ps)
            OVER (PARTITION BY segment_name)                       AS median_power_ps
    FROM dbo.vw_vehicle_performance
),
averages AS (
    SELECT
        segment_name,
        COUNT(*)                              AS variants,
        COUNT(kerb_weight_kg)                 AS variants_with_weight,   -- coverage of power-to-weight
        AVG(power_ps)                         AS avg_power_ps,
        AVG(torque_nm)                        AS avg_torque_nm,
        AVG(CAST(price_inr AS FLOAT))         AS avg_price_inr,
        AVG(mileage_kmpl)                     AS avg_mileage_kmpl,
        AVG(power_to_weight_ps_per_tonne)     AS avg_power_to_weight,
        AVG(price_per_ps)                     AS avg_price_per_ps
    FROM dbo.vw_vehicle_performance
    GROUP BY segment_name
)
SELECT
    a.segment_name,
    a.variants,
    a.variants_with_weight,
    a.avg_power_ps,
    md.median_power_ps,
    a.avg_torque_nm,
    a.avg_price_inr,
    md.median_price_inr,
    a.avg_mileage_kmpl,
    a.avg_power_to_weight,
    a.avg_price_per_ps
FROM averages AS a
JOIN medians  AS md ON md.segment_name = a.segment_name;
GO

/* ---- 3. Which manufacturers dominate? (counted as variants AND models) ---- */
CREATE OR ALTER VIEW dbo.vw_manufacturer_share AS
SELECT
    manufacturer_name,
    COUNT(*)                                             AS variants,
    COUNT(DISTINCT model)                                AS models,
    CAST(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER () AS DECIMAL(5,2))  AS variant_share_pct,
    AVG(power_ps)                                        AS avg_power_ps,
    AVG(CAST(price_inr AS FLOAT))                        AS avg_price_inr
FROM dbo.vw_vehicle_performance
GROUP BY manufacturer_name;
GO

/* ---- 4. Top 10 power-to-weight within each segment (RANK + PARTITION BY) -- */
CREATE OR ALTER VIEW dbo.vw_top_power_to_weight AS
WITH ranked AS (
    SELECT
        segment_name,
        manufacturer_name,
        model,
        variant,
        fuel_type,
        power_ps,
        kerb_weight_kg,
        power_to_weight_ps_per_tonne,
        price_inr,
        RANK() OVER (
            PARTITION BY segment_name
            ORDER BY power_to_weight_ps_per_tonne DESC
        ) AS rank_in_segment
    FROM dbo.vw_vehicle_performance
    WHERE power_to_weight_ps_per_tonne IS NOT NULL
)
SELECT *
FROM ranked
WHERE rank_in_segment <= 10;
GO

/* ---- Checks: compare with the expected numbers in the chat --------------- */
SELECT * FROM dbo.vw_segment_performance ORDER BY variants DESC;
SELECT TOP 5 * FROM dbo.vw_manufacturer_share ORDER BY variants DESC;
SELECT TOP 5 * FROM dbo.vw_top_power_to_weight
WHERE segment_name = 'Hatchback' ORDER BY rank_in_segment;
GO
