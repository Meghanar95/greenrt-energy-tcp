import os, sys, pandas as pd
from multiprocessing import Pool
import run_phaseA as R, sim2
D=os.path.join(os.environ.get("GREENRT_WORK","work"),"phaseA_fresh"); os.makedirs(D,exist_ok=True)
def job(s):
    out=f"{D}/realistic_s{s}.csv"
    if os.path.exists(out): return
    P=R.build_problem(); rows=sim2.run(P,R.CONDS["realistic"],s,300,50)
    df=pd.DataFrame(rows); df["cond"]="realistic_fresh"; df.to_csv(out,index=False)
if __name__=="__main__":
    with Pool(2) as p: p.map(job, range(100,110))
