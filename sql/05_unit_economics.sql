-- M2: Unit economics waterfall by city x hour_band since launch (and day/night summary)
-- Allocates night store cost (Rs 2,300 per night-enabled store per night since launch)
-- across that store-night's orders while retaining zero-order store-nights in city totals.

CREATE OR REPLACE TABLE ue_store_nights AS
SELECT s.store_id,
       s.city,
       s.night_date,
       s.store_cost,
       count(o.order_id) AS orders,
       CASE WHEN count(o.order_id) > 0 THEN max(s.store_cost) / count(o.order_id) ELSE NULL END AS cost_per_order
FROM night_store_cost s
LEFT JOIN orders_clean o
  ON o.store_id = s.store_id
 AND o.band = 'night'
 AND o.since_launch
 AND o.ts_ist::DATE = s.night_date
GROUP BY s.store_id, s.city, s.night_date, s.store_cost;

-- City x hour band (with zero-order store-nights explicitly preserved in night store_cost)
CREATE OR REPLACE TABLE ue_city_hour_band AS
WITH ord AS (
  SELECT city,
         CASE
           WHEN hr < 4  THEN '1 Night 00-04'
           WHEN hr < 11 THEN '2 Morning 04-11'
           WHEN hr < 17 THEN '3 Midday 11-17'
           WHEN hr < 22 THEN '4 Evening 17-22'
           ELSE '5 Late 22-24'
         END AS hour_band,
         band,
         count(*) AS orders,
         sum(gmv) AS gmv,
         sum(discount) AS discount,
         sum(delivery_fee) AS delivery_fee,
         sum(refund_gmv) AS refund_gmv,
         sum(net_revenue) AS net_revenue,
         sum(rider_cost) AS rider_cost,
         sum(packaging_cost) AS packaging_cost
  FROM orders_clean
  WHERE since_launch
  GROUP BY ALL
),
sc AS (
  SELECT city,
         '1 Night 00-04' AS hour_band,
         sum(store_cost) AS store_cost,
         count(*) AS store_nights,
         count(*) FILTER (WHERE orders = 0) AS zero_order_store_nights
  FROM ue_store_nights
  GROUP BY city
)
SELECT o.city,
       o.hour_band,
       o.band,
       o.orders,
       coalesce(sc.store_nights, 0) AS store_nights,
       coalesce(sc.zero_order_store_nights, 0) AS zero_order_store_nights,
       round(o.gmv / o.orders, 2) AS gmv_per_order,
       round(o.discount / o.orders, 2) AS discount_per_order,
       round(o.delivery_fee / o.orders, 2) AS delivery_fee_per_order,
       round(o.net_revenue / o.orders, 2) AS net_revenue_per_order,
       round(o.rider_cost / o.orders, 2) AS rider_cost_per_order,
       round(o.packaging_cost / o.orders, 2) AS packaging_cost_per_order,
       round(coalesce(sc.store_cost, 0) / o.orders, 2) AS store_cost_per_order,
       round((o.net_revenue - o.rider_cost - o.packaging_cost) / o.orders, 2) AS cm_before_store_per_order,
       round((o.net_revenue - o.rider_cost - o.packaging_cost - coalesce(sc.store_cost, 0)) / o.orders, 2) AS cm_per_order,
       round(o.net_revenue - o.rider_cost - o.packaging_cost - coalesce(sc.store_cost, 0), 2) AS total_contribution
FROM ord o
LEFT JOIN sc ON o.city = sc.city AND o.hour_band = sc.hour_band
ORDER BY o.city, o.hour_band;

-- Overall day vs night waterfall since launch
CREATE OR REPLACE TABLE ue_band_summary AS
WITH ord AS (
  SELECT band,
         count(*) AS orders,
         sum(gmv) AS gmv,
         sum(discount) AS discount,
         sum(delivery_fee) AS delivery_fee,
         sum(refund_gmv) AS refund_gmv,
         sum(net_revenue) AS net_revenue,
         sum(rider_cost) AS rider_cost,
         sum(packaging_cost) AS packaging_cost
  FROM orders_clean
  WHERE since_launch
  GROUP BY band
),
sc AS (
  SELECT 'night' AS band,
         sum(store_cost) AS store_cost,
         count(*) AS store_nights,
         count(*) FILTER (WHERE orders = 0) AS zero_order_store_nights
  FROM ue_store_nights
)
SELECT o.band,
       o.orders,
       coalesce(sc.store_nights, 0) AS store_nights,
       coalesce(sc.zero_order_store_nights, 0) AS zero_order_store_nights,
       round(o.gmv / o.orders, 2) AS gmv_per_order,
       round(o.discount / o.orders, 2) AS discount_per_order,
       round(o.delivery_fee / o.orders, 2) AS delivery_fee_per_order,
       round(o.net_revenue / o.orders, 2) AS net_revenue_per_order,
       round(o.rider_cost / o.orders, 2) AS rider_cost_per_order,
       round(o.packaging_cost / o.orders, 2) AS packaging_cost_per_order,
       round(coalesce(sc.store_cost, 0) / o.orders, 2) AS store_cost_per_order,
       round((o.net_revenue - o.rider_cost - o.packaging_cost) / o.orders, 2) AS cm_before_store_per_order,
       round((o.net_revenue - o.rider_cost - o.packaging_cost - coalesce(sc.store_cost, 0)) / o.orders, 2) AS cm_per_order,
       round(o.net_revenue - o.rider_cost - o.packaging_cost - coalesce(sc.store_cost, 0), 2) AS total_contribution,
       round((o.net_revenue - 0.22 * o.refund_gmv - o.rider_cost - o.packaging_cost - coalesce(sc.store_cost, 0)) / o.orders, 2) AS cm_per_order_less_22pct_refund,
       round((o.net_revenue - o.refund_gmv - o.rider_cost - o.packaging_cost - coalesce(sc.store_cost, 0)) / o.orders, 2) AS cm_per_order_less_full_refund
FROM ord o
LEFT JOIN sc USING(band)
ORDER BY o.band;

-- City-level night economics + sensitivity at control delivery fee
CREATE OR REPLACE TABLE ue_city_night AS
SELECT city,
       orders,
       store_nights,
       zero_order_store_nights,
       round(orders * 1.0 / store_nights, 2) AS orders_per_store_night,
       gmv_per_order,
       net_revenue_per_order,
       rider_cost_per_order,
       packaging_cost_per_order,
       store_cost_per_order,
       cm_before_store_per_order,
       cm_per_order,
       total_contribution
FROM ue_city_hour_band
WHERE band = 'night'
ORDER BY cm_per_order;

SELECT * FROM ue_band_summary;
SELECT * FROM ue_city_night;
SELECT * FROM ue_city_hour_band;
