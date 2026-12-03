"""Revision 2 (reviewer): (a) cold-start-aware cost model on the realistic condition;
(b) GreenRT ablations under faults unrelated to the change (p_rand = 0.5, 1.0) with the v2 simulator."""
import os, sys, math, random, pickle, numpy as np, pandas as pd
from multiprocessing import Pool
import run_phaseA as R, sim2
from data import load_energy
D = os.environ.get("GREENRT_OUT", "results/phaseD"); os.makedirs(D, exist_ok=True)
base = dict(s=0.2, p_out=0.3, p_faulty=0.6, flaky=0.05)
# per-class first-execution cost measured in Section 3.5 (median J per test class, by module); others: overall median
FIRST = {"maven-artifact": 3.56, "maven-compat": 16.40, "maven-core": 21.51, "maven-model-builder": 4.39}
FIRST_DEFAULT = 9.6

def metrics_cost(P, order, faults, cost, budgets=(0.1, 0.25)):
    n = len(order); pos = np.empty(n, int); pos[order] = np.arange(n)
    first = np.where(P.K[faults], pos[None, :], n).min(1); m = len(faults)
    c = cost[order]; cum = np.cumsum(c); tot = cum[-1]; tail = tot - np.concatenate([[0], cum[:-1]])
    r = dict(APFDc_E=(tail[first] - 0.5 * c[first]).sum() / (tot * m), E_first=cum[first].min(),
             E_first_pct=100 * cum[first].min() / tot)
    for q in budgets: r[f"det@{int(q*100)}"] = (cum[first] <= q * tot).mean()
    return r

def cold_run(seed):
    out = f"{D}/cold_s{seed}.csv"
    if os.path.exists(out): return
    P = R.build_problem(); En = load_energy(os.environ.get("GREENRT_ENERGY", "data/maven/energy_runs.csv"))
    F = np.array([FIRST.get(En[t]["module"], FIRST_DEFAULT) for t in P.tests])
    Ew, Ec = P.E.copy(), P.E + F                    # warm (steady-state) and cold-aware per-test cost
    cond = base
    cov_obs, builds = sim2.make_history(P, 300, cond["s"], cond["p_out"], cond["p_faulty"], cond["flaky"], seed)
    nbr = (cov_obs.T.astype(np.int32) @ cov_obs.astype(np.int32)) > 0
    n = len(P.tests); st = sim2.State(n); prng = random.Random(seed)
    g = sim2.GreenRT(P, redundancy=False, seed=seed)
    poolW = [sim2.greedy_tfidf(P, prng, True) for _ in range(30)]
    P.E = Ec; poolC = [sim2.greedy_tfidf(P, prng, True) for _ in range(30)]; P.E = Ew
    rows = []
    for i, b in enumerate(builds):
        Fz = sim2.features(P, cov_obs, nbr, st, b)
        if i >= 50 and len(b["faults"]):
            ch = b["changed"]; rr = np.random.default_rng(seed * 7919 + i)
            p = g.proba(Fz)
            O = {"Random": rr.permutation(n),
                 "Cheapest-first (warm E)": np.argsort(Ew, kind="stable"),
                 "Cheapest-first (cold-aware E)": np.argsort(Ec, kind="stable"),
                 "GreedyE (warm E)": poolW[i % 30], "GreedyE (cold-aware E)": poolC[i % 30],
                 "AddCov-per-J (warm E)": sim2.additional_greedy(P, cov_obs, ch, Ew),
                 "AddCov-per-J (cold-aware E)": sim2.additional_greedy(P, cov_obs, ch, Ec),
                 "GreenRT (warm E)": np.lexsort((Ew, -p / Ew)),
                 "GreenRT (cold-aware E)": np.lexsort((Ec, -p / Ec)),
                 "GreenRT lam0.5 (warm E)": np.lexsort((Ew, -p / Ew ** 0.5))}
            for k, o in O.items():
                for cname, cost in (("warm", Ew), ("cold", Ec)):
                    r = metrics_cost(P, o, b["faults"], cost); r.update(method=k, scored_on=cname, build=i, seed=seed)
                    rows.append(r)
        g.learn(Fz, b); st.update(b["obs_fail"])
    pd.DataFrame(rows).to_csv(out + ".tmp", index=False); os.replace(out + ".tmp", out); print("cold", seed, flush=True)

def rand_run(a):
    pr, seed = a; out = f"{D}/rand{pr}_s{seed}.csv"
    if os.path.exists(out): return
    P = R.build_problem(); rows = sim2.run(P, dict(base, p_rand=pr), seed, 300, 50)
    df = pd.DataFrame(rows); df["cond"] = f"rand{pr}"; df.to_csv(out + ".tmp", index=False); os.replace(out + ".tmp", out)
    print("rand", pr, seed, flush=True)

def job(a):
    return cold_run(a[1]) if a[0] == "cold" else rand_run(a[1:])

if __name__ == "__main__":
    jobs = [("cold", s) for s in range(10)] + [("rand", pr, s) for pr in (0.5, 1.0) for s in range(5)]
    with Pool(int(sys.argv[1]) if len(sys.argv) > 1 else 2) as p: p.map(job, jobs)
