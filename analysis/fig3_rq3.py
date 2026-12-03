"""Figure 3: Det@10% per project on real failures (v3 replay), estimated and measured-only energies."""
import numpy as np, pandas as pd, matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
import sys
IN = sys.argv[1] if len(sys.argv) > 1 else "results/phaseB_v3/phaseB_v3_all.csv.gz"; OUT = sys.argv[2] if len(sys.argv) > 2 else "figures/Fig3_real_failures_by_project.png"
plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False})
b = pd.read_csv(IN); b["proj"] = b.project.str.split("@").str[1]
projs = ["jOOQ", "jade4j", "wicket-bootstrap", "jsprit", "jcabi-github"]
meth = [("Change+History-per-J", "#1f5fae", 1), ("GreenRT-lam1.0", "#6f9bd1", 1), ("Cheapest-first", "#8c8c8c", .7), ("GreedyE", "#b2453c", .9)]
lab = {"GreenRT-lam1.0": "GreenRT (λ = 1)"}
fig, axs = plt.subplots(1, 2, figsize=(10, 3.2), sharey=True)
for ax, v, title in [(axs[0], "imputed", "Estimated energies (1,074 failing builds)"), (axs[1], "measured_only", "Measured energies only (376 failing builds)")]:
    t = b[b.variant == v].pivot_table(index="proj", columns="method", values="det10").loc[projs]; xs = np.arange(len(projs))
    for i, (k, c, a) in enumerate(meth): ax.bar(xs + (i - 1.5) * .2, 100 * t[k], .2, color=c, alpha=a, label=lab.get(k, k))
    ax.set_xticks(xs); ax.set_xticklabels(projs, fontsize=8); ax.set_ylim(0, 100); ax.set_title(title, fontsize=9, loc="left")
axs[0].set_ylabel("Failures found within 10%\nof suite energy (%)"); axs[0].legend(frameon=False, fontsize=7.5, ncol=2, loc="upper left")
fig.tight_layout(); fig.savefig(OUT, dpi=200)
