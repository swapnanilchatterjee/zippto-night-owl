# AI Judgment Log (M7)

This file documents where AI helped in this project, how every output was verified, and specific errors caught along the way.

## Tools used
- **Claude**: drafted the initial build guide (`AGENTS.md`), SQL structure, and reference numbers.
- **Antigravity CLI**: created project files, wrote `sql/04_data_quality.sql`, `sql/05_unit_economics.sql`, `report/make_report.py`, `README.md`, executed the pipeline, verified outputs against the guide, and built the PDF report.

## Real errors caught & corrected

1. **Non-standard city count bug (from drafting guide)**
   - *What happened*: An early check meant to count rows with badly spelled city names used a faulty condition and returned every row in the dataset (`340,249`).
   - *How it was caught*: Impossible result — `city` cannot be misspelled on 100% of rows.
   - *Fix*: Inspected raw city value counts directly (`trim(city) NOT IN ('Mumbai', 'Bengaluru', 'Gurugram', 'Hyderabad')`), giving the true count of **102,359** raw rows.

2. **DuckDB `BinderException` in `sql/05_unit_economics.sql` (during this build)**
   - *What happened*: `CASE WHEN count(o.order_id) > 0 THEN s.store_cost / count(o.order_id) ELSE NULL END` failed in DuckDB 1.5.6 with `Binder Error: Cannot mix aggregates with non-aggregated columns!` even when `GROUP BY ALL` was used.
   - *How it was caught*: Running `python run.py` immediately surfaced the error; we isolated the exact failing statement via `con.extract_statements(...)`.
   - *Fix*: Wrapped `s.store_cost` in `max(s.store_cost)` and listed the explicit `GROUP BY` columns.

3. **Typo in `sql/04_data_quality.sql` exact-duplicate expression (during this build)**
   - *What happened*: The initial draft had a redundant `count(*) - count(*)` prefix on the exact-duplicate check.
   - *Fix*: Replaced with `(SELECT count(*) FROM raw) - (SELECT count(*) FROM (SELECT DISTINCT * FROM raw))`, verified to return **1,133** exact duplicates.

## Manual verification checks to run and record yourself
Before your interview / submission, spot-check these directly in DuckDB or CSV:
- [ ] Trace 5 orders end-to-end from `data/orders.csv` to `orders_clean`
- [ ] Pick 1 UTC order placed between `18:30Z` and `22:30Z` and confirm adding `+5h30m` moves it into the `00:00-04:00 IST` night band (and onto the next calendar date!)
- [ ] Pick 1 duplicate `(order_id, status)` pair and confirm which row `ORDER BY source_system` kept
- [ ] Pick 1 refunded order (`-R` suffix) and verify `refund_gmv` matches the original order
- [ ] Confirm `night_store_cost` has `16 stores × 56 nights = 896` rows × `₹2,300 = ₹2,060,800`
- [ ] After building the Looker Studio dashboard, verify post-launch scorecards match: night CM `-₹21.52`, day CM `₹97.17`, night AOV `₹475.08`, day AOV `₹575.30`, night repeat `85.72%`
