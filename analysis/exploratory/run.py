"""Replay simulated CI builds and evaluate every method on identical builds."""
import argparse, json, random, statistics as st, sys, time
import pandas as pd
from data import load_energy, load_pit, test_source
from scenarios import make_builds
from metrics import apfd, apfd_cost, budget_detection, cost_to_first_failure
import methods as M

def evaluate(ctx, builds, warmup, seed, budgets=(0.1, 0.25, 0.5)):
    learners = {"GreenRT": M.GreenRT(ctx, seed=seed),
                "GreenRT-noEnergy": M.GreenRT(ctx, use_energy=False, seed=seed),
                "GreenRT-noContext": M.GreenRT(ctx, use_context=False, seed=seed),
                "GreenRT-noHistory": M.GreenRT(ctx, use_history=False, seed=seed)}
    col = M.Coleman(ctx)
    static = {"Random": M.m_random, "Original": M.m_original, "Shortest-first": M.m_shortest,
              "Cheapest-energy-first": M.m_cheapest, "History": M.m_history,
              "Change-coverage": M.m_change, "GreedyR": M.m_greedyR, "GreedyE": M.m_greedyE,
              "GreedyE-meanrep": M.m_greedyE_mean, "COLEMAN": col.order}
    allm = {**static, **{k: v.order for k, v in learners.items()}}
    # GREEDY orders do not depend on the build: compute a pool once and sample per build (as the
    # authors average 50 runs). Saves time without changing the method.
    pool_rng = random.Random(seed)
    pools = {k: [static[k](ctx, None, pool_rng) for _ in range(50)]
             for k in ("GreedyR", "GreedyE", "GreedyE-meanrep")}
    rows = []
    for i, b in enumerate(builds):
        rng = random.Random(seed * 100003 + i)
        if i >= warmup and b["faults"]:
            fk = [b["fault_killers"][f] for f in b["faults"]]
            for name, fn in allm.items():
                order = pools[name][i % 50] if name in pools else fn(ctx, b, rng)
                assert len(order) == len(ctx.tests)
                r = dict(build=i, method=name, n_faults=len(fk),
                         APFD=apfd(order, fk), APFDc_energy=apfd_cost(order, fk, ctx.E),
                         APFDc_time=apfd_cost(order, fk, ctx.T),
                         energy_to_first_fail=cost_to_first_failure(order, b["failing"], ctx.E))
                for q in budgets:
                    r[f"detect@{int(q*100)}%E"] = budget_detection(order, fk, ctx.E, q)
                rows.append(r)
        for l in learners.values(): l.learn(b)
        ctx.record(b["failing"])
    return pd.DataFrame(rows)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--maven", required=True); ap.add_argument("--energy", required=True)
    ap.add_argument("--builds", type=int, default=300); ap.add_argument("--warmup", type=int, default=50)
    ap.add_argument("--seeds", type=int, default=10); ap.add_argument("--out", default="results.csv")
    ap.add_argument("--main-sources", default=None)
    ap.add_argument("--exclude", default="org.apache.maven.project.DefaultMavenProjectBuilderTest")
    a = ap.parse_args()
    en = load_energy(a.energy)
    ms = {l.strip().lstrip("./") for l in open(a.main_sources)} if a.main_sources else None
    faults = load_pit(a.maven, main_sources=ms, known_tests=set(en))
    tests = set(en) - set(a.exclude.split(","))
    killed = [f for f in faults if f["killers"] & tests]
    print(f"tests {len(tests)}, faults {len(faults)} (non-generated), detectable {len(killed)}", flush=True)
    covers = {t: set() for t in tests}
    for f in faults:
        for t in f["coverers"] & tests: covers[t].add(f["cls"])
    src = {t: test_source(a.maven, en[t]["module"], t) for t in tests}
    out = []
    for s in range(a.seeds):
        builds = make_builds(faults, tests, n_builds=a.builds, seed=s)
        fk = {f["id"]: f["killers"] & tests for f in faults}
        for b in builds: b["fault_killers"] = fk
        ctx = M.Context(sorted(tests), {t: en[t]["energy"] for t in tests},
                        {t: en[t]["time"] for t in tests}, covers, src)
        t0 = time.time(); df = evaluate(ctx, builds, a.warmup, s); df["seed"] = s
        out.append(df); print(f"seed {s} done in {time.time()-t0:.0f}s", flush=True)
    res = pd.concat(out); res.to_csv(a.out, index=False)
    cols = ["APFD", "APFDc_energy", "detect@10%E", "detect@25%E", "detect@50%E", "energy_to_first_fail"]
    print(res.groupby("method")[cols].mean().sort_values("APFDc_energy", ascending=False).round(4).to_string())

if __name__ == "__main__":
    main()
