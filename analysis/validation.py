"""Section 3.5: do warm-JVM per-test energies predict the energy of running a subset of tests?"""
import sys, numpy as np, pandas as pd
sys.path.insert(0, "eval"); from data import load_energy
from scipy import stats
E = load_energy("data/maven/energy_runs.csv")
v = pd.read_csv("results/validation/validation_runs.csv"); v = v[v.status == "ok"].copy()
v["classes"] = v["classes"].fillna("")
v["sum_e"] = v.classes.apply(lambda s: sum(E[c]["energy"] for c in s.split(";") if c))
v["missing"] = v.classes.apply(lambda s: sum(c not in E for c in s.split(";") if c))
v["sum_t"] = v.classes.apply(lambda s: sum(E[c]["time"] for c in s.split(";") if c))
print("classes without per-test energy:", v.missing.sum())
w = v[(v["mode"] == "warm") & (v.n_classes > 0)]
c = v[v["mode"] == "cold"]
empty = c[c.n_classes == 0].groupby("module").energy_j.agg(["mean", "std", "count"]); print("empty-suite cold energy\n", empty)
cs = c[c.n_classes > 0].copy(); cs["above_empty"] = cs.energy_j - cs.module.map(empty["mean"])
def rep(df, y, name):
    x, yy = df.sum_e.values, df[y].values
    r = stats.spearmanr(x, yy).correlation; p = stats.pearsonr(np.log10(x), np.log10(np.clip(yy, 1e-6, None)))[0]
    ratio = yy / x
    print(f"{name}: n={len(df)} spearman={r:.3f} log-pearson={p:.3f} ratio median={np.median(ratio):.2f} IQR=[{np.percentile(ratio,25):.2f},{np.percentile(ratio,75):.2f}]")
    for m, g in df.groupby("module"):
        rr = g[y] / g.sum_e
        print(f"   {m:22s} n={len(g)} rho={stats.spearmanr(g.sum_e, g[y]).correlation:.2f} ratio med={rr.median():.2f}")
rep(w, "energy_j", "WARM per-iteration vs sum")
rep(cs, "energy_j", "COLD total vs sum")
rep(cs[cs.above_empty > 0], "above_empty", "COLD above empty vs sum")
print("cold share that is per-JVM overhead (empty / total), median:", (cs.module.map(empty["mean"]) / cs.energy_j).median().round(3))
print(cs.groupby("module")[["energy_j", "sum_e"]].median())
# repeatability
for mode, g in v[v.n_classes>0].groupby("mode"):
    k = g.groupby(["module","order","frac"]).energy_j.agg(["mean","std","count"]); k = k[k["count"]>1]
    print(mode, "median CV between reps", (k["std"]/k["mean"]).median().round(3))
# budget question: does a prefix's share of summed per-test energy match its share of measured energy (warm)?
for mode, df, y in [("warm", w, "energy_j"), ("cold-above-empty", cs, "above_empty")]:
    rows=[]
    for (m,o), g in df.groupby(["module","order"]):
        full = df[(df.module==m)&(df.frac==1.0)]
        if full.empty: continue
        F, S = full[y].mean(), full.sum_e.mean()
        for fr, h in g.groupby("frac"):
            if fr==1.0: continue
            rows.append((m,o,fr, h.sum_e.mean()/S, h[y].mean()/F))
    r=pd.DataFrame(rows,columns=["module","order","frac","pred_share","meas_share"])
    print(mode, "prefix share: n",len(r)," spearman",round(stats.spearmanr(r.pred_share,r.meas_share).correlation,3), " median abs diff", round((r.pred_share-r.meas_share).abs().median(),3))
    print(r.groupby("frac")[["pred_share","meas_share"]].median().round(3))
v.to_csv("results/validation/validation_joined.csv", index=False)
