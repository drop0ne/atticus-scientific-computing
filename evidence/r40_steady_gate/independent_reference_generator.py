"""Planning-only independent thermal reference. No project solver imports or candidate execution.
Mass-weighted symmetric modes with exact exponential forcing for the semi-discrete solution;
per-mode scalar trapezoids for fully discrete references, exact continuum in resistance-space.
"""
from functools import lru_cache
import hashlib,json,sys
from pathlib import Path
import mpmath as mp
mp.mp.dps=int(sys.argv[2]) if len(sys.argv)>2 else 50
F=mp.mpf
L=list(map(F,['.2','.3','.5']));A=F('.01');T0=F('293.15');gamma=F('.006')
LEFT=[F(0),F('.2'),F('.5')]
K={'main':[F(50),F(100),F(200)],'equal_alpha':[F(50),F(100),F(200)],'homogeneous':[F(100)]*3}
C={'main':[F('5e5'),F('1e6'),F('4e6')],'equal_alpha':[F('5e5'),F('1e6'),F('2e6')],'homogeneous':[F('1e6')]*3}
@lru_cache(None)
def modes(kind,n):
 k=K[kind];c=C[kind]
 x=[left+(i+F('.5'))*length/n for left,length in zip(LEFT,L) for i in range(n)]
 dx=[l/n for l in L for _ in range(n)]
 mat=[j for j in range(3) for _ in range(n)]
 # Resistance coordinate boundaries. This yields all discrete conductances directly
 # from distances in s and exact physical total R (including the boundary half-cells).
 total=sum(l/kk for l,kk in zip(L,k)); R=total/A
 s=[(sum(L[p]/k[p] for p in range(j))+(xx-LEFT[j])/k[j])/total for j,xx in zip(mat,x)]
 ext=[F(0),*s,F(1)]
 g=[1/(R*(hi-lo)) for lo,hi in zip(ext,ext[1:])]
 M=[c[j]*A*h for h,j in zip(dx,mat)]
 sqrt=[mp.sqrt(m) for m in M]
 h=mp.zeros(len(x))
 for i,m in enumerate(M):
  h[i,i]=(g[i]+g[i+1])/m
  if i+1<len(x):h[i,i+1]=h[i+1,i]=-g[i+1]/(sqrt[i]*sqrt[i+1])
 eig,V=mp.eigsy(h)
 steady=[T0+20*b for b in s]
 amp=[5*mp.sin(mp.pi*b) for b in s]
 force=[a*(mp.pi**2/(k[j]*total**2)-gamma*c[j])*A*d for j,a,d in zip(mat,amp,dx)]
 u0=V.T*mp.matrix([a*w for a,w in zip(amp,sqrt)])
 src=V.T*mp.matrix([p/w for p,w in zip(force,sqrt)])
 return locals()
def ref(kind,n,steps):
 d=modes(kind,n);eig=d['eig'];N=len(eig);dt=F(200)/steps;decay=mp.exp(-gamma*dt)
 r=[(1-z*dt/2)/(1+z*dt/2) for z in eig]
 fac=[dt*(1+decay)/(2+dt*z) for z in eig]
 def real(v):return [d['steady'][i]+t/d['sqrt'][i] for i,t in enumerate(d['V']*mp.matrix(v))]
 def at(m):
  t=dt*m;E=decay**m
  semi=real([mp.exp(-z*t)*d['u0'][i]+(t*E if z==gamma else (E-mp.exp(-z*t))/(z-gamma))*d['src'][i] for i,z in enumerate(eig)])
  coef=[r[i]**m*d['u0'][i]+fac[i]*d['src'][i]*(m*decay**(m-1) if decay==r[i] else (decay**m-r[i]**m)/(decay-r[i])) for i in range(N)]
  full=real(coef);cont=[b+E*a for a,b in zip(d['amp'],d['steady'])]
  ext=[T0,*full,T0+20]; P=[g*(a-b) for g,a,b in zip(d['g'],ext,ext[1:])]
  return {'full_K':full,'semi_K':semi,'continuum_K':cont,'all_face_power_W':P}
 def weighted(base,a,b):
  if base==1:return b-a
  return base**a*(1-base**(b-a))/(1-base)+(base**b-base**a)/2
 def interval(a,b):
  wd=weighted(decay,a,b)
  coef=[]
  for i,z in enumerate(eig):
   wr=weighted(r[i],a,b)
   if decay==r[i]: mixed=mp.diff(lambda x:weighted(x,a,b),decay)
   else: mixed=(wd-wr)/(decay-r[i])
   coef.append((d['u0'][i]*wr+fac[i]*d['src'][i]*mixed)/(b-a))
  mean=real(coef);ext=[T0,*mean,T0+20]
  return {'mean_temperature_K':mean,'source_heat_J':[f*dt*wd for f in d['force']],
          'face_heat_J':[dt*(b-a)*g*(left-right) for g,left,right in zip(d['g'],ext,ext[1:])]}
 intervals=[interval(0,steps//2),interval(steps//2,steps)]
 shots=[at(q) for q in (0,steps//2,steps)];first=at(1)
 ec=max(abs(a-b) for shot in shots for a,b in zip(shot['full_K'],shot['continuum_K']))
 et=max(abs(a-b) for shot in shots for a,b in zip(shot['full_K'],shot['semi_K']))
 return {'centers_m':d['x'],'mass_capacity_J_K':d['M'],'resistance_coordinate':d['s'],'conductances_W_K':d['g'],'dt_s':dt,'n_per_region':n,'steps':steps,
         'manufactured_source_W_t0':d['force'],'steady_K':d['steady'],'observations':shots,'intervals':intervals,'first_step':first,'continuum_error_K':ec,'semidiscrete_error_K':et}
def convert(x):
 if isinstance(x,mp.mpf):return float(x)
 if isinstance(x,dict):return {k:convert(v) for k,v in x.items()}
 if isinstance(x,(list,tuple)):return list(map(convert,x))
 return x
if __name__=='__main__':
 out=Path(sys.argv[1]); values={f'space_{i}':ref('main',n,512) for i,n in enumerate((2,4,8),1)}
 values.update({f'time_{i}':ref('main',8,n) for i,n in enumerate((8,16,32),1)})
 values.update({kind:ref(kind,4,512) for kind in ('homogeneous','equal_alpha')})
 full=convert(values);out.write_text(json.dumps(full,sort_keys=True,allow_nan=False,separators=(',',':'))+'\n')
 for name,d in values.items():print(name,float(d['continuum_error_K']),float(d['semidiscrete_error_K']))
 for study,key in [('space','continuum_error_K'),('time','semidiscrete_error_K')]:
  Q=[values[f'{study}_{i}'][key] for i in (1,2,3)]
  print(study,[float(mp.log(a/b,2)) for a,b in zip(Q,Q[1:])])
