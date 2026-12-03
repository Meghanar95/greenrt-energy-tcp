#!/usr/bin/env python3
"""Summarise every RTPTorrent project so we can choose subjects (no pandas needed)."""
import csv, os, subprocess, sys, collections, statistics as st
R = os.path.expanduser("~/greenrt/rtptorrent/rtp-torrent")
commit_of = {}
with open(f"{R}/tr_all_built_commits.csv") as f:
    for r in csv.DictReader(f): commit_of[r["tr_job_id"]] = r["git_commit_id"]

def git(repo, *args):
    p = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)
    return p.returncode, p.stdout

rows = []
for proj in sorted(os.listdir(R)):
    main = f"{R}/{proj}/{proj}.csv"
    if not os.path.isfile(main): continue
    off = set()
    if os.path.exists(f"{R}/{proj}/{proj}-offenders.csv"):
        off = {l.strip() for l in open(f"{R}/{proj}/{proj}-offenders.csv")} - {"tr_job_id"}
    jobs = collections.defaultdict(lambda: [0, 0.0, 0])    # tests, duration, failing classes
    classes = set(); order = []
    with open(main, newline="") as f:
        for r in csv.DictReader(f):
            j = r["travisJobId"]
            if j in off: continue
            if j not in jobs: order.append(j)
            jobs[j][0] += 1
            try: jobs[j][1] += float(r["duration"] or 0)
            except ValueError: pass
            if int(r["failures"] or 0) + int(r["errors"] or 0) > 0: jobs[j][2] += 1
            classes.add(r["testName"])
    nj = len(jobs); fj = [v[2] for v in jobs.values() if v[2] > 0]
    last = order[-1] if order else ""
    sha = commit_of.get(last, "")
    repo = f"{R}/repo/{proj}"
    tool, javav = "?", "?"
    if sha and os.path.isdir(repo):
        if git(repo, "cat-file", "-e", f"{sha}:pom.xml")[0] == 0:
            tool = "maven"
            _, pom = git(repo, "show", f"{sha}:pom.xml")
            for key in ("<maven.compiler.source>", "<source>", "<java.version>", "<jdk.version>"):
                if key in pom:
                    javav = pom.split(key, 1)[1].split("<", 1)[0].strip(); break
        elif git(repo, "cat-file", "-e", f"{sha}:build.gradle")[0] == 0: tool = "gradle"
        elif git(repo, "cat-file", "-e", f"{sha}:BUCK")[0] == 0: tool = "buck"
        else: tool = "other/sha-missing"
    rows.append(dict(project=proj, jobs=nj, test_classes=len(classes),
                     classes_per_job=round(st.median([v[0] for v in jobs.values()]), 1) if jobs else 0,
                     failing_jobs=len(fj), failing_pct=round(100 * len(fj) / max(nj, 1), 1),
                     fail_classes_per_failing_job=round(st.mean(fj), 2) if fj else 0,
                     suite_seconds_median=round(st.median([v[1] for v in jobs.values()]), 1) if jobs else 0,
                     last_job=last, last_sha=sha[:12], tool=tool, java=javav))
    print(rows[-1], flush=True)

out = os.path.expanduser("~/greenrt/rtp_summary.csv")
with open(out, "w", newline="") as f:
    w = csv.DictWriter(f, rows[0].keys()); w.writeheader(); w.writerows(rows)
print("written", out)
