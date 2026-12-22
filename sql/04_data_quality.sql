-- M1: Data quality audit and row-count waterfall

CREATE OR REPLACE TABLE dq_funnel AS
WITH
  s0 AS (SELECT count(*) AS cnt FROM raw),
  s1 AS (SELECT count(*) AS cnt FROM dedup),
  s2 AS (SELECT count(*) AS cnt FROM dedup WHERE NOT is_test),
  s3 AS (SELECT count(*) AS cnt FROM dedup WHERE NOT is_test AND status <> 'CANCELLED'),
  s4 AS (SELECT count(*) AS cnt FROM orders_clean)
SELECT 1 AS step_order, 'Raw rows loaded from orders.csv' AS stage, cnt AS row_count, 0 AS rows_removed FROM s0
UNION ALL
SELECT 2, 'After deduplication (unique order_id + status)', s1.cnt, s0.cnt - s1.cnt FROM s0, s1
UNION ALL
SELECT 3, 'After removing test orders (is_test = true)', s2.cnt, s1.cnt - s2.cnt FROM s1, s2
UNION ALL
SELECT 4, 'After removing cancelled orders', s3.cnt, s2.cnt - s3.cnt FROM s2, s3
UNION ALL
SELECT 5, 'After moving refund rows to join table (delivered orders)', s4.cnt, s3.cnt - s4.cnt FROM s3, s4
ORDER BY step_order;

CREATE OR REPLACE TABLE dq_issues AS
SELECT 'Duplicate order rows (same order_id + status)' AS issue,
       (SELECT count(*) FROM raw) - (SELECT count(*) FROM dedup) AS rows_affected,
       'All raw rows' AS scope,
       'Keep one row per (order_id, status), deterministic ORDER BY source_system' AS fix
UNION ALL
SELECT 'Exact duplicate rows (identical across all columns)',
       (SELECT count(*) FROM raw) - (SELECT count(*) FROM (SELECT DISTINCT * FROM raw)),
       'Subset of duplicate rows',
       'Removed by deduplication step'
UNION ALL
SELECT 'Non-standard city spellings',
       (SELECT count(*) FROM raw WHERE trim(city) NOT IN ('Mumbai', 'Bengaluru', 'Gurugram', 'Hyderabad')),
       'Raw rows',
       'Normalize lower(trim(city)) variants to Mumbai, Bengaluru, Gurugram, Hyderabad'
UNION ALL
SELECT 'UTC timestamps (legacy_pos, ends with Z)',
       (SELECT count(*) FROM raw WHERE created_at LIKE '%Z'),
       'Raw rows',
       'Parse ISO-8601 UTC and add INTERVAL 5 hours 30 minutes to convert to IST'
UNION ALL
SELECT 'Test orders (C_TEST_QA, is_test = true)',
       (SELECT count(*) FROM raw WHERE lower(is_test) = 'true'),
       'Raw rows (' || (SELECT count(*) FROM dedup WHERE is_test)::VARCHAR || ' after dedup)',
       'Exclude from analysis and refunds'
UNION ALL
SELECT 'Refund rows (negative GMV, -R order_id suffix)',
       (SELECT count(*) FROM raw WHERE status = 'REFUNDED'),
       'Raw rows (' || (SELECT count(*) FROM dedup WHERE status = 'REFUNDED' AND NOT is_test)::VARCHAR || ' non-test after dedup)',
       'Strip -R suffix, aggregate refund GMV, and left-join onto original delivered order'
UNION ALL
SELECT 'Cancelled orders (non-test after dedup)',
       (SELECT count(*) FROM dedup WHERE status = 'CANCELLED' AND NOT is_test),
       'Post-dedup non-test rows',
       'Exclude from delivered-orders analysis';

SELECT * FROM dq_funnel ORDER BY step_order;
SELECT * FROM dq_issues;
