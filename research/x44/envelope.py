"""Recheck resource bounds for the registered R44-L shapes without running a solver."""
from math import factorial
import json

def require(ok):
    if not ok:
        raise ValueError("resource proof")

def minor(n):
    # Strict power-of-two upper bounds, count binary digits in magnitudes.
    return 2099*n+(factorial(n)-1).bit_length()

def shape(n,k):
    r=n-k
    q=r+1
    u=lambda m: sum(i*i for i in range(1,m))
    # Bordered minors include any one RHS. Largest two pre-division terms
    # multiply order (n-1) minors. Every invalid pivot stops before use.
    elim=2*minor(n-1)+1
    sol=minor(k)
    back=2*sol+(k-1).bit_length()
    # M, N, h and substitution residuals have at most k+1 terms.
    field=2099+sol+k.bit_length()
    H=1074+sol
    scale=max(H+10,field)+1
    ideal_num=field+scale+10
    ideal_den=2*H+20
    # Include the unreduced numerator times D, quotient, denominator shift
    # and twice the remainder. Factor/word products have <=4196 bits.
    round_peak=max(ideal_num+1074,ideal_den+2046,4196+1074)
    bound=max(elim,back,round_peak,minor(n))
    # Meter ticks on the longest successful branch. Failure paths can
    # only shorten a stage. An unresolved overlap computes no rounded norm.
    updates=2*u(n)+3*u(r)+u(k)+k*(k-1)//2*q
    cov=lambda m: 11+13*m*m
    stages={
        "setup_decode_innovations":1+2*(n+n*n+k)+k,
        "elimination":5*updates,
        "substitute_and_residuals":q*(k*(k+2)+k*(2*k+2)),
        "parent_covariance":cov(n),
        "den_delta_means_schur":1+2*k+(r+r*r)*(2*k+2),
        "scale_targets":3+r*r+1,
        "stored_location_schur_scatter":8*(r+2*r*r)+4*r*r,
        "terminal_covariance":cov(r),
        "exact_fields":3*r+6*r*r+1+4*r*r,
        "delta_solves_ideal_round":3+3*k*q+1+9*r*r,
        "residual_diagnostics":5+53*q if n<=4 else 3*q
    }
    work=sum(stages.values())
    # A hex pair needs sign, 2 prefixes, 4 quotes, brackets and comma.
    # Denominators are positive. Include 16 bytes of pair punctuation.
    pair=lambda a,b: (a+3)//4+(b+3)//4+16
    size=(2*r*r*pair(ideal_num,ideal_den)
          +(r+r*r+1)*pair(field,H)+q*k*pair(sol,sol)
          +((1+2*q)*pair(4200,4200) if n<=4 else 0)+8192)
    require(bound<=29413 and work<=30000 and size<=524288)
    return dict(n=n,k=k,r=r,minor=minor(n),unreduced_elimination=elim,
                back=back,field=field,rounding=round_peak,bits=bound,
                ticks=work,by_stage=stages,diagnostic_bytes=size)

if __name__=="__main__":
    print(json.dumps([shape(n,k) for n,k in
          ((3,2),(4,2),(5,2),(5,3),(6,2),(6,3),(7,3),(7,4),(8,4))],
          sort_keys=True,separators=(",",":")))
