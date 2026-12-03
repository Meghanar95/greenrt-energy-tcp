#!/usr/bin/env python3
"""Phase C: measure each Maven test class the way GREEDYE's replication package does
(one full `mvn -f <module>/pom.xml -Dtest=<class> verify` per measurement), with AMD uProf.
Energy above idle for the whole Maven invocation is recorded. Restart-safe, 3 rounds."""
import csv, datetime as dt, glob, os, random, statistics as st, subprocess, sys, time
sys.path.insert(0, os.path.expanduser("~/greenrt/measure"))
import measure_energy as M

OUT = os.path.expanduser("~/greenrt/measure/results/greedye_style_runs.csv")
FIELDS = ["round", "module", "test_class", "launch_ms", "after_ms", "mvn_s", "rc",
          "idle_w", "idle_sd", "run_w", "core_idle_w", "core_run_w",
          "energy_j", "core_energy_j", "n_samples", "status", "ts_utc"]

def one(mod, cls, rnd, pre=2.0, post=2.0, max_s=90):
    tag = f"g{rnd}_{cls}"; win_out, lin_out = f"{M.WIN_DIR}\\{tag}", f"{M.LIN_DIR}/{tag}"
    M.sh(f"rm -rf '{lin_out}'")
    day = dt.datetime.now(M.WIN_TZ)
    up = subprocess.Popen([M.UPROF, "timechart", "--event", "power", "--interval", "100",
                           "--duration", str(int(pre + max_s + post + 4)), "-o", win_out],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.0 + pre)
    launch = time.time() * 1000
    r = subprocess.run(f"mvn -o -q -f {M.MAVEN}/{mod}/pom.xml -Dtest={cls} "
                       f"-Dsurefire.failIfNoSpecifiedTests=false verify",
                       shell=True, capture_output=True, text=True, timeout=max_s + 60)
    after = time.time() * 1000
    up.wait()
    row = dict(round=rnd, module=mod, test_class=cls, launch_ms=int(launch), after_ms=int(after),
               mvn_s=(after - launch) / 1000, rc=r.returncode,
               ts_utc=dt.datetime.now(dt.timezone.utc).isoformat())
    files = glob.glob(f"{lin_out}/**/timechart.csv", recursive=True)
    if not files: row["status"] = "no_uprof_csv"; return row
    s = M.read_uprof(files[0], day)
    idle = [(w, c) for t, w, c in s if (s[0][0] + 500 <= t <= launch - 100) or (t >= after + 500)]
    run = [(w, c) for t, w, c in s if launch + 100 <= t <= after]
    status = "ok" if r.returncode == 0 else "mvn_failed"
    if not s or s[-1][0] < after + 300: status = "uprof_ended_early"
    if len(idle) < 10: status = "short_idle"
    if len(run) < 0.8 * (after - launch) / 100: status = "missing_samples"
    if not idle or not run:
        row.update(status=f"no_samples(idle={len(idle)},run={len(run)})", n_samples=len(run))
        M.sh(f"rm -rf '{lin_out}'"); return row
    iw, ic = st.mean(w for w, _ in idle), st.mean(c for _, c in idle)
    rw, rc_ = st.mean(w for w, _ in run), st.mean(c for _, c in run)
    secs = (after - launch) / 1000
    row.update(idle_w=round(iw, 3), idle_sd=round(st.pstdev([w for w, _ in idle]), 3), run_w=round(rw, 3),
               core_idle_w=round(ic, 3), core_run_w=round(rc_, 3), energy_j=(rw - iw) * secs,
               core_energy_j=(rc_ - ic) * secs, n_samples=len(run), status=status)
    M.sh(f"rm -rf '{lin_out}'")
    return row

def main(rounds=3):
    print("java:", M.sh("java -version 2>&1 | head -1").stdout.strip(), flush=True)
    tests = M.discover()
    done = set()
    if os.path.exists(OUT):
        done = {(int(r["round"]), r["test_class"]) for r in csv.DictReader(open(OUT)) if r["status"] in ("ok", "mvn_failed")}
    new = not os.path.exists(OUT)
    f = open(OUT, "a", newline=""); w = csv.DictWriter(f, FIELDS)
    if new: w.writeheader(); f.flush()
    for rnd in range(1, rounds + 1):
        order = tests[:]; random.Random(2000 + rnd).shuffle(order)
        for i, (mod, cls) in enumerate(order, 1):
            if (rnd, cls) in done: continue
            while True:
                b, l, g = M.busy()
                if not b: break
                print(f"  waiting: load {l:.1f}, gpu {g}%", flush=True); time.sleep(60)
            row = one(mod, cls, rnd); w.writerow(row); f.flush()
            print(f"[g r{rnd} {i}/{len(order)}] {cls}: {row['status']} mvn={row['mvn_s']:.1f}s "
                  f"E={row.get('energy_j', float('nan')):.1f} J", flush=True)

if __name__ == "__main__":
    main()
