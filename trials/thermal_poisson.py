"""Fixed steady piecewise-Poisson benchmark, using the registered thermal descriptor."""
import hashlib
import json
from pathlib import Path

from asc.numerical_arrays import binding, quantity_array
from asc.spatial_mesh import RectangularMesh
from asc.thermal_descriptor import validate
from trials.thermal_interface import face_conductance, solve_steady

FIXTURE = Path(__file__).with_name("thermal_poisson_v1.json")
REGISTERED = "ef779008c307aaa77b62f3a91c64cfa3b45f71888ea5b705410b17c370236efd"


def run():
    """Load and solve the three fixed steady problems, returning their complete cell fields."""
    import numpy as np
    from tools.verify_thermal_poisson import verify

    raw = FIXTURE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != REGISTERED:
        raise ValueError("Poisson registration")
    d = json.loads(raw)
    descriptor_hash = validate(d)
    geom = d["geometry"]
    lx, ly, depth = geom["length_x_m"], geom["length_y_m"], geom["thickness_m"]
    cut = geom["interface_x_m"]
    left,right = (m["conductivity_W_m_K"] for m in d["materials"])
    model = d["model"]
    resistance = cut/left + (lx-cut)/right
    cases = []
    for nx,ny in d["meshes"]:
        mesh = RectangularMesh(lx,ly,nx,ny)
        x = (np.arange(nx)+0.5)*mesh.dx
        y = (np.arange(ny)+0.5)*mesh.dy
        cut_index = round(cut/mesh.dx)
        k = np.where(x<cut,left,right)
        source_W = np.tile(2*model["excess_K"]/(k*resistance**2) * depth*mesh.dx*mesh.dy,(ny,1))
        field = solve_steady(mesh,depth,k,source_W,model["left_K"],model["right_K"])
        area = depth*mesh.dy
        contact = face_conductance(area,mesh.dx/2,left,mesh.dx/2,right)
        outward = {"left":float(np.sum(field[:,0]-model["left_K"])*2*left*area/mesh.dx),
                   "right":float(np.sum(field[:,-1]-model["right_K"])*2*right*area/mesh.dx),
                   "bottom":0.0,"top":0.0}
        temperatures = quantity_array([ny,nx],["y","x"],field.ravel().tolist(),"K")
        cases.append({"cells_xy":[nx,ny],"x_centers":quantity_array([nx],["x"],x.tolist(),"m"),
                      "y_centers":quantity_array([ny],["y"],y.tolist(),"m"),
                      "temperature":temperatures,"temperature_sha256":binding(temperatures),
                      "cell_source":quantity_array([ny,nx],["y","x"],source_W.ravel().tolist(),"W"),
                      "boundary_out_W":outward,
                      "contact_left_to_right_W":float(np.sum(field[:,cut_index-1]-field[:,cut_index])*contact)})
    result = {"schema":"ASC-S2-STEADY-POISSON-1","status":"PASS","empirical_validation":"NOT_RUN",
              "fixture":d,"fixture_sha256":REGISTERED,"descriptor_sha256":descriptor_hash,"cases":cases}
    verify(result)
    return result
