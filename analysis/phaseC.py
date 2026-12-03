"""RQ1: compare the build-tool and warm-JVM protocols (Table 4, Figure 1 data).
Usage: GREENRT_WORK=work python analysis/phaseC.py   (needs work/problem.pkl from run_phaseA.py)"""
import os, sys, random, pickle
import numpy as np, pandas as pd
from scipy.stats import spearmanr, kendalltau, wilcoxon
sys.path.insert(0, os.path.dirname(__file__))
import sim2
from data import load_energy
W = os.environ.get("GREENRT_WORK", "work"); M = "data/maven"
g = pd.read_csv(f"{M}/greedye_style_runs.csv"); ok = g[g.status == "ok"]
G = ok.groupby("test_class").agg(E=("energy_j", "mean"), s=("mvn_s", "mean"))
Wm = pd.DataFrame(load_energy(f"{M}/energy_runs.csv")).T[["energy", "time", "module"]]
Wm[["energy", "time"]] = Wm[["energy", "time"]].astype(float)
J = G.join(Wm, how="inner"); os.makedirs("results/phaseC", exist_ok=True); J.to_csv("results/phaseC/phaseC_joined.csv")
def r2(y, grp):
    y = np.log(y); return 1 - ((y - y.groupby(grp).transform("mean")) ** 2).sum() / ((y - y.mean()) ** 2).sum()
print("median build-tool J %.0f, warm J %.4f" % (J.E.median(), J.energy.median()))
print("rho %.2f tau %.2f, rho(build-tool, mvn s) %.2f, R2 module %.2f vs %.2f" % (
    spearmanr(J.E, J.energy).statistic, kendalltau(J.E, J.energy).statistic, spearmanr(J.E, J.s).statistic,
    r2(J.E, J.module), r2(J.energy, J.module)))
P = pickle.load(open(f"{W}/problem.pkl", "rb"))
gs = np.array([J.E.get(t, np.nan) for t in P.tests]); gs = np.where(np.isnan(gs), np.nanmedian(gs), gs); true = P.E.copy()
rows = []
for seed in range(10):
    cov, builds = sim2.make_history(P, 300, 0.2, 0.3, 0.6, 0.05, seed); rng = random.Random(seed); pools = {}
    for name, E in [("GreedyE (build-tool energy)", gs), ("GreedyE (warm-JVM energy)", true)]:
        P.E = E; pools[name] = [sim2.greedy_tfidf(P, rng, True) for _ in range(30)]
    P.E = true
    pools["Cheapest (build-tool energy)"] = [np.argsort(gs, kind="stable")]
    pools["Cheapest (warm-JVM energy)"] = [np.argsort(true, kind="stable")]
    for i, b in enumerate(builds):
        if i < 50 or not len(b["faults"]): continue
        for k, pool in pools.items():
            r = sim2.metrics(P, pool[i % len(pool)], b["faults"]); r.update(method=k, seed=seed, build=i); rows.append(r)
d = pd.DataFrame(rows); print(d.groupby("method")[["APFDc_E", "det@10", "det@25", "E_first"]].mean().round(3))
