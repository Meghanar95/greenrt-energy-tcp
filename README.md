# Replication package: energy-aware regression test prioritization in CI

This package reproduces every number, table and figure of the paper
"An Empirical Study of Energy-Aware Regression Test Prioritization in Continuous Integration Using Per-Test Energy and Change–History Signals for Energy-Efficient Fault Detection"
(Meghana R and Piyush Kumar Pareek, NMIT / VTU), submitted to Empirical Software Engineering.

## Contents

| Folder | What it holds |
| --- | --- |
| `measurement/` | Energy measurement (`validation/`: additivity check of per-test energies, Section 3.5): warm-JVM protocol (`RepeatRunner.java`, `measure_energy.py`), build-tool protocol of prior work (`measure_greedye_style.py`), RTPTorrent build and measurement scripts |
| `analysis/` | Simulation of CI histories and all 19 techniques (`sim2.py`, `run_phaseA.py`, `fresh.py`), revision runs with corrected GreenRT variants, the fault-rate and unrelated-fault sweeps and the lambda grid (`phaseA3.py`, `phaseA2.py`), real-history replay with the lambda grid and overhead logging (`rtp_replay.py`), statistics (`stats_phaseA.py`, `rq3_tables.py`), RQ1 analysis (`phaseC.py`), figures (`make_figures.py`, `fig4_lambda.py`) |
| `analysis/superseded/` | Also `rtp_replay_v2.py`, which used each test's duration from the job being ranked (fixed in v3). |
| `analysis/superseded/` (v1) | First versions of `sim2.py` and `rtp_replay.py`. In `sim2_v1.py` the lambda and ablation variants were derived from GreenRT+R by mistake; the paper reports only corrected runs |
| `analysis/exploratory/` | First exploratory evaluation (superseded by `sim2.py`; kept for transparency) |
| `data/maven/` | Warm-JVM energy measurements (`energy_runs.csv`), build-tool measurements (`greedye_style_runs.csv`), PIT 1.25.7 full mutation matrices per module (`pit/`), list of hand-written source files (`main_sources.txt`) |
| `data/rtptorrent/` | Warm-JVM energy measurements and job-to-commit maps for jOOQ, jade4j, wicket-bootstrap, jsprit and jcabi-github |
| `results/` | Per-build results for every technique: `phaseA/` (RQ2, 70 runs), `phaseA_fresh/` (RQ2 confirmation, seeds 100-109), `phaseB/` (RQ3), `phaseC/` (RQ1), `phaseA2/` (sensitivity sweeps), `phaseA3/` (corrected realistic and fresh runs with lambda grid), `phaseB_v2/` (superseded RQ3 replay; estimation errors in `energy_estimation_error.csv`), `phaseB_v3/` (final RQ3/RQ4 results, block-bootstrap, selection, estimation-error and overhead analyses), `phaseD/` (cold-aware costs and unrelated-fault ablations), `validation/` (Section 3.5) |
| `figures/` | Figures 1-4 |

## Measurement set-up (as used in the paper)

- AMD Ryzen Threadripper PRO 5995WX, 125 GB RAM, Windows host with Ubuntu (WSL2).
- AMD uProf 6.0 (`AMDuProfCLI timechart --event power --interval 100`) on the Windows host; tests run in WSL2.
- OpenJDK 17 and Maven 3.9.12 for Apache Maven 3.9.9; OpenJDK 8 for the RTPTorrent subjects (`measurement/settings-http.xml` routes their old HTTP repositories to Maven Central over HTTPS).
- Each test class: >= 2 s idle, one warm-up run, a >= 5 s loop of repeated runs in one JVM, >= 2 s idle; three rounds in random order; energy per run = (mean loop power - mean idle power) x loop time / runs.

## Reproducing the analyses (no special hardware needed)

```bash
pip install numpy pandas scipy scikit-learn matplotlib
bash setup_work.sh /path/to/rtp-torrent        # RTPTorrent v1.1 from doi 10.5281/zenodo.4046180
export GREENRT_WORK=work OMP_NUM_THREADS=1
python analysis/run_phaseA.py --plan main --procs 2   # RQ2: 70 simulation runs -> work/phaseA
python analysis/fresh.py                              # RQ2 confirmation on seeds 100-109
python analysis/stats_phaseA.py realistic             # Table 5 and effect sizes
python analysis/phaseC.py                             # RQ1: Table 4, correlations
for p in jOOQ@jOOQ neuland@jade4j l0rdn1kk0n@wicket-bootstrap jsprit@jsprit jcabi@jcabi-github; do
  python analysis/rtp_replay.py work/D_$p $p            # RQ3 with estimated energy for unmeasured classes
  python analysis/rtp_replay.py work/D_$p $p measured   # RQ3, measured classes only
done
python analysis/phaseA3.py                            # corrected realistic + fresh runs, lambda grid
python analysis/phaseA2.py                            # p_f, unrelated-fault and lambda sweeps
python analysis/rq3_tables.py                         # Tables 12-13, per-project effect sizes
python analysis/make_figures.py && python analysis/fig4_lambda.py
```

Results are deterministic for a given seed. The provided `results/` folder holds the exact outputs used in the paper.

## Re-measuring energy (needs an AMD processor and uProf, or an adapted power reader)

See the header of `measurement/measure_energy.py`. Environment variables `GREENRT_PROJECT`, `GREENRT_OUT`,
`GREENRT_RUNNER_DIR` and `GREENRT_MVN_ARGS` select the project; `measurement/run_rtp_energy.sh` measures the five
RTPTorrent subjects. The script pauses while the machine is busy and resumes after interruptions.

## Mapping to the paper

| Paper item | Produced by |
| --- | --- |
| Table 2 | `data/*/energy_runs.csv`, `data/maven/greedye_style_runs.csv` |
| Table 8 | `results/phaseB_v2/energy_estimation_error.csv` |
| Table 9, Figure 1 | `analysis/phaseC.py`, `results/phaseC/phaseC_seed.txt` |
| Tables 10-11, Figure 2 | `analysis/phaseA3.py`, `analysis/phaseA2.py`, `analysis/run_phaseA.py`, `analysis/stats_phaseA.py` |
| Table 12 (cold-aware costs), unrelated-fault ablations | `analysis/phaseD.py`, `results/phaseD/` |
| Tables 13-14, Figure 3, selection and estimation-error analyses | `analysis/rtp_replay.py` (v3: durations from earlier jobs only), `analysis/perturb_rtp.py`, `analysis/rq3_v3.py`, `analysis/fig3_rq3.py`, `results/phaseB_v3/` |
| Table 15, Figure 4 | `results/phaseB_v3/` (`t_predict_s`, `train_log_*.csv`, `overhead.txt`), `analysis/fig4_lambda.py` |
| Wilcoxon/Holm tests (Section 6.2) | `results/phaseA3/phaseA3_wilcoxon.txt` |
| Table 3 (Section 3.5) | `measurement/validation/`, `results/validation/validation_runs.csv`, `analysis/validation.py` |

## Licences

Code: MIT (see `LICENSE`). Measurement data and results: CC BY 4.0. Apache Maven and the RTPTorrent subjects keep their own licences and are not redistributed here; PIT mutation matrices refer to Apache Maven 3.9.9 (Apache License 2.0).
