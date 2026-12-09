"""Fixed P05 selectors, with distinct capture and statistical family orders."""

UNEQUAL_OPERATIONS = (
    "unequal_equal_control", "unequal_space_1", "unequal_space_2", "unequal_space_3",
    "unequal_time_1", "unequal_time_2", "unequal_time_3",
)

STUDENT_T_FAMILY_OPERATIONS = tuple(
    f"tcopula_{case}_{shard}"
    for case in ("negative", "zero", "positive")
    for shard in range(6)
)
STUDENT_T_OPERATIONS = tuple(sorted(STUDENT_T_FAMILY_OPERATIONS))
