"""Scalar reference for the fixed two-material thermal interface studies."""
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from asc.numerical_arrays import binding
from tools.verify_heat_rod import quantity, require

FIXTURE = ROOT / "trials/thermal_interface_v1.json"
REFERENCE_K = 293.15
HEIGHT = 0.5
DEPTH = 0.025
ALPHA = 1.0e-4
GAMMA = 0.002
RATE = ALPHA * (math.pi / HEIGHT)**2


def _amplitudes(ny, steps):
    """Independent fully discrete forced modal recurrence and cumulative trapezoids in K s."""
    h = HEIGHT / ny
    dt = 200.0 / steps
    mesh_rate = 4 * ALPHA * (math.sin(math.pi/(2*ny))/h)**2
    half = dt * mesh_rate/2
    g = (1-half)/(1+half)
    drive = (RATE-GAMMA)*dt*0.5/(1+half)
    amplitudes, integral, source_integral = [4.0], [0.0], [0.0]
    for s in range(1, steps+1):
        previous = 4*math.exp(-GAMMA*(s-1)*dt)
        current = 4*math.exp(-GAMMA*s*dt)
        next_value = g*amplitudes[-1] + drive*(previous+current)
        integral.append(integral[-1] + dt*(amplitudes[-1] + next_value)/2)
        source_integral.append(source_integral[-1] + dt*(previous+current)/2)
        amplitudes.append(next_value)
    return mesh_rate, amplitudes, integral, source_integral


def _semidiscrete(mesh_rate, t):
    # Variation of constants. expm1 avoids subtracting nearby exponentials.
    delta = mesh_rate-GAMMA
    gain = -math.expm1(-delta*t)/delta if delta else t
    return 4*(math.exp(-mesh_rate*t) + (RATE-GAMMA)*math.exp(-GAMMA*t)*gain)


def _resistance(x, left, right):
    """Normalized piecewise-integrated thermal resistance of a one-metre, two-layer strip."""
    return (min(x, 0.5)/left + max(x-0.5, 0)/right)/(0.5/left + 0.5/right)


def check_cancel_sample(sample):
    """Verify the first advanced lower-left cell of the coarsest heterogeneous run."""
    require(type(sample) is list and len(sample) == 2 and type(sample[0]) is int and sample[0] == 1,
            "cancelled interface timestep")
    dt = 200.0/256
    _, amplitude, _, _ = _amplitudes(3, 256)
    wanted = REFERENCE_K + 15*_resistance(0.5/4, 50, 200)*(1+dt/1000) + amplitude[1]*math.cos(math.pi/6)
    require(type(sample[1]) is float and abs(sample[1]-wanted) < 5e-10, "cancelled interface cell")


def _faces(sample, nx, ny, left, right, slope):
    """Return all face powers oriented toward increasing x/y. Neumann powers in W at x ends."""
    dx, dy = 1/nx, HEIGHT/ny
    k = [left if i < nx//2 else right for i in range(nx)]
    # Full interface and boundary faces use physical half-cell distances. At the
    # two outer x-faces the Neumann datum prescribes the normal conductive power.
    resistance = 0.5/left + 0.5/right
    prescribed = -slope*DEPTH*dy/resistance
    xp = []
    for j in range(ny):
        row = [prescribed]
        for i in range(1, nx):
            conductance = DEPTH*dy / ((dx/2)/k[i-1] + (dx/2)/k[i])
            row.append(conductance*(sample[j*nx+i-1] - sample[j*nx+i]))
        xp.extend([*row, prescribed])
    yp = [0.0]*nx
    for j in range(1, ny):
        for i in range(nx):
            yp.append(k[i]*DEPTH*dx*(sample[(j-1)*nx+i] - sample[j*nx+i])/dy)
    yp.extend([0.0]*nx)
    return xp, yp


def _interface(sample, nx, ny, left, right):
    """One-sided independent linear extrapolants in K and axial flux densities in W/m²."""
    cut = nx//2
    trace, flux = [], []
    for j in range(ny):
        row = sample[j*nx:(j+1)*nx]
        ldiff = row[cut-1]-row[cut-2]
        rdiff = row[cut+1]-row[cut]
        trace.append((row[cut-1]+ldiff/2, row[cut]-rdiff/2))
        flux.append((-left*ldiff*nx,-right*rdiff*nx))
    return trace, flux

REGISTERED = "4070b98b1de108a5b85b8bded664b4d3da60a846366f8451c0d405d8c932063b"
RESULT_KEYS = {
    "schema", "status", "operation", "fixture_sha256", "fixture", "empirical_validation", "vertices",
    "x_centers", "y_centers", "dt_s", "completed_steps", "times", "temperature", "interval_mean_temperature",
    "interval_source_heat", "steady_temperature", "steady_left_out_W", "steady_right_out_W", "contact_temperature",
    "contact_power_left_to_right", "contact_heat_left_to_right", "boundary_power_out", "cumulative_heat_out",
    "material_energy", "cumulative_source_heat", "temperature_sha256", "contact_conductance_W_per_K"
}
SIDES = ("left", "right", "bottom", "top")
MATERIALS = ("left", "right")


def _close(value, wanted, limit, label):
    require(type(value) is float and abs(value-wanted) <= limit, label)


def _grid(result, nx, ny):
    mesh = result["vertices"]
    require(type(mesh) is dict and set(mesh) == {"intervals_xy","spacing_xy_m","x","y","boundaries"},
            "full vertex grid")
    require(binding(mesh["intervals_xy"]) == binding([nx,ny]) and
            binding(mesh["spacing_xy_m"]) == binding([1/nx,HEIGHT/ny]), "mesh dimensions")
    for axis, n, length in (("x",nx,1.0),("y",ny,HEIGHT)):
        vertices = quantity(mesh, axis, [n+1], [axis], "m")
        centers = quantity(result, axis+"_centers", [n], [axis], "m")
        require(max(abs(v-length*j/n) for j,v in enumerate(vertices)) < 1e-15, "vertices")
        require(max(abs(v-length*(j+0.5)/n) for j,v in enumerate(centers)) < 1e-15, "cell centers")
    faces = {side: [] for side in SIDES}
    for node in range((nx+1)*(ny+1)):
        j,i = divmod(node,nx+1)
        for key, selected in zip(SIDES,(i==0,i==nx,j==0,j==ny),strict=True):
            if selected:
                faces[key].append(node)
    normals = ((-1,0),(1,0),(0,-1),(0,1))
    expected = {key: {"unit_normal_xy": list(normal), "node_indices": faces[key]}
                for key,normal in zip(SIDES,normals,strict=True)}
    require(binding(mesh["boundaries"]) == binding(expected), "boundary identity or orientation")


def _traces(result, name, keys, unit):
    require(type(result[name]) is dict and set(result[name]) == set(keys), name + " identity")
    return {key:quantity(result[name],key,[3],["time"],unit) for key in keys}


def verify(result, operation=None):
    """Check all absolute fields, both cell inventories and the four faces of every finite volume."""
    raw = FIXTURE.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == REGISTERED, "interface registration")
    spec = json.loads(raw)
    require(type(result) is dict and set(result) == RESULT_KEYS, "interface result shape")
    op = result["operation"]
    require(type(op) is str and op in spec["operations"] and (operation is None or op == operation),
            "interface partition identity")
    require(result["schema"] == "ASC-S2-THERMAL-INTERFACE-RESULT-1" and result["status"] == "PASS"
            and result["empirical_validation"] == "NOT_RUN" and result["fixture_sha256"] == REGISTERED
            and binding(result["fixture"]) == binding(spec), "interface fixture or disposition")
    config = spec["operations"][op]
    limits = spec["limits"]
    nx,ny = config["cells_xy"]
    steps = config["steps"]
    times = spec["observation_times_s"]
    dt = times[-1]/steps
    require(type(result["completed_steps"]) is int and result["completed_steps"] == steps
            and type(result["dt_s"]) is float and result["dt_s"] == dt
            and quantity(result,"times",[3],["time"],"s") == times, "time grid")
    _grid(result,nx,ny)
    left,right = (50.0,50.0) if config.get("homogeneous") else (50.0,200.0)
    dx, dy = 1/nx, HEIGHT/ny
    resistance = 0.5/left + 0.5/right
    gface = DEPTH*dy/((dx/2)/left + (dx/2)/right)
    _close(result["contact_conductance_W_per_K"],gface,1e-12*gface,"contact series-resistance law")
    field = quantity(result,"temperature",[3,ny,nx],["time","y","x"],"K")
    require(binding(result["temperature"]) == result["temperature_sha256"],"temperature digest")
    means = quantity(result,"interval_mean_temperature",[2,ny,nx],["time","y","x"],"K")
    sources = quantity(result,"interval_source_heat",[2,ny,nx],["time","y","x"],"J")
    steady = quantity(result,"steady_temperature",[ny,nx],["y","x"],"K")
    contact_T = quantity(result,"contact_temperature",[3,ny],["time","y"],"K")
    contact_P = quantity(result,"contact_power_left_to_right",[3,ny],["time","y"],"W")
    contact_Q = quantity(result,"contact_heat_left_to_right",[3],["time"],"J")
    side_P = _traces(result,"boundary_power_out",SIDES,"W")
    side_Q = _traces(result,"cumulative_heat_out",SIDES,"J")
    energy = _traces(result,"material_energy",MATERIALS,"J")
    generated = _traces(result,"cumulative_source_heat",MATERIALS,"J")
    ratios = [_resistance((i+.5)*dx,left,right) for i in range(nx)]
    modes = [math.cos(math.pi*(j+.5)/ny) for j in range(ny)]
    capacity = [(left if i<nx//2 else right)/ALPHA*DEPTH*dx*dy for i in range(nx)]
    count = nx*ny
    _close(result["steady_left_out_W"],15*DEPTH*HEIGHT/resistance,limits["power_W"],"steady left resistance")
    _close(result["steady_right_out_W"],-15*DEPTH*HEIGHT/resistance,limits["power_W"],"steady right resistance")
    for index,v in enumerate(steady):
        _close(v, REFERENCE_K+15*ratios[index%nx],limits["steady_K"],"steady cell temperatures")
    mesh_rate, amplitudes, integrals, drive_integrals = _amplitudes(ny,steps)
    errors = [0.0]*3
    max_cell = max_material = max_total = max_jump_K = max_jump_W = 0.0
    field_energy_previous = None
    source_total = {key:0.0 for key in MATERIALS}
    for obs,t in enumerate(times):
        idx = round(t/dt)
        slope = 15*(1+t/1000)
        factors = (4*math.exp(-GAMMA*t),_semidiscrete(mesh_rate,t),amplitudes[idx])
        sample = field[obs*count:(obs+1)*count]
        for pos,temp in enumerate(sample):
            j,i = divmod(pos,nx)
            for which,amp in enumerate(factors):
                ref = REFERENCE_K+slope*ratios[i]+amp*modes[j]
                errors[which] = max(errors[which],abs(temp-ref))
        if obs == 0:
            require(errors[0] <= limits["initial_K"], "initial material field")
        traces, fluxes = _interface(sample,nx,ny,left,right)
        for j in range(ny):
            target = REFERENCE_K+slope*_resistance(0.5,left,right)+factors[2]*modes[j]
            _close(contact_T[obs*ny+j],target,limits["trace_K"],"contact temperature")
            for trace in traces[j]:
                _close(trace,target,limits["trace_K"],"one-sided contact temperature")
            max_jump_K = max(max_jump_K, abs(traces[j][0]-traces[j][1]))
            contact = -slope*DEPTH*dy/resistance
            _close(contact_P[obs*ny+j],contact,limits["power_W"],"contact power orientation")
            for flux in fluxes[j]:
                _close(flux*DEPTH*dy,contact,limits["power_W"],"one-sided normal flux")
            max_jump_W = max(max_jump_W,abs(fluxes[j][0]-fluxes[j][1])*DEPTH*dy)
        out_W = slope*DEPTH*HEIGHT/resistance
        out_J = 15*(t+t*t/2000)*DEPTH*HEIGHT/resistance
        for side,w,q in zip(SIDES,(out_W,-out_W,0.,0.),(out_J,-out_J,0.,0.),strict=True):
            _close(side_P[side][obs],w,limits["power_W"],side+" signed power")
            _close(side_Q[side][obs],q,limits["heat_J"],side+" signed integrated heat")
        _close(contact_Q[obs],-out_J,limits["heat_J"],"oriented contact integral")
        field_energy = {}
        for key,columns in zip(MATERIALS,(range(nx//2),range(nx//2,nx)),strict=True):
            field_energy[key] = math.fsum(capacity[i]*(sample[j*nx+i]-REFERENCE_K) for j in range(ny) for i in columns)
            _close(energy[key][obs],field_energy[key],limits["material_balance_J"],key+" field inventory")
        if obs:
            start = (obs-1)*count
            avg = means[start:start+count]
            deposited = sources[start:start+count]
            duration = t-times[obs-1]
            old = round(times[obs-1]/dt)
            slope_avg = 15*(1+(t+times[obs-1])/2000)
            amp_avg = (integrals[idx]-integrals[old])/duration
            xflow,yflow = _faces(avg,nx,ny,left,right,slope_avg)
            for pos,mean in enumerate(avg):
                j,i = divmod(pos,nx)
                _close(mean,REFERENCE_K+slope_avg*ratios[i]+amp_avg*modes[j],limits["discrete_temperature_K"],
                       "time-integrated temperature")
                expected_J = capacity[i]*(duration*15*ratios[i]/1000 +
                        (RATE-GAMMA)*modes[j]*(drive_integrals[idx]-drive_integrals[old]))
                _close(deposited[pos],expected_J,limits["cell_balance_J"],"manufactured cell heat source")
                inbound_J = duration*(xflow[j*(nx+1)+i]-xflow[j*(nx+1)+i+1]+yflow[pos]-yflow[pos+nx])
                residual = capacity[i]*(sample[pos]-field[(obs-1)*count+pos]) - deposited[pos] - inbound_J
                max_cell = max(max_cell,abs(residual))
            interface_J = duration*math.fsum(xflow[j*(nx+1)+nx//2] for j in range(ny))
            _close(interface_J,contact_Q[obs]-contact_Q[obs-1],limits["heat_J"],"integrated contact field")
            material_residuals = []
            for key,cols,sign in zip(MATERIALS,(range(nx//2),range(nx//2,nx)),(1,-1),strict=True):
                added = math.fsum(deposited[j*nx+i] for j in range(ny) for i in cols)
                source_total[key] += added
                outward = side_Q[key][obs]-side_Q[key][obs-1] + sign*interface_J
                residual = field_energy[key]-field_energy_previous[key]+outward-added
                material_residuals.append(residual)
            max_material = max(max_material,*map(abs,material_residuals))
            max_total = max(max_total,abs(math.fsum(material_residuals)))
        for key in MATERIALS:
            _close(generated[key][obs],source_total[key],limits["material_balance_J"],key+" cumulative source")
        field_energy_previous = field_energy
    require(errors[2] <= limits["discrete_temperature_K"], "fully discrete interface evolution")
    require(max_cell <= limits["cell_balance_J"] and max_material <= limits["material_balance_J"] and
            max_total <= limits["total_balance_J"], "cell, material or total heat balance")
    if "max_continuum_K" in config:
        require(0 < errors[0] <= config["max_continuum_K"] and
                errors[1] <= errors[0]*limits["space_time_error_fraction"],"space error and time contamination")
    if "max_semidiscrete_K" in config:
        require(0 < errors[1] <= config["max_semidiscrete_K"],"time error")
    size = len(json.dumps(result,allow_nan=False,sort_keys=True,separators=(",",":")).encode("ascii"))
    require(size <= limits["max_encoded_result_bytes"],"registered interface payload cap")
    return {"status":"PASS","operation":op,"field_values":len(field),"result_bytes":size,
            "max_continuum_K":errors[0],"max_semidiscrete_K":errors[1],"max_fully_discrete_K":errors[2],
            "max_cell_imbalance_J":max_cell,"max_material_imbalance_J":max_material,"max_total_imbalance_J":max_total,
            "max_contact_temperature_jump_K":max_jump_K,"max_contact_power_jump_W":max_jump_W}


def verify_study(results):
    """Verify both independently refined error sequences and the additional homogeneous control."""
    spec = json.loads(FIXTURE.read_bytes())
    require(type(results) is dict and set(results)==set(spec["operations"]),"complete interface study")
    cases = {op:verify(result,op) for op,result in results.items()}
    orders = {}
    for study,stat in (("space","max_continuum_K"),("time","max_semidiscrete_K")):
        errors = [cases[f"interface_{study}_{level}"][stat] for level in (1,2,3)]
        orders[study] = [math.log2(a/b) for a,b in zip(errors,errors[1:])]
        lo,hi = spec["limits"][study+"_order"]
        require(all(lo <= v <= hi for v in orders[study]),study+" order")
    return {"status":"PASS","cases":cases,"orders":orders,"empirical_validation":"NOT_RUN"}
