-- Q1
SELECT count(*) AS delivered_orders FROM orders_clean;
-- Q2
SELECT city, round(sum(gmv-refund_gmv),2) AS net_gmv FROM orders_clean WHERE since_launch GROUP BY city ORDER BY net_gmv DESC;
-- Q3
SELECT round(100.0*count(*) FILTER (WHERE band='night')/count(*),2) AS night_share_pct FROM orders_clean WHERE since_launch;
-- Q4, Q5, Q9
SELECT band, round(avg(gmv),2) AS aov, round(100*avg(on_time::INT),2) AS on_time_pct,
  round(100*sum(refund_gmv)/sum(gmv),2) AS refund_rate_pct
FROM orders_clean WHERE since_launch GROUP BY band ORDER BY band;
-- Q6
SELECT band, round((sum(net_revenue-rider_cost-packaging_cost)
  - CASE WHEN band='night' THEN (SELECT sum(store_cost) FROM night_store_cost) ELSE 0 END)/count(*),2) AS cm_per_order
FROM orders_clean WHERE since_launch GROUP BY band ORDER BY band;
-- Q7
WITH o AS (SELECT city, count(*) n, sum(net_revenue-rider_cost-packaging_cost) m FROM orders_clean WHERE since_launch AND band='night' GROUP BY city),
s AS (SELECT city, sum(store_cost) sc FROM night_store_cost GROUP BY city)
SELECT city, round((m-sc)/n,2) AS cm_per_night_order FROM o JOIN s USING(city) ORDER BY cm_per_night_order;
-- Q8
SELECT round(100.0*avg((n>=2)::INT),2) AS night_repeat_pct FROM
 (SELECT customer_id, count(*) n FROM orders_clean WHERE since_launch AND band='night' GROUP BY customer_id);
-- Q10
SELECT (SELECT count(*) FROM typed)-(SELECT count(*) FROM dedup) AS duplicate_rows_removed;
-- Q11
SELECT count(*) AS utc_raw_rows FROM raw WHERE created_at LIKE '%Z';
-- Q12
WITH a AS (SELECT experiment_group g, count(*) users FROM read_csv('data/experiment_assignment.csv') GROUP BY 1),
o AS (SELECT experiment_group g, count(*) n FROM orders_clean WHERE since_launch AND band='night' GROUP BY 1),
r AS (SELECT g, n*1.0/users AS per_user FROM a JOIN o USING(g))
SELECT max(per_user) FILTER (WHERE g='free_delivery') AS free, max(per_user) FILTER (WHERE g='control') AS control,
  round(100*(max(per_user) FILTER (WHERE g='free_delivery')/max(per_user) FILTER (WHERE g='control')-1),2) AS lift_pct FROM r;
