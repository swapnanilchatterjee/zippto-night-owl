CREATE OR REPLACE TABLE night_alloc AS
SELECT s.store_id,s.city,s.night_date,s.store_cost,count(o.order_id) n
FROM night_store_cost s LEFT JOIN orders_clean o ON o.store_id=s.store_id AND o.band='night' AND o.ts_ist::DATE=s.night_date
GROUP BY ALL;

CREATE OR REPLACE TABLE dash_orders AS
WITH x AS (
 SELECT o.*, coalesce(a.store_cost/a.n,0) AS store_cost,
  CASE WHEN hr<4 THEN '1 Night 00-04' WHEN hr<11 THEN '2 Morning 04-11' WHEN hr<17 THEN '3 Midday 11-17'
       WHEN hr<22 THEN '4 Evening 17-22' ELSE '5 Late 22-24' END AS hour_band
 FROM orders_clean o LEFT JOIN night_alloc a ON o.band='night' AND o.since_launch AND a.store_id=o.store_id AND a.night_date=o.ts_ist::DATE)
SELECT ts_ist::DATE AS order_date, 'wk ' || week::VARCHAR AS week, city, store_id, band AS day_night, hour_band, experiment_group,
 CASE WHEN since_launch THEN 'post' ELSE 'pre' END AS launch_period,
 count(*) AS orders, sum(gmv) AS gmv, sum(refund_gmv) AS refunds, sum(on_time::INT) AS on_time_orders,
 sum(net_revenue) AS net_revenue, sum(rider_cost) AS rider_cost, sum(packaging_cost) AS packaging_cost,
 sum(store_cost) AS store_cost, sum(net_revenue-rider_cost-packaging_cost-store_cost) AS contribution
FROM x GROUP BY ALL;

CREATE OR REPLACE TABLE dash_customers AS
SELECT customer_id, city, band AS day_night, experiment_group, count(*) AS orders, (count(*)>=2)::INT AS repeat_flag
FROM orders_clean WHERE since_launch GROUP BY ALL;
