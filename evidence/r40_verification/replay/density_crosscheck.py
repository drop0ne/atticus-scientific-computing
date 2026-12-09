"""Verify the conditional density by dividing joint by marginal densities at the actual stored samples."""
from pathlib import Path
import argparse, hashlib, json
import numpy as np
from scipy.stats import multivariate_normal, multivariate_t, norm, t

def check(directory):
    R = np.array([[1., .5, -.25], [.5, 1., .25], [-.25, .25, 1.]])
    S = np.array([[.75, -.375], [-.375, .9375]])
    mu = np.array([1., .5])
    cases = {}
    for family in ('g_cond','t_cond'):
        differences = []
        original = {}
        for shard in range(8):
            op = f'elliptic_{family}_{shard}'
            path=directory/(op+'.json'); raw=path.read_bytes(); e=json.loads(raw)
            assert e['operation']==op and e['status']=='PASS'
            data = [np.array(c['samples']['values']).reshape(c['samples']['shape']) for c in e['result']['chunks']]
            y = np.concatenate(data)
            assert y.shape==(192,2)
            joint=np.column_stack((y[:,0],np.full(y.shape[0],2.),y[:,1]))
            if family=='g_cond':
                via_joint=multivariate_normal.logpdf(joint,cov=R)-norm.logpdf(2.)
                conditional=multivariate_normal.logpdf(y,mean=mu,cov=S)
            else:
                via_joint=multivariate_t.logpdf(joint,shape=R,df=6)-t.logpdf(2.,6)
                conditional=multivariate_t.logpdf(y,loc=mu,shape=10/7*S,df=7)
            differences.extend(np.abs(via_joint-conditional).tolist())
            original[op]=hashlib.sha256(raw).hexdigest()
        assert max(differences)<1e-11
        cases[family]={'points':len(differences),'max_abs_log_density_error':max(differences),'capture_sha256':original}
    return {'schema':'ASC-R40-CONDITIONAL-DENSITY-DIAGNOSTIC-1','method':'SciPy joint log-density minus observed-axis marginal log-density, compared with derived conditional log-density','scope':'SUPPLEMENTAL_IDENTITY_CHECK','cases':cases,'status':'PASS'}
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('directory',type=Path);parser.add_argument('output',type=Path);a=parser.parse_args()
    d=check(a.directory)
    with a.output.open('x') as f:json.dump(d,f,indent=2);f.write('\n')
    print({k:v['max_abs_log_density_error'] for k,v in d['cases'].items()})
