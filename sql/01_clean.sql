CREATE OR REPLACE TABLE raw AS SELECT * FROM read_csv('data/orders.csv', header=true, all_varchar=true);

CREATE OR REPLACE TABLE typed AS
SELECT order_id, regexp_replace(order_id,'-R$','') AS base_order_id, customer_id, store_id, rider_id,
  CASE lower(trim(city)) WHEN 'bombay' THEN 'Mumbai' WHEN 'mumbai' THEN 'Mumbai'
    WHEN 'bangalore' THEN 'Bengaluru' WHEN 'blr' THEN 'Bengaluru' WHEN 'bengaluru' THEN 'Bengaluru'
    WHEN 'gurgaon' THEN 'Gurugram' WHEN 'gurugram' THEN 'Gurugram'
    WHEN 'hyd' THEN 'Hyderabad' WHEN 'hyderabad' THEN 'Hyderabad' END AS city,
  CASE WHEN created_at LIKE '%Z'
    THEN strptime(created_at,'%Y-%m-%dT%H:%M:%SZ') + INTERVAL '5 hours 30 minutes'
    ELSE strptime(created_at,'%Y-%m-%d %H:%M:%S') END AS ts_ist,
  source_system, status, gmv::DOUBLE AS gmv, discount::DOUBLE AS discount,
  delivery_fee::DOUBLE AS delivery_fee, promised_minutes::INT AS promised_minutes,
  TRY_CAST(delivered_minutes AS DOUBLE) AS delivered_minutes, lower(is_test)='true' AS is_test
FROM raw;

CREATE OR REPLACE TABLE dedup AS SELECT * FROM typed
QUALIFY row_number() OVER (PARTITION BY order_id, status ORDER BY source_system)=1;

CREATE OR REPLACE TABLE refunds AS SELECT base_order_id AS order_id, -sum(gmv) AS refund_gmv
FROM dedup WHERE status='REFUNDED' AND NOT is_test GROUP BY 1;

CREATE OR REPLACE TABLE orders_clean AS
SELECT d.order_id, d.customer_id, d.store_id, d.city, d.ts_ist,
  CASE WHEN hour(d.ts_ist)<4 THEN 'night' ELSE 'day' END AS band,
  hour(d.ts_ist) AS hr, date_trunc('week', d.ts_ist)::DATE AS week,
  d.ts_ist >= TIMESTAMP '2026-09-28' AS since_launch,
  d.gmv, d.discount, d.delivery_fee, coalesce(r.refund_gmv,0) AS refund_gmv,
  d.delivered_minutes <= d.promised_minutes AS on_time,
  coalesce(e.experiment_group,'unassigned') AS experiment_group,
  0.22*(d.gmv-d.discount)+d.delivery_fee AS net_revenue,
  c.rider_cost_per_order AS rider_cost, 7.0 AS packaging_cost
FROM dedup d
LEFT JOIN refunds r USING(order_id)
LEFT JOIN read_csv('data/cost_rider_by_hour.csv', header=true) c ON c.hour=hour(d.ts_ist)
LEFT JOIN read_csv('data/experiment_assignment.csv', header=true) e USING(customer_id)
WHERE d.status='DELIVERED' AND NOT d.is_test;

CREATE OR REPLACE TABLE night_store_cost AS
SELECT s.store_id, s.city, n::DATE AS night_date, 2300.0 AS store_cost
FROM read_csv('data/stores.csv', header=true) s,
 generate_series(TIMESTAMP '2026-09-28', (SELECT date_trunc('day',max(ts_ist)) FROM orders_clean), INTERVAL 1 DAY) t(n)
WHERE lower(s.night_enabled::VARCHAR)='true';
