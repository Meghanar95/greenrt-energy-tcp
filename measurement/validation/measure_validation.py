#!/usr/bin/env python3
"""Validation experiment (revision): do per-test warm-JVM energies predict the energy of running a
SUBSET of tests (a prioritized prefix)?
  warm mode : one JVM loops the whole subset >= 5 s  -> energy per subset iteration  (additivity)
  cold mode : a fresh JVM runs the subset once, as surefire does per module -> energy incl. JVM start
For each module: subsets = prefixes (10/25/50/100% of its classes) of 3 random orders + the empty set,
2 repetitions each, all in random order. Results: results/validation_runs.csv (restart-safe).
Run with Java 17 (Maven 3.9.9), machine otherwise idle."""
import csv, datetime as dt, glob, os, random, statistics as st, subprocess, sys, time
sys.path.insert(0, os.path.expanduser("~/greenrt/measure")); import measure_energy as M
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.expanduser("~/greenrt/measure/results/validation_runs.csv")
TMP = os.path.expanduser("~/greenrt/tmp"); os.makedirs(TMP, exist_ok=True)   # /tmp is a small tmpfs on recent Ubuntu
MODULES = ["maven-core", "maven-model-builder", "maven-compat", "maven-artifact"]
FIELDS = ["mode", "module", "order", "frac", "n_classes", "rep", "classes", "launch_ms", "start_ms", "end_ms",
          "after_ms", "iterations", "failures", "idle_w", "idle_sd", "run_w", "core_idle_w", "core_run_w",
          "energy_j", "core_energy_j", "window_s", "n_samples", "status", "ts_utc"]

def one(mode, mod, cls, tag, cp):
    win_out, lin_out = f"{M.WIN_DIR}\\v_{tag}", f"{M.LIN_DIR}/v_{tag}"
    M.sh(f"rm -rf '{lin_out}'"); lst = os.path.join(TMP, f"val_{tag}.txt"); open(lst, "w").write("\n".join(cls) + "\n")
    secs = 5.0 if mode == "warm" else 0.0
    day = dt.datetime.now(M.WIN_TZ)
    up = subprocess.Popen([M.UPROF, "timechart", "--event", "power", "--interval", "100",
                           "--duration", str(40 if mode == "cold" else 20), "-o", win_out],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(3.0); launch = time.time() * 1000; res = os.path.join(TMP, f"val_{tag}.res")
    r = subprocess.run(["java", "-XX:+UseSerialGC", "-Xms512m", "-Xmx2g", "-cp", cp, "SuiteRunner", lst, str(secs), res],
                       cwd=f"{M.MAVEN}/{mod}", capture_output=True, text=True, timeout=600)
    after = time.time() * 1000; up.wait()
    row = dict(mode=mode, module=mod, n_classes=len(cls), launch_ms=int(launch), after_ms=int(after),
               ts_utc=dt.datetime.now(dt.timezone.utc).isoformat())
    if r.returncode != 0 or not os.path.exists(res): row["status"] = "runner_error"; return row
    s0, s1, it, fails, jvm0 = (int(x) for x in open(res).read().split(",")); os.remove(res)
    f = glob.glob(f"{lin_out}/**/timechart.csv", recursive=True)
    if not f: row["status"] = "no_uprof_csv"; return row
    s = M.read_uprof(f[0], day)
    # window: warm = loop only; cold = from JVM launch to JVM exit (what a CI run pays)
    w0, w1 = (s0, s1) if mode == "warm" else (launch, after)
    idle = [(w, c) for t, w, c in s if (s[0][0] + 500 <= t <= launch - 100) or (t >= after + 500)]
    run = [(w, c) for t, w, c in s if w0 + 100 <= t <= w1 + (100 if mode == "cold" else 0)]
    if len(idle) < 10 or not run: row.update(status=f"no_samples({len(idle)},{len(run)})"); return row
    iw, ic = st.mean(w for w, _ in idle), st.mean(c for _, c in idle)
    rw, rc = st.mean(w for w, _ in run), st.mean(c for _, c in run)
    win = (w1 - w0) / 1000 + (0.1 if mode == "cold" else 0)
    ok = len(run) >= 0.8 * (w1 - w0) / 100 and s[-1][0] > after + 300
    row.update(start_ms=s0, end_ms=s1, iterations=it, failures=fails, idle_w=round(iw, 3),
               idle_sd=round(st.pstdev([w for w, _ in idle]), 3), run_w=round(rw, 3), core_idle_w=round(ic, 3),
               core_run_w=round(rc, 3), energy_j=(rw - iw) * win / it, core_energy_j=(rc - ic) * win / it,
               window_s=win, n_samples=len(run), status="ok" if ok else "missing_samples")
    M.sh(f"rm -rf '{lin_out}'"); return row

def main():
    tests = M.discover(); exclude = {"org.apache.maven.project.DefaultMavenProjectBuilderTest"}
    by_mod = {m: sorted(c for mm, c in tests if mm == m and c not in exclude) for m in MODULES}
    plan = []
    for m in MODULES:
        cl = by_mod[m]
        for o in range(3):
            order = cl[:]; random.Random(100 * o + len(m)).shuffle(order)
            for frac in (0.1, 0.25, 0.5, 1.0):
                if frac == 1.0 and o > 0: continue
                k = max(1, round(frac * len(order)))
                for mode in ("warm", "cold"):
                    for rep in (1, 2): plan.append((mode, m, o, frac, order[:k], rep))
        for rep in (1, 2, 3): plan.append(("cold", m, -1, 0.0, [], rep))     # empty suite = JVM/JUnit overhead
    random.Random(7).shuffle(plan)
    done = set()
    if os.path.exists(OUT):
        done = {(r["mode"], r["module"], r["order"], r["frac"], r["rep"]) for r in csv.DictReader(open(OUT)) if r["status"] == "ok"}
    new = not os.path.exists(OUT); f = open(OUT, "a", newline=""); w = csv.DictWriter(f, FIELDS)
    if new: w.writeheader(); f.flush()
    print("java:", M.sh("java -version 2>&1 | head -1").stdout.strip(), "| planned", len(plan), flush=True)
    cps = {}
    for i, (mode, m, o, frac, cls, rep) in enumerate(plan, 1):
        key = (mode, m, str(o), str(frac), str(rep))
        if key in done: continue
        if m not in cps:
            cps[m] = M.classpath(m) + ":" + HERE
        while True:
            b, l, g = M.busy()
            if not b: break
            print(f"  waiting: load {l:.1f}, gpu {g}%", flush=True); time.sleep(60)
        row = one(mode, m, cls, f"{i}", cps[m])
        row.update(order=o, frac=frac, rep=rep, classes=";".join(cls)); w.writerow(row); f.flush()
        print(f"[{i}/{len(plan)}] {mode} {m} order{o} {frac:.2f} ({len(cls)} cls) rep{rep}: {row.get('status')} "
              f"E={row.get('energy_j', float('nan')):.3f} J it={row.get('iterations')}", flush=True)

if __name__ == "__main__":
    main()
