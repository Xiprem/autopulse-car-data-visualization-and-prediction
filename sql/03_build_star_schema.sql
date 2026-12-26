/* ============================================================================
   Step 3b - Build the star schema for NEW CARS in the autopulse database.

   Run AFTER load_to_sql.py has created and filled dbo.stg_new_cars.
   Safe to re-run: it drops and rebuilds the four tables each time.

   How to run in SSMS: open this file, check the dropdown says "autopulse",
   press F5 (Execute).

   Tables created
     dim_manufacturer   one row per make            (39 rows expected)
     dim_segment        one row per body segment    (6 rows expected)
     dim_vehicle        one row per variant         (1,267 rows expected)
     fact_vehicle_specs one row per variant: the numbers (1,267 rows expected)
   ============================================================================ */

USE autopulse;
GO

/* ---- 1. Drop old tables (children first, because of foreign keys) -------- */
-- The used-car tables (built later by 05_build_used_car_schema.sql) point at the shared
-- dimension tables, so they must be dropped first. If you re-run this script, re-run 05 after it.
IF OBJECT_ID('dbo.fact_used_listing',  'U') IS NOT NULL DROP TABLE dbo.fact_used_listing;
IF OBJECT_ID('dbo.dim_used_vehicle',   'U') IS NOT NULL DROP TABLE dbo.dim_used_vehicle;
IF OBJECT_ID('dbo.fact_vehicle_specs', 'U') IS NOT NULL DROP TABLE dbo.fact_vehicle_specs;
IF OBJECT_ID('dbo.dim_vehicle',        'U') IS NOT NULL DROP TABLE dbo.dim_vehicle;
IF OBJECT_ID('dbo.dim_segment',        'U') IS NOT NULL DROP TABLE dbo.dim_segment;
IF OBJECT_ID('dbo.dim_manufacturer',   'U') IS NOT NULL DROP TABLE dbo.dim_manufacturer;
GO

/* ---- 2. Create the tables ------------------------------------------------ */
CREATE TABLE dbo.dim_manufacturer (
    manufacturer_id    INT IDENTITY(1,1) PRIMARY KEY,
    manufacturer_name  NVARCHAR(50) NOT NULL UNIQUE
);

CREATE TABLE dbo.dim_segment (
    segment_id    INT IDENTITY(1,1) PRIMARY KEY,
    segment_name  NVARCHAR(50) NOT NULL UNIQUE
);

CREATE TABLE dbo.dim_vehicle (
    vehicle_id           INT           NOT NULL PRIMARY KEY,
    manufacturer_id      INT           NOT NULL REFERENCES dbo.dim_manufacturer(manufacturer_id),
    segment_id           INT           NOT NULL REFERENCES dbo.dim_segment(segment_id),
    model                NVARCHAR(80)  NOT NULL,
    variant              NVARCHAR(120) NOT NULL,
    fuel_type            NVARCHAR(20)  NULL,
    transmission         NVARCHAR(20)  NULL,   -- Manual / Automatic
    transmission_detail  NVARCHAR(20)  NULL,   -- Manual / Automatic / AMT / DCT / CVT
    drivetrain           NVARCHAR(10)  NULL,   -- FWD / RWD / AWD / 4WD
    emission_norm        NVARCHAR(10)  NULL,
    seating_capacity     TINYINT       NULL,
    body_type_raw        NVARCHAR(40)  NULL
);

CREATE TABLE dbo.fact_vehicle_specs (
    vehicle_id           INT           NOT NULL PRIMARY KEY
                                       REFERENCES dbo.dim_vehicle(vehicle_id),
    price_inr            BIGINT        NOT NULL,        -- ex-showroom, rupees
    power_ps             DECIMAL(6,1)  NULL,
    torque_nm            DECIMAL(7,1)  NULL,
    displacement_cc      INT           NULL,
    cylinders            TINYINT       NULL,
    gears                TINYINT       NULL,
    kerb_weight_kg       INT           NULL,
    mileage_kmpl         DECIMAL(5,2)  NULL,            -- ARAI certified
    ground_clearance_mm  INT           NULL,
    length_mm            INT           NULL,
    width_mm             INT           NULL,
    height_mm            INT           NULL,
    wheelbase_mm         INT           NULL,
    fuel_tank_l          DECIMAL(5,1)  NULL,
    is_over_1cr          BIT           NOT NULL,        -- priced at 1 crore or more
    data_notes           NVARCHAR(400) NULL             -- what the cleaning step changed
);
GO

/* ---- 3. Fill the dimension tables ---------------------------------------- */
INSERT INTO dbo.dim_manufacturer (manufacturer_name)
SELECT DISTINCT make
FROM dbo.stg_new_cars
ORDER BY make;

INSERT INTO dbo.dim_segment (segment_name)
SELECT DISTINCT segment
FROM dbo.stg_new_cars
ORDER BY segment;

/* ---- 4. Fill dim_vehicle (look up the ids with joins) -------------------- */
INSERT INTO dbo.dim_vehicle
    (vehicle_id, manufacturer_id, segment_id, model, variant, fuel_type,
     transmission, transmission_detail, drivetrain, emission_norm,
     seating_capacity, body_type_raw)
SELECT
    s.vehicle_id,
    m.manufacturer_id,
    g.segment_id,
    s.model,
    s.variant,
    s.fuel_type,
    s.transmission,
    s.transmission_detail,
    s.drivetrain,
    s.emission_norm,
    CAST(ROUND(s.seating_capacity, 0) AS TINYINT),
    s.body_type_raw
FROM dbo.stg_new_cars AS s
JOIN dbo.dim_manufacturer AS m ON m.manufacturer_name = s.make
JOIN dbo.dim_segment      AS g ON g.segment_name      = s.segment;

/* ---- 5. Fill the fact table ---------------------------------------------- */
INSERT INTO dbo.fact_vehicle_specs
    (vehicle_id, price_inr, power_ps, torque_nm, displacement_cc, cylinders,
     gears, kerb_weight_kg, mileage_kmpl, ground_clearance_mm, length_mm,
     width_mm, height_mm, wheelbase_mm, fuel_tank_l, is_over_1cr, data_notes)
SELECT
    s.vehicle_id,
    s.price_inr,
    CAST(s.power_ps  AS DECIMAL(6,1)),
    CAST(s.torque_nm AS DECIMAL(7,1)),
    CAST(ROUND(s.displacement_cc, 0)      AS INT),
    CAST(ROUND(s.cylinders, 0)            AS TINYINT),
    CAST(ROUND(s.gears, 0)                AS TINYINT),
    CAST(ROUND(s.kerb_weight_kg, 0)       AS INT),
    CAST(ROUND(s.mileage_kmpl, 2)         AS DECIMAL(5,2)),
    CAST(ROUND(s.ground_clearance_mm, 0)  AS INT),
    CAST(ROUND(s.length_mm, 0)            AS INT),
    CAST(ROUND(s.width_mm, 0)             AS INT),
    CAST(ROUND(s.height_mm, 0)            AS INT),
    CAST(ROUND(s.wheelbase_mm, 0)         AS INT),
    CAST(s.fuel_tank_l AS DECIMAL(5,1)),
    CAST(s.is_over_1cr AS BIT),
    NULLIF(s.data_notes, '')
FROM dbo.stg_new_cars AS s;
GO

/* ---- 6. Checks: run these and compare with the expected numbers ---------- */
SELECT 'dim_manufacturer'   AS table_name, COUNT(*) AS row_count, 39   AS expected FROM dbo.dim_manufacturer
UNION ALL
SELECT 'dim_segment',        COUNT(*), 6    FROM dbo.dim_segment
UNION ALL
SELECT 'dim_vehicle',        COUNT(*), 1267 FROM dbo.dim_vehicle
UNION ALL
SELECT 'fact_vehicle_specs', COUNT(*), 1267 FROM dbo.fact_vehicle_specs;

/* First real query: how many variants and what typical power/price per segment */
SELECT
    g.segment_name,
    COUNT(*)                   AS variants,
    AVG(f.power_ps)            AS avg_power_ps,
    AVG(CAST(f.price_inr AS FLOAT)) AS avg_price_inr
FROM dbo.fact_vehicle_specs AS f
JOIN dbo.dim_vehicle AS v ON v.vehicle_id = f.vehicle_id
JOIN dbo.dim_segment AS g ON g.segment_id = v.segment_id
GROUP BY g.segment_name
ORDER BY variants DESC;
GO
