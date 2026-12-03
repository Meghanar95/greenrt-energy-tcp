#!/usr/bin/env python3
"""Package what the replay needs for the 5 subjects: RTPTorrent tables, the job->commit map,
our energy measurements and the test sources at the measured commit. Output: ~/greenrt/rtp_pack.zip"""
import csv, os, subprocess, zipfile, glob
R = os.path.expanduser("~/greenrt/rtptorrent/rtp-torrent"); S = os.path.expanduser("~/greenrt/rtpsubjects")
OUT = os.path.expanduser("~/greenrt/rtp_pack.zip")
P = ["jOOQ@jOOQ", "neuland@jade4j", "l0rdn1kk0n@wicket-bootstrap", "jsprit@jsprit", "jcabi@jcabi-github"]
z = zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED)
jobs_all = {}
for p in P:
    for suf in ["", "-patches", "-offenders"]:
        f = f"{R}/{p}/{p}{suf}.csv"
        if os.path.exists(f): z.write(f, f"{p}/{p}{suf}.csv")
    with open(f"{R}/{p}/{p}.csv") as fh:
        jobs_all[p] = {r["travisJobId"] for r in csv.DictReader(fh)}
    print(p, "jobs", len(jobs_all[p]), flush=True)
    rows = []
    with open(f"{R}/tr_all_built_commits.csv") as fh:
        for r in csv.DictReader(fh):
            if r["tr_job_id"] in jobs_all[p]: rows.append(f'{r["tr_job_id"]},{r["git_commit_id"]}')
    z.writestr(f"{p}/built_commits.csv", "tr_job_id,git_commit_id\n" + "\n".join(rows) + "\n")
    d = p.replace("@", "__")
    e = os.path.expanduser(f"~/greenrt/rtp_energy/{d}/energy_runs.csv")
    if os.path.exists(e): z.write(e, f"{p}/energy_runs.csv")
    else: print("  WARNING no energy file for", p)
    lines = []
    for f in glob.glob(f"{S}/{d}/**/src/test/java/**/*.java", recursive=True):
        cls = f.split("/src/test/java/", 1)[1][:-5].replace("/", ".")
        txt = " ".join(open(f, errors="ignore").read().split())
        lines.append(f"{cls}\t{txt}")
    z.writestr(f"{p}/test_sources.tsv", "\n".join(lines) + "\n")
    print("  test sources", len(lines), flush=True)
z.close()
print("written", OUT, round(os.path.getsize(OUT) / 1e6, 1), "MB")
