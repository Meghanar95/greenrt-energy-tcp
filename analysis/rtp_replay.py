"""Phase B: replay REAL CI history from RTPTorrent with measured per-test energy.

Inputs per project (directory D):
  <proj>.csv            travisJobId,testName,index,duration,count,failures,errors,skipped
  <proj>-patches.csv    sha,name                      (files changed by each commit)
  <proj>-offenders.csv  tr_job_id                     (jobs to drop, per RTPTorrent)
  built_commits.csv     tr_job_id,git_commit_id      (subset of tr_all_built_commits)
  energy_runs.csv       our measurements at the last built commit
  test_sources.tsv      test_class<TAB>flattened source (for GREEDY's TF-IDF), optional
Each build = one Travis job, in job-id order. A fault = a test class that failed (failures+errors>0)
in that job (standard RTPTorrent evaluation). Methods only see the past plus the job's changed files.
Energy of tests not present at the measured commit is imputed from their Travis duration with a
per-project log-log fit on measured tests (reported, and checked by a sensitivity run).
"""
import csv, math, os, random, re, sys, collections, time
import numpy as np, pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.feature_extraction.text import TfidfVectorizer

def tokens(name):
    base = name.rsplit("/", 1)[-1].rsplit(".", 1)[0] if "/" in name or name.endswith(".java") else name.rsplit(".", 1)[-1]
    return base

def load_project(D, proj):
    runs = pd.read_csv(f"{D}/{proj}.csv")
    off = set(pd.read_csv(f"{D}/{proj}-offenders.csv").iloc[:, 0].astype(str)) if os.path.exists(f"{D}/{proj}-offenders.csv") else set()
    runs = runs[~runs.travisJobId.astype(str).isin(off)].copy()
    runs["fail"] = (runs.failures.fillna(0) + runs.errors.fillna(0)) > 0
    bc = pd.read_csv(f"{D}/built_commits.csv").astype(str)
    sha_of = dict(zip(bc.tr_job_id, bc.git_commit_id))
    pt = pd.read_csv(f"{D}/{proj}-patches.csv")
    files_of = pt.groupby("sha").name.apply(lambda s: [x for x in s if isinstance(x, str)]).to_dict()
    en = pd.read_csv(f"{D}/energy_runs.csv"); en = en[en.status == "ok"]
    E = en.groupby("test_class").energy_per_run_j.mean().clip(lower=None)
    T = en.groupby("test_class").time_per_run_s.mean()
    src = {}
    if os.path.exists(f"{D}/test_sources.tsv"):
        for line in open(f"{D}/test_sources.tsv", errors="ignore"):
            k, _, v = line.partition("\t"); src[k] = v
    return runs, sha_of, files_of, E, T, src

def energy_model(runs, E):
    """log E = a + b log(mean Travis duration per class), fitted on measured classes."""
    d = runs.groupby("testName").duration.mean()
    common = [c for c in E.index if c in d.index and E[c] > 0 and d[c] > 0]
    x = np.log(d[common].values); y = np.log(E[common].values)
    b, a = np.polyfit(x, y, 1); r2 = 1 - ((y - (a + b * x)) ** 2).sum() / ((y - y.mean()) ** 2).sum()
    floor = E[E > 0].min() / 2
    def f(c):
        if c in E.index and E[c] > 0: return float(E[c]), "measured"
        dur = d.get(c, np.nan)
        if dur and dur > 0: return float(math.exp(a + b * math.log(dur))), "imputed"
        return float(floor), "floor"
    return f, dict(n_fit=len(common), slope=b, r2=r2)

class Hist:
    def __init__(self): self.ew = collections.defaultdict(float); self.fails = collections.Counter(); self.runs = collections.Counter(); self.last = {}; self.n = 0
    def update(self, tests, failing):
        for t in tests:
            self.ew[t] = 0.3 * (t in failing) + 0.7 * self.ew[t]; self.runs[t] += 1
            if t in failing: self.fails[t] += 1; self.last[t] = self.n
        self.n += 1

class CoFail:
    """Association learned from the past: P(test fails | file changed)."""
    def __init__(self): self.chg = collections.Counter(); self.both = collections.Counter()
    def score(self, files, t): return max([(self.both[(f, t)] + 0.0) / (self.chg[f] + 1) for f in files] or [0.0])
    def update(self, files, failing):
        for f in files:
            self.chg[f] += 1
            for t in failing: self.both[(f, t)] += 1

def name_link(files, t):
    tn = t.rsplit(".", 1)[-1]
    for f in files:
        b = os.path.basename(f).rsplit(".", 1)[0]
        if not b: continue
        if b == tn: return 2.0                                   # the test file itself changed
        if len(b) > 3 and (tn.startswith(b) or b in tn): return 1.0
    return 0.0

def metrics(order, failing, cost):
    n = len(order); pos = {t: i for i, t in enumerate(order)}
    c = np.array([cost[t] for t in order]); cum = np.cumsum(c); tot = cum[-1]
    first = np.array(sorted(pos[t] for t in failing))
    m = len(first)
    apfd = 1 - (first + 1).sum() / (n * m) + 1 / (2 * n)
    tail = tot - np.concatenate([[0], cum[:-1]])
    apfdc = (tail[first] - 0.5 * c[first]).sum() / (tot * m)
    dc = cum[first]
    return dict(APFD=apfd, APFDc_E=apfdc, E_first=dc.min(), E_first_pct=100 * dc.min() / tot, E_suite=tot, det10=(dc <= .1 * tot).mean(),
                det25=(dc <= .25 * tot).mean(), det50=(dc <= .5 * tot).mean())

def greedy_order(tests, X, idx, E, rng, energy_aware, kappa=30):
    if X is None: o = tests[:]; rng.shuffle(o); return o
    ii = [idx[t] for t in tests]; V = X[ii]; n = len(ii); norms = np.linalg.norm(V, axis=1) + 1e-12
    first = rng.randrange(n); order = [first]; sel = np.zeros(n, bool); sel[first] = True; rep = V[first].copy()
    while len(order) < n:
        cand = np.where(~sel)[0]
        d = 1 - (V[cand] @ rep) / (norms[cand] * (np.linalg.norm(rep) + 1e-12))
        k = min(kappa, len(cand)); far = cand[np.argpartition(-d, k - 1)[:k]]
        pick = int(min(far, key=lambda j: E[tests[j]])) if energy_aware else int(rng.choice(list(far)))
        order.append(pick); sel[pick] = True; rep = (rep + V[pick]) / 2
    return [tests[j] for j in order]

def replay(D, proj, seed=0, warmup_frac=0.1, retrain_every=None, lam_list=tuple(round(0.1 * i, 1) for i in range(11)), measured_only=False, perturb_sd=0.0, perturb_seed=0):
    runs, sha_of, files_of, Emeas, Tmeas, src = load_project(D, proj)
    if measured_only: runs = runs[runs.testName.isin(set(Emeas[Emeas > 0].index))]
    Ef0, info = energy_model(runs, Emeas)
    if perturb_sd > 0:      # multiply each IMPUTED energy by a fixed log-normal factor (sensitivity analysis)
        prng_ = np.random.default_rng(perturb_seed); fac = {}
        def Ef(t):
            e, how = Ef0(t)
            if how != "measured":
                if t not in fac: fac[t] = float(np.exp(prng_.normal(0, perturb_sd)))
                e *= fac[t]
            return e, how
    else:
        Ef = Ef0
    jobs = list(dict.fromkeys(runs.sort_values(["travisJobId", "index"]).travisJobId))
    by_job = {j: g for j, g in runs.groupby("travisJobId")}
    allt = sorted(runs.testName.unique()); idx = {t: i for i, t in enumerate(allt)}
    X = TfidfVectorizer().fit_transform([src.get(t, re.sub(r"([a-z])([A-Z])", r"\1 \2", t.replace(".", " "))) for t in allt]).toarray()
    rng = random.Random(seed); H = Hist(); CF = CoFail(); Xs, ys = [], []; model = None
    DS, DN = collections.defaultdict(float), collections.Counter()
    retrain_every = retrain_every or max(25, len(jobs) // 40)
    train_log = []
    warm = int(len(jobs) * warmup_frac); rows = []; src_counts = collections.Counter()
    for k, j in enumerate(jobs):
        g = by_job[j].sort_values("index"); tests = list(dict.fromkeys(g.testName)); failing = set(g[g.fail].testName)
        files = files_of.get(sha_of.get(str(j), ""), [])
        E = {}; 
        for t in tests:
            E[t], how = Ef(t); src_counts[how] += 1
        # durations known BEFORE the job runs: mean of each test's earlier durations (v3 fix; v2 used
        # this job's own durations, which are only known after it ran)
        med_past = float(np.median([DS[t] / DN[t] for t in DN])) if DN else 1.0
        dur = {t: (DS[t] / DN[t] if DN[t] else med_past) + 1e-3 for t in tests}
        feats = np.array([[name_link(files, t), CF.score(files, t), H.ew[t], H.fails[t], H.fails[t] / max(H.runs[t], 1),
                           (H.n - H.last[t]) if t in H.last else 1e3, math.log(E[t]), math.log(dur[t])] for t in tests])
        if k >= warm and failing:
            t0 = time.perf_counter()
            p = (model.predict_proba(feats)[:, 1] if model is not None else
                 0.02 + feats[:, 0] + feats[:, 1] + feats[:, 2])
            pr = dict(zip(tests, np.clip(p, 1e-4, 1)))
            link = {t: f[0] + f[1] for t, f in zip(tests, feats)}
            O = {"Random": rng.sample(tests, len(tests)), "Original": tests,
                 "Shortest-first": sorted(tests, key=lambda t: dur[t]), "Cheapest-first": sorted(tests, key=lambda t: E[t]),
                 "History": sorted(tests, key=lambda t: (-H.ew[t], E[t])),
                 "Change-link": sorted(tests, key=lambda t: (-link[t], E[t])),
                 "Change-link-per-J": sorted(tests, key=lambda t: (-(link[t] + 1e-3) / E[t])),
                 "Change+History-per-J": sorted(tests, key=lambda t: (-(link[t] + H.ew[t] + 1e-3) / E[t])),
                 "GreedyE": greedy_order(tests, X, idx, E, rng, True), "GreedyR": greedy_order(tests, X, idx, E, rng, False)}
            for lam in lam_list:
                O[f"GreenRT-lam{lam}"] = sorted(tests, key=lambda t: (-pr[t] / E[t] ** lam, E[t]))
            t_pred = (time.perf_counter() - t0) / len(lam_list)
            for name, o in O.items():
                r = metrics(o, failing, E); r.update(project=proj, job=j, method=name, n_tests=len(tests), n_fail=len(failing), seed=seed, t_predict_s=t_pred)
                rows.append(r)
        Xs.append(feats); ys.append(np.array([t in failing for t in tests], int))
        H.update(tests, failing); CF.update(files, failing)
        for t, d_ in zip(g.testName, g.duration.fillna(0)): DS[t] += float(d_); DN[t] += 1
        if (k + 1) % retrain_every == 0 and k + 1 >= 50:
            y = np.concatenate(ys)
            if y.sum() >= 10:
                t1 = time.perf_counter()
                model = HistGradientBoostingClassifier(max_iter=150, learning_rate=0.08, class_weight="balanced", random_state=seed).fit(np.vstack(Xs), y)
                train_log.append((k + 1, len(y), time.perf_counter() - t1))
    info["train_log"] = train_log
    return pd.DataFrame(rows), info, src_counts

if __name__ == "__main__":
    D, proj = sys.argv[1], sys.argv[2]; mo = len(sys.argv) > 3 and sys.argv[3] == "measured"
    df, info, sc = replay(D, proj, measured_only=mo)
    tl = info.pop("train_log"); pd.DataFrame(tl, columns=["after_jobs", "rows", "fit_s"]).to_csv(f"{D}/train_log_{proj}{'_measured' if mo else ''}.csv", index=False)
    print(proj, "energy fit:", info, "energy source:", dict(sc), "failing jobs evaluated:", df.job.nunique())
    print(df.groupby("method")[["APFDc_E", "det10", "det25", "E_first", "APFD"]].mean().sort_values("APFDc_E", ascending=False).round(4).to_string())
    df["variant"] = "measured_only" if mo else "imputed"; df.to_csv(f"{D}/replay_{proj}{'_measured' if mo else ''}.csv", index=False)
