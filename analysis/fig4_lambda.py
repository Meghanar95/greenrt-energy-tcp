"""Figure 4: APFD vs APFD-E for GreenRT over the lambda grid.
Left: Maven simulation, realistic condition (mean over all scored builds of 10 runs).
Right: RTPTorrent, macro-average over five projects (estimated energies)."""
import pandas as pd, matplotlib.pyplot as plt
BLUE, GREY = "#2060b0", "#8a8a8a"
a = pd.read_csv("results/phaseA3/phaseA3_all.csv.gz"); a = a[a.cond == "realistic"]
sim = a.groupby("method")[["APFD", "APFDc_E"]].mean()
sim.loc["GreenRT-lam1.0"] = sim.loc["GreenRT"]
d = pd.read_csv("results/phaseB_v3/phaseB_v3_all.csv.gz"); d = d[d.variant == "imputed"]
real = d.groupby(["method", "project"])[["APFD", "APFDc_E"]].mean().groupby("method").mean()
lams = [round(0.1 * i, 1) for i in range(11)]
fig, axs = plt.subplots(1, 2, figsize=(10, 4.2))
for ax, tab, refs, title in [
    (axs[0], sim, ["AddCov-per-J", "GreedyE"], "Maven, mutation faults (realistic, 10 runs)"),
    (axs[1], real, ["Change+History-per-J", "GreedyE"], "Five RTPTorrent projects, real failures (macro-average)")]:
    pts = tab.loc[[f"GreenRT-lam{l}" for l in lams]]
    ax.plot(pts.APFD, pts.APFDc_E, "-o", color=BLUE, ms=4, lw=2)
    for l in (0.0, 0.3, 0.5, 1.0):
        r = tab.loc[f"GreenRT-lam{l}"]
        ax.annotate(f"λ={l:g}", (r.APFD, r.APFDc_E), textcoords="offset points",
                    xytext=(6, 2) if l == 0.3 else (4, -12 if l == 1.0 else 6), color=BLUE, fontsize=9)
    for m in refs:
        r = tab.loc[m]; ax.plot(r.APFD, r.APFDc_E, "s", color=GREY, ms=7)
        ax.annotate(m, (r.APFD, r.APFDc_E), textcoords="offset points", xytext=(-90, -14) if m == "AddCov-per-J" else (6, 4), color=GREY, fontsize=9)
    ax.set_title(title, fontsize=10, loc="left")
    ax.set_xlabel("APFD (faults per test)"); ax.set_ylabel("APFD-E (faults per joule)")
    ax.spines[["top", "right"]].set_visible(False)
fig.suptitle("The energy weight λ trades faults found per test for faults found per joule", x=0.02, ha="left", fontsize=11)
fig.tight_layout(); fig.savefig("figures/Fig4_lambda_tradeoff.png", dpi=200)
print(real.loc[["GreenRT-lam0.0","GreenRT-lam1.0","GreedyE","Change+History-per-J"]])
