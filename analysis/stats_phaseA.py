"""Statistics for Phase A: per-condition means, Wilcoxon signed-rank (paired by build) with Holm
correction, Vargha-Delaney A12 effect sizes."""
import glob, os, sys
import numpy as np, pandas as pd
from scipy.stats import wilcoxon

D = os.path.join(os.environ.get("GREENRT_RESULTS", "results"), "phaseA")
def a12(x, y):
    x, y = np.asarray(x), np.asarray(y)
    r = pd.Series(np.r_[x, y]).rank().values
    return (r[:len(x)].sum() / len(x) - (len(x) + 1) / 2) / len(y)
def mag(a):
    d = abs(a - 0.5)
    return "negligible" if d < 0.06 else "small" if d < 0.14 else "medium" if d < 0.21 else "large"
def holm(p):
    p = np.asarray(p); o = np.argsort(p); adj = np.empty_like(p); m = len(p); run = 0
    for k, i in enumerate(o):
        run = max(run, min(1, (m - k) * p[i])); adj[i] = run
    return adj

def load(cond=None):
    d = pd.concat([pd.read_csv(f) for f in glob.glob(f"{D}/*.csv")])
    return d if cond is None else d[d.cond == cond]

METRICS = [("APFDc_E", "hi"), ("det@10", "hi"), ("det@25", "hi"), ("E_first", "lo"), ("APFD", "hi")]

def compare(d, ref="GreenRT", others=None):
    piv = {m: d.pivot_table(index=["seed", "build"], columns="method", values=m) for m, _ in METRICS}
    others = others or [c for c in piv["APFDc_E"].columns if c != ref]
    out = []
    for o in others:
        for m, better in METRICS:
            a, b = piv[m][ref], piv[m][o]
            diff = (a - b).values
            p = 1.0 if np.allclose(diff, 0) else wilcoxon(a, b, zero_method="zsplit").pvalue
            A = a12(a, b) if better == "hi" else a12(-a, -b)      # A>0.5 means ref better
            out.append(dict(vs=o, metric=m, ref_mean=a.mean(), other_mean=b.mean(), p=p, A12=A, effect=mag(A)))
    r = pd.DataFrame(out); r["p_holm"] = holm(r.p.values); return r

if __name__ == "__main__":
    cond = sys.argv[1] if len(sys.argv) > 1 else "realistic"
    d = load(cond); print(cond, "builds", d.groupby(["seed", "build"]).ngroups, "seeds", d.seed.nunique())
    print(d.groupby("method")[[m for m, _ in METRICS]].mean().sort_values("APFDc_E", ascending=False).round(4).to_string())
    r = compare(d, others=["AddCov-per-J", "AddCov-per-s", "AddCov-per-J+dep", "Change-coverage", "GreedyE",
                           "Cheapest-first", "COLEMAN", "GreenRT-noContext", "GreenRT-noHistory",
                           "GreenRT-noRedundancy", "GreenRT-lam0.0", "GreenRT-lam0.5"])
    pd.set_option("display.width", 200)
    print(r.round({"ref_mean": 4, "other_mean": 4, "A12": 3}).to_string(formatters={"p": "{:.1e}".format, "p_holm": "{:.1e}".format}))
