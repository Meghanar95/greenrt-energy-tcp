"""Prioritisation methods. Every method gets the same per-build context and returns an order
over the same test set. Nothing a method sees comes from the current build's outcome."""
import heapq, math, random
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.ensemble import HistGradientBoostingClassifier

# --------------------------------------------------------------------------- shared context
class Context:
    def __init__(self, tests, energy, time, covers, sources):
        self.tests = list(tests)                     # fixed discovery order ("original")
        self.E, self.T = energy, time                # J and s per test class
        self.covers = covers                         # test -> set(production classes)
        self.X = TfidfVectorizer().fit_transform([sources.get(t, "") for t in self.tests])
        self.idx = {t: i for i, t in enumerate(self.tests)}
        self.hist = {t: [] for t in self.tests}      # per-build fail flags, oldest first

    def record(self, failing):
        for t in self.tests:
            self.hist[t].append(1 if t in failing else 0)

# --------------------------------------------------------------------------- simple baselines
def m_random(ctx, b, rng): o = ctx.tests[:]; rng.shuffle(o); return o
def m_original(ctx, b, rng): return ctx.tests[:]
def m_shortest(ctx, b, rng): return sorted(ctx.tests, key=lambda t: ctx.T[t])
def m_cheapest(ctx, b, rng): return sorted(ctx.tests, key=lambda t: ctx.E[t])

def ewma(h, a=0.3):
    s = 0.0
    for x in h: s = a * x + (1 - a) * s
    return s

def m_history(ctx, b, rng):
    """Recent-failure first (exponentially weighted), ties by cheapest energy."""
    return sorted(ctx.tests, key=lambda t: (-ewma(ctx.hist[t]), ctx.E[t]))

def m_change(ctx, b, rng):
    """Change-aware: tests covering more changed classes first, ties by energy."""
    return sorted(ctx.tests, key=lambda t: (-len(ctx.covers[t] & b["changed"]), ctx.E[t]))

# --------------------------------------------------------------------------- GREEDY_R / GREEDY_E
def _greedy(ctx, rng, kappa=30, energy_aware=False, mean_rep=False):
    """Port of Verdecchia et al.'s replication code (greedy.py). mean_rep=True uses the
    true average of selected vectors, as the paper text describes; False matches their code."""
    X = ctx.X; n = X.shape[0]
    dense = X.toarray()
    norms = np.linalg.norm(dense, axis=1) + 1e-12
    first = rng.randrange(n)
    order, sel = [first], {first}
    rep = dense[first].copy(); acc = dense[first].copy()
    while len(order) < n:
        cand = [i for i in range(n) if i not in sel]
        sims = dense[cand] @ rep / (norms[cand] * (np.linalg.norm(rep) + 1e-12))
        dist = 1 - sims
        k = min(kappa, len(cand))
        far = [cand[j] for j in np.argpartition(-dist, k - 1)[:k]]
        pick = min(far, key=lambda i: ctx.E[ctx.tests[i]]) if energy_aware else rng.choice(far)
        order.append(pick); sel.add(pick)
        if mean_rep:
            acc += dense[pick]; rep = acc / len(order)
        else:
            rep = (rep + dense[pick]) / 2
    return [ctx.tests[i] for i in order]

def m_greedyR(ctx, b, rng): return _greedy(ctx, rng, energy_aware=False)
def m_greedyE(ctx, b, rng): return _greedy(ctx, rng, energy_aware=True)
def m_greedyE_mean(ctx, b, rng): return _greedy(ctx, rng, energy_aware=True, mean_rep=True)

# --------------------------------------------------------------------------- COLEMAN-style bandit
class Coleman:
    """Simplified COLEMAN (Prado Lima & Vergilio): FRRMAB-like sliding-window bandit where each
    test is an arm; reward = 1 if the test failed. Order by UCB score."""
    def __init__(self, ctx, window=100, c=0.5):
        self.ctx, self.w, self.c = ctx, window, c
    def order(self, ctx, b, rng):
        n = len(ctx.hist[ctx.tests[0]])
        lo = max(0, n - self.w)
        def ucb(t):
            h = ctx.hist[t][lo:]
            mean = sum(h) / len(h) if h else 0.0
            return mean + self.c * math.sqrt(2 * math.log(max(n - lo, 1) + 1) / (len(h) + 1))
        return sorted(ctx.tests, key=lambda t: (-ucb(t), rng.random()))

# --------------------------------------------------------------------------- GreenRT
FEATS = ["n_cov_changed", "frac_cov_changed", "any_cov_changed", "ewma", "fails_total",
         "fail_rate", "age_last_fail", "last", "n_cov", "log_E", "log_T"]

def features(ctx, b, t):
    h = ctx.hist[t]; n = len(h)
    cc = len(ctx.covers[t] & b["changed"])
    last_fail = max((i for i, x in enumerate(h) if x), default=None)
    return [cc, cc / max(len(b["changed"]), 1), int(cc > 0), ewma(h), sum(h),
            sum(h) / n if n else 0.0, (n - last_fail) if last_fail is not None else 1e3,
            h[-1] if h else 0, len(ctx.covers[t]), math.log(ctx.E[t] + 1e-9), math.log(ctx.T[t] + 1e-9)]

class GreenRT:
    """Context-aware fault likelihood (gradient-boosted, retrained online on past builds) and an
    energy-aware decision rule: order by P(fail)/E (expected failures per joule)."""
    def __init__(self, ctx, use_context=True, use_history=True, use_energy=True,
                 retrain_every=10, min_builds=20, seed=0):
        self.ctx, self.uc, self.uh, self.ue = ctx, use_context, use_history, use_energy
        self.every, self.min_b, self.seed = retrain_every, min_builds, seed
        self.Xs, self.ys, self.model, self.n = [], [], None, 0
        keep = [i for i, f in enumerate(FEATS)
                if (use_context or f not in ("n_cov_changed", "frac_cov_changed", "any_cov_changed"))
                and (use_history or f not in ("ewma", "fails_total", "fail_rate", "age_last_fail", "last"))]
        self.keep = keep

    def _f(self, b, t): return [features(self.ctx, b, t)[i] for i in self.keep]

    def predict(self, b):
        ctx = self.ctx
        if self.model is None:       # cold start: change coverage, then history
            return {t: (len(ctx.covers[t] & b["changed"]) if self.uc else 0) + ewma(ctx.hist[t]) + 1e-3
                    for t in ctx.tests}
        X = np.array([self._f(b, t) for t in ctx.tests])
        p = self.model.predict_proba(X)[:, 1]
        return {t: max(pi, 1e-6) for t, pi in zip(ctx.tests, p)}

    def order(self, ctx, b, rng):
        p = self.predict(b)
        key = (lambda t: -p[t] / ctx.E[t]) if self.ue else (lambda t: -p[t])
        return sorted(ctx.tests, key=lambda t: (key(t), ctx.E[t]))

    def learn(self, b):
        """Called after the build, with its outcome (feedback loop)."""
        for t in self.ctx.tests:
            self.Xs.append(self._f(b, t)); self.ys.append(1 if t in b["failing"] else 0)
        self.n += 1
        if self.n >= self.min_b and self.n % self.every == 0 and sum(self.ys) > 5:
            self.model = HistGradientBoostingClassifier(max_iter=200, learning_rate=0.05,
                                                        class_weight="balanced",
                                                        random_state=self.seed)
            self.model.fit(np.array(self.Xs), np.array(self.ys))
