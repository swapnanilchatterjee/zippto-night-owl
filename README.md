# Zippto Night Owl: Are Late-Night Orders Making or Losing Money?

End-to-end analytics pipeline, A/B experiment readout, dashboard exports, and executive PDF report built with **DuckDB SQL**, **Python**, and **ReportLab**.

## Key Finding
**Do not keep night delivery in its current form. End free night delivery now.** Keep Bengaluru and Mumbai nights on a paid-fee trial, and cut back night stores in Gurugram and Hyderabad.

- **Night vs Day CM/order (since launch):** **−₹21.52** vs **₹97.17** (about **−₹6.32 lakh** total loss over 8 weeks).
- **City night CM/order:** Hyderabad **−₹52.14**, Gurugram **−₹50.65**, Mumbai **−₹9.41**, Bengaluru **−₹1.77**.
- **Free delivery A/B lift:** **+14.85%** on average in night orders per assigned user (0.7467 vs 0.6501, p < 0.001), but the lift faded from **+36.6%** in Week 1 to **0.0%** in Week 8 and lowered margin per user by **₹7.47** before store cost.

## Links
- **Dataset:** https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797833337810-zippto_night_owl_v1.1.zip
- **GitHub Repository:** https://github.com/swapnanilchatterjee/zippto-night-owl
- **Live Dashboard (Streamlit on Render):** https://zippto-night-owl-dashboard.onrender.com
- **Report PDF:** https://github.com/swapnanilchatterjee/zippto-night-owl/blob/main/report/Zippto_Night_Owl_Report.pdf

## How to Run
1. Install Python 3.10+ and dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Download and unzip the dataset directly into `data/` (so `data/orders.csv`, `data/stores.csv`, etc. exist). Raw data is intentionally excluded from Git via `.gitignore`.
3. Run the full pipeline from scratch:
   ```bash
   python run.py
   python experiment.py
   python report/make_report.py
   ```

## File List
| Path | Purpose |
|---|---|
| `sql/01_clean.sql` | Cleans raw orders: city standardization, UTC→IST conversion, deduplication, test exclusion, refund join, cost joins, and night store cost table |
| `sql/02_questions.sql` | Queries answering all 12 business questions |
| `sql/03_dashboard.sql` | Builds `dash_orders` and `dash_customers` aggregates for Looker Studio |
| `sql/04_data_quality.sql` | Cleaning row-count funnel and data quality issues table (M1) |
| `sql/05_unit_economics.sql` | Unit economics waterfall by band, city × night, and city × hour band (M2) |
| `run.py` | Runs all SQL scripts, prints Q1–Q12, and exports CSVs to `outputs/` |
| `experiment.py` | Randomisation checks (SRM, city balance, pre-period), metric CIs/p-values, and weekly novelty check |
| `report/make_report.py` | Generates charts and builds `report/Zippto_Night_Owl_Report.pdf` dynamically from query outputs |
| `AI_LOG.md` | Honest log of AI assistance, errors caught, and manual verification checklist (M7) |
| `requirements.txt` | Python package dependencies |

## Cleaning Decisions & Assumptions
- **Night definition:** `00:00–04:00 IST`; everything else is day.
- **Since launch:** `>= 2026-09-28 00:00:00 IST`.
- **UTC → IST:** Raw timestamps ending in `Z` (`legacy_pos`, 102,224 rows) are shifted by `+5 hours 30 minutes` *before* assigning the night band and order date.
- **Deduplication:** Unique key is `(order_id, status)` with deterministic ordering by `source_system`, removing **3,702** duplicate rows (including 1,133 exact duplicates).
- **Refunds:** Refund rows carry `-R` IDs and negative GMV; they are stripped, aggregated, and left-joined onto the original delivered order's time and city.
- **Unit economics formula:** Follows `cost_sheet.json`: `net_revenue = 0.22 * (gmv - discount) + delivery_fee`, `contribution = net_revenue - rider_cost - 7.0 - store_cost`. Refunds are not deducted in the headline metric; sensitivity checks (22% and 100% refund deduction) leave the conclusion unchanged.
- **Night store cost:** ₹2,300/night for all 16 night-enabled stores over 56 post-launch nights (`896 store-nights = ₹2,060,800`), preserving zero-order store-nights in city totals.

## Reproducibility Check
Deleting `outputs/` and re-running `python run.py`, `python experiment.py`, and `python report/make_report.py` regenerates the DuckDB database, all CSV exports, charts, and the 5-page PDF report identically.
