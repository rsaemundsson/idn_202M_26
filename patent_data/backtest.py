#!/usr/bin/env python3
"""Backtest: Can patent filings predict EV battery market revenue?"""
import json, csv, math, os

os.chdir(os.path.dirname(os.path.abspath(__file__)))

# Chemistry relevance weights for battery market
cw = {
    'li-ion':1.0, 'solid-state':0.3, 'sodium-ion':0.2, 'lithium-sulfur':0.15,
    'flow-battery':0.05, 'lithium-air':0.05, 'lead-acid':0.02, 'zinc-ion':0.01,
    'fuel-cell':0.1, 'supercapacitor':0.05, 'li-polymer':0.8, 'nickel-mh':0.05,
    'other':0.1, 'primary-cell':0.02, 'nickel-cadmium':0.01, 'nickel-zinc':0.01,
    'thermal':0.02, 'metal-air':0.05,
}

# Count patents by (chemistry, year)
cy = {}
with open('consolidated/all_patents.csv') as f:
    for row in csv.DictReader(f):
        fd = row.get('filing_date', '')
        c = row.get('chemistry', '')
        if fd and len(fd) >= 4:
            try:
                y = int(fd[:4])
                if 2000 <= y <= 2025:
                    cy[(c, y)] = cy.get((c, y), 0) + 1
            except ValueError:
                pass

def wp(yr):
    """Weighted patent count for a given year."""
    return sum(cy.get((c, yr), 0) * w for c, w in cw.items())

# Load market data
with open('market_data.json') as f:
    m = json.load(f)

rev = {k: v for k, v in m['battery_market_revenue_billion_usd'].items() if k != 'description'}
evs = {k: v for k, v in m['global_ev_sales_millions'].items() if k != 'description'}
bd = {k: v for k, v in m['global_ev_battery_demand_gwh'].items() if k != 'description'}

def ls(x):
    return math.log(x) if x > 0 else 0

# Test multiple lags
res = {}
bl = None
br2 = -999

for lag in [2, 3, 4, 5]:
    ps = [(int(k), ls(wp(int(k)-lag)), ls(v), v, wp(int(k)-lag))
          for k, v in rev.items() if wp(int(k)-lag) > 0]
    if len(ps) < 4:
        continue

    xs = [p[1] for p in ps]
    ys = [p[2] for p in ps]
    n = len(xs)
    xm = sum(xs) / n
    ym = sum(ys) / n
    sxy = sum((xs[i]-xm)*(ys[i]-ym) for i in range(n))
    sxx = sum((xs[i]-xm)**2 for i in range(n))
    if sxx == 0:
        continue

    b = sxy / sxx
    a = ym - b * xm
    pr = [a + b * x for x in xs]
    ssr = sum((ys[i]-pr[i])**2 for i in range(n))
    sst = sum((ys[i]-ym)**2 for i in range(n))
    r2 = 1 - ssr/sst if sst > 0 else 0

    mapes = []
    yd = {}
    for i, p in enumerate(ps):
        pv = math.exp(pr[i])
        av = p[3]
        ape = abs(pv - av) / av * 100
        mapes.append(ape)
        yd[p[0]] = {'actual': av, 'predicted': round(pv, 1),
                     'patents': round(p[4], 1), 'error_pct': round(ape, 1)}

    mape = sum(mapes) / len(mapes)

    # Leave-one-out CV
    cve = []
    for h in range(n):
        xt = [xs[i] for i in range(n) if i != h]
        yt = [ys[i] for i in range(n) if i != h]
        nt = len(xt)
        xmt = sum(xt) / nt
        ymt = sum(yt) / nt
        sxyt = sum((xt[i]-xmt)*(yt[i]-ymt) for i in range(nt))
        sxxt = sum((xt[i]-xmt)**2 for i in range(nt))
        if sxxt == 0:
            continue
        bc = sxyt / sxxt
        ac = ymt - bc * xmt
        cve.append(abs(math.exp(ac + bc * xs[h]) - ps[h][3]) / ps[h][3] * 100)

    cvm = sum(cve) / len(cve) if cve else 999

    res[lag] = {'r2': round(r2, 4), 'mape': round(mape, 2), 'cv_mape': round(cvm, 2),
                'b': round(b, 4), 'a': round(a, 4), 'n': n, 'yd': yd}
    if r2 > br2:
        br2 = r2
        bl = lag

# Naive baseline (CAGR extrapolation)
ry = sorted([(int(k), v) for k, v in rev.items()])
be = []
for i in range(2, len(ry)):
    _, a2 = ry[i]
    _, p1 = ry[i-1]
    _, p2 = ry[i-2]
    if p2 > 0:
        be.append(abs(p1 * (p1/p2) - a2) / a2 * 100)
nm = sum(be) / len(be)

# Pearson and Spearman correlation
bps = [(int(k), wp(int(k)-bl), v) for k, v in rev.items() if wp(int(k)-bl) > 0]
wv = [p[1] for p in bps]
rv = [p[2] for p in bps]
nc = len(wv)
wm = sum(wv) / nc
rm = sum(rv) / nc
cv2 = sum((wv[i]-wm)*(rv[i]-rm) for i in range(nc))
ws = math.sqrt(sum((x-wm)**2 for x in wv))
rs = math.sqrt(sum((x-rm)**2 for x in rv))
pr_r = cv2 / (ws * rs) if ws * rs > 0 else 0

def rl(v):
    s = sorted(enumerate(v), key=lambda x: x[1])
    r = [0] * len(v)
    for i, (idx, _) in enumerate(s):
        r[idx] = i + 1
    return r

wr = rl(wv)
rr = rl(rv)
ds = sum((wr[i]-rr[i])**2 for i in range(nc))
sp = 1 - (6*ds) / (nc*(nc*nc-1))

# Granger-style: trend-only vs trend+patents
yn = sorted(int(k) for k in rev.keys())
rlg = [ls(rev[str(y)]) for y in yn]
tv = [y - min(yn) for y in yn]
ng = len(tv)
tg = sum(tv) / ng
rlm = sum(rlg) / ng
sxyt2 = sum((tv[i]-tg)*(rlg[i]-rlm) for i in range(ng))
sxxt2 = sum((tv[i]-tg)**2 for i in range(ng))
bt = sxyt2 / sxxt2
at = rlm - bt * tg
pt = [at + bt * tv[i] for i in range(ng)]
srt = sum((rlg[i]-pt[i])**2 for i in range(ng))
stt = sum((rlg[i]-rlm)**2 for i in range(ng))
r2t = 1 - srt/stt

cd2 = [(tv[i], ls(wp(yn[i]-bl)), rlg[i]) for i in range(ng) if wp(yn[i]-bl) > 0]
r2c = r2t
r2i = 0
if len(cd2) >= 4:
    nc2 = len(cd2)
    tc = [d[0] for d in cd2]
    pc = [d[1] for d in cd2]
    yc = [d[2] for d in cd2]
    x1m = sum(tc)/nc2
    x2m = sum(pc)/nc2
    ymc = sum(yc)/nc2
    s11 = sum((tc[i]-x1m)**2 for i in range(nc2))
    s22 = sum((pc[i]-x2m)**2 for i in range(nc2))
    s12 = sum((tc[i]-x1m)*(pc[i]-x2m) for i in range(nc2))
    s1y = sum((tc[i]-x1m)*(yc[i]-ymc) for i in range(nc2))
    s2y = sum((pc[i]-x2m)*(yc[i]-ymc) for i in range(nc2))
    dt = s11*s22 - s12*s12
    if dt != 0:
        b1 = (s22*s1y - s12*s2y) / dt
        b2 = (s11*s2y - s12*s1y) / dt
        ac2 = ymc - b1*x1m - b2*x2m
        pc2 = [ac2 + b1*tc[i] + b2*pc[i] for i in range(nc2)]
        src = sum((yc[i]-pc2[i])**2 for i in range(nc2))
        stc = sum((yc[i]-ymc)**2 for i in range(nc2))
        r2c = 1 - src/stc
        r2i = r2c - r2t

# Multi-target test (3-year lag against revenue, EV sales, battery demand)
tr = {}
for tn, td in [('revenue', rev), ('ev_sales', evs), ('battery_demand', bd)]:
    tps = [(int(k), ls(wp(int(k)-3)), ls(v), v) for k, v in td.items() if wp(int(k)-3) > 0]
    if len(tps) < 4:
        continue
    txs = [p[1] for p in tps]
    tys = [p[2] for p in tps]
    tn2 = len(txs)
    txm = sum(txs)/tn2
    tym = sum(tys)/tn2
    tsxy = sum((txs[i]-txm)*(tys[i]-tym) for i in range(tn2))
    tsxx = sum((txs[i]-txm)**2 for i in range(tn2))
    if tsxx == 0:
        continue
    tb = tsxy/tsxx
    ta = tym - tb*txm
    tpr = [ta + tb*x for x in txs]
    tssr = sum((tys[i]-tpr[i])**2 for i in range(tn2))
    tsst = sum((tys[i]-tym)**2 for i in range(tn2))
    tr2 = 1 - tssr/tsst if tsst > 0 else 0
    tme = [abs(math.exp(tpr[i]) - tps[i][3]) / tps[i][3] * 100 for i in range(tn2)]
    tr[tn] = {'r2': round(tr2, 4), 'mape': round(sum(tme)/len(tme), 2), 'n': tn2}

best = res[bl]

# Determine signal strength
if best['r2'] > 0.9 and best['cv_mape'] < 15 and r2i > 0.01:
    sig = 'STRONG'
    vd = 'Yes, real signal. Patent activity is a statistically meaningful leading indicator.'
elif best['r2'] > 0.8 and best['cv_mape'] < 20:
    sig = 'MODERATE'
    vd = 'Moderate signal. Patents correlate with revenue but much may reflect shared exponential growth.'
elif best['r2'] > 0.6:
    sig = 'WEAK'
    vd = 'Weak signal. Correlation exists but largely driven by shared upward trend.'
else:
    sig = 'NONE'
    vd = 'No reliable signal found.'

out = {
    'backtest_summary': {
        'question': 'Can patents predict EV battery market revenue?',
        'dataset': {'patents': sum(cy.values()), 'revenue_years': len(rev)},
        'best_lag': bl,
        'signal': sig,
        'verdict': vd
    },
    'best_model': {
        'lag': bl, 'r2': best['r2'], 'pearson_r': round(pr_r, 4),
        'spearman_rho': round(sp, 4), 'mape': best['mape'], 'cv_mape': best['cv_mape'],
        'elasticity': best['b'],
        'predictions': {str(k): v for k, v in sorted(best['yd'].items())}
    },
    'all_lags': {str(k): {kk: vv for kk, vv in v.items() if kk != 'yd'}
                 for k, v in sorted(res.items())},
    'multi_target_3yr': tr,
    'baseline': {'naive_mape': round(nm, 2), 'patent_mape': best['mape'],
                 'beats_naive': best['mape'] < nm},
    'granger': {'trend_r2': round(r2t, 4), 'trend_patents_r2': round(r2c, 4),
                'marginal_r2': round(r2i, 4), 'patents_add_info': r2i > 0.01},
    'caveats': [
        'Small sample (n=' + str(best['n']) + ')',
        'Spurious correlation risk',
        '14% patent subset',
        'Revenue includes non-EV segments',
        'No forward test',
        'Uncontrolled confounders'
    ]
}

print(json.dumps(out, indent=2))
