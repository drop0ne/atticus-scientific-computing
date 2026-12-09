"""Independent SciPy density/CDF and exact-generator checks on the completed native capture set."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess
import numpy as np
from scipy import linalg,stats

ap=argparse.ArgumentParser(); ap.add_argument('checkout',type=Path); ap.add_argument('captures',type=Path);ap.add_argument('out',type=Path)
args=ap.parse_args();root=args.checkout.resolve()
spec=json.loads((root/'trials/elliptical_conditioning_v1.json').read_bytes())
revision=subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],text=True).strip()
checks=[];samples={key:[] for key in spec['cases']}; receipts={};max_delta=0.;restores=0
for op,row in spec['operations'].items():
    data=(args.captures/(op+'.json')).read_bytes(); env=json.loads(data); r=env['result']
    assert env['status']=='PASS' and env['source']['revision']==revision and r['operation']==op
    c=spec['cases'][row['case']]; d=c['dimension']; w=c['consumed_per_row']; df=c['df']
    raw=np.vstack([np.reshape(x['source_uniforms']['values'],(48,w)) for x in r['chunks']]); y=np.vstack([np.reshape(x['samples']['values'],(48,d)) for x in r['chunks']])
    rng=np.random.Generator(np.random.Philox(key=0));rng.bit_generator.state=r['checkpoint']
    assert np.array_equal(rng.random((95,w)),raw[97:]);restores+=1
    z=stats.norm.ppf(raw[:,:d]); expected=z@linalg.cholesky(c['scatter'],lower=False)
    if df:
        chi=stats.expon.ppf(raw[:,d:d+3]).sum(axis=1)*2
        if df==7:chi+=stats.norm.ppf(raw[:,-1])**2
        expected/=np.sqrt(chi[:,None]/df)
    expected+=c['location']
    delta=float(np.max(np.abs(expected-y))); max_delta=max(max_delta,delta)
    assert np.allclose(expected,y,rtol=3e-12,atol=3e-12)
    receipts[op]=hashlib.sha256(data).hexdigest();samples[row['case']].append((row['shard_index'],y))
for name,parts in samples.items():
    c=spec['cases'][name];d=c['dimension'];df=c['df']; y=np.vstack([v for _,v in sorted(parts)])
    mu=np.array(c['location']); S=np.array(c['scatter']); z=(y-mu)/np.sqrt(np.diag(S));p=stats.t.cdf(z,df) if df else stats.norm.cdf(z)
    for i in range(d):
        gap=float(stats.kstest(p[:,i],stats.uniform.cdf).statistic)
        checks.append((name,f'dkw_{i}',gap,gap<=spec['family']['dkw_bound']))
    radial=np.einsum('ij,ji->i',y-mu,linalg.solve(S,(y-mu).T,assume_a='pos'))
    obs={'orthant':int(np.sum(np.all((y-mu)>0,axis=1))),'radial':int(np.sum(radial<=d))}
    for i in range(d):
        obs[f'tail_{i}']=int(np.count_nonzero(np.abs(z[:,i])>stats.norm.ppf(.975)))
        for j in range(i):obs[f'sign_{j}_{i}']=int(np.count_nonzero(z[:,i]*z[:,j]>0))
    for k,r in c['binomial_regions'].items():
        lo,hi=r['inclusive'];k0=obs[k];checks.append((name,k,k0,lo<=k0<=hi))
    cov=(y-mu).T@(y-mu)/len(y);means=np.mean(y,axis=0)
    for k,r in c['moments'].items():
        dims=[int(v) for v in k.split('_')[1:]]
        obs=float(cov[tuple(dims)] if len(dims)==2 else means[dims[0]])
        checks.append((name,k,obs,abs(obs-r['target'])<=r['halfwidth']))
assert len(checks)==64 and restores==32
res={'status':'PASS' if all(r[3] for r in checks) else 'FAIL_OR_INCONCLUSIVE','checks':checks,'shards':32,'rows':6144,
     'restores':restores,'max_scipy_transform_discrepancy':max_delta,'revision':revision,'sha256':receipts}
with args.out.open('x') as f:json.dump(res,f,indent=2)
print(res['status'],len(checks),max_delta,hashlib.sha256(args.out.read_bytes()).hexdigest())
