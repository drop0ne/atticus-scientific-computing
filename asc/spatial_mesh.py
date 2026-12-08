"""Bounded, node-centred SI rectangular grids for the fixed spatial trials."""
from dataclasses import dataclass
import math

from asc.numerical_arrays import quantity_array


@dataclass(frozen=True)
class RectangularMesh:
    """Lengths in metres and interval counts; the row-major node shape is (ny+1,nx+1)."""

    length_x: float
    length_y: float
    nx: int
    ny: int

    def __post_init__(self):
        for length in (self.length_x, self.length_y):
            if type(length) is not float or not math.isfinite(length) or length <= 0:
                raise ValueError("positive finite length in metres required")
        for n in (self.nx, self.ny):
            if type(n) is not int or not 3 <= n <= 63:
                raise ValueError("rectangular grid requires 3 to 63 intervals on each axis")
        if self.dx == 0.0 or self.dy == 0.0:
            raise ValueError("mesh spacing underflow")

    @property
    def dx(self):
        """Spacing between x-nodes in metres."""
        return self.length_x / self.nx

    @property
    def dy(self):
        """Spacing between y-nodes in metres."""
        return self.length_y / self.ny

    def as_record(self):
        """Return SI coordinates, outward unit normals and full-grid boundary node indices."""
        width = self.nx + 1
        faces = {
            "left": ([-1, 0], [j * width for j in range(self.ny + 1)]),
            "right": ([1, 0], [j * width + self.nx for j in range(self.ny + 1)]),
            "bottom": ([0, -1], list(range(width))),
            "top": ([0, 1], list(range(self.ny * width, (self.ny + 1) * width))),
        }
        return {
            "intervals_xy": [self.nx, self.ny], "spacing_xy_m": [self.dx, self.dy],
            "x": quantity_array([width], ["x"], [self.length_x * (i/self.nx) for i in range(width)], "m"),
            "y": quantity_array([self.ny + 1], ["y"],
                                [self.length_y * (j/self.ny) for j in range(self.ny + 1)], "m"),
            "boundaries": {side: {"unit_normal_xy": normal, "node_indices": nodes}
                           for side, (normal, nodes) in faces.items()},
        }

    def nodal_history(self, count, values, unit):
        """Encode complete, bounded near-to-far time slices, each in row-major (y,x) order."""
        return quantity_array([count, self.ny + 1, self.nx + 1], ["time", "y", "x"], values, unit)
