"""Independent downstream probe: original captured observations -> ordinals -> scores -> synchronous events."""
import argparse,hashlib,json,sys,subprocess,math
from pathlib import Path
from scipy.stats import t

p=argparse.ArgumentParser();p.add_argument('checkout',type=Path);p.add_argument('caps',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
root=a.checkout.resolve();sys.path.insert(0,str(root))
from tools.elliptical_synthetic_bridge import evaluate
cap=(a.caps/'elliptic_t6_0.json').read_bytes();env=json.loads(cap)
assert env['source']['revision']==subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],text=True).strip()
r=env['result'];observed=evaluate(r); vals=r['chunks'][0]['samples']['values']; rows=[vals[i:i+3] for i in range(0,30,3)]
pits=t.cdf(rows,6)
item_rows=[];scores=[];initial=[]
for p0,p1,_ in pits[:2]:
    a1=int(p0*5)+1;b1=int(p1*9)+1
    item_rows.append([a1,6-a1,b1,10-b1]); scores.append([a1-3.,b1-5.]);initial.append(1 if a1>=3 else -1)
assert observed['items']==item_rows and [x['scores'] for x in observed['scores']]==scores and observed['initial']==initial
draws=pits[2:10,0]; s=initial.copy();events=[]
for tick,c in enumerate((0,1,0,-1)):
    p_a=(6+sum(s)+c)/10;p_b=(4+s[1]+c)/10
    s=[1 if draws[2*tick]<p_a else -1,1 if draws[2*tick+1]<p_b else -1]
    events.append(s.copy())
    if tick==1:assert observed['checkpoint']['state']==s
assert s==observed['final'] and [v['state'] for v in observed['events']]==[x for pair in events for x in pair]
res={'status':'PASS','source_envelope_sha256':hashlib.sha256(cap).hexdigest(),'revision':env['source']['revision'],
     'source_result_sha256':observed['shard_sha256'],'scoring_rows':[0,1],'draw_rows':list(range(2,10)),
     'items':item_rows,'scores':scores,'initial':initial,'four_synchronous_states':events,'restored_checkpoint':observed['checkpoint'],
     'maximum_pit_difference':max(abs(x-y) for x,y in zip(draws,observed['event_uniforms'])),'scope':'INVENTED_UNITS_ONLY'}
with a.output.open('x') as f:json.dump(res,f,indent=2)
print(res['status'],res['scores'],events,hashlib.sha256(a.output.read_bytes()).hexdigest())
