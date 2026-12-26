"""Exact EO, DR, and HTR subgroup predicates, diagnostics, and HTR tables."""

from __future__ import annotations

from collections import deque
from functools import lru_cache
from typing import Sequence

from .cube import (
    EDGE_NAMES,
    MOVE_CUBES,
    ROT_X,
    ROT_Y,
    ROT_Z,
    CubieCube,
    perm_parity,
)
from .moves import HALF_TURN_MOVES

EO_AXES: tuple[str, ...] = ("FB", "RL", "UD")
DR_AXES: tuple[str, ...] = ("UD", "FB", "RL")

_IDENTITY = CubieCube.solved()

# Rotation R such that cube.conjugate(R) puts the target EO axis onto canonical FB.
EO_ROTATIONS: dict[str, CubieCube] = {
    "FB": _IDENTITY,
    "RL": ROT_Y,
    "UD": ROT_X,
}

# Rotation R such that cube.conjugate(R) puts the target DR axis onto canonical UD.
DR_ROTATIONS: dict[str, CubieCube] = {
    "UD": _IDENTITY,
    "FB": ROT_X,
    "RL": ROT_Z,
}

# Orthogonal EO axes whose conjunction (plus CO=0) characterizes DR on each axis.
DR_ORTHOGONAL_EO_AXES: dict[str, tuple[str, str]] = {
    "UD": ("FB", "RL"),
    "FB": ("UD", "RL"),
    "RL": ("UD", "FB"),
}

_E_SLICE_INDICES: tuple[int, ...] = (8, 9, 10, 11)
_M_SLICE_INDICES: tuple[int, ...] = (1, 3, 5, 7)
_S_SLICE_INDICES: tuple[int, ...] = (0, 2, 4, 6)
_E_SLICE_SET: frozenset[int] = frozenset(_E_SLICE_INDICES)
_M_SLICE_SET: frozenset[int] = frozenset(_M_SLICE_INDICES)
_S_SLICE_SET: frozenset[int] = frozenset(_S_SLICE_INDICES)

_TETRAD_A: frozenset[int] = frozenset((0, 2, 5, 7))  # URF, ULB, DLF, DRB
_TETRAD_B: frozenset[int] = frozenset((1, 3, 4, 6))  # UFL, UBR, DFR, DBL


def _validate_eo_axis(axis: str) -> CubieCube:
    if axis not in EO_ROTATIONS:
        raise ValueError(f"Invalid EO axis {axis!r}. Expected one of {EO_AXES}.")
    return EO_ROTATIONS[axis]


def _validate_dr_axis(axis: str) -> CubieCube:
    if axis not in DR_ROTATIONS:
        raise ValueError(f"Invalid DR axis {axis!r}. Expected one of {DR_AXES}.")
    return DR_ROTATIONS[axis]


def is_eo(cube: CubieCube, axis: str = "FB") -> bool:
    """Return True if all 12 edges are oriented with respect to ``axis``."""
    rot = _validate_eo_axis(axis)
    rc = cube.conjugate(rot)
    return all(o == 0 for o in rc.eo)


def bad_edges(cube: CubieCube, axis: str = "FB") -> list[str]:
    """Return edge slot names (in the unrotated cube frame) that are misoriented on ``axis``."""
    rot = _validate_eo_axis(axis)
    rc = cube.conjugate(rot)
    orig_slots = [rot.ep[j] for j in range(12) if rc.eo[j] != 0]
    orig_slots.sort()
    return [EDGE_NAMES[i] for i in orig_slots]


def eo_status(cube: CubieCube) -> dict:
    """Compute EO diagnostics for all three axes (FB, RL, UD)."""
    axes_info: dict[str, dict] = {}
    solved_axes: list[str] = []
    for axis in EO_AXES:
        bad = bad_edges(cube, axis)
        ok = len(bad) == 0
        if ok:
            solved_axes.append(axis)
        axes_info[axis] = {
            "is_eo": ok,
            "bad_edge_count": len(bad),
            "bad_edges": bad,
        }
    return {
        "axes": axes_info,
        "solved_axes": solved_axes,
        "is_any_eo": len(solved_axes) > 0,
    }


def is_dr(cube: CubieCube, axis: str = "UD") -> bool:
    """Return True if ``cube`` is in the Domino Reduction subgroup for ``axis``."""
    rot = _validate_dr_axis(axis)
    rc = cube.conjugate(rot)
    return (
        all(c == 0 for c in rc.co)
        and all(e == 0 for e in rc.eo)
        and _E_SLICE_SET.issuperset(rc.ep[8:12])
    )


def dr_status(cube: CubieCube) -> dict:
    """Compute DR diagnostics for all three axes (UD, FB, RL)."""
    eo_map = {axis: is_eo(cube, axis) for axis in EO_AXES}
    axes_info: dict[str, dict] = {}
    solved_axes: list[str] = []
    for axis in DR_AXES:
        rot = DR_ROTATIONS[axis]
        rc = cube.conjugate(rot)
        bad_corners = sum(1 for c in rc.co if c != 0)
        misplaced_slice = sum(1 for idx in _E_SLICE_INDICES if rc.ep[idx] not in _E_SLICE_SET)
        bad_dr_edges = misplaced_slice * 2
        all_eo_ok = all(e == 0 for e in rc.eo)
        ok = (bad_corners == 0) and all_eo_ok and (misplaced_slice == 0)
        if ok:
            solved_axes.append(axis)
        orth_eo_solved = [ax for ax in DR_ORTHOGONAL_EO_AXES[axis] if eo_map[ax]]
        if ok:
            case_label: str | None = "DR"
        elif orth_eo_solved:
            case_label = f"{bad_corners}c{bad_dr_edges}e"
        else:
            case_label = None
        axes_info[axis] = {
            "is_dr": ok,
            "bad_corner_count": bad_corners,
            "misplaced_slice_edges": misplaced_slice,
            "bad_dr_edge_count": bad_dr_edges,
            "eo_axes_solved": orth_eo_solved,
            "dr_case_label": case_label,
        }
    return {
        "axes": axes_info,
        "solved_axes": solved_axes,
        "is_any_dr": len(solved_axes) > 0,
    }


def _compose_perm(p: tuple[int, ...], q: tuple[int, ...]) -> tuple[int, ...]:
    return tuple(p[q[i]] for i in range(len(p)))


def _build_subgroup_graph(
    identity: tuple[int, ...],
    generators: Sequence[tuple[int, ...]],
) -> tuple[dict[tuple[int, ...], int], list[list[int]], list[int]]:
    """Enumerate exact subgroup graph and BFS distances from identity."""
    to_idx: dict[tuple[int, ...], int] = {identity: 0}
    states: list[tuple[int, ...]] = [identity]
    dist: list[int] = [0]
    adj: list[list[int]] = []
    queue: deque[int] = deque([0])
    while queue:
        u = queue.popleft()
        cur = states[u]
        d = dist[u] + 1
        row: list[int] = []
        for g in generators:
            nxt = _compose_perm(cur, g)
            v = to_idx.get(nxt)
            if v is None:
                v = len(states)
                to_idx[nxt] = v
                states.append(nxt)
                dist.append(d)
                queue.append(v)
            row.append(v)
        adj.append(row)
    return to_idx, adj, dist


@lru_cache(maxsize=1)
def _get_htr_tables() -> tuple[
    dict[tuple[int, ...], int],
    list[list[int]],
    list[int],
    dict[tuple[int, ...], int],
    list[list[int]],
    list[int],
]:
    """Lazily build exact HTR subgroup tables over {U2, D2, R2, L2, F2, B2}.

    Corner subgroup size is exactly 96 (max distance 4).
    Edge subgroup size is exactly 6912 (max distance 8).
    Joint HTR subgroup size is 96 * 6912 = 663,552.
    """
    c_gens = [MOVE_CUBES[m].cp for m in HALF_TURN_MOVES]
    e_gens = [MOVE_CUBES[m].ep for m in HALF_TURN_MOVES]
    c_to_idx, c_adj, c_dist = _build_subgroup_graph(tuple(range(8)), c_gens)
    e_to_idx, e_adj, e_dist = _build_subgroup_graph(tuple(range(12)), e_gens)
    return c_to_idx, c_adj, c_dist, e_to_idx, e_adj, e_dist


def _slice_parity(ep: Sequence[int], indices: Sequence[int]) -> int:
    mapping = {orig: pos for pos, orig in enumerate(indices)}
    local = [mapping[ep[i]] for i in indices]
    return perm_parity(local)


def is_htr(cube: CubieCube) -> bool:
    """Return True if ``cube`` belongs strictly to <U2, D2, R2, L2, F2, B2>."""
    if any(c != 0 for c in cube.co) or any(e != 0 for e in cube.eo):
        return False
    c_to_idx, _, _, e_to_idx, _, _ = _get_htr_tables()
    return cube.cp in c_to_idx and cube.ep in e_to_idx


def htr_status(cube: CubieCube) -> dict:
    """Return detailed HTR diagnostics, including fake-HTR detection."""
    c_to_idx, _, c_dist, e_to_idx, _, e_dist = _get_htr_tables()
    all_three_dr = is_dr(cube, "UD") and is_dr(cube, "FB") and is_dr(cube, "RL")

    corners_in_tetrads = (
        {cube.cp[i] for i in _TETRAD_A} == _TETRAD_A
        and {cube.cp[i] for i in _TETRAD_B} == _TETRAD_B
    )
    oriented = all(c == 0 for c in cube.co) and all(e == 0 for e in cube.eo)
    c_idx = c_to_idx.get(cube.cp) if oriented else None
    e_idx = e_to_idx.get(cube.ep) if oriented else None
    corners_in_htr = c_idx is not None

    edges_in_slices = (
        _E_SLICE_SET.issuperset(cube.ep[8:12])
        and _M_SLICE_SET.issuperset(cube.ep[i] for i in _M_SLICE_INDICES)
        and _S_SLICE_SET.issuperset(cube.ep[i] for i in _S_SLICE_INDICES)
    )
    if edges_in_slices:
        total_slice_parity = (
            _slice_parity(cube.ep, _E_SLICE_INDICES)
            + _slice_parity(cube.ep, _M_SLICE_INDICES)
            + _slice_parity(cube.ep, _S_SLICE_INDICES)
        )
        edge_slice_parity_even = (total_slice_parity % 2) == 0
    else:
        edge_slice_parity_even = False

    htr_ok = (c_idx is not None) and (e_idx is not None)
    is_fake_htr = all_three_dr and corners_in_tetrads and not htr_ok

    return {
        "is_htr": htr_ok,
        "is_fake_htr": is_fake_htr,
        "all_three_dr": all_three_dr,
        "corners_in_tetrads": corners_in_tetrads,
        "corners_in_htr_subgroup": corners_in_htr,
        "edges_in_slices": edges_in_slices,
        "edge_slice_parity_even": edge_slice_parity_even,
        "htr_corner_distance": c_dist[c_idx] if c_idx is not None else None,
        "htr_edge_distance": e_dist[e_idx] if e_idx is not None else None,
    }
