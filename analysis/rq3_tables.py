import pandas as pd, numpy as np
d=pd.read_csv('results/phaseB_v2/phaseB_v2_all.csv.gz')
M=['Change+History-per-J','GreenRT-lam1.0','GreenRT-lam0.5','Change-link-per-J','Change-link','History','Cheapest-first','GreenRT-lam0.0','GreedyE','Shortest-first','Random','GreedyR','Original']
rng=np.random.default_rng(1)
for v in ['imputed','measured_only']:
  x=d[(d.variant==v)&d.method.isin(M)]
  # per-method per-project per-job matrix
  out={}
  projs=sorted(x.proj.unique())
  boots={m:[] for m in M}
  piv={p:x[x.proj==p].pivot_table(index='job',columns='method',values=['APFDc_E','det10'],aggfunc='mean') for p in projs}
  for b in range(2000):
    acc={m:np.zeros(2) for m in M}
    for p in projs:
      P=piv[p]; idx=rng.integers(0,len(P),len(P)); s=P.iloc[idx].mean()
      for m in M: acc[m]+=np.array([s[('APFDc_E',m)],s[('det10',m)]])/len(projs)
    for m in M: boots[m].append(acc[m])
  print(v)
  for m in M:
    B=np.array(boots[m]); pt=np.mean([piv[p][('APFDc_E',m)].mean() for p in projs]); dt=np.mean([piv[p][('det10',m)].mean() for p in projs])
    ef=x[x.method==m].groupby('proj').E_first_pct.mean().mean(); ap=x[x.method==m].groupby('proj').APFD.mean().mean()
    print(f"{m:22s} {pt:.3f} [{np.percentile(B[:,0],2.5):.3f}, {np.percentile(B[:,0],97.5):.3f}] {dt*100:.1f} [{np.percentile(B[:,1],2.5)*100:.1f}, {np.percentile(B[:,1],97.5)*100:.1f}] Ef {ef:.1f} APFD {ap:.3f}")
  pp=x.groupby(['method','proj'])['APFDc_E'].mean().unstack().round(3).loc[M]; print(pp)
  # A12 CH vs GreenRT per project
  for p in projs:
    P=piv[p]; a=P[('APFDc_E','Change+History-per-J')]; g=P[('APFDc_E','GreenRT-lam1.0')]; c=P[('APFDc_E','Cheapest-first')];e=P[('APFDc_E','GreedyE')]
    def A(u,w): 
      u=u.values;w=w.values; return ((u[:,None]>w[None,:]).mean()+0.5*(u[:,None]==w[None,:]).mean())
    print(p, 'CH>GRT', round(A(a,g),3),'GRT>Cheap',round(A(g,c),3),'GRT>GreedyE',round(A(g,e),3), 'n',len(P))
