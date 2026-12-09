"""Reseal deliberately altered native results in memory and record independent refusals."""
import argparse,copy,hashlib,json,sys
import numpy as np
from scipy.special import ndtri
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('checkout',type=Path);p.add_argument('caps',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
sys.path.insert(0,str(a.checkout.resolve()))
from asc.numerical_arrays import binding
from tools.verify_elliptical_conditioning import verify,verify_study
from tools.elliptical_synthetic_bridge import evaluate
def read(op):return json.loads((a.caps/(op+'.json')).read_bytes())['result']
def reseal(r):
    raw=[]; out=[]
    for ch in r['chunks']:
        for name,dest in (('source_uniforms',raw),('samples',out)):
            v=ch[name]['values'];w=ch[name]['shape'][1]
            dest.extend(v[i:i+w] for i in range(0,len(v),w))
        ch['sha256']=binding({k:v for k,v in ch.items() if k!='sha256'})
    r['restart_suffix_sha256']=r['restored_suffix_sha256']=binding([raw[97:],out[97:]])
refused={}
def refuse(name,call):
    try:call()
    except ValueError as e:refused[name]=str(e)
    else:raise AssertionError(name)
for op in ('elliptic_t6_0','elliptic_t_cond_0'):
    orig=read(op); case=orig['case'];d=len(orig['location']); S=np.array(orig['scatter']); L=np.linalg.cholesky(S);df=orig['df']
    for change in ('wrong_scale','wrong_df','coordinate_permutation','sign_flip','independent_scales','lost_buffer','bad_covariance','bad_location','missing_chunk','key_alias','reordered_source','restored_digest','shared_scale_removed'):
        r=copy.deepcopy(orig);ch=r['chunks'][2]; raw=np.reshape(ch['source_uniforms']['values'],ch['source_uniforms']['shape']); xy=np.reshape(ch['samples']['values'],ch['samples']['shape']);loc=np.array(r['location']); centered=xy-loc
        if change=='wrong_scale':xy[:]=loc+centered*np.sqrt(7/10 if d==2 else 1.5)
        elif change=='wrong_df':xy[:]=loc+centered*np.sqrt((df-1)/df)
        elif change=='coordinate_permutation':xy[:]=xy[:,::-1]
        elif change=='sign_flip':xy[:,0]=2*loc[0]-xy[:,0]
        elif change=='independent_scales':
            chi=-2*np.log1p(-raw[:,d:d+3]).sum(axis=1)
            if df==7:chi+=ndtri(raw[:,-1])**2
            xy[:,1]=loc[1]+centered[:,1]*np.sqrt(chi/np.roll(chi,1))
        elif change=='shared_scale_removed':xy[:]=loc+ndtri(raw[:,:d])@L.T
        elif change=='lost_buffer':r['checkpoint']['buffer_pos']=4
        elif change=='bad_covariance':r['covariance']=r['scatter']
        elif change=='bad_location':r['location'][0]+=1.
        elif change=='missing_chunk':r['chunks'].pop()
        elif change=='key_alias':r['high_key']+=1
        elif change=='reordered_source':raw[[0,1]]=raw[[1,0]]; ch['source_uniforms']['values']=raw.flatten().tolist()
        ch['samples']['values']=xy.flatten().tolist();reseal(r)
        if change=='restored_digest':r['restored_suffix_sha256']='0'*64
        refuse(case+'_'+change,lambda: verify(r,op))
refuse('misbound_downstream',lambda: evaluate(read('elliptic_t6_1')))
refuse('truncated_family',lambda: verify_study({}))
out={'status':'PASS','refusals':refused}
with a.output.open('x') as f:json.dump(out,f,indent=2)
print(len(refused),hashlib.sha256(a.output.read_bytes()).hexdigest())
