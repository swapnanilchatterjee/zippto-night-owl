import duckdb, pathlib

pathlib.Path('outputs').mkdir(exist_ok=True)
con = duckdb.connect('outputs/zippto.duckdb')

for f in ['sql/01_clean.sql', 'sql/03_dashboard.sql', 'sql/04_data_quality.sql', 'sql/05_unit_economics.sql']:
    con.execute(pathlib.Path(f).read_text())

for s in con.extract_statements(pathlib.Path('sql/02_questions.sql').read_text()):
    print(con.execute(s).df().to_string(index=False), '\n')

tables = [
    'dash_orders',
    'dash_customers',
    'dq_funnel',
    'dq_issues',
    'ue_store_nights',
    'ue_city_hour_band',
    'ue_band_summary',
    'ue_city_night',
]
for t in tables:
    con.execute(f"COPY {t} TO 'outputs/{t}.csv' (HEADER)")

print('=== Data Quality & Unit Economics exported to outputs/ ===')
for t in ['dq_funnel', 'dq_issues', 'ue_band_summary', 'ue_city_night']:
    print(f'--- {t} ---')
    print(con.execute(f'SELECT * FROM {t}').df().to_string(index=False), '\n')
