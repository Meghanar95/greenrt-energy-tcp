"""Revision simulations: fault-probability sweep, faults unrelated to the change, lambda sweep."""
import os, pandas as pd
from multiprocessing import Pool
import run_phaseA as R, sim2
D = os.path.join(os.environ.get("GREENRT_WORK", "work"), "phaseA2"); os.makedirs(D, exist_ok=True)
base = dict(s=0.2, p_out=0.3, p_faulty=0.6, flaky=0.05)
C = {"pf0.3": dict(base, p_faulty=0.3), "pf0.9": dict(base, p_faulty=0.9),
     "rand0.5": dict(base, p_rand=0.5), "rand1.0": dict(base, p_rand=1.0),
     "lamgrid": dict(base, lambdas=tuple(round(0.1 * i, 1) for i in range(11)))}
def job(a):
    name, seed = a; out = f"{D}/{name}_s{seed}.csv"
    if os.path.exists(out): return
    P = R.build_problem(); rows = sim2.run(P, C[name], seed, 300, 50)
    df = pd.DataFrame(rows); df["cond"] = name; df.to_csv(out + ".tmp", index=False); os.replace(out + ".tmp", out)
    print(name, seed, flush=True)
if __name__ == "__main__":
    with Pool(2) as p: p.map(job, [(c, s) for c in C for s in range(5)])
