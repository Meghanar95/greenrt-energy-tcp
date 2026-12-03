import argparse, os, pickle, time, sys
import pandas as pd
from multiprocessing import Pool
from data import load_energy, load_pit, test_source
import sim2

import os as _os; D = _os.environ.get("GREENRT_WORK", "work")
EXCLUDE = {"org.apache.maven.project.DefaultMavenProjectBuilderTest"}

def build_problem():
    cache = f"{D}/problem.pkl"
    if os.path.exists(cache): return pickle.load(open(cache, "rb"))
    en = load_energy(f"{D}/energy_runs.csv")
    ms = {l.strip().lstrip("./") for l in open(f"{D}/main_sources.txt")}
    faults = load_pit(f"{D}/maven", main_sources=ms, known_tests=set(en))
    tests = sorted(set(en) - EXCLUDE)
    src = {t: test_source(f"{D}/maven", en[t]["module"], t) for t in tests}
    P = sim2.Problem(tests, {t: en[t]["energy"] for t in tests}, {t: en[t]["time"] for t in tests}, faults, src)
    pickle.dump(P, open(cache, "wb")); return P

CONDS = {
    "ideal":     dict(s=0.0, p_out=0.0, p_faulty=0.6, flaky=0.0),
    "realistic": dict(s=0.2, p_out=0.3, p_faulty=0.6, flaky=0.05),
}
for s in (0.0, 0.1, 0.2, 0.3, 0.4, 0.5):
    CONDS[f"stale{s}"] = dict(s=s, p_out=0.3, p_faulty=0.6, flaky=0.05)
for po in (0.0, 0.15, 0.3, 0.5):
    CONDS[f"out{po}"] = dict(s=0.2, p_out=po, p_faulty=0.6, flaky=0.05)

def job(args):
    name, seed, nb, wu = args
    out = f"{D}/phaseA/{name}_s{seed}.csv"
    if os.path.exists(out): return out
    P = build_problem(); t0 = time.time()
    rows = sim2.run(P, CONDS[name], seed, n_builds=nb, warmup=wu)
    df = pd.DataFrame(rows); df["cond"] = name
    df.to_csv(out + ".tmp", index=False); os.replace(out + ".tmp", out)
    print(f"{name} seed {seed}: {time.time()-t0:.0f}s", flush=True); return out

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", default="main"); ap.add_argument("--builds", type=int, default=300)
    ap.add_argument("--warmup", type=int, default=50); ap.add_argument("--procs", type=int, default=2)
    a = ap.parse_args()
    os.makedirs(f"{D}/phaseA", exist_ok=True); build_problem()
    if a.plan == "smoke":
        jobs = [("realistic", 0, 80, 30)]
    else:
        jobs = [(c, s, a.builds, a.warmup) for c in ("realistic", "ideal") for s in range(10)]
        jobs += [(c, s, a.builds, a.warmup) for c in CONDS if c.startswith(("stale", "out")) for s in range(5)]
    with Pool(a.procs) as pool:
        for _ in pool.imap_unordered(job, jobs): pass
