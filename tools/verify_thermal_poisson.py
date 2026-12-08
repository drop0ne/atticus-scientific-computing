"""Verify the second fixed thermal problem through independent integrated flux and resistance."""
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from asc.numerical_arrays import binding
from tools.verify_heat_rod import quantity, require

FIXTURE = ROOT/"trials/thermal_poisson_v1.json"
REGISTERED = "ef779008c307aaa77b62f3a91c64cfa3b45f71888ea5b705410b17c370236efd"


def _case(record, d, nx, ny):
    """Check each absolute cell T (K), source (W), face (W) and maximum energy residual (W)."""
    require(set(record) == {"cells_xy","x_centers","y_centers","temperature","temperature_sha256",
                            "cell_source","boundary_out_W","contact_left_to_right_W"}
            and binding(record["cells_xy"]) == binding([nx,ny]),"registered Poisson grid")
    shape, axes = [ny,nx],["y","x"]
    t = quantity(record,"temperature",shape,axes,"K")
    require(binding(record["temperature"]) == record["temperature_sha256"],"Poisson field hash")
    sources = quantity(record,"cell_source",shape,axes,"W")
    limits = d["limits"]
    geom = d["geometry"]
    lx, ly, cut, depth = (geom[key] for key in ("length_x_m","length_y_m","interface_x_m","thickness_m"))
    dx,dy = lx/nx, ly/ny
    x = quantity(record,"x_centers",[nx],["x"],"m")
    y = quantity(record,"y_centers",[ny],["y"],"m")
    require(all(abs(value-(i+0.5)*dx)<1e-14 for i,value in enumerate(x)) and
            all(abs(value-(j+0.5)*dy)<1e-14 for j,value in enumerate(y)), "Poisson coordinates")
    kl,kr = (m["conductivity_W_m_K"] for m in d["materials"])
    k = [kl if xi<cut else kr for xi in x]
    resistance = cut/kl+(lx-cut)/kr
    model = d["model"]
    a,b,excess = model["left_K"],model["right_K"],model["excess_K"]
    area = depth*dy
    # q is oriented right. dq/dx equals the volumetric heat source times area.
    cell_Q = [2*excess*area*dx/(ki*resistance**2) for ki in k]
    prefix = [math.fsum(cell_Q[:i]) for i in range(nx+1)]
    face_R = [dx/(2*k[0]*area),*(dx/(2*area)*(1/left+1/right) for left,right in zip(k,k[1:])),
              dx/(2*k[-1]*area)]
    q0 = (a-b-math.fsum(q*r for q,r in zip(prefix,face_R,strict=True)))/math.fsum(face_R)
    flow = [q0+s for s in prefix]
    discrete = [a-math.fsum(flow[j]*face_R[j] for j in range(i+1)) for i in range(nx)]
    cut_index = round(cut/dx)
    continuum_err = fully_err = residual_err = 0.0
    for index,temp in enumerate(t):
        j,i = divmod(index,nx)
        fraction = (min(x[i],cut)/kl + max(x[i]-cut,0)/kr)/resistance
        continuum = a+(b-a)*fraction+excess*fraction*(1-fraction)
        continuum_err = max(continuum_err,abs(temp-continuum))
        fully_err = max(fully_err,abs(temp-discrete[i]))
        require(abs(sources[index]-cell_Q[i])<=limits["source_error_W"],"Poisson source")
        west = (a if i==0 else t[index-1])-temp
        east = (b if i==nx-1 else t[index+1])-temp
        inbound = west/face_R[i]+east/face_R[i+1]
        if j:
            inbound += (t[index-nx]-temp)*k[i]*dx*depth/dy
        if j+1<ny:
            inbound += (t[index+nx]-temp)*k[i]*dx*depth/dy
        residual_err = max(residual_err,abs(inbound+sources[index]))
    require(fully_err <= limits["max_discrete_K"],"fully discrete Poisson field")
    require(residual_err <= limits["cell_residual_W"],"Poisson cell residual")
    sides = record["boundary_out_W"]
    expected = {"left":-ny*flow[0],"right":ny*flow[-1],"bottom":0.,"top":0.}
    require(set(sides) == set(expected) and all(type(sides[side]) is float and
            abs(sides[side]-value)<=limits["per_face_W"] for side,value in expected.items()),"signed Poisson faces")
    contact = record["contact_left_to_right_W"]
    require(type(contact) is float and abs(contact-ny*flow[cut_index])<=limits["per_face_W"],"Poisson contact")
    require(abs(math.fsum(sources)-math.fsum(sides.values())) <= 4*limits["per_face_W"],"Poisson total heat")
    return {"cells_xy":[nx,ny],"continuum_error_K":continuum_err,"discrete_error_K":fully_err,
            "max_cell_residual_W":residual_err,"total_source_W":math.fsum(sources),"left_out_W":sides["left"],
            "right_out_W":sides["right"],"contact_left_to_right_W":contact}


def verify(result):
    """Require complete fixed geometry, independent per-cell/face checks and measured x-refinement."""
    raw = FIXTURE.read_bytes()
    require(hashlib.sha256(raw).hexdigest()==REGISTERED,"registered Poisson source")
    d = json.loads(raw)
    require(type(result) is dict and set(result)=={"schema","status","empirical_validation","fixture",
            "fixture_sha256","descriptor_sha256","cases"} and result["schema"]=="ASC-S2-STEADY-POISSON-1"
            and result["status"]=="PASS" and result["empirical_validation"]=="NOT_RUN"
            and result["fixture_sha256"]==REGISTERED and result["descriptor_sha256"]==binding(d)
            and binding(result["fixture"])==binding(d),"Poisson fixture identity")
    require(type(result["cases"]) is list and len(result["cases"])==len(d["meshes"]),"Poisson study completeness")
    rows = [_case(row,d,*mesh) for row,mesh in zip(result["cases"],d["meshes"],strict=True)]
    errors = [row["continuum_error_K"] for row in rows]
    require(all(0 < e < b for e,b in zip(errors,d["limits"]["max_continuum_K"],strict=True)),"Poisson spatial errors")
    orders = [math.log2(a/b) for a,b in zip(errors,errors[1:])]
    lo,hi = d["limits"]["order"]
    require(all(lo <= value <= hi for value in orders),"Poisson refinement order")
    size = len(json.dumps(result,allow_nan=False,sort_keys=True,separators=(",",":")).encode("ascii"))
    require(size<=d["outputs"]["max_result_bytes"],"Poisson result ceiling")
    return {"status":"PASS","orders":orders,"cases":rows,"result_bytes":size,"empirical_validation":"NOT_RUN"}
