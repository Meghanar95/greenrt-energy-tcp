"""Sensitivity of RQ3 to energy-estimation error: each IMPUTED energy is multiplied by a fixed
log-normal factor whose spread matches the leave-one-out error of Table 8 (sd_ln = MAE_log10 / 0.798 * ln 10)."""
import os, sys, math, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import rtp_replay as R
MAE = {"jOOQ@jOOQ": 0.58, "neuland@jade4j": 0.51, "l0rdn1kk0n@wicket-bootstrap": 0.64, "jsprit@jsprit": 0.30, "jcabi@jcabi-github": 0.51}
proj, ps = sys.argv[1], int(sys.argv[2]); sd = MAE[proj] / math.sqrt(2 / math.pi) * math.log(10)
df, info, sc = R.replay(os.path.join(os.environ.get("GREENRT_RTP", "work/rtp"), f"D_{proj}"), proj, perturb_sd=sd, perturb_seed=ps,
                        lam_list=(0.0, 0.5, 1.0))
df["perturb_seed"] = ps; df["perturb_sd"] = sd
df.to_csv(os.path.join(os.environ.get("GREENRT_OUT", "results/phaseB_v3"), f"perturb_{proj}_{ps}.csv"), index=False); print(proj, ps, round(sd, 2), flush=True)
