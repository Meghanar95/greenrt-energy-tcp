"""Figures 1-3 of the paper. Usage: GREENRT_WORK=work python analysis/make_figures.py"""
import os, sys, numpy as np, pandas as pd, matplotlib
matplotlib.use("Agg"); import matplotlib.pyplot as plt
sys.path.insert(0, os.path.dirname(__file__)); import stats_phaseA as S
plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False})
GREY, BLUE, RED = "#8c8c8c", "#1f5fae", "#b2453c"; os.makedirs("figures", exist_ok=True)
J = pd.read_csv("results/phaseC/phaseC_joined.csv", index_col=0)
fig, ax = plt.subplots(figsize=(6.3, 3.4)); ax.scatter(J.energy, J.E, s=12, c=BLUE, alpha=.75, edgecolor="none")
ax.set_xscale("log"); ax.set_yscale("log"); ax.set_xlabel("Warm-JVM energy of one test execution (J, log scale)")
ax.set_ylabel("Build-tool reading per test (J, log scale)")
ax.set_title("Test energies span seven orders of magnitude; build-tool readings vary only 3-fold\n(Maven, 186 test classes; Spearman ρ = 0.50)", fontsize=9, loc="left")
ax.axhline(J.E.median(), color=GREY, lw=.8, ls="--"); fig.tight_layout(); fig.savefig("figures/Fig1_measurement_protocols.png", dpi=300)
d = S.load(); x = d[d.cond.str.startswith("stale")].copy(); x["s"] = x.cond.str[5:].astype(float)
m = {"GreenRT-noRedundancy": ("GreenRT (λ = 1)", BLUE, "-"), "AddCov-per-J": ("AddCov-per-J", GREY, "--"), "GreedyE": ("GreedyE", RED, ":")}
fig, axs = plt.subplots(1, 2, figsize=(6.6, 2.8))
for k, (lab, c, ls) in m.items():
    t = x[x.method == k].groupby("s")[["det@10", "E_first"]].mean()
    axs[0].plot(t.index, 100 * t["det@10"], ls, color=c, marker="o", ms=3, label=lab); axs[1].plot(t.index, t["E_first"], ls, color=c, marker="o", ms=3)
axs[0].set_ylabel("Faults found within 10%\nof suite energy (%)"); axs[1].set_ylabel("Energy to first failure (J)")
for a in axs: a.set_xlabel("Coverage staleness s")
axs[0].set_ylim(0, 100); axs[1].set_ylim(0, None); axs[0].legend(frameon=False, fontsize=7.5, loc="lower left")
fig.tight_layout(); fig.savefig("figures/Fig2_staleness_sensitivity.png", dpi=300)
# Figure 3 is produced by analysis/fig3_rq3.py (final v3 replay); Figure 4 by analysis/fig4_lambda.py.
