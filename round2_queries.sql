-- Q02: GMV by cleaned city post-launch (IST)
WITH cleaned_orders AS (
    SELECT DISTINCT ON (order_id)
        order_id,
        CASE
            WHEN LOWER(TRIM(city)) IN ('bengaluru', 'bangalore', 'blr') THEN 'Bengaluru'
            WHEN LOWER(TRIM(city)) IN ('mumbai', 'bombay') THEN 'Mumbai'
            WHEN LOWER(TRIM(city)) IN ('gurugram', 'gurgaon') THEN 'Gurugram'
            WHEN LOWER(TRIM(city)) IN ('hyderabad', 'hyd') THEN 'Hyderabad'
            ELSE NULL
        END AS city_clean,
        CASE
            WHEN TRIM(created_at) LIKE '%Z'
                THEN (CAST(created_at AS TIMESTAMPTZ) AT TIME ZONE 'Asia/Kolkata')
            ELSE CAST(created_at AS TIMESTAMP)
        END AS ts_ist,
        gmv
    FROM orders
    WHERE COALESCE(is_test, FALSE) = FALSE
)
SELECT
    city_clean,
    SUM(gmv) AS total_gmv
FROM cleaned_orders
WHERE ts_ist >= TIMESTAMP '2026-09-28 00:00:00'
GROUP BY city_clean
ORDER BY total_gmv DESC;