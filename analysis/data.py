"""Load the three inputs: per-test energy, PIT fault matrix, test source code."""
import csv, glob, os, re, statistics as st
import xml.etree.ElementTree as ET
from collections import defaultdict

def load_energy(path, metric="energy_per_run_j", time_metric="time_per_run_s"):
    """Mean energy (J) and time (s) per test class over valid repetitions."""
    e, t = defaultdict(list), defaultdict(list)
    mod = {}
    for r in csv.DictReader(open(path)):
        if r["status"] != "ok":
            continue
        e[r["test_class"]].append(float(r[metric]))
        t[r["test_class"]].append(float(r[time_metric]))
        mod[r["test_class"]] = r["module"]
    out = {}
    pos = [st.mean(v) for v in e.values() if st.mean(v) > 0]
    floor = min(pos) / 2 if pos else 1e-9     # tests whose energy is below measurement resolution
    for c in e:
        out[c] = dict(module=mod[c], energy=max(st.mean(e[c]), floor), time=st.mean(t[c]),
                      energy_sd=st.pstdev(e[c]) if len(e[c]) > 1 else float("nan"), n=len(e[c]))
    return out

_TEST_RE = re.compile(r"\(([\w.$]+)\)\s*$")

def test_class_of(name, known=None):
    """PIT JUnit4 test id -> test class. e.g. 'a.b.FooTest.testX(a.b.FooTest)' -> 'a.b.FooTest'."""
    name = name.strip()
    if known is not None and name in known:              # PIT sometimes reports just the class
        return name
    m = _TEST_RE.search(name)
    if m:
        return m.group(1).split("$")[0]
    m = re.search(r"\[class:([\w.$]+)\]", name)          # JUnit platform style, just in case
    if m:
        return m.group(1).split("$")[0]
    return name.rsplit(".", 1)[0].split("$")[0]

def load_pit(maven_dir, exclude_generated=True, main_sources=None, known_tests=None):
    """Return list of faults: dict(id, module, cls, method, line, mutator, status, killers, coverers)."""
    faults, fid = [], 0
    for f in sorted(glob.glob(f"{maven_dir}/**/target/pit-reports/mutations.xml", recursive=True)):
        module = os.path.relpath(f, maven_dir).split("/target/")[0]
        for m in ET.parse(f).getroot().iter("mutation"):
            g = lambda k: (m.findtext(k) or "").strip()
            cls, src = g("mutatedClass"), g("sourceFile")
            if exclude_generated:
                pkg = cls.rsplit(".", 1)[0].replace(".", "/")
                rel = f"{module}/src/main/java/{pkg}/{src}"
                if (rel not in main_sources) if main_sources is not None else \
                        (not os.path.exists(f"{maven_dir}/{rel}")):
                    continue                                     # generated code (Modello etc.)
            killers = {test_class_of(x, known_tests) for x in g("killingTests").split("|") if x.strip()}
            succ = {test_class_of(x, known_tests) for x in g("succeedingTests").split("|") if x.strip()}
            faults.append(dict(id=fid, module=module, cls=cls.split("$")[0], method=g("mutatedMethod"),
                               line=int(g("lineNumber") or 0), mutator=g("mutator").rsplit(".", 1)[-1],
                               status=m.get("status"), killers=killers, coverers=killers | succ))
            fid += 1
    return faults

def test_source(maven_dir, module, test_class):
    p = f"{maven_dir}/{module}/src/test/java/{test_class.replace('.', '/')}.java"
    return re.sub(r"\s+", " ", open(p, errors="ignore").read()) if os.path.exists(p) else ""
