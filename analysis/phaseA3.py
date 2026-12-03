"""Revision re-run with corrected GreenRT variants (v2 naming)."""
import os, pandas as pd
from multiprocessing import Pool
import run_phaseA as R, sim2
D = os.path.join(os.environ.get("GREENRT_WORK", "work"), "phaseA3"); os.makedirs(D, exist_ok=True)
base = dict(s=0.2, p_out=0.3, p_faulty=0.6, flaky=0.05)
lam = tuple(round(0.1 * i, 1) for i in range(11))
def job(a):
    name, seed = a; out = f"{D}/{name}_s{seed}.csv"
    if os.path.exists(out): return
    P = R.build_problem(); rows = sim2.run(P, dict(base, lambdas=lam), seed, 300, 50)
    df = pd.DataFrame(rows); df["cond"] = name; df.to_csv(out + ".tmp", index=False); os.replace(out + ".tmp", out)
    print(name, seed, flush=True)
if __name__ == "__main__":
    jobs = [("realistic", s) for s in range(10)] + [("fresh", s) for s in range(100, 110)]
    with Pool(2) as p: p.map(job, jobs)
