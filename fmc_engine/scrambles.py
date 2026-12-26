"""Scramble and targeted drill generators for EO, DR, and HTR practice."""

from __future__ import annotations

import random

from .cube import CubieCube
from .moves import (
    ALL_MOVES,
    HALF_TURN_MOVES,
    Move,
    format_moves,
)
from .solvers import (
    _solve_double_slice_bounded,
    _solve_dr_finish_bounded,
    _solve_leave_slice_bounded,
    eo_distance,
    dr_to_htr_distance,
    find_optimal_double_slice_insertions,
    find_optimal_eos,
    find_optimal_htrs,
    find_optimal_slice_insertions,
    htr_case,
    solve_htr_finish,
)
from .subgroups import EO_AXES, DR_AXES, bad_edges, dr_status, eo_status, is_dr, is_eo, is_htr

_EO_ALLOWED_MOVES: dict[str, tuple[Move, ...]] = {
    axis: tuple(m for m in ALL_MOVES if not (m.axis == axis and m.is_quarter_turn))
    for axis in EO_AXES
}

_DR_ALLOWED_MOVES: dict[str, tuple[Move, ...]] = {
    axis: tuple(m for m in ALL_MOVES if m.axis == axis or m.is_half_turn)
    for axis in DR_AXES
}


def _random_non_canceling_sequence(
    rng: random.Random,
    pool: tuple[Move, ...],
    length: int,
    avoid_start_axis: str | None = None,
    avoid_end_axis: str | None = None,
) -> list[Move]:
    seq: list[Move] = []
    for i in range(length):
        prev = seq[-1] if seq else None
        prev_axis = prev.axis if prev else None
        candidates = []
        for mv in pool:
            if prev is not None:
                if mv.face == prev.face:
                    continue
                if mv.axis == prev_axis and mv.face < prev.face:
                    continue
            if i == 0 and avoid_start_axis and mv.axis == avoid_start_axis:
                continue
            if i == length - 1 and avoid_end_axis and mv.axis == avoid_end_axis:
                continue
            candidates.append(mv)
        seq.append(rng.choice(candidates))
    return seq


def generate_wca_fmc_scramble(inner_length: int = 18, seed: int | None = None) -> str:
    """Generate a WCA-style padded FMC scramble: ``R' U' F <inner> R' U' F``."""
    if inner_length < 2:
        raise ValueError("inner_length must be at least 2.")
    rng = random.Random(seed)
    prefix = [Move("R", 3), Move("U", 3), Move("F", 1)]
    suffix = [Move("R", 3), Move("U", 3), Move("F", 1)]
    inner = _random_non_canceling_sequence(
        rng,
        ALL_MOVES,
        inner_length,
        avoid_start_axis="FB",
        avoid_end_axis="RL",
    )
    return format_moves(prefix + inner + suffix)


def generate_eo_drill(
    axis: str | None = "ALL",
    min_depth: int = 3,
    max_depth: int = 5,
    seed: int | None = None,
) -> dict:
    """Generate a scramble for EO practice on all axes (``"ALL"``) or one specific axis."""
    clean_axis = "ALL" if axis is None else axis.strip().upper()
    if clean_axis != "ALL" and clean_axis not in EO_AXES:
        raise ValueError(f"Invalid EO axis {axis!r}. Expected 'ALL' or one of {EO_AXES}.")
    if min_depth < 1 or max_depth < min_depth or max_depth > 7:
        raise ValueError("Depth range must satisfy 1 <= min_depth <= max_depth <= 7.")
    rng = random.Random(seed)
    for _ in range(500):
        scramble = generate_wca_fmc_scramble(
            inner_length=18, seed=rng.randrange(0, 2**31)
        )
        cube = CubieCube.solved().apply_moves(scramble)
        if clean_axis == "ALL":
            dists = {ax: eo_distance(cube, ax) for ax in EO_AXES}
            min_dist = min(dists.values())
            if all(d >= 1 for d in dists.values()) and min_depth <= min_dist <= max_depth:
                return {
                    "scramble": scramble,
                    "axis": "ALL",
                    "axes": list(EO_AXES),
                    "optimal_eo_by_axis": dists,
                    "optimal_eo_htm": min_dist,
                    "bad_edges_by_axis": {ax: bad_edges(cube, ax) for ax in EO_AXES},
                    "bad_edges": bad_edges(cube, "FB"),
                    "optimal_eos": find_optimal_eos(
                        cube,
                        axes=EO_AXES,
                        include_inverse=True,
                        max_solutions_per_axis_side=5,
                    ),
                }
        else:
            dist = eo_distance(cube, clean_axis)
            if min_depth <= dist <= max_depth:
                axis_bad = bad_edges(cube, clean_axis)
                return {
                    "scramble": scramble,
                    "axis": clean_axis,
                    "axes": [clean_axis],
                    "optimal_eo_by_axis": {clean_axis: dist},
                    "optimal_eo_htm": dist,
                    "bad_edges_by_axis": {clean_axis: axis_bad},
                    "bad_edges": axis_bad,
                    "optimal_eos": find_optimal_eos(
                        cube,
                        axes=(clean_axis,),
                        include_inverse=True,
                        max_solutions_per_axis_side=5,
                    ),
                }
    raise RuntimeError(
        f"Failed to generate EO drill for axis={clean_axis} depth=[{min_depth}, {max_depth}]."
    )


def generate_dr_drill(
    axis: str = "UD",
    eo_axis: str = "FB",
    walk_length: int = 22,
    seed: int | None = None,
) -> dict:
    """Generate a single-axis EO-solved (most of the time) position not yet in DR."""
    if axis not in DR_AXES:
        raise ValueError(f"Invalid DR axis {axis!r}. Expected one of {DR_AXES}.")
    if eo_axis not in EO_AXES or eo_axis == axis:
        raise ValueError(
            f"eo_axis must be one of {EO_AXES} and orthogonal to DR axis {axis!r}."
        )
    if walk_length < 1:
        raise ValueError("walk_length must be at least 1.")

    rng = random.Random(seed)
    eo_pool = _EO_ALLOWED_MOVES[eo_axis]

    for _ in range(200):
        full_moves = _random_non_canceling_sequence(rng, eo_pool, walk_length)
        cube = CubieCube.solved().apply_moves(full_moves)
        dr_info = dr_status(cube)
        if not is_eo(cube, eo_axis) or dr_info["is_any_dr"]:
            continue
        if len(eo_status(cube)["solved_axes"]) > 1 and rng.random() < 0.95:
            continue
        return {
            "scramble": format_moves(full_moves),
            "dr_axis": axis,
            "eo_axis": eo_axis,
            "dr_status": dr_info,
        }
    raise RuntimeError(
        f"Failed to generate DR drill for dr_axis={axis}, eo_axis={eo_axis}."
    )


def generate_dr_finish_drill(
    axis: str = "UD",
    min_finish_htm: int = 12,
    max_finish_htm: int = 15,
    seed: int | None = None,
) -> dict:
    """Generate a single-axis DR-solved (non-HTR) state with optimal DR finish in [min, max] HTM."""
    if axis not in DR_AXES:
        raise ValueError(f"Invalid DR axis {axis!r}. Expected one of {DR_AXES}.")
    if min_finish_htm < 1 or max_finish_htm < min_finish_htm or max_finish_htm > 16:
        raise ValueError("DR finish range must satisfy 1 <= min_finish_htm <= max_finish_htm <= 16.")

    rng = random.Random(seed)
    dr_pool = _DR_ALLOWED_MOVES[axis]
    walk_len = max(min_finish_htm + 3, min(max_finish_htm + 3, 20))
    for _ in range(500):
        walk = _random_non_canceling_sequence(rng, dr_pool, walk_len)
        cube = CubieCube.solved().apply_moves(walk)
        if cube.is_solved() or is_htr(cube) or dr_status(cube)["solved_axes"] != [axis]:
            continue
        solved = _solve_dr_finish_bounded(cube, axis=axis, max_bound=max_finish_htm)
        if solved is not None and min_finish_htm <= solved["htm"] <= max_finish_htm:
            return {
                "scramble": format_moves(walk),
                "dr_axis": axis,
                "optimal_finish": solved["moves"],
                "optimal_finish_htm": solved["htm"],
            }
    raise RuntimeError(
        f"Failed to generate DR finish drill for axis={axis} finish=[{min_finish_htm}, {max_finish_htm}]."
    )


def generate_leave_slice_drill(
    axis: str = "UD",
    min_skeleton_htm: int = 11,
    max_skeleton_htm: int = 13,
    max_insertion_delta: int = 2,
    centers_e2: bool | None = None,
    seed: int | None = None,
) -> dict:
    """Generate a single-axis DR state with a leave-slice skeleton and optimal slice insertions.

    When ``centers_e2`` is ``None`` (default), leaves the DR-slice centers offset by a half turn
    (``E2``/``S2``/``M2``) 50% of the time.
    """
    if axis not in DR_AXES:
        raise ValueError(f"Invalid DR axis {axis!r}. Expected one of {DR_AXES}.")
    if min_skeleton_htm < 1 or max_skeleton_htm < min_skeleton_htm or max_skeleton_htm > 14:
        raise ValueError(
            "Skeleton length range must satisfy 1 <= min_skeleton_htm <= max_skeleton_htm <= 14."
        )

    rng = random.Random(seed)
    use_e2 = (rng.random() < 0.5) if centers_e2 is None else bool(centers_e2)
    dr_pool = _DR_ALLOWED_MOVES[axis]
    walk_len = max(min_skeleton_htm + 6, min(max_skeleton_htm + 7, 22))
    for _ in range(500):
        walk = _random_non_canceling_sequence(rng, dr_pool, walk_len)
        cube = CubieCube.solved().apply_moves(walk)
        if cube.is_solved() or is_htr(cube) or dr_status(cube)["solved_axes"] != [axis]:
            continue
        ls = _solve_leave_slice_bounded(
            cube, axis=axis, max_bound=max_skeleton_htm, centers_e2=use_e2
        )
        if ls is None or not (min_skeleton_htm <= ls["htm"] <= max_skeleton_htm):
            continue
        ins = find_optimal_slice_insertions(
            cube, ls["moves"], axis=axis, max_slices=4, max_solutions=5
        )
        if not ins["solutions"] or ins["optimal_delta"] > max_insertion_delta:
            continue
        return {
            "scramble": format_moves(walk),
            "dr_axis": axis,
            "slice_name": ins["slice_name"],
            "centers_e2": use_e2,
            "center_offset": ls["center_offset"],
            "skeleton": ls["moves"],
            "skeleton_htm": ls["htm"],
            "remaining_label": ls["remaining_label"],
            "optimal_inserted_htm": ins["optimal_htm"],
            "optimal_delta": ins["optimal_delta"],
            "optimal_insertions": ins["solutions"],
        }
    raise RuntimeError(
        f"Failed to generate leave-slice drill for axis={axis} skel=[{min_skeleton_htm}, {max_skeleton_htm}]."
    )


def generate_double_slice_drill(
    axis: str = "UD",
    min_skeleton_htm: int = 10,
    max_skeleton_htm: int = 12,
    max_insertion_delta: int = 3,
    centers_e2: bool | None = None,
    seed: int | None = None,
) -> dict:
    """Generate a single-axis DR state with a skeleton leaving the DR slice + one other slice unsolved.

    When ``centers_e2`` is ``None`` (default), leaves the DR-slice centers offset by a half turn
    (``E2``/``S2``/``M2``) 50% of the time.
    """
    if axis not in DR_AXES:
        raise ValueError(f"Invalid DR axis {axis!r}. Expected one of {DR_AXES}.")
    if min_skeleton_htm < 1 or max_skeleton_htm < min_skeleton_htm or max_skeleton_htm > 13:
        raise ValueError(
            "Skeleton length range must satisfy 1 <= min_skeleton_htm <= max_skeleton_htm <= 13."
        )

    rng = random.Random(seed)
    use_e2 = (rng.random() < 0.5) if centers_e2 is None else bool(centers_e2)
    dr_pool = _DR_ALLOWED_MOVES[axis]
    for _ in range(1000):
        walk = _random_non_canceling_sequence(rng, dr_pool, 20)
        cube = CubieCube.solved().apply_moves(walk)
        if cube.is_solved() or is_htr(cube) or dr_status(cube)["solved_axes"] != [axis]:
            continue
        ds = _solve_double_slice_bounded(
            cube, axis=axis, max_bound=max_skeleton_htm, centers_e2=use_e2
        )
        if ds is None or not (min_skeleton_htm <= ds["htm"] <= max_skeleton_htm):
            continue
        ins = find_optimal_double_slice_insertions(
            cube, ds["moves"], axis=axis, max_slices=5, max_solutions=5
        )
        if not ins["solutions"] or ins["optimal_delta"] > max_insertion_delta:
            continue
        return {
            "scramble": format_moves(walk),
            "dr_axis": axis,
            "dr_slice_name": ins["dr_slice_name"],
            "other_slice_name": ins["other_slice_name"],
            "slice_names": ins["slice_names"],
            "centers_e2": use_e2,
            "center_offset": ds["center_offset"],
            "skeleton": ds["moves"],
            "skeleton_htm": ds["htm"],
            "remaining_label": ds["remaining_label"],
            "optimal_inserted_htm": ins["optimal_htm"],
            "optimal_delta": ins["optimal_delta"],
            "optimal_insertions": ins["solutions"],
        }
    raise RuntimeError(
        f"Failed to generate double-slice drill for axis={axis} skel=[{min_skeleton_htm}, {max_skeleton_htm}]."
    )


def generate_htr_drill(
    min_finish_htm: int = 10,
    max_finish_htm: int = 14,
    seed: int | None = None,
) -> dict:
    """Generate a genuine HTR state with optimal half-turn finish in [min, max] HTM."""
    if min_finish_htm < 1 or max_finish_htm < min_finish_htm or max_finish_htm > 15:
        raise ValueError("HTR finish range must satisfy 1 <= min <= max <= 15.")
    rng = random.Random(seed)
    for _ in range(500):
        walk = _random_non_canceling_sequence(rng, HALF_TURN_MOVES, rng.choice((21, 22)))
        cube = CubieCube.solved().apply_moves(walk)
        if cube.is_solved():
            continue
        solved = solve_htr_finish(cube)
        if min_finish_htm <= solved["htm"] <= max_finish_htm:
            return {
                "scramble": format_moves(walk),
                "optimal_finish": solved["moves"],
                "optimal_finish_htm": solved["htm"],
            }
    raise RuntimeError(
        f"Failed to generate HTR drill for finish range [{min_finish_htm}, {max_finish_htm}]."
    )


def generate_htr_reduction_drill(
    axis: str = "UD",
    min_depth: int = 7,
    max_depth: int = 10,
    seed: int | None = None,
) -> dict:
    """Generate a DR-solved state whose optimal HTR (with NISS) is in [min_depth, max_depth] HTM."""
    if axis not in DR_AXES:
        raise ValueError(f"Invalid DR axis {axis!r}. Expected one of {DR_AXES}.")
    if min_depth < 1 or max_depth < min_depth or max_depth > 12:
        raise ValueError("HTR depth range must satisfy 1 <= min_depth <= max_depth <= 12.")

    rng = random.Random(seed)
    dr_pool = _DR_ALLOWED_MOVES[axis]
    for _ in range(500):
        walk = _random_non_canceling_sequence(rng, dr_pool, 25)
        cube = CubieCube.solved().apply_moves(walk)
        if is_htr(cube) or dr_status(cube)["solved_axes"] != [axis]:
            continue
        opt = find_optimal_htrs(
            cube,
            axis=axis,
            include_inverse=True,
            include_niss=True,
            max_solutions=5,
        )
        if min_depth <= opt["optimal_htm"] <= max_depth:
            return {
                "scramble": format_moves(walk),
                "dr_axis": axis,
                "htr_case": htr_case(cube, axis=axis)["label"],
                "optimal_htr_htm": opt["optimal_htm"],
                "optimal_normal_htm": opt["optimal_normal_htm"],
                "optimal_inverse_htm": opt["optimal_inverse_htm"],
                "optimal_htrs": opt["solutions"],
            }
    raise RuntimeError(
        f"Failed to generate HTR reduction drill for axis={axis} depth=[{min_depth}, {max_depth}]."
    )


def generate_htr_recognition_drill(
    axis: str = "UD",
    seed: int | None = None,
) -> dict:
    """Generate a single-axis DR state (not HTR) for HTR case recognition practice."""
    if axis not in DR_AXES:
        raise ValueError(f"Invalid DR axis {axis!r}. Expected one of {DR_AXES}.")

    rng = random.Random(seed)
    dr_pool = _DR_ALLOWED_MOVES[axis]
    for _ in range(500):
        walk = _random_non_canceling_sequence(rng, dr_pool, 25)
        cube = CubieCube.solved().apply_moves(walk)
        if cube.is_solved() or is_htr(cube) or dr_status(cube)["solved_axes"] != [axis]:
            continue
        case = htr_case(cube, axis=axis)
        opt_htm = dr_to_htr_distance(cube, axis=axis)
        return {
            "scramble": format_moves(walk),
            "dr_axis": axis,
            "htr_case": case["label"],
            "corner_subset": case["corner_subset"],
            "bad_edges": case["bad_edges"],
            "optimal_htr_htm": opt_htm,
        }
    raise RuntimeError(f"Failed to generate HTR recognition drill for axis={axis}.")
