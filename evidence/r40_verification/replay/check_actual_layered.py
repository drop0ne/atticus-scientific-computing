"""Independently replay and falsify captured layered results; never invoke a solver."""
from pathlib import Path
import argparse
import copy
import hashlib
import json
import math
import sys


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('producer',type=Path);p.add_argument('science',type=Path);p.add_argument('output',type=Path)
    args=p.parse_args()
    sys.path.insert(0,str(args.producer.resolve()))
    from tools.verify_layered_thermal import verify,verify_study,check_cancel_sample
    from asc.numerical_arrays import binding
    from trials.layered_elliptical_operations import LAYERED_OPERATIONS
    def digest(data):return hashlib.sha256(data).hexdigest()
    def read(path):return json.loads(path.read_bytes())
    def demand(ok,msg):
        if not ok:raise ValueError(msg)
    def reject(label,fn,refusals):
        try:fn()
        except ValueError as exc:refusals[label]=str(exc);return
        raise ValueError('accepted altered original: '+label)
    paths={op:args.science/(op+'.json') for op in (*LAYERED_OPERATIONS,'layered_controls')}
    rows={op:read(path) for op,path in paths.items()}; ids={r['source']['revision'] for r in rows.values()}
    demand(len(ids)==1 and all(r['operation']==name and r['status']=='PASS' for name,r in rows.items()),'producer identity')
    results={op:rows[op]['result'] for op in LAYERED_OPERATIONS};study=verify_study(results)
    fixture=read(args.producer/'trials/layered_transient_v1.json');numeric={};refusals={}
    for op,descriptor in fixture['operations'].items():
        out=results[op];mesh=descriptor['geometry']['faces_m'];regions=descriptor['regions'];A=descriptor['geometry']['area_m2']
        x=[(l+h)/2 for l,h in zip(mesh,mesh[1:])];base=293.15;gamma=.006;amp=5.
        RA=math.fsum((r['right_m']-r['left_m'])/r['k_W_m_K'] for r in regions)
        s=[math.fsum(max(0.,min(xx,r['right_m'])-r['left_m'])/r['k_W_m_K'] for r in regions)/RA for xx in x]
        ini=[base+20*b+amp*math.sin(math.pi*b) for b in s]
        maxini=max(abs(a-b) for a,b in zip(ini,out['temperature']['values'][:len(x)],strict=True))
        demand(maxini<=fixture['limits']['initial_K'],'manufactured initial state')
        # Evaluate every cell's physical source at every step, with an independent straight sum
        # (not the modal/geometric oracle, candidate's accumulator or an inferred region sum).
        coeff=[]
        for i,(b,xx) in enumerate(zip(s,x,strict=True)):
            region=next(r for r in regions if r['left_m']<xx<r['right_m'])
            strength=(math.pi**2/(region['k_W_m_K']*RA**2)-gamma*region['C_J_m3_K'])*amp*math.sin(math.pi*b)
            coeff.append(strength*A*(mesh[i+1]-mesh[i]))
        dt=out['dt_s'];steps=out['completed_steps'];mean=[]
        for start,end in ((0,steps//2),(steps//2,steps)):
            weight=dt*math.fsum((math.exp(-gamma*k*dt)+math.exp(-gamma*(k+1)*dt))/2 for k in range(start,end))
            mean.extend(coef*weight for coef in coeff)
        maxq=max(abs(a-b) for a,b in zip(mean,out['interval_source_heat']['values'],strict=True))
        demand(maxq<=fixture['limits']['heat_J'],'independent actual source integral')
        numeric[op]={'cells':len(x),'observed_initial_error_K':maxini,'observed_source_integral_error_J':maxq}
    op='layered_space_3';r=results[op]
    for key,step in [('temperature',.01),('interval_mean_temperature',.01),('interval_source_heat',1.),
                     ('face_power',.3),('cumulative_face_heat',1.),('interface_temperature',.01),
                     ('material_energy',1.),('cumulative_source_heat',1.),('faces',.001),('centers',.001)]:
        changed=copy.deepcopy(r);v=changed[key]['values'];q=len(v)//2;v[q]+=step;v[q+1]-=step
        if key=='temperature':changed['temperature_sha256']=binding(changed['temperature'])
        reject('compensating_'+key,lambda:verify(changed,op),refusals)
    for key,val in [('dt_s',0.125),('completed_steps',True),('fixture_sha256','0'*64),
                    ('descriptor_sha256','0'*64),('scope','PRODUCTION')]:
        reject('changed_'+key,lambda:verify({**r,key:val},op),refusals)
    no_control=dict(results);del no_control['layered_equal_alpha']
    reject('missing_equal_alpha',lambda:verify_study(no_control),refusals)
    swapped=dict(results);swapped['layered_time_1'],swapped['layered_time_2']=swapped['layered_time_2'],swapped['layered_time_1']
    reject('swapped_refinement_receipts',lambda:verify_study(swapped),refusals)
    def walk(value):
        if isinstance(value,dict):
            if value.get('schema')=='ASC-LAYERED-STEP-1':return value
            for child in value.values():
                found=walk(child)
                if found:return found
        elif isinstance(value,list):
            for child in value:
                found=walk(child)
                if found:return found
    first=walk(rows['layered_controls']);demand(first is not None,'missing real first step')
    check_cancel_sample(first)
    for field,val in [('time_s',0.),('completed_steps',False),('operation','layered_space_2')]:
        reject('first_step_'+field,lambda:check_cancel_sample({**first,field:val}),refusals)
    for field in ('temperature','face_power'):
        obj=copy.deepcopy(first);obj[field]['values'].reverse()
        reject('reversed_first_step_'+field,lambda:check_cancel_sample(obj),refusals)
    report={'schema':'ASC-R40-INDEPENDENT-LAYERED-1','status':'PASS','producer_revision':ids.pop(),
            'source_envelopes_sha256':{op:digest(path.read_bytes()) for op,path in paths.items()},
            'independent_direct_source':numeric,'registered_study':study,'falsifications':refusals,
            'verified_cancel_observation':first,'execution_authenticity_on_replay':'UNKNOWN'}
    with args.output.open('x') as out:json.dump(report,out,sort_keys=True,indent=2,allow_nan=False);out.write('\n')
    print(len(numeric),'transients;',len(refusals),'altered cases rejected')


if __name__=='__main__':main()
