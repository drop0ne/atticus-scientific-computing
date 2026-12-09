"""Read-only validation of versioned fixed thermal problem families in SI units."""
import math

from asc.numerical_arrays import binding


def _keys(obj, names):
    if type(obj) is not dict or set(obj) != set(names.split()):
        raise ValueError("thermal descriptor fields")


def _number(value, positive=False):
    if type(value) not in (float, int) or (type(value) is int and value.bit_length() > 1023):
        raise ValueError("thermal parameter outside binary64 range")
    if not math.isfinite(value) or (positive and value <= 0):
        raise ValueError("finite thermal parameter")


def _contact_modes(model, materials, cut):
    """Validate the three-mode half-domain basis and its constant-diffusivity reference."""
    _keys(model, "name reference_K modes")
    _number(model["reference_K"], True)
    modes = model["modes"]
    signatures = [(2, 0, "CONTINUOUS"), (1, 0, "INVERSE_CONDUCTIVITY"), (1, 1, "INVERSE_CONDUCTIVITY")]
    if type(modes) is not list or len(modes) != len(signatures) or cut != 0.5:
        raise ValueError("three registered contact modes at the geometric midpoint required")
    rates = [m["conductivity_W_m_K"]/m["volumetric_capacity_J_m3_K"] for m in materials]
    if not 0 < rates[0] == rates[1] or not math.isfinite(rates[0]):
        raise ValueError("contact cosine basis requires equal finite positive diffusivities")
    for mode, signature in zip(modes, signatures, strict=True):
        _keys(mode, "x_harmonic y_harmonic contact_scaling left_amplitude_K decay_rate_per_s")
        if (type(mode["x_harmonic"]) is not int or type(mode["y_harmonic"]) is not int or
                (mode["x_harmonic"], mode["y_harmonic"], mode["contact_scaling"]) != signature):
            raise ValueError("unsupported spatial eigenfunction")
        _number(mode["left_amplitude_K"])
        _number(mode["decay_rate_per_s"], True)
    # The (1,0) and (1,1) components share the same x factor. Both the (2,0)
    # and (1,1) terms are needed for an excess field of spatial rank two.
    if modes[0]["left_amplitude_K"] == 0 or modes[2]["left_amplitude_K"] == 0:
        raise ValueError("nonseparable contact field requires nonzero (2,0) and (1,1) modes")


def validate(descriptor):
    """Validate the SI model, face-aligned grids and declared output bounds and return its SHA-256."""
    d = descriptor
    _keys(d,"schema id geometry materials model boundaries coordinates meshes time outputs limits")
    if d["schema"] == "ASC-THERMAL-PROBLEM-3":
        # Version 3 admits one preregistered model. Canonical hashing binds the
        # ordered coefficients, JSON types, geometry, refinements and all limits.
        digest = binding(d)
        if digest != "54f016808839fac5dc1cadee5abce0eb07ab54130bd011cf2f29de4d3bc24947":
            raise ValueError("unregistered unequal-diffusivity descriptor")
        return digest
    if d["schema"] not in ("ASC-THERMAL-PROBLEM-1", "ASC-THERMAL-PROBLEM-2") or type(d["id"]) is not str or not 0 < len(d["id"]) <= 80:
        raise ValueError("thermal descriptor identity")
    geometry = d["geometry"]
    _keys(geometry,"length_x_m length_y_m thickness_m interface_x_m")
    for value in geometry.values():
        _number(value,True)
    cut = geometry["interface_x_m"]/geometry["length_x_m"]
    if not 0 < cut < 1:
        raise ValueError("thermal interface position")
    if type(d["materials"]) is not list or len(d["materials"]) != 2:
        raise ValueError("two ordered materials required")
    for m in d["materials"]:
        _keys(m,"conductivity_W_m_K volumetric_capacity_J_m3_K")
        for v in m.values():
            _number(v,True)
    model = d["model"]
    v2 = d["schema"] == "ASC-THERMAL-PROBLEM-2"
    families = ("TRANSIENT_CONTACT_COSINE_SUM",) if v2 else ("STEADY_RESISTANCE_QUADRATIC", "TRANSIENT_RESISTANCE_COSINE")
    if type(model) is not dict or model.get("name") not in families:
        raise ValueError("thermal model identity")
    steady = model["name"] == "STEADY_RESISTANCE_QUADRATIC"
    if v2:
        _contact_modes(model, d["materials"], cut)
        x_boundary = "INSULATED"
    else:
        _keys(model, "name left_K right_K excess_K" if steady else
              "name reference_K steady_difference_K ramp_time_s cosine_amplitude_K decay_rate_per_s")
        for key, value in model.items():
            if key != "name":
                _number(value, key in ("left_K", "right_K", "reference_K", "ramp_time_s", "decay_rate_per_s"))
        x_boundary = "DIRICHLET" if steady else "MANUFACTURED_NEUMANN"
    expected = {"x": x_boundary, "y": "INSULATED", "thickness": "INSULATED", "interface": "PERFECT_CONTACT"}
    if d["boundaries"] != expected or d["coordinates"] != {
            "location":"CELL_CENTERS","ordering":["y","x"] if steady else ["time","y","x"]}:
        raise ValueError("thermal boundary or coordinate convention")
    meshes = d["meshes"]
    if type(meshes) is not list or not 1 <= len(meshes) <= 16:
        raise ValueError("thermal mesh schedule")
    times = d["time"]
    _keys(times,"mode observations_s step_counts")
    observations = times["observations_s"]
    counts = times["step_counts"]
    if type(observations) is not list or type(counts) is not list:
        raise ValueError("thermal time dimensions")
    if steady:
        if times["mode"] != "STEADY" or observations or counts:
            raise ValueError("steady time contract")
    else:
        if times["mode"] != "TRANSIENT" or not 2 <= len(observations) <= 64 or len(counts) != len(meshes):
            raise ValueError("thermal transient schedule")
        for v in observations:
            _number(v)
        if observations[0] != 0 or any(a >= b for a,b in zip(observations,observations[1:])):
            raise ValueError("increasing thermal observations")
        for n in counts:
            if type(n) is not int or not 1 <= n <= 4096:
                raise ValueError("thermal timestep budget")
            for v in observations:
                step = n*(v/observations[-1])
                if abs(step-round(step)) > 1e-12:
                    raise ValueError("observation outside timestep grid")
    for pair in meshes:
        if type(pair) is not list or len(pair) != 2 or any(type(n) is not int or not 3 <= n <= 63 for n in pair):
            raise ValueError("thermal mesh extent")
        nx,ny = pair
        face_position = nx * cut
        face_index = round(face_position)
        if abs(face_position - face_index) > 1e-12:
            raise ValueError("contact must lie on a mesh face")
        # The transient verifier extrapolates two independent centers from each side.
        required_cells = 1 if steady else 2
        if min(face_index, nx - face_index) < required_cells:
            raise ValueError("insufficient cells on one side of the contact")
        if nx*ny*max(1,len(observations)) > 4096:
            raise ValueError("temperature field exceeds SI array limit")
    outputs = d["outputs"]
    _keys(outputs,"max_result_bytes field_unit heat_flow_unit")
    if (type(outputs["max_result_bytes"]) is not int or not 1 <= outputs["max_result_bytes"] <= 62000
            or outputs["field_unit"] != "K" or outputs["heat_flow_unit"] != "W"):
        raise ValueError("thermal output units or byte ceiling")
    limits = d["limits"]
    if steady:
        _keys(limits, "max_continuum_K order max_discrete_K cell_residual_W per_face_W source_error_W")
        if type(limits["max_continuum_K"]) is not list or len(limits["max_continuum_K"]) != len(meshes):
            raise ValueError("one spatial error threshold per mesh")
        for value in limits["max_continuum_K"]:
            _number(value, True)
        order_keys = {"order"}
        scalar_keys = limits.keys() - order_keys - {"max_continuum_K"}
    elif v2:
        _keys(limits, "space_order time_order space_time_error_fraction space_max_continuum_K "
              "time_max_semidiscrete_K space_strip_continuum_fraction initial_K fully_discrete_K "
              "trace_K power_W heat_J cell_balance_J material_balance_J total_balance_J")
        if len(meshes) != 6:
            raise ValueError("three space and three time partitions required")
        for coarse, fine in zip(meshes[:2], meshes[1:3], strict=True):
            if fine != [2*coarse[0], 2*coarse[1]]:
                raise ValueError("spatial refinement must double both cell counts")
        if counts[:3] != [counts[0]]*3:
            raise ValueError("spatial refinement requires a fixed timestep")
        if meshes[3:] != [meshes[2]]*3:
            raise ValueError("temporal refinement requires the finest spatial mesh")
        if counts[4] != 2*counts[3] or counts[5] != 2*counts[4]:
            raise ValueError("temporal refinement must double the step count")
        vectors = {"space_max_continuum_K", "time_max_semidiscrete_K", "space_strip_continuum_fraction"}
        for key in vectors:
            if type(limits[key]) is not list or len(limits[key]) != 3:
                raise ValueError("one threshold per refinement level required")
            for value in limits[key]:
                _number(value, True)
        order_keys = {"space_order", "time_order"}
        scalar_keys = limits.keys() - order_keys - vectors
    else:
        _keys(limits, "space_order time_order space_time_error_fraction initial_K discrete_temperature_K "
              "steady_K trace_K power_W heat_J cell_balance_J material_balance_J total_balance_J "
              "max_encoded_result_bytes")
        if (type(limits["max_encoded_result_bytes"]) is not int or
                limits["max_encoded_result_bytes"] != outputs["max_result_bytes"]):
            raise ValueError("inconsistent output byte ceilings")
        order_keys = {"space_order", "time_order"}
        scalar_keys = limits.keys() - order_keys
    for key in order_keys:
        pair = limits[key]
        if type(pair) is not list or len(pair) != 2:
            raise ValueError("two limits required for convergence order")
        for value in pair:
            _number(value, True)
        if pair[0] > pair[1]:
            raise ValueError("inverted convergence order interval")
    for key in scalar_keys:
        _number(limits[key], True)
    return binding(d)


def from_interface_fixture(fixture):
    """Describe the fixed heterogeneous transient and its observation/refinement settings without dispatch."""
    if fixture["field_location"] != "CELL_CENTERS" or fixture["axis_order"] != ["time","y","x"]:
        raise ValueError("registered interface axis semantics")
    if (fixture["interface_law"] != "PERFECT_CONTACT_HALF_CELL_RESISTANCES_IN_SERIES" or
            fixture["boundary_law"] != "MANUFACTURED_NEUMANN_LEFT_RIGHT_INSULATED_TOP_BOTTOM_AND_THICKNESS"):
        raise ValueError("registered interface boundary semantics")
    cases = [case for _, case in sorted(fixture["operations"].items()) if not case.get("homogeneous")]
    descriptor = {"schema":"ASC-THERMAL-PROBLEM-1", "id":fixture["id"], "geometry":fixture["geometry"],
                  "materials":[fixture["materials"]["left"],fixture["materials"]["right"]],
                  "model":{"name":"TRANSIENT_RESISTANCE_COSINE",**fixture["manufactured"]},
                  "boundaries":{"x":"MANUFACTURED_NEUMANN","y":"INSULATED","thickness":"INSULATED","interface":"PERFECT_CONTACT"},
                  "coordinates":{"location":"CELL_CENTERS","ordering":["time","y","x"]},
                  "meshes":[case["cells_xy"] for case in cases],
                  "time":{"mode":"TRANSIENT","observations_s":fixture["observation_times_s"],
                          "step_counts":[case["steps"] for case in cases]},
                  "outputs":{"max_result_bytes":fixture["limits"]["max_encoded_result_bytes"],
                             "field_unit":"K","heat_flow_unit":"W"}, "limits":fixture["limits"]}
    validate(descriptor)
    return descriptor
