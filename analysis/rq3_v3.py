"""RQ3/RQ4 tables after the v3 replay (durations from earlier jobs only).
Macro-average CIs: (i) i.i.d. job bootstrap within project, (ii) moving-block bootstrap over consecutive
failing jobs (block lengths 5, 10, 25) to respect temporal dependence."""
import sys, numpy as np, pandas as pd
IN = sys.argv[1] if len(sys.argv) > 1 else "results/phaseB_v3/phaseB_v3_all.csv.gz"
d = pd.read_csv(IN)
M = ['Change+History-per-J','GreenRT-lam1.0','GreenRT-lam0.5','Change-link-per-J','Change-link','History','Cheapest-first',
     'GreenRT-lam0.0','GreedyE','Shortest-first','Random','GreedyR','Original']
rng = np.random.default_rng(1)
def boot_idx(n, L):
    if L == 1: return rng.integers(0, n, n)
    starts = rng.integers(0, max(n - L + 1, 1), int(np.ceil(n / L)))
    return np.concatenate([np.arange(s, min(s + L, n)) for s in starts])[:n]
def macro_ci(piv, metric, L, B=2000):
    projs = sorted(piv); out = {m: [] for m in M}
    for _ in range(B):
        acc = {m: 0.0 for m in M}
        for p in projs:
            P = piv[p]; s = P.iloc[boot_idx(len(P), L)].mean()
            for m in M: acc[m] += s[(metric, m)] / len(projs)
        for m in M: out[m].append(acc[m])
    return {m: np.percentile(v, [2.5, 97.5]) for m, v in out.items()}
def A12(u, w):
    u, w = np.asarray(u), np.asarray(w); return (u[:, None] > w[None, :]).mean() + 0.5 * (u[:, None] == w[None, :]).mean()
res = {}
for v in ['imputed', 'measured_only']:
    x = d[(d.variant == v) & d.method.isin(M)]
    projs = sorted(x.project.unique())
    piv = {p: x[x.project == p].sort_values('job').pivot_table(index='job', columns='method', values=['APFDc_E','det10','E_first_pct','APFD'], aggfunc='mean') for p in projs}
    pm = x.groupby(['method','project'])[['APFDc_E','det10','E_first_pct','APFD']].mean()
    mac = pm.groupby('method').mean().loc[M]
    print(f"\n=== {v}: macro-average (per-project range in braces)")
    cis = {L: (macro_ci(piv, 'APFDc_E', L), macro_ci(piv, 'det10', L)) for L in (1, 10)}
    for m in M:
        lo, hi = pm.loc[m, 'APFDc_E'].min(), pm.loc[m, 'APFDc_E'].max()
        a1, d1 = cis[1][0][m], cis[1][1][m]; a10, d10 = cis[10][0][m], cis[10][1][m]
        print(f"{m:22s} APFD-E {mac.loc[m,'APFDc_E']:.3f} iid[{a1[0]:.3f},{a1[1]:.3f}] blk10[{a10[0]:.3f},{a10[1]:.3f}] range{{{lo:.3f}-{hi:.3f}}} | "
              f"Det10 {100*mac.loc[m,'det10']:.1f} iid[{100*d1[0]:.1f},{100*d1[1]:.1f}] blk10[{100*d10[0]:.1f},{100*d10[1]:.1f}] | Ef {mac.loc[m,'E_first_pct']:.1f} | APFD {mac.loc[m,'APFD']:.3f}")
    for L in (5, 25):
        c = macro_ci(piv, 'APFDc_E', L, 1000)
        print(f"block {L}: CH [{c['Change+History-per-J'][0]:.3f},{c['Change+History-per-J'][1]:.3f}] GRT [{c['GreenRT-lam1.0'][0]:.3f},{c['GreenRT-lam1.0'][1]:.3f}] GreedyE [{c['GreedyE'][0]:.3f},{c['GreedyE'][1]:.3f}]")
    print("per-project APFD-E"); print(pm['APFDc_E'].unstack().loc[['Change+History-per-J','GreenRT-lam1.0','Change-link-per-J','Cheapest-first','GreedyE','Random']].round(3))
    print("per-project Det10"); print((100*pm['det10'].unstack()).loc[['Change+History-per-J','GreenRT-lam1.0','Cheapest-first','GreedyE']].round(1))
    for p in projs:
        P = piv[p]; f = lambda a, b: A12(P[('APFDc_E', a)], P[('APFDc_E', b)])
        print(f"{p:28s} n={len(P):4d} A12 CH>GRT {f('Change+History-per-J','GreenRT-lam1.0'):.2f}  GRT>GreedyE {f('GreenRT-lam1.0','GreedyE'):.2f}  GRT>Cheap {f('GreenRT-lam1.0','Cheapest-first'):.2f}")
    # paired difference CH - GRT with block bootstrap per project
    for p in projs:
        P = piv[p]; diff = (P[('APFDc_E','Change+History-per-J')] - P[('APFDc_E','GreenRT-lam1.0')]).values
        bs = [diff[boot_idx(len(diff), 10)].mean() for _ in range(2000)]
        print(f"  {p:28s} CH-GRT mean diff {diff.mean():+.3f} blk10 CI [{np.percentile(bs,2.5):+.3f},{np.percentile(bs,97.5):+.3f}]")
    # lambda: best per project
    lam = d[(d.variant == v) & d.method.str.startswith('GreenRT-lam')].groupby(['project','method'])[['APFDc_E','APFD']].mean()
    print("lambda curve (macro):"); print(lam.groupby('method').mean().round(3).T)
    best = lam['APFDc_E'].unstack(); print("best lambda per project (APFD-E):", best.idxmax(axis=1).to_dict())
    print("APFD-E at lam0.3/0.5 relative to max per project:", (best[['GreenRT-lam0.3','GreenRT-lam0.5']].div(best.max(axis=1), axis=0)).round(3).to_dict())
