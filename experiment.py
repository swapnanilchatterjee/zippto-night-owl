import duckdb, numpy as np, pandas as pd
from scipy import stats
con = duckdb.connect('outputs/zippto.duckdb')
u = con.execute("""
WITH a AS (SELECT customer_id, experiment_group AS g FROM read_csv('data/experiment_assignment.csv')),
pre AS (SELECT customer_id, count(*) n, sum(gmv) gmv FROM orders_clean WHERE NOT since_launch GROUP BY 1),
post AS (SELECT customer_id, count(*) n, count(*) FILTER (WHERE band='night') night_n, avg(gmv) aov,
  sum(net_revenue-rider_cost-packaging_cost) m,
  sum(net_revenue-rider_cost-packaging_cost) FILTER (WHERE band='night') night_m FROM orders_clean WHERE since_launch GROUP BY 1)
SELECT g, coalesce(pre.n,0) pre_orders, coalesce(pre.gmv,0) pre_gmv,
  (coalesce(night_n,0)>0)::INT night_conversion, coalesce(night_n,0) night_orders, coalesce(post.n,0) all_orders,
  aov, coalesce(m,0) margin_per_user, coalesce(night_m,0) night_margin_per_user
FROM a LEFT JOIN pre USING(customer_id) LEFT JOIN post USING(customer_id)""").df()

def compare(t, c):
    diff = t.mean() - c.mean()
    se = np.sqrt(t.var()/len(t) + c.var()/len(c))
    return dict(free=t.mean(), control=c.mean(), diff=diff, ci_low=diff-1.96*se, ci_high=diff+1.96*se,
                lift_pct=100*diff/c.mean(), p=stats.ttest_ind(t, c, equal_var=False).pvalue)

rows = []
for col in u.columns[1:]:
    t = u.loc[u.g=='free_delivery', col].dropna(); c = u.loc[u.g=='control', col].dropna()
    rows.append(dict(metric=col, **compare(t, c)))
res = pd.DataFrame(rows); res.to_csv('outputs/experiment_results.csv', index=False); print(res.round(4).to_string(index=False))
size = u.g.value_counts(); print('SRM p =', stats.chisquare(size).pvalue)
city = con.execute("""SELECT c.city, a.experiment_group g, count(*) n FROM read_csv('data/experiment_assignment.csv') a
 JOIN read_csv('data/customers.csv') c USING(customer_id) GROUP BY ALL""").df()
city['city'] = city.city.str.strip().str.lower()
tab = city.pivot_table(index='city', columns='g', values='n', aggfunc='sum')
print(tab); print('city balance p =', stats.chi2_contingency(tab).pvalue)

# Weekly lift in night orders per assigned user, with 95% CI (novelty check)
w = con.execute("""
WITH a AS (SELECT customer_id, experiment_group g FROM read_csv('data/experiment_assignment.csv')),
wk AS (SELECT DISTINCT week FROM orders_clean WHERE since_launch),
o AS (SELECT customer_id, week, count(*) n FROM orders_clean WHERE since_launch AND band='night' GROUP BY ALL)
SELECT week, g, coalesce(n,0) n FROM a CROSS JOIN wk LEFT JOIN o USING(customer_id, week)""").df()
weekly = pd.DataFrame([dict(week=k, **compare(d.loc[d.g=='free_delivery','n'], d.loc[d.g=='control','n'])) for k, d in w.groupby('week')])
weekly.to_csv('outputs/experiment_weekly.csv', index=False); print(weekly.round(4).to_string(index=False))
