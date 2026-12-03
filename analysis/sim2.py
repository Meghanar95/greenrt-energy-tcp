"""Phase A evaluation: realistic CI simulation on measured Maven data (vectorised).

Realism knobs (all reported in the paper):
  staleness  s : share of test->class coverage links that are wrong in the coverage the methods
                 see (true links dropped with prob s; the same number of false links added)
  p_out        : prob. that a fault introduced by a change lands in a dependent (co-covered)
                 class instead of the changed class itself
  p_faulty     : prob. that a changed class actually introduces a fault (others are clean)
  flaky_frac   : share of tests that are flaky; each flaky test fails spuriously w.p. 0.1/build
Methods only ever see: observed coverage, changed classes, past (observed) failures, energy, time.
Metrics are computed on real faults only (flaky failures are not faults).
"""
import math, random
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.ensemble import HistGradientBoostingClassifier

# ============================================================== static problem
class Problem:
    def __init__(self, tests, energy, time, faults, sources):
        self.tests = list(tests); n = len(self.tests)
        ti = {t: i for i, t in enumerate(self.tests)}
        self.E = np.array([energy[t] for t in self.tests]); self.T = np.array([time[t] for t in self.tests])
        classes = sorted({f["cls"] for f in faults}); ci = {c: j for j, c in enumerate(classes)}
        self.classes = classes
        cov = np.zeros((n, len(classes)), bool)
        for f in faults:
            for t in f["coverers"]:
                if t in ti: cov[ti[t], ci[f["cls"]]] = True
        self.cov = cov                                            # true coverage (test x class)
        det = [f for f in faults if any(t in ti for t in f["killers"])]
        self.f_cls = np.array([ci[f["cls"]] for f in det])
        K = np.zeros((len(det), n), bool)
        for k, f in enumerate(det):
            for t in f["killers"]:
                if t in ti: K[k, ti[t]] = True
        self.K = K                                                # fault x test: test detects fault
        self.faults_of = [np.where(self.f_cls == j)[0] for j in range(len(classes))]
        self.fault_classes = np.array([j for j in range(len(classes)) if len(self.faults_of[j])])
        self.X = TfidfVectorizer().fit_transform([sources.get(t, "") for t in self.tests]).toarray()

# ============================================================== one simulated history
def observed_coverage(P, s, rng):
    cov = P.cov.copy()
    if s <= 0: return cov
    true = np.argwhere(cov)
    drop = true[rng.random(len(true)) < s]
    cov[drop[:, 0], drop[:, 1]] = False
    n_add = len(drop)
    rows = rng.integers(0, cov.shape[0], n_add); cols = rng.integers(0, cov.shape[1], n_add)
    cov[rows, cols] = True
    return cov

def make_history(P, n_builds, s, p_out, p_faulty, flaky_frac, seed, max_changed=4, p_rand=0.0):
    rng = np.random.default_rng(seed); prng = random.Random(seed)
    cov_obs = observed_coverage(P, s, rng)
    # dependency neighbours from TRUE co-coverage (where faults really propagate)
    co = (P.cov.T.astype(np.int32) @ P.cov.astype(np.int32)) > 0
    np.fill_diagonal(co, False)
    fc = list(P.fault_classes)
    order = prng.sample(fc, len(fc))
    w = np.array([1.0 / (order.index(c) + 1) ** 0.8 for c in fc]); w /= w.sum()
    n = len(P.tests)
    flaky = rng.random(n) < flaky_frac
    builds = []
    for _ in range(n_builds):
        k = int(rng.integers(1, max_changed + 1))
        changed = set(rng.choice(fc, size=min(k, len(fc)), replace=False, p=w).tolist())
        flist = []
        for c in changed:
            if rng.random() >= p_faulty: continue
            tgt = c
            if p_rand > 0 and rng.random() < p_rand:          # fault unrelated to the change
                cand = [j for j in fc if j not in changed]
                tgt = int(prng.choice(cand)) if cand else c
            elif rng.random() < p_out:
                nb = [j for j in np.where(co[c])[0] if len(P.faults_of[j]) and j not in changed]
                if nb: tgt = int(prng.choice(nb))
            fs = P.faults_of[tgt]
            flist += prng.sample(list(fs), min(len(fs), prng.randint(1, 2)))
        real = P.K[flist].any(0) if flist else np.zeros(n, bool)
        spurious = flaky & (rng.random(n) < 0.1)
        builds.append(dict(changed=np.array(sorted(changed)), faults=np.array(flist, int),
                           real_fail=real, obs_fail=real | spurious))
    return cov_obs, builds

# ============================================================== metrics (real faults only)
def metrics(P, order, faults, budgets=(0.1, 0.25, 0.5)):
    n = len(order); pos = np.empty(n, int); pos[order] = np.arange(n)
    Kf = P.K[faults]                                              # m x n
    first = np.where(Kf, pos[None, :], n).min(1)                  # position of first detecting test
    m = len(faults)
    apfd = 1 - (first + 1).sum() / (n * m) + 1 / (2 * n)
    cE = P.E[order]; cumE = np.cumsum(cE); tot = cumE[-1]
    # APFDc (Elbaum): sum over faults of (cost from TF_i to end - 0.5*cost(TF_i)) / (total * m)
    tail = tot - np.concatenate([[0], cumE[:-1]])                 # cost from position i to end
    apfdc = (tail[first] - 0.5 * cE[first]).sum() / (tot * m)
    det_cost = cumE[first]                                        # energy until each fault found
    r = dict(APFD=apfd, APFDc_E=apfdc, E_first=det_cost.min(), E_all=det_cost.max())
    for q in budgets:
        r[f"det@{int(q*100)}"] = (det_cost <= q * tot).mean()
    return r

# ============================================================== methods
def ewma_update(e, x, a=0.3): return a * x + (1 - a) * e

class State:
    """Observed history the methods may use (built from obs_fail only)."""
    def __init__(self, n, window=100):
        self.ewma = np.zeros(n); self.fails = np.zeros(n); self.nb = 0
        self.last = np.full(n, -1); self.prev = np.zeros(n); self.win = []; self.window = window
    def update(self, obs):
        o = obs.astype(float)
        self.ewma = ewma_update(self.ewma, o); self.fails += o
        self.last[obs] = self.nb; self.prev = o; self.nb += 1
        self.win.append(o); self.win = self.win[-self.window:]

def order_by(key, tiebreak):
    return np.lexsort((tiebreak, key))                            # ascending by key, then tiebreak

def additional_greedy(P, cov_obs, rel, cost):
    """Classic additional-coverage greedy on the classes relevant to this change, per unit cost.
    When nothing adds new relevant coverage, reset (standard) and continue; leftovers by cost."""
    n = len(P.tests); left = np.ones(n, bool); order = []
    C = cov_obs[:, rel] if len(rel) else np.zeros((n, 0), bool)
    uncovered = np.ones(C.shape[1], bool)
    while left.any():
        gain = (C[:, uncovered]).sum(1).astype(float)
        gain[~left] = -1
        if gain.max() <= 0:
            if uncovered.all() or C.shape[1] == 0 or not (C[left].any()):
                rest = np.where(left)[0]; order += list(rest[np.argsort(cost[rest])]); break
            uncovered[:] = True; continue
        i = int(np.argmax(np.where(left, gain / cost, -1)))
        order.append(i); left[i] = False; uncovered &= ~C[i]
    return np.array(order)

def greedy_tfidf(P, rng, energy_aware, kappa=30, mean_rep=False):
    X = P.X; n = X.shape[0]; norms = np.linalg.norm(X, axis=1) + 1e-12
    first = rng.randrange(n); order = [first]; sel = np.zeros(n, bool); sel[first] = True
    rep = X[first].copy(); acc = X[first].copy()
    while len(order) < n:
        cand = np.where(~sel)[0]
        d = 1 - (X[cand] @ rep) / (norms[cand] * (np.linalg.norm(rep) + 1e-12))
        k = min(kappa, len(cand)); far = cand[np.argpartition(-d, k - 1)[:k]]
        pick = int(far[np.argmin(P.E[far])]) if energy_aware else int(rng.choice(list(far)))
        order.append(pick); sel[pick] = True
        if mean_rep: acc += X[pick]; rep = acc / len(order)
        else: rep = (rep + X[pick]) / 2
    return np.array(order)

# ---------------------------------------------------------------- GreenRT v2
def features(P, cov_obs, nbr_obs, st, b):
    ch = b["changed"]
    nch = cov_obs[:, ch].sum(1) if len(ch) else np.zeros(len(P.tests))
    nb = nbr_obs[ch].any(0) if len(ch) else np.zeros(cov_obs.shape[1], bool)
    nnb = cov_obs[:, nb].sum(1)
    ncov = cov_obs.sum(1)
    age = np.where(st.last >= 0, st.nb - st.last, 1000)
    rate = st.fails / max(st.nb, 1)
    return {"ctx": np.c_[nch, nch / max(len(ch), 1), nch > 0, nnb, nnb > 0, ncov],
            "hist": np.c_[st.ewma, st.fails, rate, age, st.prev],
            "cost": np.c_[np.log(P.E), np.log(P.T)]}

class GreenRT:
    def __init__(self, P, use_ctx=True, use_hist=True, lam=1.0, redundancy=True,
                 every=25, min_builds=25, seed=0):
        self.P, self.uc, self.uh, self.lam, self.red = P, use_ctx, use_hist, lam, redundancy
        self.every, self.min_b, self.seed = every, min_builds, seed
        self.Xs, self.ys, self.model, self.nb = [], [], None, 0
    def _x(self, F):
        parts = ([F["ctx"]] if self.uc else []) + ([F["hist"]] if self.uh else []) + [F["cost"]]
        return np.hstack(parts)
    def proba(self, F):
        if self.model is None:      # cold start: observed change coverage + recent failures
            s = (F["ctx"][:, 0] if self.uc else 0) + (F["hist"][:, 0] if self.uh else 0)
            return 0.02 + 0.9 * (s / (s.max() + 1e-9) if np.max(s) > 0 else s)
        return np.clip(self.model.predict_proba(self._x(F))[:, 1], 1e-4, 1)
    def order(self, F, cov_obs, rel):
        P = self.P; p = self.proba(F); cost = P.E ** self.lam
        if not self.red:
            return np.lexsort((P.E, -p / cost))
        # redundancy-aware: probability that a test still finds something new decays when tests
        # already chosen cover the same relevant classes (w_c = P(fault in c still undetected))
        n = len(P.tests); left = np.ones(n, bool); order = []
        C = cov_obs[:, rel] if len(rel) else np.zeros((n, 0), bool)
        w = np.ones(C.shape[1]); cnt = np.maximum(C.sum(1), 1)
        for _ in range(n):
            share = np.where(C.any(1), (C * w).sum(1) / cnt, 1.0)
            v = np.where(left, p * share / cost, -np.inf)
            i = int(np.argmax(v)); order.append(i); left[i] = False
            w = w * np.where(C[i], 1 - p[i], 1.0)
        return np.array(order)
    def learn(self, F, b):
        self.Xs.append(self._x(F)); self.ys.append(b["obs_fail"].astype(int)); self.nb += 1
        if self.nb >= self.min_b and self.nb % self.every == 0:
            y = np.concatenate(self.ys)
            if y.sum() >= 10:
                self.model = HistGradientBoostingClassifier(max_iter=120, learning_rate=0.08,
                                                            class_weight="balanced", random_state=self.seed)
                self.model.fit(np.vstack(self.Xs), y)

# ============================================================== one run
def run(P, cond, seed, n_builds=300, warmup=50, lambdas=(0.0, 0.5, 1.0)):
    cov_obs, builds = make_history(P, n_builds, cond["s"], cond["p_out"], cond["p_faulty"],
                                   cond["flaky"], seed, p_rand=cond.get("p_rand", 0.0))
    lambdas = cond.get("lambdas", lambdas)
    nbr_obs = (cov_obs.T.astype(np.int32) @ cov_obs.astype(np.int32)) > 0   # co-coverage, observed
    n = len(P.tests); st = State(n); prng = random.Random(seed)
    # v2 (revision): the final GreenRT has no redundancy step; ablations and lambda variants derive from it
    L = {"GreenRT": GreenRT(P, redundancy=False, seed=seed),
         "GreenRT+R": GreenRT(P, redundancy=True, seed=seed),
         "GreenRT-noContext": GreenRT(P, use_ctx=False, redundancy=False, seed=seed),
         "GreenRT-noHistory": GreenRT(P, use_hist=False, redundancy=False, seed=seed)}
    lam_models = {f"GreenRT-lam{l}": l for l in lambdas if l != 1.0}  # share GreenRT's model
    pools = {"GreedyR": [greedy_tfidf(P, prng, False) for _ in range(30)],
             "GreedyE": [greedy_tfidf(P, prng, True) for _ in range(30)],
             "GreedyE-meanrep": [greedy_tfidf(P, prng, True, mean_rep=True) for _ in range(30)]}
    rows = []
    for i, b in enumerate(builds):
        F = features(P, cov_obs, nbr_obs, st, b)
        if i >= warmup and len(b["faults"]):
            ch = b["changed"]
            rel = np.where(nbr_obs[ch].any(0) | np.isin(np.arange(cov_obs.shape[1]), ch))[0] if len(ch) else ch
            rr = np.random.default_rng(seed * 7919 + i)
            orders = {
                "Random": rr.permutation(n), "Original": np.arange(n),
                "Shortest-first": np.argsort(P.T, kind="stable"),
                "Cheapest-first": np.argsort(P.E, kind="stable"),
                "History": order_by(-st.ewma, P.E),
                "COLEMAN": order_by(-(np.mean(st.win, 0) if st.win else np.zeros(n))
                                    - 0.5 * np.sqrt(2 * math.log(len(st.win) + 2) / (len(st.win) + 1)),
                                    rr.random(n)),
                "Change-coverage": order_by(-F["ctx"][:, 0], P.E),
                "AddCov-per-J": additional_greedy(P, cov_obs, ch, P.E),
                "AddCov-per-s": additional_greedy(P, cov_obs, ch, P.T),
                "AddCov-per-J+dep": additional_greedy(P, cov_obs, rel, P.E),
            }
            for k, pool in pools.items(): orders[k] = pool[i % len(pool)]
            for k, m in L.items(): orders[k] = m.order(F, cov_obs, rel)
            g = L["GreenRT"]
            for k, l in lam_models.items():
                lam0, g.lam = g.lam, l; orders[k] = g.order(F, cov_obs, rel); g.lam = lam0
            for k, o in orders.items():
                assert len(o) == n and len(set(o.tolist())) == n, k
                r = metrics(P, o, b["faults"]); r.update(method=k, build=i, seed=seed, n_faults=len(b["faults"]))
                rows.append(r)
        for m in L.values(): m.learn(F, b)
        st.update(b["obs_fail"])
    return rows
