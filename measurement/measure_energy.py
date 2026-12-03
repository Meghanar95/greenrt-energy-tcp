#!/usr/bin/env python3
"""Per-test-class energy for Apache Maven 3.9.9 on the department server.

Method (one measurement = one test class, one repetition):
  1. start AMD uProf (Windows) logging socket package power every 100 ms;
  2. wait PRE s  -> idle baseline before;
  3. start a warm JVM that runs the test class once (warm-up), then repeatedly for >= RUN_SECS;
  4. wait POST s -> idle baseline after;
  5. energy per run = sum((P - P_idle) * dt over the loop window) / runs.
Results are appended to results/energy_runs.csv (restart-safe). Rounds visit classes in a
fresh random order so slow drift in background power does not bias any class.
"""
import argparse, csv, datetime as dt, glob, os, random, re, subprocess, sys, time
from zoneinfo import ZoneInfo

UPROF = "/mnt/c/Program Files/AMD/AMDuProf/bin/AMDuProfCLI.exe"
WIN_DIR = r"C:\greenrt_uprof\runs"           # uProf writes here (Windows path)
LIN_DIR = "/mnt/c/greenrt_uprof/runs"        # same folder seen from Linux
WIN_TZ = ZoneInfo("Asia/Kolkata")            # Windows clock is IST, Linux is UTC
HERE = os.path.dirname(os.path.abspath(__file__))
MAVEN = os.path.expanduser(os.environ.get("GREENRT_PROJECT", "~/greenrt/subjects/maven"))
OUT = os.path.expanduser(os.environ.get("GREENRT_OUT", os.path.join(HERE, "results")))
RUNNER_DIR = os.path.expanduser(os.environ.get("GREENRT_RUNNER_DIR", HERE))
MVN_ARGS = os.environ.get("GREENRT_MVN_ARGS", "")
FIELDS = ["round", "module", "test_class", "start_ms", "end_ms", "runs", "failures",
          "warmup_ms", "idle_w", "idle_sd", "loop_w", "n_samples",
          "energy_per_run_j", "energy_se_j", "core_idle_w", "core_loop_w", "core_energy_per_run_j", "time_per_run_s", "status", "ts_utc"]

def sh(cmd, **kw):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True, **kw)

# ---------------------------------------------------------------- test discovery
def discover():
    """Test classes that actually ran under surefire (module, class)."""
    out = []
    for f in sorted(glob.glob(f"{MAVEN}/**/target/surefire-reports/TEST-*.xml", recursive=True)):
        mod = os.path.relpath(f, MAVEN).split("/target/")[0] if not os.path.relpath(f, MAVEN).startswith("target/") else "."
        cls = os.path.basename(f)[5:-4]
        txt = open(f, errors="ignore").read(2000)
        m = re.search(r'tests="(\d+)"', txt)
        if m and int(m.group(1)) > 0:
            out.append((mod, cls))
    return out

def classpath(mod):
    """test-classes:classes:dependencies for one module, cached in results/cp/."""
    cache = os.path.join(OUT, "cp", mod.replace("/", "_") + ".txt")
    if not os.path.exists(cache):
        os.makedirs(os.path.dirname(cache), exist_ok=True)
        r = sh(f"mvn -q {MVN_ARGS} -f {MAVEN}/{mod}/pom.xml dependency:build-classpath "
               f"-Dmdep.includeScope=test -Dmdep.outputFile={cache}")
        if r.returncode != 0:
            sys.exit(f"classpath failed for {mod}:\n{r.stdout[-2000:]}{r.stderr[-2000:]}")
    deps = open(cache).read().strip()
    return f"{MAVEN}/{mod}/target/test-classes:{MAVEN}/{mod}/target/classes:{deps}:{RUNNER_DIR}"

def compile_runner(cp):
    if not os.path.exists(os.path.join(RUNNER_DIR, "RepeatRunner.class")):
        os.makedirs(RUNNER_DIR, exist_ok=True)
        r = sh(f"javac -source 1.6 -target 1.6 -cp '{cp}' -d {RUNNER_DIR} {HERE}/RepeatRunner.java 2>&1 || "
               f"javac -cp '{cp}' -d {RUNNER_DIR} {HERE}/RepeatRunner.java")
        if r.returncode != 0:
            sys.exit(r.stderr)

# ---------------------------------------------------------------- uProf parsing
def read_uprof(csv_path, day):
    """Return [(epoch_ms, package_watts, sum_of_core_watts)] from a uProf timechart.csv."""
    rows, started, col, cores = [], False, None, []
    with open(csv_path, errors="ignore") as f:
        for line in f:
            p = [x.strip() for x in line.strip().split(",")]
            if not started:
                if p and p[0] == "RecordId":
                    col = p.index("socket0-package-power"); started = True
                    cores = [i for i, n in enumerate(p) if re.fullmatch(r"core\d+-power", n)]
                continue
            if len(p) <= col or not p[0].isdigit():
                continue
            h, m, s, ms = (int(x) for x in p[1].split(":"))
            t = dt.datetime(day.year, day.month, day.day, h, m, s, ms * 1000, tzinfo=WIN_TZ)
            csum = sum(float(p[i]) for i in cores if i < len(p) and p[i])
            rows.append((t.timestamp() * 1000, float(p[col]), csum))
    return rows

# ---------------------------------------------------------------- one measurement
def measure(mod, cls, rnd, run_secs, pre, post, cp):
    tag = f"r{rnd}_{cls}"
    win_out, lin_out = f"{WIN_DIR}\\{tag}", f"{LIN_DIR}/{tag}"
    sh(f"rm -rf '{lin_out}'")
    dur = int(pre + run_secs + post + 6)                 # generous: warm-up + JVM start
    day = dt.datetime.now(WIN_TZ)
    up = subprocess.Popen([UPROF, "timechart", "--event", "power", "--interval", "100",
                           "--duration", str(dur), "-o", win_out],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.0 + pre)                                # uProf start-up + idle-before window
    launch_ms = time.time() * 1000
    res = os.path.join(OUT, "tmp_runner.txt")
    r = subprocess.run(["java", "-XX:+UseSerialGC", "-Xms512m", "-Xmx2g",
                        "-cp", cp, "RepeatRunner", cls, str(run_secs), res],
                       cwd=f"{MAVEN}/{mod}", capture_output=True, text=True,
                       timeout=run_secs + 300)
    after_ms = time.time() * 1000
    up.wait()
    row = dict(round=rnd, module=mod, test_class=cls, ts_utc=dt.datetime.now(dt.timezone.utc).isoformat())
    if r.returncode != 0 or not os.path.exists(res):
        row["status"] = "runner_error"; return row, r.stderr[-1500:]
    start_ms, end_ms, runs, fails, warm = (int(x) for x in open(res).read().split(","))
    os.remove(res)
    files = glob.glob(f"{lin_out}/**/timechart.csv", recursive=True)
    if not files:
        row["status"] = "no_uprof_csv"; return row, ""
    s = read_uprof(files[0], day)
    # idle: before JVM launch (skip first 0.5 s of uProf) and after JVM exit (+0.5 s guard)
    is_idle = lambda t: (s[0][0] + 500 <= t <= launch_ms - 100) or (t >= after_ms + 500)
    is_loop = lambda t: t - 100 >= start_ms and t <= end_ms
    idle = [w for t, w, c in s if is_idle(t)]; loop = [w for t, w, c in s if is_loop(t)]
    idle_c = [c for t, w, c in s if is_idle(t)]; loop_c = [c for t, w, c in s if is_loop(t)]
    status = "ok"
    if not s or s[-1][0] < end_ms + 300: status = "uprof_ended_early"
    if len(idle) < 10: status = "short_idle"
    if len(loop) < 0.8 * (end_ms - start_ms) / 100: status = "missing_samples"
    if fails: status = (status + "+" if status != "ok" else "") + "test_failures"
    import statistics as st
    idle_w = st.mean(idle) if idle else float("nan")
    idle_sd = st.pstdev(idle) if len(idle) > 1 else float("nan")
    loop_w = st.mean(loop) if loop else float("nan")
    window_s = (end_ms - start_ms) / 1000
    e = (loop_w - idle_w) * window_s / runs if runs else float("nan")
    ic, lc = (st.mean(idle_c) if idle_c else float("nan")), (st.mean(loop_c) if loop_c else float("nan"))
    e_core = (lc - ic) * window_s / runs if runs else float("nan")
    # standard error of the energy estimate (package), from sample noise
    se = ((idle_sd ** 2 / max(len(idle), 1) + (st.pstdev(loop) if len(loop) > 1 else 0) ** 2
           / max(len(loop), 1)) ** 0.5) * window_s / runs if runs else float("nan")
    row.update(start_ms=start_ms, end_ms=end_ms, runs=runs, failures=fails, warmup_ms=warm,
               idle_w=round(idle_w, 3), idle_sd=round(idle_sd, 3), loop_w=round(loop_w, 3),
               n_samples=len(loop), energy_per_run_j=e, energy_se_j=se,
               core_idle_w=round(ic, 3), core_loop_w=round(lc, 3), core_energy_per_run_j=e_core, time_per_run_s=window_s / runs,
               status=status)
    sh(f"rm -rf '{lin_out}'")                            # keep disk use small
    return row, ""

# ---------------------------------------------------------------- idle guard
def busy():
    """True if the machine is not idle enough to measure (other jobs running)."""
    load1 = float(open("/proc/loadavg").read().split()[0])
    g = sh("nvidia-smi --query-gpu=utilization.gpu --format=csv,noheader,nounits")
    gpu = max([int(x) for x in g.stdout.split()] or [0]) if g.returncode == 0 else 0
    return load1 > 2.0 or gpu > 40, load1, gpu

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--run-secs", type=float, default=5.0)
    ap.add_argument("--pre", type=float, default=2.0)
    ap.add_argument("--post", type=float, default=2.0)
    ap.add_argument("--only", help="regex on test class (for trials)")
    ap.add_argument("--limit", type=int, help="first N classes (for trials)")
    ap.add_argument("--no-guard", action="store_true", help="skip idle check (trials only)")
    ap.add_argument("--out", default="energy_runs.csv")
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True); os.makedirs(LIN_DIR, exist_ok=True)
    tests = discover()
    if a.only: tests = [t for t in tests if re.search(a.only, t[1])]
    if a.limit: tests = tests[:a.limit]
    print(f"{len(tests)} test classes", flush=True)
    path = os.path.join(OUT, a.out)
    done = set()
    if os.path.exists(path):
        done = {(int(r["round"]), r["test_class"]) for r in csv.DictReader(open(path))
                if r["status"].startswith("ok") or "test_failures" in r["status"]}
    new = not os.path.exists(path)
    f = open(path, "a", newline=""); w = csv.DictWriter(f, FIELDS)
    if new: w.writeheader(); f.flush()
    cps = {}
    for rnd in range(1, a.rounds + 1):
        order = tests[:]; random.Random(1000 + rnd).shuffle(order)
        for i, (mod, cls) in enumerate(order, 1):
            if (rnd, cls) in done:
                print(f"[r{rnd}] {cls}: already measured, skipping", flush=True); continue
            if mod not in cps:
                cps[mod] = classpath(mod); compile_runner(cps[mod])
            while not a.no_guard:
                b, l, g = busy()
                if not b: break
                print(f"  waiting: load {l:.1f}, gpu {g}%", flush=True); time.sleep(60)
            row, err = measure(mod, cls, rnd, a.run_secs, a.pre, a.post, cps[mod])
            w.writerow(row); f.flush()
            print(f"[r{rnd} {i}/{len(order)}] {cls}: {row.get('status')} "
                  f"E/run={row.get('energy_per_run_j', float('nan')):.4f} J "
                  f"runs={row.get('runs')} idle={row.get('idle_w')}±{row.get('idle_sd')} W "
                  f"loop={row.get('loop_w')} W | cores idle={row.get('core_idle_w')} loop={row.get('core_loop_w')} W", flush=True)
            if err: print(err, flush=True)

if __name__ == "__main__":
    main()
