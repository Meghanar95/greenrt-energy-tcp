"""Simulated CI history on one code base: each build changes a few production classes and
introduces faults (PIT mutants) in them. Standard mutation-based TCP set-up; seeded and logged."""
import random
from collections import defaultdict

def make_builds(faults, tests, n_builds=300, seed=0, max_changed=4, max_faults_per_cls=2):
    """tests: set of test classes kept in the study. Returns list of builds:
    dict(changed=set(classes), faults=[fault ids], failing=set(test classes))."""
    rng = random.Random(seed)
    detectable = [f for f in faults if f["killers"] & tests]
    by_cls = defaultdict(list)
    for f in detectable:
        by_cls[f["cls"]].append(f)
    classes = sorted(by_cls)
    # change frequency is skewed in real projects: a few classes change often (Zipf-like weights)
    weights = {c: 1.0 / (i + 1) ** 0.8 for i, c in enumerate(rng.sample(classes, len(classes)))}
    builds = []
    for _ in range(n_builds):
        k = rng.randint(1, max_changed)
        changed = set()
        while len(changed) < min(k, len(classes)):
            changed.add(rng.choices(classes, weights=[weights[c] for c in classes])[0])
        fl = []
        for c in changed:
            if rng.random() < 0.6:                       # not every change is faulty
                fl += rng.sample(by_cls[c], min(len(by_cls[c]), rng.randint(1, max_faults_per_cls)))
        failing = set().union(*[f["killers"] & tests for f in fl]) if fl else set()
        builds.append(dict(changed=changed, faults=[f["id"] for f in fl], failing=failing))
    return builds
