"""Versioned selectors for the finite-volume and elliptical-conditioning studies."""

LAYERED_TRANSIENT_OPERATIONS = (
    "layered_space_1", "layered_space_2", "layered_space_3",
    "layered_time_1", "layered_time_2", "layered_time_3",
    "layered_homogeneous", "layered_equal_alpha",
)
LAYERED_OPERATIONS = ("layered_steady", *LAYERED_TRANSIENT_OPERATIONS)
ELLIPTICAL_OPERATIONS = tuple(
    f"elliptic_{case}_{shard}"
    for case in ("g3", "t6", "g_cond", "t_cond")
    for shard in range(8)
)
