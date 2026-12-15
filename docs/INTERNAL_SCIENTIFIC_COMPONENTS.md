# Internal scientific components

## R45 accepted with findings · December 15, 2026

[Exact factorization and X44](INTEGRATED_RESEARCH.md) are accepted in separate registered developer event scopes at [`f86b8686ee2df99c9619a4dbd29aeaf02a2b64fa`](https://github.com/drop0ne/atticus-scientific-computing/commit/f86b8686ee2df99c9619a4dbd29aeaf02a2b64fa). [Scientific acceptance](R45_ACCEPTANCE.md) records the independent review limits. R46-A01 covers laboratory, certificate and validation research. All nine holds remain in force.

## Earlier R44 scope

Direct simultaneous conditioning of trusted dimensionless synthetic Gaussian and Student-t laws with five or six coordinates, two or three distinct named observations and two to four retained coordinates. Restoration covers detached terminals only. [Scope and limits](R44_ACCEPTANCE.md) · [Qualification](R44_QUALIFICATION.md)

[Accepted R43 scope](R43_ACCEPTANCE.md) · R43 covers direct conditioning of trusted dimensionless Gaussian and Student-t laws in three or four dimensions on exactly two named coordinates. Developer capture only. STAT-03 remains partial.

The version 1 catalogue describes Python interfaces for developers working in a trusted ASC source checkout. It records the module, functions, input domain, output, dependencies and failure conditions of each component. The offline exact SDK has its own immutable wheel inventory and versioned request protocol. [Internal catalogue](../state/internal_scientific_components.json) · [Exact SDK registry](../state/local_capabilities.json) · [Wheel build and installation](LINUX_DEVELOPER_PACKAGE.md)

| Interface | Available to the caller | Dependency and evidence boundary |
| --- | --- | --- |
| ASC-LOCAL-1 | 20 operation IDs and 21 revision contracts. Use the installed SDK or CLI for exact rational, integer, polynomial and matrix operations. | Offline Linux x86-64 wheel, standard-GIL CPython 3.14.10, standard library, Linux process controls and revision-bound installed qualification. |
| ASC-INTERNAL-SCIENCE-1 | Import named Python primitives in a trusted checkout. Finite trials select registered data and call these primitives. | The experimental numerical profile pins NumPy 2.5.5 and SciPy 1.18.1 by wheel hash. Each accepted trial needs mathematical replay, source binding and observed process controls. |
| Finite native supervisor | Submit one registered selector through the existing scientific trial runner. It records the process, limits, input binding and complete output. | Linux x86-64, the pinned trial environment, bounded channels and one native thread. Production capability registration, ordinary native dispatch and external empirical validation retain their separate gates. |

## Thermal assembly and SI output

The layer descriptor orders the regions along the rod, assigns positive isotropic conductivity and volumetric heat capacity, places material interfaces on cell faces and specifies the endpoint and source models. Validate the descriptor before choosing the solver. The same entry point routes ASC-THERMAL-PROBLEM-1, -2 and -3 to the historical descriptor validator. A malformed coefficient or mesh is an input error. A recognized model outside the implemented family has a distinct unsupported-model disposition.

For a face between cells with temperatures 300 K and 295 K, the area is 0.01 m². The cell-center distances to the face are 0.05 m and 0.10 m. The conductivities are 50 and 100 W/(m K). Adding the two half-cell thermal resistances gives a conductance of 5 W/K and an oriented heat flow of 25 W toward the cooler cell. The SI adapter preserves the physical unit and row layout.

```python
from asc.numerical_arrays import quantity_array, unpack_quantity
from asc.thermal_control_volume import face_conductance

g = face_conductance(0.01, 0.05, 50.0, 0.10, 100.0)
face_power = quantity_array([1], ["x"], [g * (300.0 - 295.0)], "W")
shape, watts = unpack_quantity(face_power, ["x"], "W")
assert shape == [1] and abs(watts[0] - 25.0) < 1e-12
```

The same face conductance enters the layered rod and the plate assembly. Each internal face adds a symmetric pair of opposite heat transfers. Their sum vanishes when integrated over the whole mesh. A cell balance in W compares source and net outward power. A transient balance in J also includes the change in stored heat. The sparse Crank–Nicolson step accepts the interval-integrated source in J and retains cell heat capacities in J/K. Passing source power directly to that step would give an incorrect result whenever the step size differs from one second.

## Conditional distributions

The scatter and conditioning primitives require only the Python standard library. The registered sampling trials use the locked native profile. The conditional interface retains the order of unobserved axes. For a zero-mean three-dimensional Gaussian with unit marginal variances and the scatter matrix below, observing the first coordinate at 2 gives a conditional mean of 1 for the second coordinate and 0 for the third. Their conditional variances are 0.75 and 1 and their conditional covariance is 0.25. These synthetic quantities are dimensionless.

```python
from asc.elliptical import condition

scatter = [[1.0, 0.5, 0.0], [0.5, 1.0, 0.25], [0.0, 0.25, 1.0]]
conditional = condition([0.0, 0.0, 0.0], scatter, None, 0, 2.0)
assert conditional["remaining"] == [1, 2]
assert conditional["location"] == [1.0, 0.0]
assert conditional["covariance"] == [[0.75, 0.25], [0.25, 1.0]]
```

The same operation can work with named coordinates. This form carries the parent distribution and coordinate identity into the output descriptor.

```python
from asc.elliptical import make_law, condition_law, source_width

law = make_law(["x", "y", "z"], [0.0, 0.0, 0.0], scatter)
conditional_law = condition_law(law, "x", 2.0)
assert conditional_law["coordinates"] == ["y", "z"]
assert source_width(conditional_law) == 2
```

A registered trial supplies a row-major matrix of open-interval uniform inputs to `sample_from_uniforms`. For t6 the producer uses three additional uniforms to construct one positive shared scale per row. The conditional t7 uses four. The stream descriptor records the fixed keys, row width, partition size and restart position independently of the conditioning calculation.

The conditioning primitive accepts integer degrees of freedom from 1 through 999, so the returned conditional law stays inside the covariance component’s range of 1 through 1,000. For a multivariate Student-t law, conditional scatter and covariance have different scales. The registered finite-variance case returns both under the appropriate conditional degrees of freedom. The historical bivariate copula with two degrees of freedom has infinite variance. Its scatter and bounded marginal or rank evidence retain their original meaning. [Earlier Student-t evidence](STUDENT_T_COPULA.md)

## Reproduction and limits

Use the exact producer checkout and the pinned trial interpreter for the fixed native execution. A scientific process has 10 CPU seconds, a 25-second wall deadline, 512 MiB address space, 65,536 bytes of stdout and regular-file allowance, 8,192 bytes of stderr and a zero core-file limit. Query the measured result size, complete stdout, CPU time, peak RSS, launch-to-readiness interval and cleanup interval in its own receipt. File and process controls must also be observed. The exact-worker cancellation diagnostic uses its separate 3,000 ms deadline. [Native trial procedure](NATIVE_NUMERICAL_PROFILE.md) · [Cycle and replay](NUMERICAL_CYCLE.md) · [Release gates](RELEASE_ACCEPTANCE.md)
