
-- ZIPPTO NIGHT OWL: ROUND 2
-- PostgreSQL SQL analysis: Q1-Q12
-- Definitions:
-- Night: 00:00-03:59 IST
-- Launch: 2026-09-28 00:00 IST
-- Cleaning: exclude test orders and exact duplicate rows.

-- =========================================================
-- COMMON CLEANING VIEWS
-- Run this script in one PostgreSQL session.
-- =========================================================

CREATE TEMP VIEW cleaned_orders AS
SELECT
    order_id,
    customer_id,
    store_id,
    rider_id,
    city,
    CASE
        WHEN LOWER(TRIM(city)) IN ('bengaluru', 'bangalore', 'blr')
            THEN 'Bengaluru'
        WHEN LOWER(TRIM(city)) IN ('mumbai', 'bombay')
            THEN 'Mumbai'
        WHEN LOWER(TRIM(city)) IN ('gurugram', 'gurgaon')
            THEN 'Gurugram'
        WHEN LOWER(TRIM(city)) IN ('hyderabad', 'hyd')
            THEN 'Hyderabad'
        ELSE NULL
    END AS city_clean,
    CASE
        WHEN source_system = 'legacy_pos'
            THEN (created_at::timestamptz AT TIME ZONE 'Asia/Kolkata')
        WHEN source_system = 'app'
            THEN created_at::timestamp
        ELSE NULL
    END AS ts_ist,
    source_system,
    status,
    gmv::numeric AS gmv,
    COALESCE(discount::numeric, 0) AS discount,
    COALESCE(delivery_fee::numeric, 0) AS delivery_fee,
    promo_code,
    promised_minutes::numeric AS promised_minutes,
    delivered_minutes::numeric AS delivered_minutes,
    is_test
FROM (
    SELECT DISTINCT *
    FROM orders
    WHERE LOWER(TRIM(COALESCE(is_test::text, 'false')))
          NOT IN ('true', '1', 'yes', 'y')
) AS o;


CREATE TEMP VIEW refund_map AS
SELECT
    REGEXP_REPLACE(order_id, '-R$', '') AS original_id,
    SUM(gmv) AS refund_gmv
FROM cleaned_orders
WHERE status = 'REFUNDED' OR gmv < 0
GROUP BY REGEXP_REPLACE(order_id, '-R$', '');


CREATE TEMP VIEW delivered_unique AS
SELECT DISTINCT ON (d.order_id)
    d.order_id,
    d.customer_id,
    d.store_id,
    d.city_clean,
    d.ts_ist,
    d.status,
    d.gmv,
    d.discount,
    d.delivery_fee,
    d.promised_minutes,
    d.delivered_minutes,
    COALESCE(r.refund_gmv, 0) AS refund_gmv,
    EXTRACT(HOUR FROM d.ts_ist)::integer AS hour_ist
FROM cleaned_orders d
LEFT JOIN refund_map r
    ON d.order_id = r.original_id
WHERE d.status = 'DELIVERED'
  AND d.ts_ist IS NOT NULL
ORDER BY d.order_id, d.ts_ist;


CREATE TEMP VIEW post_launch_orders AS
SELECT *
FROM delivered_unique
WHERE ts_ist >= TIMESTAMP '2026-09-28 00:00:00';


-- =========================================================
-- Q1. Delivered orders after cleaning (all 16 weeks)
-- =========================================================

SELECT
    COUNT(*) AS delivered_orders_all_weeks
FROM cleaned_orders
WHERE status = 'DELIVERED';


-- =========================================================
-- Q2. Net GMV by city since launch
-- Net GMV = delivered order GMV + linked negative refunds
-- =========================================================

SELECT
    city_clean AS city,
    ROUND(SUM(gmv + refund_gmv), 2) AS net_gmv
FROM post_launch_orders
WHERE city_clean IS NOT NULL
GROUP BY city_clean
ORDER BY net_gmv DESC;


-- =========================================================
-- Q3. Night order share since launch
-- =========================================================

SELECT
    COUNT(*) FILTER (
        WHERE hour_ist BETWEEN 0 AND 3
    ) AS night_orders,
    COUNT(*) AS total_delivered_orders,
    ROUND(
        100.0 * COUNT(*) FILTER (
            WHERE hour_ist BETWEEN 0 AND 3
        ) / NULLIF(COUNT(*), 0),
        2
    ) AS night_order_share_pct
FROM post_launch_orders;


-- =========================================================
-- Q4. Average GMV / AOV: day vs night
-- =========================================================

SELECT
    CASE
        WHEN hour_ist BETWEEN 0 AND 3 THEN 'night'
        ELSE 'day'
    END AS period,
    COUNT(*) AS orders,
    ROUND(AVG(gmv), 2) AS average_gmv
FROM post_launch_orders
GROUP BY period
ORDER BY period;


-- =========================================================
-- Q5. On-time delivery percentage: day vs night
-- =========================================================

SELECT
    CASE
        WHEN hour_ist BETWEEN 0 AND 3 THEN 'night'
        ELSE 'day'
    END AS period,
    COUNT(*) AS orders,
    COUNT(*) FILTER (
        WHERE delivered_minutes <= promised_minutes
    ) AS on_time_orders,
    ROUND(
        100.0 * COUNT(*) FILTER (
            WHERE delivered_minutes <= promised_minutes
        ) / NULLIF(COUNT(*), 0),
        2
    ) AS on_time_pct
FROM post_launch_orders
GROUP BY period
ORDER BY period;


-- =========================================================
-- Q6. Contribution margin per order: day vs night
-- Includes night store costs for all store-nights,
-- including store-nights with zero orders.
-- =========================================================

WITH last_day AS (
    SELECT MAX(ts_ist)::date AS last_date
    FROM cleaned_orders
),
night_count AS (
    SELECT
        GREATEST(
            0,
            (last_date - DATE '2026-09-28') + 1
        ) AS nights
    FROM last_day
),
store_cost AS (
    SELECT
        COUNT(*) FILTER (
            WHERE LOWER(TRIM(night_enabled::text))
                  IN ('true', '1', 'yes', 'y')
        ) * (SELECT nights FROM night_count) * 2300.0
            AS total_night_store_cost
    FROM stores
),
order_economics AS (
    SELECT
        CASE
            WHEN hour_ist BETWEEN 0 AND 3 THEN 'night'
            ELSE 'day'
        END AS period,
        gmv,
        refund_gmv,
        discount,
        delivery_fee,
        hour_ist,
        0.22 * (gmv + refund_gmv - discount)
            + delivery_fee
            - COALESCE(rc.rider_cost_per_order, 0)
            - 7.0 AS cm_before_store
    FROM post_launch_orders p
    LEFT JOIN cost_rider_by_hour rc
        ON p.hour_ist = rc.hour
),
period_summary AS (
    SELECT
        period,
        COUNT(*) AS orders,
        SUM(cm_before_store) AS cm_before_store
    FROM order_economics
    GROUP BY period
)
SELECT
    p.period,
    p.orders,
    ROUND(p.cm_before_store, 2) AS cm_before_store,
    CASE
        WHEN p.period = 'night'
            THEN ROUND(s.total_night_store_cost, 2)
        ELSE 0
    END AS night_store_cost,
    ROUND(
        p.cm_before_store
        - CASE
            WHEN p.period = 'night'
                THEN s.total_night_store_cost
            ELSE 0
          END,
        2
    ) AS total_cm,
    ROUND(
        (
            p.cm_before_store
            - CASE
                WHEN p.period = 'night'
                    THEN s.total_night_store_cost
                ELSE 0
              END
        ) / NULLIF(p.orders, 0),
        2
    ) AS cm_per_order
FROM period_summary p
CROSS JOIN store_cost s
ORDER BY p.period;


-- =========================================================
-- Q7. City with the most negative night CM per order
-- =========================================================

WITH last_day AS (
    SELECT MAX(ts_ist)::date AS last_date
    FROM cleaned_orders
),
night_count AS (
    SELECT
        GREATEST(
            0,
            (last_date - DATE '2026-09-28') + 1
        ) AS nights
    FROM last_day
),
city_store_cost AS (
    SELECT
        s.city AS city_clean,
        COUNT(*) FILTER (
            WHERE LOWER(TRIM(s.night_enabled::text))
                  IN ('true', '1', 'yes', 'y')
        ) * (SELECT nights FROM night_count) * 2300.0
            AS night_store_cost
    FROM stores s
    GROUP BY s.city
),
night_economics AS (
    SELECT
        p.city_clean,
        COUNT(*) AS night_orders,
        SUM(
            0.22 * (p.gmv + p.refund_gmv - p.discount)
            + p.delivery_fee
            - COALESCE(rc.rider_cost_per_order, 0)
            - 7.0
        ) AS cm_before_store
    FROM post_launch_orders p
    LEFT JOIN cost_rider_by_hour rc
        ON p.hour_ist = rc.hour
    WHERE p.hour_ist BETWEEN 0 AND 3
    GROUP BY p.city_clean
)
SELECT
    n.city_clean AS city,
    n.night_orders,
    ROUND(n.cm_before_store, 2) AS cm_before_store,
    ROUND(COALESCE(s.night_store_cost, 0), 2)
        AS night_store_cost,
    ROUND(
        n.cm_before_store - COALESCE(s.night_store_cost, 0),
        2
    ) AS total_cm,
    ROUND(
        (
            n.cm_before_store - COALESCE(s.night_store_cost, 0)
        ) / NULLIF(n.night_orders, 0),
        2
    ) AS cm_per_night_order
FROM night_economics n
LEFT JOIN city_store_cost s
    ON n.city_clean = s.city_clean
ORDER BY cm_per_night_order ASC;


-- =========================================================
-- Q8. Night repeat customer rate
-- =========================================================

WITH customer_night_orders AS (
    SELECT
        customer_id,
        COUNT(DISTINCT order_id) AS night_orders
    FROM post_launch_orders
    WHERE hour_ist BETWEEN 0 AND 3
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS total_night_customers,
    COUNT(*) FILTER (
        WHERE night_orders >= 2
    ) AS repeat_night_customers,
    COUNT(*) FILTER (
        WHERE night_orders = 1
    ) AS single_order_night_customers,
    ROUND(
        100.0 * COUNT(*) FILTER (
            WHERE night_orders >= 2
        ) / NULLIF(COUNT(*), 0),
        2
    ) AS night_repeat_rate_pct
FROM customer_night_orders;


-- =========================================================
-- Q9. Refund value rate: day vs night
-- Refund value rate = absolute refunded GMV / gross GMV
-- =========================================================

SELECT
    CASE
        WHEN hour_ist BETWEEN 0 AND 3 THEN 'night'
        ELSE 'day'
    END AS period,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(ABS(SUM(refund_gmv)), 2) AS refunded_gmv_abs,
    ROUND(
        100.0 * ABS(SUM(refund_gmv))
        / NULLIF(SUM(gmv), 0),
        2
    ) AS refund_value_rate_pct
FROM post_launch_orders
GROUP BY period
ORDER BY period;


-- =========================================================
-- Q10. Exact duplicate order rows removed
-- Test rows are excluded before duplicate counting.
-- =========================================================

WITH non_test AS (
    SELECT *
    FROM orders
    WHERE LOWER(TRIM(COALESCE(is_test::text, 'false')))
          NOT IN ('true', '1', 'yes', 'y')
),
deduplicated AS (
    SELECT DISTINCT *
    FROM non_test
)
SELECT
    (SELECT COUNT(*) FROM orders) AS raw_rows,
    (
        SELECT COUNT(*)
        FROM orders
        WHERE LOWER(TRIM(COALESCE(is_test::text, 'false')))
              IN ('true', '1', 'yes', 'y')
    ) AS test_rows_excluded,
    (SELECT COUNT(*) FROM non_test)
        - (SELECT COUNT(*) FROM deduplicated)
        AS exact_duplicate_rows_removed;


-- =========================================================
-- Q11. Raw rows with UTC Z-suffixed timestamps
-- =========================================================

SELECT
    COUNT(*) FILTER (
        WHERE TRIM(created_at::text) LIKE '%Z'
    ) AS utc_z_timestamp_rows,
    COUNT(*) AS total_raw_rows,
    ROUND(
        100.0 * COUNT(*) FILTER (
            WHERE TRIM(created_at::text) LIKE '%Z'
        ) / NULLIF(COUNT(*), 0),
        2
    ) AS utc_z_timestamp_share_pct
FROM orders;


-- =========================================================
-- Q12. Experiment: night orders per assigned user
-- Includes assigned users with zero night orders.
-- =========================================================

WITH customer_night_orders AS (
    SELECT
        customer_id,
        COUNT(DISTINCT order_id) AS night_orders
    FROM post_launch_orders
    WHERE hour_ist BETWEEN 0 AND 3
    GROUP BY customer_id
),
assigned_users AS (
    SELECT
        e.customer_id,
        e.experiment_group,
        COALESCE(n.night_orders, 0) AS night_orders
    FROM experiment_assignment e
    LEFT JOIN customer_night_orders n
        ON e.customer_id = n.customer_id
),
experiment_summary AS (
    SELECT
        experiment_group,
        COUNT(DISTINCT customer_id) AS assigned_users,
        SUM(night_orders) AS total_night_orders,
        AVG(night_orders::numeric)
            AS mean_night_orders_per_user
    FROM assigned_users
    GROUP BY experiment_group
)
SELECT
    experiment_group,
    assigned_users,
    total_night_orders,
    ROUND(mean_night_orders_per_user, 4)
        AS mean_night_orders_per_user,
    ROUND(
        100.0 * (
            MAX(mean_night_orders_per_user) FILTER (
                WHERE experiment_group = 'free_delivery'
            ) OVER ()
            / NULLIF(
                MAX(mean_night_orders_per_user) FILTER (
                    WHERE experiment_group = 'control'
                ) OVER (),
                0
            ) - 1
        ),
        2
    ) AS night_order_lift_pct
FROM experiment_summary
ORDER BY experiment_group;
