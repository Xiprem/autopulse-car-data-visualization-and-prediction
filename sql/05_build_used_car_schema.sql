/* ============================================================================
   Used cars, Step 2 - Build the used-car tables in the autopulse database.

   Run AFTER:  03_build_star_schema.sql (new cars)  and  python load_to_sql.py used
   Safe to re-run: it drops and rebuilds only the two used-car tables.

   In SSMS: open this file, check the dropdown says "autopulse", press F5.

   What it does
     1. Adds the makes that appear only in used cars (Chevrolet, Daewoo...) and the
        "Unknown" segment to the SHARED tables dim_manufacturer and dim_segment.
        This is what lets one make or segment slicer filter both new and used cars.
     2. Creates dim_used_vehicle (who/what the car is) and
        fact_used_listing (the numbers), one row per listing.
   ============================================================================ */

USE autopulse;
GO

/* ---- 1. Drop the old used-car tables (children first) ------------------- */
IF OBJECT_ID('dbo.fact_used_listing', 'U') IS NOT NULL DROP TABLE dbo.fact_used_listing;
IF OBJECT_ID('dbo.dim_used_vehicle',  'U') IS NOT NULL DROP TABLE dbo.dim_used_vehicle;
GO

/* ---- 2. Extend the shared dimensions ------------------------------------ */
INSERT INTO dbo.dim_manufacturer (manufacturer_name)
SELECT DISTINCT s.make
FROM dbo.stg_used_cars AS s
WHERE NOT EXISTS (SELECT 1 FROM dbo.dim_manufacturer AS m WHERE m.manufacturer_name = s.make)
ORDER BY s.make;

INSERT INTO dbo.dim_segment (segment_name)
SELECT DISTINCT s.segment
FROM dbo.stg_used_cars AS s
WHERE NOT EXISTS (SELECT 1 FROM dbo.dim_segment AS g WHERE g.segment_name = s.segment)
ORDER BY s.segment;
GO

/* ---- 3. Create the used-car tables -------------------------------------- */
CREATE TABLE dbo.dim_used_vehicle (
    listing_id       INT           NOT NULL PRIMARY KEY,
    manufacturer_id  INT           NOT NULL REFERENCES dbo.dim_manufacturer(manufacturer_id),
    segment_id       INT           NOT NULL REFERENCES dbo.dim_segment(segment_id),
    name_raw         NVARCHAR(150) NOT NULL,   -- the original listing name
    model            NVARCHAR(40)  NOT NULL,
    variant          NVARCHAR(80)  NULL,
    fuel_type        NVARCHAR(20)  NULL,
    transmission     NVARCHAR(20)  NULL,
    seller_type      NVARCHAR(30)  NULL,       -- Individual / Dealer / Trustmark Dealer
    owner            NVARCHAR(30)  NULL,
    owner_rank       TINYINT       NULL        -- 0 test drive, 1 first owner ... 4 fourth and above
);

CREATE TABLE dbo.fact_used_listing (
    listing_id         INT           NOT NULL PRIMARY KEY
                                     REFERENCES dbo.dim_used_vehicle(listing_id),
    model_year         SMALLINT      NOT NULL,
    age_years          SMALLINT      NOT NULL,     -- 2020 minus model_year
    selling_price_inr  BIGINT        NOT NULL,
    km_driven          INT           NOT NULL,
    engine_cc          INT           NULL,
    power_ps           DECIMAL(6,1)  NULL,
    torque_nm          DECIMAL(7,1)  NULL,
    mileage_kmpl       DECIMAL(5,2)  NULL,
    seats              TINYINT       NULL,
    is_km_outlier      BIT           NOT NULL,
    data_notes         NVARCHAR(400) NULL
);
GO

/* ---- 4. Fill them from the staging table -------------------------------- */
INSERT INTO dbo.dim_used_vehicle
    (listing_id, manufacturer_id, segment_id, name_raw, model, variant,
     fuel_type, transmission, seller_type, owner, owner_rank)
SELECT
    s.listing_id,
    m.manufacturer_id,
    g.segment_id,
    s.name_raw,
    s.model,
    NULLIF(s.variant, ''),
    s.fuel_type,
    s.transmission,
    s.seller_type,
    s.owner,
    CAST(ROUND(s.owner_rank, 0) AS TINYINT)
FROM dbo.stg_used_cars AS s
JOIN dbo.dim_manufacturer AS m ON m.manufacturer_name = s.make
JOIN dbo.dim_segment      AS g ON g.segment_name      = s.segment;

INSERT INTO dbo.fact_used_listing
    (listing_id, model_year, age_years, selling_price_inr, km_driven, engine_cc,
     power_ps, torque_nm, mileage_kmpl, seats, is_km_outlier, data_notes)
SELECT
    s.listing_id,
    CAST(s.[year] AS SMALLINT),
    CAST(s.age_years AS SMALLINT),
    s.selling_price_inr,
    CAST(s.km_driven AS INT),
    CAST(ROUND(s.engine_cc, 0) AS INT),
    CAST(s.power_ps  AS DECIMAL(6,1)),
    CAST(s.torque_nm AS DECIMAL(7,1)),
    CAST(ROUND(s.mileage_kmpl, 2) AS DECIMAL(5,2)),
    CAST(ROUND(s.seats, 0) AS TINYINT),
    CAST(s.is_km_outlier AS BIT),
    NULLIF(s.data_notes, '')
FROM dbo.stg_used_cars AS s;
GO

/* ---- 5. Checks: compare with the expected numbers in the chat ----------- */
SELECT 'dim_manufacturer (shared)' AS table_name, COUNT(*) AS row_count, 45   AS expected FROM dbo.dim_manufacturer
UNION ALL
SELECT 'dim_segment (shared)',      COUNT(*), 7    FROM dbo.dim_segment
UNION ALL
SELECT 'dim_used_vehicle',          COUNT(*), 6926 FROM dbo.dim_used_vehicle
UNION ALL
SELECT 'fact_used_listing',         COUNT(*), 6926 FROM dbo.fact_used_listing;

SELECT
    g.segment_name,
    COUNT(*)                          AS listings,
    AVG(CAST(f.selling_price_inr AS FLOAT)) AS avg_price_inr,
    AVG(CAST(f.age_years AS FLOAT))   AS avg_age_years
FROM dbo.fact_used_listing AS f
JOIN dbo.dim_used_vehicle  AS v ON v.listing_id = f.listing_id
JOIN dbo.dim_segment       AS g ON g.segment_id = v.segment_id
GROUP BY g.segment_name
ORDER BY listings DESC;
GO
