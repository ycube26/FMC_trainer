"""Exact optimal EO, DR-to-HTR, DR-finish, leave-slice, slice-insertion, and HTR-finish solvers."""

from __future__ import annotations

from collections import defaultdict, deque
from functools import lru_cache
from itertools import combinations
from typing import Sequence

from .cube import MOVE_CUBES, ROT_X, ROT_Y, ROT_Z, CubieCube, perm_parity
from .moves import (
    ALL_MOVES,
    AXIS_FACES,
    HALF_TURN_MOVES,
    Move,
    cancel_moves,
    format_moves,
    invert_moves,
    parse_moves,
)
from .niss import evaluate_niss
from .subgroups import (
    DR_AXES,
    DR_ROTATIONS,
    EO_AXES,
    EO_ROTATIONS,
    _get_htr_tables,
    is_dr,
    is_eo,
    is_htr,
)

# Canonical indices into ALL_MOVES (U, U2, U', D, D2, D', R, R2, R', L, L2, L', F, F2, F', B, B2, B').
_ALL_MOVE_CUBES: tuple[CubieCube, ...] = tuple(MOVE_CUBES[m] for m in ALL_MOVES)
_MOVE_FACES: tuple[int, ...] = tuple(i // 3 for i in range(18))
_MOVE_AXES: tuple[int, ...] = tuple(i // 6 for i in range(18))
_FB_QUARTER_TURN_INDICES: frozenset[int] = frozenset((12, 14, 15, 17))  # F, F', B, B'

# Half-turn canonical opposite pairing: (U2, D2)=0/1, (R2, L2)=2/3, (F2, B2)=4/5.


def _eo_coord(eo: tuple[int, ...] | list[int]) -> int:
    coord = 0
    for i in range(11):
        if eo[i]:
            coord |= 1 << i
    return coord


def _coord_to_eo(coord: int) -> tuple[int, ...]:
    bits = [(coord >> i) & 1 for i in range(11)]
    bits.append(sum(bits) & 1)
    return tuple(bits)


@lru_cache(maxsize=1)
def _get_eo_tables() -> tuple[list[list[int]], list[int]]:
    """Build 2048-state EO transition table and exact BFS distance table."""
    trans: list[list[int]] = [[0] * 18 for _ in range(2048)]
    move_cubes = [MOVE_CUBES[m] for m in ALL_MOVES]
    for coord in range(2048):
        eo = _coord_to_eo(coord)
        row = trans[coord]
        for m_idx, mc in enumerate(move_cubes):
            new_coord = 0
            for i in range(11):
                if eo[mc.ep[i]] ^ mc.eo[i]:
                    new_coord |= 1 << i
            row[m_idx] = new_coord

    # Reverse transition table (move m^-1 maps target -> source).
    inv_move_idx = [
        (m_idx // 3) * 3 + (2 - (m_idx % 3)) for m_idx in range(18)
    ]
    dist = [-1] * 2048
    dist[0] = 0
    queue: deque[int] = deque([0])
    while queue:
        u = queue.popleft()
        nd = dist[u] + 1
        row = trans[u]
        for m_idx in range(18):
            v = row[inv_move_idx[m_idx]]
            if dist[v] == -1:
                dist[v] = nd
                queue.append(v)
    return trans, dist


def _face_map_from_conj(rot: CubieCube) -> dict[str, str]:
    """Map a face in the conjugated frame back to the original cube frame.

    Finds ``orig_face`` such that ``orig_move.conjugate(rot) == conj_move``.
    """
    rot_inv = rot.inverse()
    mapping: dict[str, str] = {}
    for conj_f in ("U", "D", "R", "L", "F", "B"):
        conj_cube = MOVE_CUBES[Move(conj_f, 1)]
        target = conj_cube.conjugate(rot_inv)
        for orig_f in ("U", "D", "R", "L", "F", "B"):
            if MOVE_CUBES[Move(orig_f, 1)] == target:
                mapping[conj_f] = orig_f
                break
    return mapping


_AXIS_FACE_MAPS: dict[str, dict[str, str]] = {
    axis: _face_map_from_conj(rot) for axis, rot in EO_ROTATIONS.items()
}


def eo_distance(cube: CubieCube, axis: str = "FB") -> int:
    """Return exact minimum HTM moves needed to solve EO on ``axis`` (normal side)."""
    if axis not in EO_ROTATIONS:
        raise ValueError(f"Invalid EO axis {axis!r}. Expected one of {EO_AXES}.")
    _, dist = _get_eo_tables()
    rc = cube.conjugate(EO_ROTATIONS[axis])
    return dist[_eo_coord(rc.eo)]


def _search_eos_for_coord(
    start_coord: int,
    max_extra_moves: int,
    max_solutions: int,
) -> list[list[int]]:
    trans, dist = _get_eo_tables()
    min_d = dist[start_coord]
    if min_d == 0:
        return [[]]

    solutions: list[list[int]] = []
    path: list[int] = []

    def dfs(coord: int, g: int, bound: int, last_face: int, last_axis: int) -> None:
        if len(solutions) >= max_solutions:
            return
        h = dist[coord]
        if g + h > bound:
            return
        if coord == 0:
            if g == bound:
                solutions.append(list(path))
            return
        remaining = bound - g
        row = trans[coord]
        for m_idx in range(18):
            if remaining == 1 and m_idx not in _FB_QUARTER_TURN_INDICES:
                continue
            face = _MOVE_FACES[m_idx]
            if face == last_face:
                continue
            axis = _MOVE_AXES[m_idx]
            if axis == last_axis and face < last_face:
                continue
            path.append(m_idx)
            dfs(row[m_idx], g + 1, bound, face, axis)
            path.pop()
            if len(solutions) >= max_solutions:
                return

    for bound in range(min_d, min_d + max_extra_moves + 1):
        dfs(start_coord, 0, bound, -1, -1)
        if len(solutions) >= max_solutions:
            break
    return solutions


def _search_eos_exact(
    start_coord: int,
    target_d: int,
    max_solutions: int,
) -> list[list[int]]:
    """Find up to ``max_solutions`` EO sequences reaching solved EO at exact depth ``target_d``."""
    trans, dist = _get_eo_tables()
    if target_d == 0:
        return [[]] if start_coord == 0 else []
    if dist[start_coord] > target_d:
        return []

    solutions: list[list[int]] = []
    path: list[int] = []

    def dfs(coord: int, g: int, last_face: int, last_axis: int) -> None:
        if len(solutions) >= max_solutions:
            return
        h = dist[coord]
        if g + h > target_d:
            return
        if coord == 0:
            if g == target_d:
                solutions.append(list(path))
            return
        remaining = target_d - g
        row = trans[coord]
        for m_idx in range(18):
            if remaining == 1 and m_idx not in _FB_QUARTER_TURN_INDICES:
                continue
            face = _MOVE_FACES[m_idx]
            if face == last_face:
                continue
            axis = _MOVE_AXES[m_idx]
            if axis == last_axis and face < last_face:
                continue
            path.append(m_idx)
            dfs(row[m_idx], g + 1, face, axis)
            path.pop()
            if len(solutions) >= max_solutions:
                return

    dfs(start_coord, 0, -1, -1)
    return solutions


def find_optimal_eos(
    cube: CubieCube,
    axes: tuple[str, ...] = EO_AXES,
    include_inverse: bool = True,
    max_extra_moves: int = 0,
    max_solutions_per_axis_side: int | None = 5,
    include_niss: bool = False,
    max_niss_per_axis: int | None = 10,
    max_htm: int | None = None,
) -> list[dict]:
    """Find optimal (and optionally near-optimal / mid-EO NISS) EOs across axes and sides."""
    if max_htm is not None and max_htm < 0:
        raise ValueError("max_htm must be >= 0.")
    sol_cap = 10**9 if max_solutions_per_axis_side is None else max_solutions_per_axis_side

    results: list[dict] = []
    sides: list[tuple[str, CubieCube]] = [("normal", cube)]
    if include_inverse:
        sides.append(("inverse", cube.inverse()))

    for axis in axes:
        if axis not in EO_ROTATIONS:
            raise ValueError(f"Invalid EO axis {axis!r}. Expected one of {EO_AXES}.")

    _, eo_dist = _get_eo_tables()
    eo_cap: int | None = None
    if max_htm is not None:
        global_min = min(
            eo_dist[_eo_coord(base_cube.conjugate(EO_ROTATIONS[axis]).eo)]
            for axis in axes
            for _, base_cube in sides
        )
        eo_cap = max(global_min, min(max_htm, global_min + max(2, max_extra_moves)))

    for axis in axes:
        rot = EO_ROTATIONS[axis]
        face_map = _AXIS_FACE_MAPS[axis]
        for side, base_cube in sides:
            rc = base_cube.conjugate(rot)
            coord = _eo_coord(rc.eo)
            if eo_cap is not None:
                raw_sols: list[list[int]] = []
                d0 = eo_dist[coord]
                for td in range(d0, eo_cap + 1):
                    rem = sol_cap - len(raw_sols)
                    if rem <= 0:
                        break
                    raw_sols.extend(_search_eos_exact(coord, td, rem))
            else:
                raw_sols = _search_eos_for_coord(
                    coord, max_extra_moves, sol_cap
                )
            for idx_seq in raw_sols:
                mapped = [
                    Move(face_map[ALL_MOVES[i].face], ALL_MOVES[i].power)
                    for i in idx_seq
                ]
                moves_str = format_moves(mapped)
                if side == "inverse":
                    niss_str = f"({moves_str})" if moves_str else "()"
                else:
                    niss_str = moves_str
                results.append(
                    {
                        "axis": axis,
                        "side": side,
                        "moves": moves_str,
                        "niss_notation": niss_str,
                        "htm": len(mapped),
                    }
                )

    if include_niss and include_inverse and (max_niss_per_axis is None or max_niss_per_axis > 0):
        _, dist = _get_eo_tables()
        seen_niss: set[tuple[str, str, str]] = set()
        if max_niss_per_axis is None:
            niss_axis_cap = 10**9
            niss_quota = 10**9
            comp_cap = 10**9
        else:
            niss_axis_cap = max_niss_per_axis
            niss_quota = 12 if eo_cap is not None else 3
            comp_cap = 3 if eo_cap is not None else 2
        for axis in axes:
            rot = EO_ROTATIONS[axis]
            face_map = _AXIS_FACE_MAPS[axis]
            rc = cube.conjugate(rot)
            rc_inv = rc.inverse()
            best_d = min(dist[_eo_coord(rc.eo)], dist[_eo_coord(rc_inv.eo)])
            if best_d <= 1 and eo_cap is None:
                continue

            for base in (rc, rc_inv):
                for m_idx in range(18):
                    d2 = 1 + dist[_eo_coord(base.compose(_ALL_MOVE_CUBES[m_idx]).inverse().eo)]
                    if d2 < best_d:
                        best_d = d2

            def _fmt_eo(seq: list[int]) -> str:
                return format_moves(
                    [Move(face_map[ALL_MOVES[i].face], ALL_MOVES[i].power) for i in seq]
                )

            added_axis = 0

            def _collect_niss_eo(
                base: CubieCube,
                prefix_is_normal: bool,
                target_d: int,
                max_k: int,
                quota: int,
            ) -> None:
                nonlocal added_axis
                added = 0
                path: list[int] = []

                def dfs(cur: CubieCube, k: int, tk: int, lf: int, la: int) -> None:
                    nonlocal added, added_axis
                    if added >= quota or added_axis >= niss_axis_cap:
                        return
                    if k == tk:
                        oc = _eo_coord(cur.inverse().eo)
                        need = target_d - tk
                        if dist[oc] <= need:
                            comps = _search_eos_exact(oc, need, min(comp_cap, quota - added))
                            ps = _fmt_eo(path)
                            for comp in comps:
                                cs = _fmt_eo(comp)
                                ns, invs = (ps, cs) if prefix_is_normal else (cs, ps)
                                key = (axis, ns, invs)
                                if key in seen_niss:
                                    continue
                                seen_niss.add(key)
                                niss_str = f"{ps} ({cs})" if prefix_is_normal else f"({ps}) {cs}"
                                results.append(
                                    {
                                        "axis": axis,
                                        "side": "niss",
                                        "moves": "",
                                        "normal_moves": ns,
                                        "inverse_moves": invs,
                                        "niss_notation": niss_str,
                                        "htm": target_d,
                                    }
                                )
                                added += 1
                                added_axis += 1
                                if added >= quota or added_axis >= niss_axis_cap:
                                    return
                        return
                    for m_idx in range(18):
                        face = _MOVE_FACES[m_idx]
                        if face == lf:
                            continue
                        ax = _MOVE_AXES[m_idx]
                        if ax == la and face < lf:
                            continue
                        path.append(m_idx)
                        dfs(cur.compose(_ALL_MOVE_CUBES[m_idx]), k + 1, tk, face, ax)
                        path.pop()
                        if added >= quota or added_axis >= niss_axis_cap:
                            return

                for tk in range(1, max_k + 1):
                    if tk >= target_d or added >= quota or added_axis >= niss_axis_cap:
                        break
                    dfs(base, 0, tk, -1, -1)

            niss_hi = eo_cap if eo_cap is not None else (best_d + max_extra_moves)
            for td in range(max(2, best_d), niss_hi + 1):
                if added_axis >= niss_axis_cap:
                    continue
                _collect_niss_eo(rc, True, td, min(2, td // 2), niss_quota)
                _collect_niss_eo(rc_inv, False, td, min(2, (td - 1) // 2), niss_quota)

    results.sort(key=lambda item: (item["htm"], item["axis"], item["side"], item["niss_notation"]))
    return results


def _solve_htr_finish_bounded(cube: CubieCube, max_bound: int = 16) -> dict | None:
    """Find an optimal half-turn finish within ``max_bound`` HTM, or ``None`` if exceeded.

    Raises ``ValueError`` if ``cube`` is not in ``<U2, D2, R2, L2, F2, B2>``.
    """
    if not is_htr(cube):
        raise ValueError("Cube is not in HTR (<U2, D2, R2, L2, F2, B2>).")

    c_to_idx, c_adj, c_dist, e_to_idx, e_adj, e_dist = _get_htr_tables()
    c0 = c_to_idx[cube.cp]
    e0 = e_to_idx[cube.ep]
    if c0 == 0 and e0 == 0:
        return {"moves": "", "htm": 0, "nodes_expanded": 1}

    bound = max(c_dist[c0], e_dist[e0])
    if bound > max_bound:
        return None

    nodes = 0
    path: list[int] = []

    def dfs(c: int, e: int, g: int, b: int, last: int) -> bool:
        nonlocal nodes
        nodes += 1
        hc = c_dist[c]
        he = e_dist[e]
        h = hc if hc > he else he
        if g + h > b:
            return False
        if h == 0:
            return True
        cr = c_adj[c]
        er = e_adj[e]
        for m in range(6):
            if m == last:
                continue
            if last >= 0 and (m ^ 1) == last and m < last:
                continue
            path.append(m)
            if dfs(cr[m], er[m], g + 1, b, m):
                return True
            path.pop()
        return False

    while bound <= max_bound:
        if dfs(c0, e0, 0, bound, -1):
            moves_str = format_moves([HALF_TURN_MOVES[m] for m in path])
            return {"moves": moves_str, "htm": len(path), "nodes_expanded": nodes}
        bound += 1

    return None


def solve_htr_finish(cube: CubieCube) -> dict:
    """Find an optimal half-turn finish for a cube strictly inside HTR.

    Raises ``ValueError`` if ``cube`` is not in ``<U2, D2, R2, L2, F2, B2>``.
    """
    result = _solve_htr_finish_bounded(cube, max_bound=16)
    if result is None:
        raise RuntimeError("HTR finish search exceeded depth bound of 16.")
    return result


# ---------------------------------------------------------------------------
# Exact DR -> HTR solver (index [G_DR : G_HTR] = 29,400)
# ---------------------------------------------------------------------------

_DR_UD_MOVES: tuple[Move, ...] = tuple(
    m for m in ALL_MOVES if m.axis == "UD" or m.is_half_turn
)
_DR_UD_MOVE_CUBES: tuple[CubieCube, ...] = tuple(MOVE_CUBES[m] for m in _DR_UD_MOVES)
_DR_UD_FACES: tuple[str, ...] = tuple(m.face for m in _DR_UD_MOVES)
_DR_UD_AXES: tuple[str, ...] = tuple(m.axis for m in _DR_UD_MOVES)
_FACE_ORDER: dict[str, int] = {"U": 0, "D": 1, "R": 2, "L": 3, "F": 4, "B": 5}
_DR_UD_FACE_ORDER: tuple[int, ...] = tuple(_FACE_ORDER[m.face] for m in _DR_UD_MOVES)
_DR_UD_QT_INDICES: frozenset[int] = frozenset(
    i for i, m in enumerate(_DR_UD_MOVES) if m.is_quarter_turn
)
_DR_UD_INV_IDX: tuple[int, ...] = tuple(
    _DR_UD_MOVES.index(m.inverse()) for m in _DR_UD_MOVES
)
_DR_UD_NEXT_MOVES: tuple[tuple[int, ...], ...] = tuple(
    tuple(
        m
        for m in range(10)
        if _DR_UD_FACES[m] != _DR_UD_FACES[lm]
        and not (
            _DR_UD_AXES[m] == _DR_UD_AXES[lm]
            and _DR_UD_FACE_ORDER[m] < _DR_UD_FACE_ORDER[lm]
        )
    )
    for lm in range(10)
) + (tuple(range(10)),)
_DR_AXIS_FACE_MAPS: dict[str, dict[str, str]] = {
    axis: _face_map_from_conj(rot) for axis, rot in DR_ROTATIONS.items()
}

_TETRAD_A_SET: frozenset[int] = frozenset((0, 2, 5, 7))
_M_SLICE_SET: frozenset[int] = frozenset((1, 3, 5, 7))
_M_LOCAL_MAP: dict[int, int] = {1: 0, 3: 1, 5: 2, 7: 3}
_S_LOCAL_MAP: dict[int, int] = {0: 0, 2: 1, 4: 2, 6: 3}
_E_LOCAL_MAP: dict[int, int] = {8: 0, 9: 1, 10: 2, 11: 3}
_DR_HTR_EDGE_COUNT: int = 140


def _inv_perm(p: tuple[int, ...]) -> tuple[int, ...]:
    out = [0] * len(p)
    for i, v in enumerate(p):
        out[v] = i
    return tuple(out)


def _corner_coset_rep(
    cp: tuple[int, ...],
    key_to_h: dict[tuple[int, int, int, int, int], tuple[int, ...]],
) -> tuple[int, ...]:
    a_vals: list[int] = []
    b0 = -1
    for v in cp:
        if v in _TETRAD_A_SET:
            a_vals.append(v)
        elif b0 == -1:
            b0 = v
    h = key_to_h[(a_vals[0], a_vals[1], a_vals[2], a_vals[3], b0)]
    return tuple(h[v] for v in cp)


def _edge_coset_rep(ep: tuple[int, ...]) -> tuple[int, int]:
    mask = 0
    m_loc: list[int] = []
    s_loc: list[int] = []
    for i in range(8):
        v = ep[i]
        if v in _M_SLICE_SET:
            mask |= 1 << i
            m_loc.append(_M_LOCAL_MAP[v])
        else:
            s_loc.append(_S_LOCAL_MAP[v])
    e_loc = [_E_LOCAL_MAP[ep[i]] for i in range(8, 12)]
    parity = (perm_parity(m_loc) + perm_parity(s_loc) + perm_parity(e_loc)) & 1
    return (mask, parity)


@lru_cache(maxsize=1)
def _get_dr_to_htr_tables() -> tuple[
    dict[tuple[int, int, int, int, int], tuple[int, ...]],
    dict[tuple[int, ...], int],
    list[list[int]],
    dict[tuple[int, int], int],
    list[list[int]],
    list[int],
]:
    """Lazily build exact UD DR -> HTR right-coset transition and distance tables.

    420 corner cosets x 140 edge cosets (29,400 parity-valid reachable states, max depth 13).
    """
    c_to_idx = _get_htr_tables()[0]
    key_to_h: dict[tuple[int, int, int, int, int], tuple[int, ...]] = {}
    for h in c_to_idx:
        h_inv = _inv_perm(h)
        key_to_h[(h_inv[0], h_inv[2], h_inv[5], h_inv[7], h_inv[1])] = h

    c0 = _corner_coset_rep(tuple(range(8)), key_to_h)
    c_map: dict[tuple[int, ...], int] = {c0: 0}
    c_states: list[tuple[int, ...]] = [c0]
    c_adj: list[list[int]] = []
    q: deque[int] = deque([0])
    while q:
        u = q.popleft()
        cp = c_states[u]
        row: list[int] = []
        for mc in _DR_UD_MOVE_CUBES:
            rep = _corner_coset_rep(tuple(cp[mc.cp[i]] for i in range(8)), key_to_h)
            v = c_map.get(rep)
            if v is None:
                v = len(c_states)
                c_map[rep] = v
                c_states.append(rep)
                q.append(v)
            row.append(v)
        c_adj.append(row)

    e0_ep = tuple(range(12))
    e0 = _edge_coset_rep(e0_ep)
    e_map: dict[tuple[int, int], int] = {e0: 0}
    e_reps_ep: list[tuple[int, ...]] = [e0_ep]
    e_adj: list[list[int]] = []
    q = deque([0])
    while q:
        u = q.popleft()
        ep = e_reps_ep[u]
        row = []
        for mc in _DR_UD_MOVE_CUBES:
            nep = tuple(ep[mc.ep[i]] for i in range(12))
            rep = _edge_coset_rep(nep)
            v = e_map.get(rep)
            if v is None:
                v = len(e_reps_ep)
                e_map[rep] = v
                e_reps_ep.append(nep)
                q.append(v)
            row.append(v)
        e_adj.append(row)

    n_e = len(e_reps_ep)
    dist = [-1] * (len(c_states) * n_e)
    dist[0] = 0
    q = deque([0])
    while q:
        u = q.popleft()
        d = dist[u] + 1
        c, e = divmod(u, n_e)
        cr = c_adj[c]
        er = e_adj[e]
        for m in range(10):
            im = _DR_UD_INV_IDX[m]
            v = cr[im] * n_e + er[im]
            if dist[v] == -1:
                dist[v] = d
                q.append(v)

    return key_to_h, c_map, c_adj, e_map, e_adj, dist


def _dr_to_htr_indices(
    cp: tuple[int, ...],
    ep: tuple[int, ...],
) -> tuple[int, int]:
    key_to_h, c_map, _, e_map, _, _ = _get_dr_to_htr_tables()
    return (
        c_map[_corner_coset_rep(cp, key_to_h)],
        e_map[_edge_coset_rep(ep)],
    )


def _search_dr_to_htr_canonical(
    c0: int,
    e0: int,
    target_d: int,
    max_solutions: int,
) -> list[list[int]]:
    _, _, c_adj, _, e_adj, dist = _get_dr_to_htr_tables()
    if target_d == 0:
        return [[]] if dist[c0 * _DR_HTR_EDGE_COUNT + e0] == 0 else []

    solutions: list[list[int]] = []
    path: list[int] = []

    def dfs(c: int, e: int, g: int, last_face: str, last_axis: str, last_order: int) -> None:
        if len(solutions) >= max_solutions:
            return
        h = dist[c * _DR_HTR_EDGE_COUNT + e]
        if g + h > target_d:
            return
        if h == 0:
            if g == target_d:
                solutions.append(list(path))
            return
        remaining = target_d - g
        cr = c_adj[c]
        er = e_adj[e]
        for m in range(10):
            if remaining == 1 and m not in _DR_UD_QT_INDICES:
                continue
            face = _DR_UD_FACES[m]
            if face == last_face:
                continue
            axis = _DR_UD_AXES[m]
            order = _DR_UD_FACE_ORDER[m]
            if axis == last_axis and order < last_order:
                continue
            path.append(m)
            dfs(cr[m], er[m], g + 1, face, axis, order)
            path.pop()
            if len(solutions) >= max_solutions:
                return

    dfs(c0, e0, 0, "", "", -1)
    return solutions


def dr_to_htr_distance(cube: CubieCube, axis: str = "UD") -> int:
    """Return exact minimum HTM moves from DR on ``axis`` to HTR (normal side).

    Raises ``ValueError`` if ``axis`` is invalid or ``cube`` is not in DR on ``axis``.
    """
    if axis not in DR_ROTATIONS:
        raise ValueError(f"Invalid DR axis {axis!r}. Expected one of {DR_AXES}.")
    if not is_dr(cube, axis):
        raise ValueError(f"Cube is not in DR on axis {axis!r}.")
    rc = cube.conjugate(DR_ROTATIONS[axis])
    _, _, _, _, _, dist = _get_dr_to_htr_tables()
    c_idx, e_idx = _dr_to_htr_indices(rc.cp, rc.ep)
    return dist[c_idx * _DR_HTR_EDGE_COUNT + e_idx]


@lru_cache(maxsize=1)
def _get_dr_fast_tables() -> tuple[
    list[int],
    list[int],
    list[int],
    list[int],
    list[int],
    list[int],
    list[int],
]:
    """Build O(1) DR->HTR coset and inverse lookup tables indexed by DR finish coords."""
    key_to_h, c_map, _, e_map, _, _ = _get_dr_to_htr_tables()
    cp_to_idx, _, _, ud_to_idx, _, _, e_to_idx, _, _ = _get_dr_finish_tables()

    n_cp = len(cp_to_idx)
    n_ud = len(ud_to_idx)
    n_e = len(e_to_idx)

    cp_to_htr_c = [0] * n_cp
    cp_inv_idx = [0] * n_cp
    for cp, idx in cp_to_idx.items():
        cp_to_htr_c[idx] = c_map[_corner_coset_rep(cp, key_to_h)]
        cp_inv_idx[idx] = cp_to_idx[_inv_perm(cp)]

    ud_e0 = [0] * n_ud
    ud_e1 = [0] * n_ud
    ud_inv_idx = [0] * n_ud
    e_tail0 = (8, 9, 10, 11)
    e_tail1 = (9, 8, 10, 11)
    for ud, idx in ud_to_idx.items():
        ud_e0[idx] = e_map[_edge_coset_rep(ud + e_tail0)]
        ud_e1[idx] = e_map[_edge_coset_rep(ud + e_tail1)]
        ud_inv_idx[idx] = ud_to_idx[_inv_perm(ud)]

    e_par = [0] * n_e
    e_inv_idx = [0] * n_e
    for ep4, idx in e_to_idx.items():
        e_par[idx] = perm_parity(ep4)
        e_inv_idx[idx] = e_to_idx[_inv_perm(ep4)]

    return cp_to_htr_c, cp_inv_idx, ud_e0, ud_e1, ud_inv_idx, e_par, e_inv_idx


def find_optimal_htrs(
    cube: CubieCube,
    axis: str = "UD",
    include_inverse: bool = True,
    include_niss: bool = True,
    max_solutions: int | None = 5,
    max_extra_moves: int = 0,
    max_target_htm: int | None = None,
    include_standard: bool = True,
    max_dr_finish: int | None = None,
) -> dict:
    """Find exact optimal (and optionally near-optimal) HTR reduction(s) from a DR state.

    Raises ``ValueError`` if ``axis`` is invalid, ``max_solutions < 1``, ``max_extra_moves < 0``,
    or ``cube`` is not in DR.
    """
    if axis not in DR_ROTATIONS:
        raise ValueError(f"Invalid DR axis {axis!r}. Expected one of {DR_AXES}.")
    if max_solutions is not None and max_solutions < 1:
        raise ValueError("max_solutions must be at least 1.")
    if max_extra_moves < 0:
        raise ValueError("max_extra_moves must be >= 0.")
    if not is_dr(cube, axis):
        raise ValueError(f"Cube is not in DR on axis {axis!r}.")
    sol_limit = 10**9 if max_solutions is None else max_solutions

    _, _, _, _, _, dist = _get_dr_to_htr_tables()
    cp_to_idx, cp_adj, cp_dist, ud_to_idx, ud_adj, ud_dist, e_to_idx, e_adj_f, e_dist = (
        _get_dr_finish_tables()
    )
    cp_to_htr_c, cp_inv_idx, ud_e0, ud_e1, ud_inv_idx, e_par, e_inv_idx = _get_dr_fast_tables()
    face_map = _DR_AXIS_FACE_MAPS[axis]

    rc = cube.conjugate(DR_ROTATIONS[axis])
    ci0 = cp_to_idx[rc.cp]
    ui0 = ud_to_idx[rc.ep[:8]]
    ei0 = e_to_idx[(rc.ep[8] - 8, rc.ep[9] - 8, rc.ep[10] - 8, rc.ep[11] - 8)]
    c_norm = cp_to_htr_c[ci0]
    e_norm = ud_e1[ui0] if e_par[ei0] else ud_e0[ui0]
    normal_htm = dist[c_norm * _DR_HTR_EDGE_COUNT + e_norm]

    cii0 = cp_inv_idx[ci0]
    uii0 = ud_inv_idx[ui0]
    eii0 = e_inv_idx[ei0]
    c_inv = cp_to_htr_c[cii0]
    e_inv = ud_e1[uii0] if e_par[eii0] else ud_e0[uii0]
    inverse_htm = dist[c_inv * _DR_HTR_EDGE_COUNT + e_inv]

    if normal_htm == 0:
        return {
            "axis": axis,
            "optimal_htm": 0,
            "optimal_normal_htm": 0,
            "optimal_inverse_htm": 0,
            "solutions": [
                {
                    "axis": axis,
                    "side": "normal",
                    "normal_moves": "",
                    "inverse_moves": "",
                    "niss_notation": "",
                    "htm": 0,
                }
            ],
        }

    def _fmt(idx_seq: list[int]) -> str:
        return format_moves(
            [Move(face_map[_DR_UD_MOVES[i].face], _DR_UD_MOVES[i].power) for i in idx_seq]
        )

    # Phase 1: determine exact optimal HTM via O(1) integer meet-in-the-middle prefix search.
    best_htm = min(normal_htm, inverse_htm) if include_inverse else normal_htm

    def _search_min_prefix(bci: int, bui: int, bei: int) -> None:
        nonlocal best_htm

        def dfs(ci: int, ui: int, ei: int, k: int, target_k: int, lm: int) -> None:
            nonlocal best_htm
            if k == target_k:
                oci = cp_inv_idx[ci]
                oui = ud_inv_idx[ui]
                oei = e_inv_idx[ei]
                hc = cp_to_htr_c[oci]
                he = ud_e1[oui] if e_par[oei] else ud_e0[oui]
                d_other = dist[hc * _DR_HTR_EDGE_COUNT + he]
                if target_k + d_other < best_htm:
                    best_htm = target_k + d_other
                return
            cr = cp_adj[ci]
            ur = ud_adj[ui]
            er = e_adj_f[ei]
            k1 = k + 1
            if k1 == target_k:
                for m in _DR_UD_NEXT_MOVES[lm]:
                    if m in _DR_UD_QT_INDICES:
                        dfs(cr[m], ur[m], er[m], k1, target_k, m)
            else:
                for m in _DR_UD_NEXT_MOVES[lm]:
                    dfs(cr[m], ur[m], er[m], k1, target_k, m)

        target_k = 1
        while target_k * 2 < (
            min(best_htm, max_target_htm + 1) if max_target_htm is not None else best_htm
        ):
            dfs(bci, bui, bei, 0, target_k, 10)
            target_k += 1

    if include_niss and best_htm >= 2:
        _search_min_prefix(ci0, ui0, ei0)
        _search_min_prefix(cii0, uii0, eii0)

    # Phase 2: collect up to max_solutions distinct solutions in [best_htm, upper_d].
    upper_d = best_htm + max_extra_moves
    if max_target_htm is not None:
        upper_d = min(upper_d, max_target_htm)
    solutions: list[dict] = []
    seen: set[tuple[str, str]] = set()

    def _add_solution(
        side: str,
        normal_str: str,
        inverse_str: str,
        htm: int,
        niss_notation: str | None = None,
    ) -> None:
        key = (normal_str, inverse_str)
        if key in seen or len(solutions) >= sol_limit:
            return
        seen.add(key)
        if niss_notation is not None:
            niss_str = niss_notation
        elif side == "normal":
            niss_str = normal_str
        elif side == "inverse":
            niss_str = f"({inverse_str})" if inverse_str else "()"
        else:
            niss_str = f"{normal_str} ({inverse_str})"
        solutions.append(
            {
                "axis": axis,
                "side": side,
                "normal_moves": normal_str,
                "inverse_moves": inverse_str,
                "niss_notation": niss_str,
                "htm": htm,
            }
        )

    def _search_dr_to_htr_pruned(
        start_ci: int,
        start_ui: int,
        start_ei: int,
        depth: int,
        rem_fin: int,
        limit: int,
    ) -> list[list[int]]:
        if limit <= 0:
            return []
        found: list[list[int]] = []
        comp_path: list[int] = []

        def dfs_c(ci: int, ui: int, ei: int, rem: int, lm: int) -> None:
            if len(found) >= limit:
                return
            lim = rem + rem_fin
            if cp_dist[ci] > lim or ud_dist[ui] > lim or e_dist[ei] > lim:
                return
            hc = cp_to_htr_c[ci]
            he = ud_e1[ui] if e_par[ei] else ud_e0[ui]
            if dist[hc * _DR_HTR_EDGE_COUNT + he] > rem:
                return
            if rem == 0:
                found.append(comp_path.copy())
                return
            cr = cp_adj[ci]
            ur = ud_adj[ui]
            er = e_adj_f[ei]
            rem1 = rem - 1
            for m in _DR_UD_NEXT_MOVES[lm]:
                comp_path.append(m)
                dfs_c(cr[m], ur[m], er[m], rem1, m)
                comp_path.pop()
                if len(found) >= limit:
                    return

        dfs_c(start_ci, start_ui, start_ei, depth, 10)
        return found

    def _collect_niss(
        bci: int,
        bui: int,
        bei: int,
        prefix_is_normal: bool,
        target_d: int,
        max_prefix_len: int,
        rem_fin: int | None,
    ) -> None:
        path: list[int] = []

        def dfs(ci: int, ui: int, ei: int, k: int, target_k: int, lm: int) -> None:
            if len(solutions) >= sol_limit:
                return
            if max_dr_finish is not None:
                lim = max_dr_finish - k
                if cp_dist[ci] > lim or ud_dist[ui] > lim or e_dist[ei] > lim:
                    return
            if k == target_k:
                oci = cp_inv_idx[ci]
                oui = ud_inv_idx[ui]
                oei = e_inv_idx[ei]
                oc = cp_to_htr_c[oci]
                oe = ud_e1[oui] if e_par[oei] else ud_e0[oui]
                need = target_d - target_k
                if dist[oc * _DR_HTR_EDGE_COUNT + oe] <= need:
                    if rem_fin is not None:
                        comps = _search_dr_to_htr_pruned(
                            oci, oui, oei, need, rem_fin, sol_limit - len(solutions)
                        )
                    else:
                        comps = _search_dr_to_htr_canonical(
                            oc, oe, need, sol_limit - len(solutions)
                        )
                    prefix_str = _fmt(path)
                    for comp in comps:
                        comp_str = _fmt(comp)
                        if prefix_is_normal:
                            _add_solution(
                                "niss",
                                prefix_str,
                                comp_str,
                                target_d,
                                f"{prefix_str} ({comp_str})",
                            )
                        else:
                            _add_solution(
                                "niss",
                                comp_str,
                                prefix_str,
                                target_d,
                                f"({prefix_str}) {comp_str}",
                            )
                return
            cr = cp_adj[ci]
            ur = ud_adj[ui]
            er = e_adj_f[ei]
            k1 = k + 1
            if k1 == target_k:
                for m in _DR_UD_NEXT_MOVES[lm]:
                    if m not in _DR_UD_QT_INDICES:
                        continue
                    path.append(m)
                    dfs(cr[m], ur[m], er[m], k1, target_k, m)
                    path.pop()
                    if len(solutions) >= sol_limit:
                        return
            else:
                for m in _DR_UD_NEXT_MOVES[lm]:
                    path.append(m)
                    dfs(cr[m], ur[m], er[m], k1, target_k, m)
                    path.pop()
                    if len(solutions) >= sol_limit:
                        return

        for tk in range(1, max_prefix_len + 1):
            if len(solutions) >= sol_limit:
                break
            dfs(bci, bui, bei, 0, tk, 10)

    for target_d in range(best_htm, upper_d + 1):
        rem = sol_limit - len(solutions)
        if rem <= 0:
            break
        rem_fin = (max_dr_finish - target_d) if max_dr_finish is not None else None
        if rem_fin is not None and rem_fin < 0:
            break
        if include_standard:
            reserve_niss = (
                (max_solutions is not None)
                and include_niss
                and max_extra_moves > 0
                and target_d >= 2
            )
            std_budget = max(1, (rem * 2) // 3) if reserve_niss else rem
            both_sides = (normal_htm <= target_d) and (include_inverse and inverse_htm <= target_d)
            n_before = len(solutions)
            if normal_htm <= target_d:
                norm_budget = max(1, (std_budget + 1) // 2) if both_sides else std_budget
                seqs = (
                    _search_dr_to_htr_pruned(ci0, ui0, ei0, target_d, rem_fin, norm_budget)
                    if rem_fin is not None
                    else _search_dr_to_htr_canonical(c_norm, e_norm, target_d, norm_budget)
                )
                for seq in seqs:
                    _add_solution("normal", _fmt(seq), "", target_d)
            left_std = std_budget - (len(solutions) - n_before)
            if include_inverse and inverse_htm <= target_d and left_std > 0:
                seqs = (
                    _search_dr_to_htr_pruned(cii0, uii0, eii0, target_d, rem_fin, left_std)
                    if rem_fin is not None
                    else _search_dr_to_htr_canonical(c_inv, e_inv, target_d, left_std)
                )
                for seq in seqs:
                    _add_solution("inverse", "", _fmt(seq), target_d)
        if include_niss and target_d >= 2 and len(solutions) < sol_limit:
            norm_pref = target_d // 2 if target_d == best_htm else min(2, target_d // 2)
            _collect_niss(ci0, ui0, ei0, True, target_d, norm_pref, rem_fin)
        if include_niss and target_d >= 3 and len(solutions) < sol_limit:
            inv_pref = (
                (target_d - 1) // 2 if target_d == best_htm else min(2, (target_d - 1) // 2)
            )
            _collect_niss(cii0, uii0, eii0, False, target_d, inv_pref, rem_fin)

    return {
        "axis": axis,
        "optimal_htm": best_htm,
        "optimal_normal_htm": normal_htm,
        "optimal_inverse_htm": inverse_htm,
        "solutions": solutions,
    }


_S_SLICE_SLOTS: tuple[int, ...] = (0, 2, 4, 6)
_HALF_TURN_DR_INDICES: tuple[int, ...] = tuple(
    i for i, m in enumerate(_DR_UD_MOVES) if m.is_half_turn
)


@lru_cache(maxsize=1)
def _get_htr_subset_table() -> tuple[list[str], list[int]]:
    """Lazily classify all 420 UD DR corner cosets into standard HTR subsets."""
    _, c_map, c_adj, _, _, _ = _get_dr_to_htr_tables()
    n_c = len(c_map)
    c_states: list[tuple[int, ...]] = [()] * n_c
    for cp, idx in c_map.items():
        c_states[idx] = cp

    # Exact 0-1 BFS for minimum quarter-turn distance to C_HTR.
    qt_dist = [-1] * n_c
    qt_dist[0] = 0
    dq: deque[int] = deque([0])
    while dq:
        u = dq.popleft()
        d = qt_dist[u]
        for m in range(10):
            v = c_adj[u][_DR_UD_INV_IDX[m]]
            w = 1 if m in _DR_UD_QT_INDICES else 0
            if qt_dist[v] == -1 or d + w < qt_dist[v]:
                qt_dist[v] = d + w
                if w == 0:
                    dq.appendleft(v)
                else:
                    dq.append(v)

    # Half-turn connected components (20 orbits / double cosets C_HTR \ S_8 / C_HTR).
    comp = [-1] * n_c
    comps: list[list[int]] = []
    for start in range(n_c):
        if comp[start] != -1:
            continue
        cid = len(comps)
        members: list[int] = []
        q: deque[int] = deque([start])
        comp[start] = cid
        while q:
            u = q.popleft()
            members.append(u)
            for m in _HALF_TURN_DR_INDICES:
                v = c_adj[u][m]
                if comp[v] == -1:
                    comp[v] = cid
                    q.append(v)
        comps.append(members)

    c_subset_labels = [""] * n_c
    c_out_counts = [0] * n_c
    for members in comps:
        rep = c_states[members[0]]
        out = sum(1 for i in range(8) if (i in _TETRAD_A_SET) != (rep[i] in _TETRAD_A_SET))
        bad_min = min(out, 8 - out)
        qtd = qt_dist[members[0]]
        if bad_min == 0:
            subset = f"0c{qtd}"
        elif bad_min == 2:
            subset = f"2c{qtd}"
        else:
            one_face = any(
                sum(
                    1
                    for i in range(4)
                    if (i in _TETRAD_A_SET) != (c_states[u][i] in _TETRAD_A_SET)
                )
                in (0, 4)
                for u in members
            )
            subset = f"4{'a' if one_face else 'b'}{qtd}"
        for u in members:
            c_subset_labels[u] = subset
            c_out_counts[u] = out

    return c_subset_labels, c_out_counts


def htr_case(cube: CubieCube, axis: str = "UD") -> dict:
    """Classify a DR state's HTR subset and aligned bad-edge count (e.g., '2c3 2e').

    Raises ``ValueError`` if ``axis`` is invalid or ``cube`` is not in DR on ``axis``.
    """
    if axis not in DR_ROTATIONS:
        raise ValueError(f"Invalid DR axis {axis!r}. Expected one of {DR_AXES}.")
    if not is_dr(cube, axis):
        raise ValueError(f"Cube is not in DR on axis {axis!r}.")

    key_to_h, c_map, _, _, _, _ = _get_dr_to_htr_tables()
    c_subset_labels, c_out_counts = _get_htr_subset_table()
    rc = cube.conjugate(DR_ROTATIONS[axis])
    c_idx = c_map[_corner_coset_rep(rc.cp, key_to_h)]
    corner_subset = c_subset_labels[c_idx]
    out = c_out_counts[c_idx]

    raw_e = 2 * sum(1 for i in _S_SLICE_SLOTS if rc.ep[i] in _M_SLICE_SET)
    if out > 4:
        bad_edges = 8 - raw_e
    elif out == 4:
        bad_edges = min(raw_e, 8 - raw_e)
    else:
        bad_edges = raw_e

    return {
        "axis": axis,
        "corner_subset": corner_subset,
        "bad_edges": bad_edges,
        "label": f"{corner_subset} {bad_edges}e",
    }


# ---------------------------------------------------------------------------
# Exact DR finish solver (Kociemba Phase 2 IDA* over <U, D, R2, L2, F2, B2>)
# ---------------------------------------------------------------------------

def _build_dr_perm_bfs(
    n_elems: int,
    move_perms: list[tuple[int, ...]],
) -> tuple[dict[tuple[int, ...], int], list[list[int]], list[int]]:
    """Build exact permutation BFS tables over DR moves from identity."""
    start = tuple(range(n_elems))
    to_idx: dict[tuple[int, ...], int] = {start: 0}
    states: list[tuple[int, ...]] = [start]
    dist: list[int] = [0]
    adj: list[list[int]] = []
    q: deque[int] = deque([0])
    while q:
        u = q.popleft()
        cur = states[u]
        d = dist[u] + 1
        row: list[int] = []
        for mp in move_perms:
            nxt = tuple(cur[mp[i]] for i in range(n_elems))
            v = to_idx.get(nxt)
            if v is None:
                v = len(states)
                to_idx[nxt] = v
                states.append(nxt)
                dist.append(d)
                q.append(v)
            row.append(v)
        adj.append(row)
    return to_idx, adj, dist


@lru_cache(maxsize=1)
def _get_dr_finish_tables() -> tuple[
    dict[tuple[int, ...], int],
    list[list[int]],
    list[int],
    dict[tuple[int, ...], int],
    list[list[int]],
    list[int],
    dict[tuple[int, ...], int],
    list[list[int]],
    list[int],
]:
    """Lazily build Phase 2 permutation pruning tables over UD DR moves.

    Corner perm: 40,320 states (max depth 13).
    UD edge perm: 40,320 states (max depth 8).
    E-slice edge perm: 24 states (max depth 4).
    """
    cp_to_idx, cp_adj, cp_dist = _build_dr_perm_bfs(
        8, [mc.cp for mc in _DR_UD_MOVE_CUBES]
    )
    ud_to_idx, ud_adj, ud_dist = _build_dr_perm_bfs(
        8, [mc.ep[:8] for mc in _DR_UD_MOVE_CUBES]
    )
    e_to_idx, e_adj, e_dist = _build_dr_perm_bfs(
        4, [tuple(x - 8 for x in mc.ep[8:12]) for mc in _DR_UD_MOVE_CUBES]
    )
    return (
        cp_to_idx,
        cp_adj,
        cp_dist,
        ud_to_idx,
        ud_adj,
        ud_dist,
        e_to_idx,
        e_adj,
        e_dist,
    )


def _solve_dr_finish_coords(
    c0: int,
    u0: int,
    e0: int,
    axis: str,
    max_bound: int,
) -> list[Move] | None:
    """Find an optimal DR finish directly from UD DR finish coordinates."""
    if max_bound < 0:
        return None
    _, _, cp_dist, _, _, ud_dist, _, _, e_dist = _get_dr_finish_tables()
    cp_adj = _get_dr_finish_tables()[1]
    ud_adj = _get_dr_finish_tables()[4]
    e_adj = _get_dr_finish_tables()[7]
    _, _, hc_adj, _, he_adj, htr_dist = _get_dr_to_htr_tables()
    cp_to_htr_c, _, ud_e0, ud_e1, _, e_par, _ = _get_dr_fast_tables()

    hc0 = cp_to_htr_c[c0]
    he0 = ud_e1[u0] if e_par[e0] else ud_e0[u0]
    h0 = cp_dist[c0]
    hu = ud_dist[u0]
    if hu > h0:
        h0 = hu
    he_d = e_dist[e0]
    if he_d > h0:
        h0 = he_d
    hh = htr_dist[hc0 * _DR_HTR_EDGE_COUNT + he0]
    if hh > h0:
        h0 = hh
    if h0 > max_bound:
        return None
    if h0 == 0:
        return []

    path: list[int] = []

    def dfs(c: int, u: int, e: int, hc: int, he: int, rem: int, lm: int) -> bool:
        cr = cp_adj[c]
        ur = ud_adj[u]
        er = e_adj[e]
        hcr = hc_adj[hc]
        her = he_adj[he]
        rem1 = rem - 1
        for m in _DR_UD_NEXT_MOVES[lm]:
            nc = cr[m]
            if cp_dist[nc] > rem1:
                continue
            nu = ur[m]
            if ud_dist[nu] > rem1:
                continue
            ne = er[m]
            if e_dist[ne] > rem1:
                continue
            nhc = hcr[m]
            nhe = her[m]
            if htr_dist[nhc * _DR_HTR_EDGE_COUNT + nhe] > rem1:
                continue
            path.append(m)
            if rem1 == 0 or dfs(nc, nu, ne, nhc, nhe, rem1, m):
                return True
            path.pop()
        return False

    fmap = _DR_AXIS_FACE_MAPS[axis]
    for bound in range(h0, max_bound + 1):
        path.clear()
        if dfs(c0, u0, e0, hc0, he0, bound, 10):
            return [Move(fmap[_DR_UD_MOVES[m].face], _DR_UD_MOVES[m].power) for m in path]
    return None


def _solve_dr_finish_bounded(
    cube: CubieCube,
    axis: str = "UD",
    max_bound: int = 18,
) -> dict | None:
    """Find an optimal DR finish within ``max_bound`` HTM, or ``None`` if exceeded."""
    if axis not in DR_ROTATIONS:
        raise ValueError(f"Invalid DR axis {axis!r}. Expected one of {DR_AXES}.")
    if not is_dr(cube, axis):
        raise ValueError(f"Cube is not in DR on axis {axis!r}.")

    (
        cp_to_idx,
        cp_adj,
        cp_dist,
        ud_to_idx,
        ud_adj,
        ud_dist,
        e_to_idx,
        e_adj,
        e_dist,
    ) = _get_dr_finish_tables()
    _, _, hc_adj, _, he_adj, htr_dist = _get_dr_to_htr_tables()
    cp_to_htr_c, _, ud_e0, ud_e1, _, e_par, _ = _get_dr_fast_tables()

    rc = cube.conjugate(DR_ROTATIONS[axis])
    c0 = cp_to_idx[rc.cp]
    u0 = ud_to_idx[rc.ep[:8]]
    e0 = e_to_idx[(rc.ep[8] - 8, rc.ep[9] - 8, rc.ep[10] - 8, rc.ep[11] - 8)]
    hc0 = cp_to_htr_c[c0]
    he0 = ud_e1[u0] if e_par[e0] else ud_e0[u0]

    h0 = cp_dist[c0]
    hu = ud_dist[u0]
    if hu > h0:
        h0 = hu
    he_d = e_dist[e0]
    if he_d > h0:
        h0 = he_d
    hh = htr_dist[hc0 * _DR_HTR_EDGE_COUNT + he0]
    if hh > h0:
        h0 = hh
    if h0 > max_bound:
        return None
    if h0 == 0:
        return {"moves": "", "htm": 0, "nodes_expanded": 1}

    nodes = 0
    path: list[int] = []

    def dfs(c: int, u: int, e: int, hc: int, he: int, rem: int, lm: int) -> bool:
        nonlocal nodes
        nodes += 1
        cr = cp_adj[c]
        ur = ud_adj[u]
        er = e_adj[e]
        hcr = hc_adj[hc]
        her = he_adj[he]
        rem1 = rem - 1
        for m in _DR_UD_NEXT_MOVES[lm]:
            nc = cr[m]
            if cp_dist[nc] > rem1:
                continue
            nu = ur[m]
            if ud_dist[nu] > rem1:
                continue
            ne = er[m]
            if e_dist[ne] > rem1:
                continue
            nhc = hcr[m]
            nhe = her[m]
            if htr_dist[nhc * _DR_HTR_EDGE_COUNT + nhe] > rem1:
                continue
            path.append(m)
            if rem1 == 0 or dfs(nc, nu, ne, nhc, nhe, rem1, m):
                return True
            path.pop()
        return False

    fmap = _DR_AXIS_FACE_MAPS[axis]
    for bound in range(h0, max_bound + 1):
        path.clear()
        if dfs(c0, u0, e0, hc0, he0, bound, 10):
            mapped = [Move(fmap[_DR_UD_MOVES[m].face], _DR_UD_MOVES[m].power) for m in path]
            return {"moves": format_moves(mapped), "htm": len(mapped), "nodes_expanded": nodes}
    return None


def solve_dr_finish(
    cube: CubieCube,
    axis: str = "UD",
    max_bound: int = 18,
) -> dict:
    """Find an optimal DR finish using only DR moves for ``axis``.

    Raises ``ValueError`` if ``axis`` is invalid or ``cube`` is not in DR on ``axis``.
    Raises ``RuntimeError`` if no solution is found within ``max_bound``.
    """
    result = _solve_dr_finish_bounded(cube, axis=axis, max_bound=max_bound)
    if result is None:
        raise RuntimeError(f"DR finish search exceeded depth bound of {max_bound}.")
    return result


# ---------------------------------------------------------------------------
# Leave-Slice skeleton solver & exact optimal slice-insertion solver
# ---------------------------------------------------------------------------

_E_SLICE_PERMS: dict[int, tuple[int, int, int, int]] = {
    0: (0, 1, 2, 3),
    1: (3, 0, 1, 2),  # E' = U' D y
    2: (2, 3, 0, 1),  # E2 = U2 D2 y2
    3: (1, 2, 3, 0),  # E  = U D' y'
}
_E_OUTER_MOVES: dict[int, tuple[Move, ...]] = {
    0: (),
    1: (Move("U", 3), Move("D", 1)),
    2: (Move("U", 2), Move("D", 2)),
    3: (Move("U", 1), Move("D", 3)),
}
_Y_ROT_FACE: dict[int, dict[str, str]] = {
    0: {"U": "U", "D": "D", "R": "R", "L": "L", "F": "F", "B": "B"},
    1: {"U": "U", "D": "D", "R": "B", "L": "F", "F": "R", "B": "L"},
    2: {"U": "U", "D": "D", "R": "L", "L": "R", "F": "B", "B": "F"},
    3: {"U": "U", "D": "D", "R": "F", "L": "B", "F": "L", "B": "R"},
}
_ROT_Y2: CubieCube = ROT_Y.compose(ROT_Y)
_DR_SLICE_NAMES: dict[str, str] = {"UD": "E", "FB": "S", "RL": "M"}
_DR_SLICE_LABELS: dict[str, dict[int, str]] = {
    "UD": {1: "E'", 2: "E2", 3: "E"},
    "FB": {1: "S", 2: "S2", 3: "S'"},
    "RL": {1: "M", 2: "M2", 3: "M'"},
}
_DR_AXIS_INV_FACE_MAPS: dict[str, dict[str, str]] = {
    axis: {v: k for k, v in fmap.items()}
    for axis, fmap in _DR_AXIS_FACE_MAPS.items()
}


def _comp4(
    p: tuple[int, int, int, int],
    q: tuple[int, int, int, int],
) -> tuple[int, int, int, int]:
    return (p[q[0]], p[q[1]], p[q[2]], p[q[3]])


def _solve_leave_slice_bounded(
    cube: CubieCube,
    axis: str = "UD",
    max_bound: int = 14,
    centers_e2: bool = False,
) -> dict | None:
    """Find a shortest DR sequence leaving only the middle slice unsolved, or ``None``.

    When ``centers_e2`` is True, leaves the DR-slice centers offset by a half turn
    (``E2`` on ``UD``, ``S2`` on ``FB``, ``M2`` on ``RL``) relative to the fixed centers.
    """
    if axis not in DR_ROTATIONS:
        raise ValueError(f"Invalid DR axis {axis!r}. Expected one of {DR_AXES}.")
    if not is_dr(cube, axis):
        raise ValueError(f"Cube is not in DR on axis {axis!r}.")

    (
        cp_to_idx,
        cp_adj,
        cp_dist,
        ud_to_idx,
        ud_adj,
        ud_dist,
        e_to_idx,
        e_adj,
        _,
    ) = _get_dr_finish_tables()
    key_to_h, hc_map, hc_adj, he_map, he_adj, htr_dist = _get_dr_to_htr_tables()

    rc = cube.conjugate(DR_ROTATIONS[axis])
    rc_search = rc.compose(_ROT_Y2) if centers_e2 else rc
    e_forbidden = e_to_idx[(2, 3, 0, 1)] if centers_e2 else -1
    c0 = cp_to_idx[rc_search.cp]
    u0 = ud_to_idx[rc_search.ep[:8]]
    e0 = e_to_idx[tuple(x - 8 for x in rc_search.ep[8:12])]
    hc0 = hc_map[_corner_coset_rep(rc_search.cp, key_to_h)]
    he0 = he_map[_edge_coset_rep(rc_search.ep)]
    dr_slice_name = _DR_SLICE_NAMES[axis]
    center_offset = f"{dr_slice_name}2" if centers_e2 else None

    if c0 == 0 and u0 == 0:
        if e0 == 0 or e0 == e_forbidden:
            return None
        base_label = rc_search.skeleton_summary()["label"]
        return {
            "moves": "",
            "htm": 0,
            "centers_e2": centers_e2,
            "center_offset": center_offset,
            "remaining_label": f"{base_label} + {center_offset}" if centers_e2 else base_label,
            "nodes_expanded": 1,
        }

    nodes = 0
    path: list[int] = []

    def dfs(
        c: int,
        u: int,
        e: int,
        hc: int,
        he: int,
        g: int,
        bound: int,
        last_face: str,
        last_axis: str,
        last_order: int,
    ) -> bool:
        nonlocal nodes
        nodes += 1
        h = cp_dist[c]
        hu = ud_dist[u]
        if hu > h:
            h = hu
        hh = htr_dist[hc * _DR_HTR_EDGE_COUNT + he]
        if hh > h:
            h = hh
        if g + h > bound:
            return False
        if h == 0:
            return e != 0 and e != e_forbidden
        cr = cp_adj[c]
        ur = ud_adj[u]
        er = e_adj[e]
        hcr = hc_adj[hc]
        her = he_adj[he]
        for m in range(10):
            face = _DR_UD_FACES[m]
            if face == last_face:
                continue
            ax = _DR_UD_AXES[m]
            order = _DR_UD_FACE_ORDER[m]
            if ax == last_axis and order < last_order:
                continue
            path.append(m)
            if dfs(cr[m], ur[m], er[m], hcr[m], her[m], g + 1, bound, face, ax, order):
                return True
            path.pop()
        return False

    bound = max(cp_dist[c0], ud_dist[u0], htr_dist[hc0 * _DR_HTR_EDGE_COUNT + he0])
    fmap = _DR_AXIS_FACE_MAPS[axis]
    while bound <= max_bound:
        if dfs(c0, u0, e0, hc0, he0, 0, bound, "", "", -1):
            canonical_prime = [_DR_UD_MOVES[m] for m in path]
            if centers_e2:
                y2_map = _Y_ROT_FACE[2]
                mapped = [Move(fmap[y2_map[mv.face]], mv.power) for mv in canonical_prime]
                base_label = rc_search.apply_moves(canonical_prime).skeleton_summary()["label"]
                remaining_label = f"{base_label} + {center_offset}"
            else:
                mapped = [Move(fmap[mv.face], mv.power) for mv in canonical_prime]
                remaining_label = cube.apply_moves(mapped).skeleton_summary()["label"]
            return {
                "moves": format_moves(mapped),
                "htm": len(mapped),
                "centers_e2": centers_e2,
                "center_offset": center_offset,
                "remaining_label": remaining_label,
                "nodes_expanded": nodes,
            }
        bound += 1
    return None


def solve_leave_slice(
    cube: CubieCube,
    axis: str = "UD",
    max_bound: int = 14,
    centers_e2: bool = False,
) -> dict:
    """Find a shortest DR sequence leaving only the slice between the DR layers unsolved.

    Raises ``ValueError`` if ``axis`` is invalid or ``cube`` is not in DR on ``axis``.
    Raises ``RuntimeError`` if no leave-slice sequence is found within ``max_bound``.
    """
    result = _solve_leave_slice_bounded(
        cube, axis=axis, max_bound=max_bound, centers_e2=centers_e2
    )
    if result is None:
        raise RuntimeError(
            f"Leave-slice search found no unsolved-slice skeleton within depth {max_bound}."
        )
    return result


def find_optimal_slice_insertions(
    cube: CubieCube,
    skeleton: str | Sequence[Move],
    axis: str = "UD",
    max_slices: int = 4,
    max_solutions: int = 5,
) -> dict:
    """Find optimal slice insertions (E/S/M) that solve a leave-slice DR skeleton.

    Rewrites slice moves into outer-face WCA turns and applies ``cancel_moves``.
    """
    if axis not in DR_ROTATIONS:
        raise ValueError(f"Invalid DR axis {axis!r}. Expected one of {DR_AXES}.")
    if not is_dr(cube, axis):
        raise ValueError(f"Cube is not in DR on axis {axis!r}.")
    if max_slices < 2:
        raise ValueError("max_slices must be at least 2.")

    skel_moves = parse_moves(skeleton) if isinstance(skeleton, str) else list(skeleton)
    if not all(m.axis == axis or m.is_half_turn for m in skel_moves):
        raise ValueError(f"Skeleton contains moves outside the {axis} DR subgroup.")

    inv_fmap = _DR_AXIS_INV_FACE_MAPS[axis]
    fmap = _DR_AXIS_FACE_MAPS[axis]
    rc = cube.conjugate(DR_ROTATIONS[axis])
    canonical_skel = [Move(inv_fmap[m.face], m.power) for m in skel_moves]
    rc_after = rc.apply_moves(canonical_skel)

    if (
        rc_after.cp == tuple(range(8))
        and not any(o != 0 for o in rc_after.co)
        and rc_after.ep[:8] == tuple(range(8))
        and not any(o != 0 for o in rc_after.eo)
        and rc_after.ep[8:12] != (8, 9, 10, 11)
    ):
        centers_e2 = False
        target_rot = 0
        target_e: tuple[int, int, int, int] = (0, 1, 2, 3)
        min_used = 2
    elif (
        rc_after.cp == _ROT_Y2.cp
        and not any(o != 0 for o in rc_after.co)
        and rc_after.ep[:8] == _ROT_Y2.ep[:8]
        and not any(o != 0 for o in rc_after.eo)
        and rc_after.ep[8:12] != (10, 11, 8, 9)
    ):
        centers_e2 = True
        target_rot = 2
        target_e = (2, 3, 0, 1)
        min_used = 1
    else:
        raise ValueError(
            f"Skeleton does not leave a pure unsolved {axis} slice (corners and DR edges must be solved)."
        )
    dr_slice_name = _DR_SLICE_NAMES[axis]
    center_offset = f"{dr_slice_name}2" if centers_e2 else None

    L = len(canonical_skel)
    start_e: tuple[int, int, int, int] = (
        rc.ep[8] - 8,
        rc.ep[9] - 8,
        rc.ep[10] - 8,
        rc.ep[11] - 8,
    )
    mv_e: list[tuple[int, int, int, int]] = [
        (
            MOVE_CUBES[m].ep[8] - 8,
            MOVE_CUBES[m].ep[9] - 8,
            MOVE_CUBES[m].ep[10] - 8,
            MOVE_CUBES[m].ep[11] - 8,
        )
        for m in canonical_skel
    ]
    seg: list[list[tuple[int, int, int, int]]] = [
        [(0, 1, 2, 3)] * (L + 1) for _ in range(L + 1)
    ]
    for a in range(L + 1):
        cur = (0, 1, 2, 3)
        for b in range(a, L):
            cur = _comp4(cur, mv_e[b])
            seg[a][b + 1] = cur

    slice_labels = _DR_SLICE_LABELS[axis]
    best_htm: int | None = None
    solutions: list[dict] = []
    seen_moves: set[str] = set()

    def _record(ins_pairs: list[tuple[int, int]]) -> None:
        nonlocal best_htm, solutions, seen_moves
        ins_map = dict(ins_pairs)
        out: list[Move] = []
        rot = 0
        for i in range(L + 1):
            s = ins_map.get(i, 0)
            if s:
                out.extend(_E_OUTER_MOVES[s])
                rot = (rot + s) % 4
            if i < L:
                mv = canonical_skel[i]
                out.append(Move(_Y_ROT_FACE[rot][mv.face], mv.power))
        simplified = cancel_moves(out)
        htm = len(simplified)
        if best_htm is not None and htm > best_htm:
            return
        mapped = [Move(fmap[m.face], m.power) for m in simplified]
        moves_str = format_moves(mapped)
        if best_htm is None or htm < best_htm:
            best_htm = htm
            solutions = []
            seen_moves = set()
        elif len(solutions) >= max_solutions or moves_str in seen_moves:
            return
        seen_moves.add(moves_str)

        ann_parts: list[str] = []
        for i in range(L + 1):
            s = ins_map.get(i, 0)
            if s:
                ann_parts.append(f"[{slice_labels[s]}]")
            if i < L:
                ann_parts.append(str(skel_moves[i]))
        solutions.append(
            {
                "moves": moves_str,
                "htm": htm,
                "delta": htm - L,
                "slice_count": len(ins_pairs),
                "annotated": " ".join(ann_parts),
            }
        )

    chosen: list[tuple[int, int]] = []

    def dfs(
        prev_g: int,
        min_next_g: int,
        cur_e: tuple[int, int, int, int],
        rot: int,
        used: int,
    ) -> None:
        if used >= min_used and rot == target_rot:
            if _comp4(cur_e, seg[prev_g][L]) == target_e:
                _record(chosen)
        if used == max_slices:
            return
        for g in range(min_next_g, L + 1):
            e_at_g = _comp4(cur_e, seg[prev_g][g])
            if used == max_slices - 1:
                s_need = (target_rot - rot) % 4
                if s_need == 0:
                    continue
                ne = _comp4(e_at_g, _E_SLICE_PERMS[s_need])
                if _comp4(ne, seg[g][L]) == target_e:
                    chosen.append((g, s_need))
                    _record(chosen)
                    chosen.pop()
            else:
                for s in (1, 2, 3):
                    chosen.append((g, s))
                    dfs(
                        g,
                        g + 1,
                        _comp4(e_at_g, _E_SLICE_PERMS[s]),
                        (rot + s) % 4,
                        used + 1,
                    )
                    chosen.pop()

    dfs(0, 0, start_e, 0, 0)

    return {
        "axis": axis,
        "slice_name": dr_slice_name,
        "centers_e2": centers_e2,
        "center_offset": center_offset,
        "skeleton": format_moves(skel_moves),
        "skeleton_htm": L,
        "optimal_htm": best_htm if solutions else None,
        "optimal_delta": (best_htm - L) if (best_htm is not None and solutions) else None,
        "solutions": solutions,
    }


# ---------------------------------------------------------------------------
# Double-Slice skeleton solver & exact MITM double-slice insertion solver
# ---------------------------------------------------------------------------

def _compose_fmap(a: dict[str, str], b: dict[str, str]) -> dict[str, str]:
    return {f: a[b[f]] for f in ("U", "D", "R", "L", "F", "B")}


def _parity4(p: tuple[int, int, int, int]) -> int:
    inv = 0
    for i in range(4):
        for j in range(i + 1, 4):
            if p[i] > p[j]:
                inv ^= 1
    return inv


def _slice_name_for_face(face: str) -> str:
    return _DR_SLICE_NAMES[Move(face, 1).axis]


def _comp12(p: tuple[int, ...], q: tuple[int, ...]) -> tuple[int, ...]:
    return (
        p[q[0]], p[q[1]], p[q[2]], p[q[3]],
        p[q[4]], p[q[5]], p[q[6]], p[q[7]],
        p[q[8]], p[q[9]], p[q[10]], p[q[11]],
    )


def _inv12(p: tuple[int, ...]) -> tuple[int, ...]:
    out = [0] * 12
    for i, v in enumerate(p):
        out[v] = i
    return tuple(out)


_SOLVED_EP: tuple[int, ...] = tuple(range(12))
_DS_ID_F: dict[str, str] = {"U": "U", "D": "D", "R": "R", "L": "L", "F": "F", "B": "B"}
_DS_Y_F: dict[str, str] = {"U": "U", "D": "D", "R": "B", "L": "F", "F": "R", "B": "L"}
_DS_Y2_F: dict[str, str] = _compose_fmap(_DS_Y_F, _DS_Y_F)
_DS_Y3_F: dict[str, str] = _compose_fmap(_DS_Y2_F, _DS_Y_F)
_DS_X2_F: dict[str, str] = {"U": "D", "D": "U", "R": "R", "L": "L", "F": "B", "B": "F"}
_DS_Z2_F: dict[str, str] = _compose_fmap(_DS_X2_F, _DS_Y2_F)

_DS_D4: tuple[dict[str, str], ...] = (
    _DS_ID_F,
    _DS_Y_F,
    _DS_Y2_F,
    _DS_Y3_F,
    _DS_X2_F,
    _compose_fmap(_DS_X2_F, _DS_Y_F),
    _DS_Z2_F,
    _compose_fmap(_DS_X2_F, _DS_Y3_F),
)
_DS_D4_KEYS: tuple[tuple[str, ...], ...] = tuple(
    tuple(d[f] for f in ("U", "D", "R", "L", "F", "B")) for d in _DS_D4
)
_DS_D4_IDX: dict[tuple[str, ...], int] = {k: i for i, k in enumerate(_DS_D4_KEYS)}
_DS_D4_MUL: tuple[tuple[int, ...], ...] = tuple(
    tuple(
        _DS_D4_IDX[
            tuple(_compose_fmap(_DS_D4[a], _DS_D4[b])[f] for f in ("U", "D", "R", "L", "F", "B"))
        ]
        for b in range(8)
    )
    for a in range(8)
)
_DS_D4_INV: tuple[int, ...] = tuple(
    next(b for b in range(8) if _DS_D4_MUL[a][b] == 0) for a in range(8)
)

# Canonical UD-preserving slices: (outer_moves, d4_rot_idx, ep_perm).
# Indices 0..2 correspond to E', E2, E; index 3 is M2; index 4 is S2.
_DS_SLICE_OUTER: tuple[tuple[Move, ...], ...] = (
    (Move("U", 3), Move("D", 1)),
    (Move("U", 2), Move("D", 2)),
    (Move("U", 1), Move("D", 3)),
    (Move("R", 2), Move("L", 2)),
    (Move("F", 2), Move("B", 2)),
)
_DS_SLICE_ROT: tuple[int, ...] = (
    _DS_D4_IDX[tuple(_DS_Y_F[f] for f in ("U", "D", "R", "L", "F", "B"))],
    _DS_D4_IDX[tuple(_DS_Y2_F[f] for f in ("U", "D", "R", "L", "F", "B"))],
    _DS_D4_IDX[tuple(_DS_Y3_F[f] for f in ("U", "D", "R", "L", "F", "B"))],
    _DS_D4_IDX[tuple(_DS_X2_F[f] for f in ("U", "D", "R", "L", "F", "B"))],
    _DS_D4_IDX[tuple(_DS_Z2_F[f] for f in ("U", "D", "R", "L", "F", "B"))],
)
_DS_SLICE_EP: tuple[tuple[int, ...], ...] = (
    (0, 1, 2, 3, 4, 5, 6, 7, 11, 8, 9, 10),   # E'
    (0, 1, 2, 3, 4, 5, 6, 7, 10, 11, 8, 9),   # E2
    (0, 1, 2, 3, 4, 5, 6, 7, 9, 10, 11, 8),   # E
    (0, 7, 2, 5, 4, 3, 6, 1, 8, 9, 10, 11),   # M2
    (6, 1, 4, 3, 2, 5, 0, 7, 8, 9, 10, 11),   # S2
)


def _ds_slice_labels(axis: str) -> tuple[str, ...]:
    fmap = _DR_AXIS_FACE_MAPS[axis]
    e_labels = _DR_SLICE_LABELS[axis]
    return (
        e_labels[1],
        e_labels[2],
        e_labels[3],
        f"{_slice_name_for_face(fmap['R'])}2",
        f"{_slice_name_for_face(fmap['F'])}2",
    )


@lru_cache(maxsize=1)
def _get_double_slice_tables() -> tuple[list[bool], list[bool], list[int], list[bool]]:
    """Precompute HTR-compatible double-slice target flags and UD-edge pruning table."""
    _, _, _, ud_to_idx, ud_adj, _, e_to_idx, _, _ = _get_dr_finish_tables()

    idx_to_ud: list[tuple[int, ...]] = [()] * len(ud_to_idx)
    for perm, idx in ud_to_idx.items():
        idx_to_ud[idx] = perm

    s_solved_m_even = [False] * len(idx_to_ud)
    m_solved_s_even = [False] * len(idx_to_ud)
    for idx, p in enumerate(idx_to_ud):
        if (
            p[0] == 0 and p[2] == 2 and p[4] == 4 and p[6] == 6
            and (p[1], p[3], p[5], p[7]) != (1, 3, 5, 7)
            and _parity4((p[1], p[3], p[5], p[7])) == 0
        ):
            s_solved_m_even[idx] = True
        if (
            p[1] == 1 and p[3] == 3 and p[5] == 5 and p[7] == 7
            and (p[0], p[2], p[4], p[6]) != (0, 2, 4, 6)
            and _parity4((p[0], p[2], p[4], p[6])) == 0
        ):
            m_solved_s_even[idx] = True

    ds_ud_dist = [-1] * len(idx_to_ud)
    queue: deque[int] = deque()
    for idx in range(len(idx_to_ud)):
        if idx == 0 or s_solved_m_even[idx] or m_solved_s_even[idx]:
            ds_ud_dist[idx] = 0
            queue.append(idx)
    inv_m = (2, 1, 0, 5, 4, 3, 6, 7, 8, 9)
    while queue:
        u = queue.popleft()
        nd = ds_ud_dist[u] + 1
        row = ud_adj[u]
        for m in range(10):
            v = row[inv_m[m]]
            if ds_ud_dist[v] == -1:
                ds_ud_dist[v] = nd
                queue.append(v)

    idx_to_e: list[tuple[int, int, int, int]] = [(0, 1, 2, 3)] * len(e_to_idx)
    for perm, idx in e_to_idx.items():
        idx_to_e[idx] = perm
    e_unsolved_even = [idx != 0 and _parity4(p) == 0 for idx, p in enumerate(idx_to_e)]
    return s_solved_m_even, m_solved_s_even, ds_ud_dist, e_unsolved_even


def _solve_double_slice_bounded(
    cube: CubieCube,
    axis: str = "UD",
    max_bound: int = 12,
    centers_e2: bool = False,
) -> dict | None:
    """Find a shortest DR sequence leaving the DR slice + one orthogonal slice unsolved (HTR).

    When ``centers_e2`` is True, leaves the DR-slice centers offset by a half turn
    (``E2`` on ``UD``, ``S2`` on ``FB``, ``M2`` on ``RL``) relative to the fixed centers.
    """
    if axis not in DR_ROTATIONS:
        raise ValueError(f"Invalid DR axis {axis!r}. Expected one of {DR_AXES}.")
    if not is_dr(cube, axis):
        raise ValueError(f"Cube is not in DR on axis {axis!r}.")

    (
        cp_to_idx,
        cp_adj,
        cp_dist,
        ud_to_idx,
        ud_adj,
        _,
        e_to_idx,
        e_adj,
        _,
    ) = _get_dr_finish_tables()
    key_to_h, hc_map, hc_adj, he_map, he_adj, htr_dist = _get_dr_to_htr_tables()
    s_solved_m_even, m_solved_s_even, ds_ud_dist, e_unsolved_even = _get_double_slice_tables()

    rc = cube.conjugate(DR_ROTATIONS[axis])
    rc_search = rc.compose(_ROT_Y2) if centers_e2 else rc
    c0 = cp_to_idx[rc_search.cp]
    u0 = ud_to_idx[rc_search.ep[:8]]
    e0 = e_to_idx[tuple(x - 8 for x in rc_search.ep[8:12])]
    hc0 = hc_map[_corner_coset_rep(rc_search.cp, key_to_h)]
    he0 = he_map[_edge_coset_rep(rc_search.ep)]

    fmap = _DR_AXIS_FACE_MAPS[axis]
    dr_slice_name = _DR_SLICE_NAMES[axis]
    center_offset = f"{dr_slice_name}2" if centers_e2 else None

    def _result(mapped: list[Move], canonical_prime: list[Move], u_after: int, nodes: int) -> dict:
        other_slice_name = _slice_name_for_face(
            fmap["R"] if s_solved_m_even[u_after] else fmap["F"]
        )
        if centers_e2:
            base_label = rc_search.apply_moves(canonical_prime).skeleton_summary()["label"]
            remaining_label = f"{base_label} + {center_offset}"
        else:
            remaining_label = cube.apply_moves(mapped).skeleton_summary()["label"]
        return {
            "moves": format_moves(mapped),
            "htm": len(mapped),
            "centers_e2": centers_e2,
            "center_offset": center_offset,
            "dr_slice_name": dr_slice_name,
            "other_slice_name": other_slice_name,
            "slice_names": [dr_slice_name, other_slice_name],
            "remaining_label": remaining_label,
            "nodes_expanded": nodes,
        }

    if (
        c0 == 0
        and htr_dist[hc0 * _DR_HTR_EDGE_COUNT + he0] == 0
        and e_unsolved_even[e0]
        and (s_solved_m_even[u0] or m_solved_s_even[u0])
    ):
        return _result([], [], u0, 1)

    nodes = 0
    path: list[int] = []
    u_hit = -1

    def dfs(
        c: int,
        u: int,
        e: int,
        hc: int,
        he: int,
        g: int,
        bound: int,
        last_face: str,
        last_axis: str,
        last_order: int,
    ) -> bool:
        nonlocal nodes, u_hit
        nodes += 1
        h = cp_dist[c]
        hu = ds_ud_dist[u]
        if hu > h:
            h = hu
        hh = htr_dist[hc * _DR_HTR_EDGE_COUNT + he]
        if hh > h:
            h = hh
        if g + h > bound:
            return False
        if h == 0:
            if e_unsolved_even[e] and (s_solved_m_even[u] or m_solved_s_even[u]):
                u_hit = u
                return True
            return False
        cr = cp_adj[c]
        ur = ud_adj[u]
        er = e_adj[e]
        hcr = hc_adj[hc]
        her = he_adj[he]
        for m in range(10):
            face = _DR_UD_FACES[m]
            if face == last_face:
                continue
            ax = _DR_UD_AXES[m]
            order = _DR_UD_FACE_ORDER[m]
            if ax == last_axis and order < last_order:
                continue
            path.append(m)
            if dfs(cr[m], ur[m], er[m], hcr[m], her[m], g + 1, bound, face, ax, order):
                return True
            path.pop()
        return False

    bound = max(cp_dist[c0], ds_ud_dist[u0], htr_dist[hc0 * _DR_HTR_EDGE_COUNT + he0])
    while bound <= max_bound:
        if dfs(c0, u0, e0, hc0, he0, 0, bound, "", "", -1):
            canonical_prime = [_DR_UD_MOVES[m] for m in path]
            if centers_e2:
                y2_map = _Y_ROT_FACE[2]
                mapped = [Move(fmap[y2_map[mv.face]], mv.power) for mv in canonical_prime]
            else:
                mapped = [Move(fmap[mv.face], mv.power) for mv in canonical_prime]
            return _result(mapped, canonical_prime, u_hit, nodes)
        bound += 1
    return None


def solve_double_slice(
    cube: CubieCube,
    axis: str = "UD",
    max_bound: int = 12,
    centers_e2: bool = False,
) -> dict:
    """Find a shortest DR sequence leaving the DR slice and one orthogonal slice unsolved.

    Raises ``ValueError`` if ``axis`` is invalid or ``cube`` is not in DR on ``axis``.
    Raises ``RuntimeError`` if no double-slice sequence is found within ``max_bound``.
    """
    result = _solve_double_slice_bounded(
        cube, axis=axis, max_bound=max_bound, centers_e2=centers_e2
    )
    if result is None:
        raise RuntimeError(
            f"Double-slice search found no skeleton within depth {max_bound}."
        )
    return result


def find_optimal_double_slice_insertions(
    cube: CubieCube,
    skeleton: str | Sequence[Move],
    axis: str = "UD",
    max_slices: int = 5,
    max_solutions: int = 5,
) -> dict:
    """Find optimal double-slice insertions (E/S/M) solving a double-slice DR skeleton.

    Uses exact meet-in-the-middle over ``2..max_slices`` slice moves (``E/E'/E2/M2/S2`` in
    the canonical UD frame), rewrites to outer-face moves, and applies ``cancel_moves``.
    """
    if axis not in DR_ROTATIONS:
        raise ValueError(f"Invalid DR axis {axis!r}. Expected one of {DR_AXES}.")
    if not is_dr(cube, axis):
        raise ValueError(f"Cube is not in DR on axis {axis!r}.")
    if max_slices < 2 or max_slices > 5:
        raise ValueError("max_slices must be between 2 and 5.")

    skel_moves = parse_moves(skeleton) if isinstance(skeleton, str) else list(skeleton)
    if not all(m.axis == axis or m.is_half_turn for m in skel_moves):
        raise ValueError(f"Skeleton contains moves outside the {axis} DR subgroup.")

    _, _, _, ud_to_idx, _, _, e_to_idx, _, _ = _get_dr_finish_tables()
    s_solved_m_even, m_solved_s_even, _, e_unsolved_even = _get_double_slice_tables()

    inv_fmap = _DR_AXIS_INV_FACE_MAPS[axis]
    fmap = _DR_AXIS_FACE_MAPS[axis]
    rc = cube.conjugate(DR_ROTATIONS[axis])
    canonical_skel = [Move(inv_fmap[m.face], m.power) for m in skel_moves]
    rc_after = rc.apply_moves(canonical_skel)

    if any(o != 0 for o in rc_after.co) or any(o != 0 for o in rc_after.eo):
        raise ValueError(
            "Skeleton does not leave a pure HTR double-slice state (corners and EO must be solved)."
        )

    if rc_after.cp == tuple(range(8)):
        centers_e2 = False
        rel = rc_after
        target_rot = 0
        target_ep = _SOLVED_EP
    elif rc_after.cp == _ROT_Y2.cp:
        centers_e2 = True
        rel = rc_after.compose(_ROT_Y2)
        target_rot = 2
        target_ep = _ROT_Y2.ep
    else:
        raise ValueError(
            "Skeleton does not leave a pure HTR double-slice state (corners and EO must be solved)."
        )

    u_after = ud_to_idx[rel.ep[:8]]
    e_after = e_to_idx[tuple(x - 8 for x in rel.ep[8:12])]
    if not (e_unsolved_even[e_after] and (s_solved_m_even[u_after] or m_solved_s_even[u_after])):
        raise ValueError(
            f"Skeleton must leave the {axis} DR slice and exactly one orthogonal slice unsolved (even parity)."
        )

    dr_slice_name = _DR_SLICE_NAMES[axis]
    center_offset = f"{dr_slice_name}2" if centers_e2 else None
    other_slice_name = _slice_name_for_face(
        fmap["R"] if s_solved_m_even[u_after] else fmap["F"]
    )
    slice_labels = _ds_slice_labels(axis)

    L = len(canonical_skel)
    seg: list[list[tuple[int, ...]]] = [
        [_SOLVED_EP] * (L + 1) for _ in range(L + 1)
    ]
    mv_ep = [MOVE_CUBES[m].ep for m in canonical_skel]
    for a in range(L + 1):
        cur = _SOLVED_EP
        for b in range(a, L):
            cur = _comp12(cur, mv_ep[b])
            seg[a][b + 1] = cur

    eff: list[list[tuple[int, ...]]] = [[_SOLVED_EP] * 5 for _ in range(L + 1)]
    for g in range(L + 1):
        suf = seg[g][L]
        suf_inv = _inv12(suf)
        for s in range(5):
            eff[g][s] = _comp12(_comp12(suf_inv, _DS_SLICE_EP[s]), suf)

    base_ep = _comp12(rc.ep, seg[0][L])

    # Precompute 1-slice (and 2-slice when max_slices >= 3) suffixes.
    right_map: dict[tuple[tuple[int, ...], int], list[tuple[int, tuple[tuple[int, int], ...]]]] = (
        defaultdict(list)
    )
    for g1 in range(L + 1):
        for s1 in range(5):
            right_map[(eff[g1][s1], _DS_SLICE_ROT[s1])].append((g1, ((g1, s1),)))
    if max_slices >= 3:
        for g1 in range(L):
            for s1 in range(5):
                e1, r1 = eff[g1][s1], _DS_SLICE_ROT[s1]
                for g2 in range(g1 + 1, L + 1):
                    for s2 in range(5):
                        right_map[
                            (_comp12(e1, eff[g2][s2]), _DS_D4_MUL[r1][_DS_SLICE_ROT[s2]])
                        ].append((g1, ((g1, s1), (g2, s2))))

    best_htm: int | None = None
    solutions: list[dict] = []
    seen_moves: set[str] = set()

    def _record(pairs: tuple[tuple[int, int], ...]) -> None:
        nonlocal best_htm, solutions, seen_moves
        ins_map = dict(pairs)
        out: list[Move] = []
        r = 0
        for i in range(L + 1):
            s = ins_map.get(i, -1)
            if s != -1:
                for om in _DS_SLICE_OUTER[s]:
                    out.append(Move(_DS_D4[r][om.face], om.power))
                r = _DS_D4_MUL[r][_DS_SLICE_ROT[s]]
            if i < L:
                mv = canonical_skel[i]
                out.append(Move(_DS_D4[r][mv.face], mv.power))
        simplified = cancel_moves(out)
        htm = len(simplified)
        if best_htm is not None and htm > best_htm:
            return
        mapped = [Move(fmap[m.face], m.power) for m in simplified]
        moves_str = format_moves(mapped)
        if best_htm is None or htm < best_htm:
            best_htm = htm
            solutions = []
            seen_moves = set()
        elif len(solutions) >= max_solutions or moves_str in seen_moves:
            return
        seen_moves.add(moves_str)

        ann_parts: list[str] = []
        for i in range(L + 1):
            s = ins_map.get(i, -1)
            if s != -1:
                ann_parts.append(f"[{slice_labels[s]}]")
            if i < L:
                ann_parts.append(str(skel_moves[i]))
        solutions.append(
            {
                "moves": moves_str,
                "htm": htm,
                "delta": htm - L,
                "slice_count": len(pairs),
                "annotated": " ".join(ann_parts),
            }
        )

    for g1 in range(L):
        for s1 in range(5):
            ep1 = _comp12(base_ep, eff[g1][s1])
            r1 = _DS_SLICE_ROT[s1]
            need1 = (_comp12(_inv12(ep1), target_ep), _DS_D4_MUL[_DS_D4_INV[r1]][target_rot])
            if need1 in right_map:
                for fg, rpairs in right_map[need1]:
                    if fg > g1 and 1 + len(rpairs) <= max_slices:
                        _record(((g1, s1),) + rpairs)
            if max_slices < 4:
                continue
            for g2 in range(g1 + 1, L):
                for s2 in range(5):
                    ep2 = _comp12(ep1, eff[g2][s2])
                    r2 = _DS_D4_MUL[r1][_DS_SLICE_ROT[s2]]
                    need2 = (_comp12(_inv12(ep2), target_ep), _DS_D4_MUL[_DS_D4_INV[r2]][target_rot])
                    if need2 in right_map:
                        for fg, rpairs in right_map[need2]:
                            if fg > g2 and len(rpairs) == 2:
                                _record(((g1, s1), (g2, s2)) + rpairs)
                    if max_slices < 5:
                        continue
                    for g3 in range(g2 + 1, L - 1):
                        for s3 in range(5):
                            ep3 = _comp12(ep2, eff[g3][s3])
                            r3 = _DS_D4_MUL[r2][_DS_SLICE_ROT[s3]]
                            need3 = (_comp12(_inv12(ep3), target_ep), _DS_D4_MUL[_DS_D4_INV[r3]][target_rot])
                            if need3 in right_map:
                                for fg, rpairs in right_map[need3]:
                                    if fg > g3 and len(rpairs) == 2:
                                        _record(((g1, s1), (g2, s2), (g3, s3)) + rpairs)

    return {
        "axis": axis,
        "dr_slice_name": dr_slice_name,
        "other_slice_name": other_slice_name,
        "slice_names": [dr_slice_name, other_slice_name],
        "centers_e2": centers_e2,
        "center_offset": center_offset,
        "skeleton": format_moves(skel_moves),
        "skeleton_htm": L,
        "optimal_htm": best_htm if solutions else None,
        "optimal_delta": (best_htm - L) if (best_htm is not None and solutions) else None,
        "solutions": solutions,
    }


# ---------------------------------------------------------------------------
# Exact EO -> DR solver (Normal, Inverse, and NISS across all 6 axis pairs)
# ---------------------------------------------------------------------------

_EO_FB_MOVES: tuple[Move, ...] = tuple(
    m for m in ALL_MOVES if not (m.axis == "FB" and m.is_quarter_turn)
)
_EO_FB_MOVE_CUBES: tuple[CubieCube, ...] = tuple(MOVE_CUBES[m] for m in _EO_FB_MOVES)
_EO_FB_INV_IDX: tuple[int, ...] = tuple(
    _EO_FB_MOVES.index(m.inverse()) for m in _EO_FB_MOVES
)
_EO_FB_FACES: tuple[str, ...] = tuple(m.face for m in _EO_FB_MOVES)
_EO_FB_AXES: tuple[str, ...] = tuple(m.axis for m in _EO_FB_MOVES)
_EO_FB_FACE_ORDER: tuple[int, ...] = tuple(
    {"U": 0, "D": 1, "R": 0, "L": 1, "F": 0, "B": 1}[m.face] for m in _EO_FB_MOVES
)


def _build_eo_dr_rotations() -> tuple[
    dict[tuple[str, str], CubieCube],
    dict[tuple[str, str], dict[str, str]],
]:
    rots: list[CubieCube] = [CubieCube.solved()]
    seen: set[CubieCube] = {rots[0]}
    queue: list[CubieCube] = [rots[0]]
    while queue:
        cur = queue.pop()
        for gen in (ROT_X, ROT_Y, ROT_Z):
            nxt = cur.compose(gen)
            if nxt not in seen:
                seen.add(nxt)
                rots.append(nxt)
                queue.append(nxt)

    eo_targets = {
        MOVE_CUBES[Move("F", 1)],
        MOVE_CUBES[Move("B", 1)],
        MOVE_CUBES[Move("F", 3)],
        MOVE_CUBES[Move("B", 3)],
    }
    dr_targets = {
        MOVE_CUBES[Move("U", 1)],
        MOVE_CUBES[Move("D", 1)],
        MOVE_CUBES[Move("U", 3)],
        MOVE_CUBES[Move("D", 3)],
    }
    axis_rep = {"FB": "F", "RL": "R", "UD": "U"}
    rot_map: dict[tuple[str, str], CubieCube] = {}
    face_maps: dict[tuple[str, str], dict[str, str]] = {}
    for eo_ax in EO_AXES:
        for dr_ax in DR_AXES:
            if eo_ax == dr_ax:
                continue
            eo_m = MOVE_CUBES[Move(axis_rep[eo_ax], 1)]
            dr_m = MOVE_CUBES[Move(axis_rep[dr_ax], 1)]
            for r in rots:
                if eo_m.conjugate(r) in eo_targets and dr_m.conjugate(r) in dr_targets:
                    rot_map[(eo_ax, dr_ax)] = r
                    face_maps[(eo_ax, dr_ax)] = _face_map_from_conj(r)
                    break
    return rot_map, face_maps


_EO_DR_ROTATIONS, _EO_DR_FACE_MAPS = _build_eo_dr_rotations()


@lru_cache(maxsize=1)
def _get_eo_to_dr_tables() -> tuple[
    list[list[int]],
    dict[tuple[int, int, int, int], int],
    list[list[int]],
    bytearray,
]:
    """Build exact CO (2187) x E-comb (495) EO(FB)->DR(UD) transition & depth-6 BFS tables."""
    co_adj: list[list[int]] = [[0] * 14 for _ in range(2187)]
    for idx in range(2187):
        co = [0] * 8
        v = idx
        total = 0
        for i in range(6, -1, -1):
            d = v % 3
            co[i] = d
            total += d
            v //= 3
        co[7] = (-total) % 3
        row = co_adj[idx]
        for m_i, mc in enumerate(_EO_FB_MOVE_CUBES):
            nc = 0
            for i in range(7):
                nc = nc * 3 + (co[mc.cp[i]] + mc.co[i]) % 3
            row[m_i] = nc

    combs = list(combinations(range(12), 4))
    comb_to_idx: dict[tuple[int, int, int, int], int] = {c: i for i, c in enumerate(combs)}
    goal_comb = comb_to_idx[(8, 9, 10, 11)]
    ecomb_adj: list[list[int]] = [[0] * 14 for _ in range(495)]
    for idx, c in enumerate(combs):
        in_c = [False] * 12
        for x in c:
            in_c[x] = True
        row = ecomb_adj[idx]
        for m_i, mc in enumerate(_EO_FB_MOVE_CUBES):
            nc = tuple(dst for dst in range(12) if in_c[mc.ep[dst]])
            row[m_i] = comb_to_idx[nc]  # type: ignore[index]

    dist = bytearray([7]) * (2187 * 495)
    goal = goal_comb
    dist[goal] = 0
    frontier = [goal]
    for d in range(1, 7):
        nxt: list[int] = []
        for u in frontier:
            co_i = u // 495
            ec_i = u % 495
            cr = co_adj[co_i]
            er = ecomb_adj[ec_i]
            for m_i in range(14):
                im = _EO_FB_INV_IDX[m_i]
                v = cr[im] * 495 + er[im]
                if dist[v] == 7:
                    dist[v] = d
                    nxt.append(v)
        frontier = nxt

    return co_adj, comb_to_idx, ecomb_adj, dist


def _eo_dr_coords(
    cube: CubieCube,
    comb_to_idx: dict[tuple[int, int, int, int], int],
) -> tuple[int, int]:
    co = 0
    for i in range(7):
        co = co * 3 + cube.co[i]
    ec = comb_to_idx[tuple(i for i in range(12) if cube.ep[i] >= 8)]  # type: ignore[index]
    return co, ec


def _search_eo_to_dr_canonical(
    co0: int,
    ec0: int,
    target_depth: int,
    max_solutions: int,
    co_adj: list[list[int]],
    ecomb_adj: list[list[int]],
    dist: bytearray,
) -> list[list[int]]:
    if target_depth == 0:
        return [[]] if dist[co0 * 495 + ec0] == 0 else []
    results: list[list[int]] = []
    path: list[int] = []

    def dfs(
        c: int,
        e: int,
        g: int,
        last_face: str,
        last_axis: str,
        last_order: int,
    ) -> None:
        if len(results) >= max_solutions:
            return
        h = dist[c * 495 + e]
        if g + h > target_depth:
            return
        if g == target_depth:
            if h == 0:
                results.append(path.copy())
            return
        cr = co_adj[c]
        er = ecomb_adj[e]
        for m_i in range(14):
            face = _EO_FB_FACES[m_i]
            if face == last_face:
                continue
            ax = _EO_FB_AXES[m_i]
            order = _EO_FB_FACE_ORDER[m_i]
            if ax == last_axis and order < last_order:
                continue
            path.append(m_i)
            dfs(cr[m_i], er[m_i], g + 1, face, ax, order)
            path.pop()
            if len(results) >= max_solutions:
                return

    dfs(co0, ec0, 0, "", "", -1)
    return results


def _eo_to_dr_distance_canonical(
    co0: int,
    ec0: int,
    co_adj: list[list[int]],
    ecomb_adj: list[list[int]],
    dist: bytearray,
    max_bound: int = 12,
) -> int:
    b = dist[co0 * 495 + ec0]
    if b == 0:
        return 0
    while b <= max_bound:
        if _search_eo_to_dr_canonical(co0, ec0, b, 1, co_adj, ecomb_adj, dist):
            return b
        b += 1
    raise RuntimeError(f"EO->DR search exceeded depth bound of {max_bound}.")


def _validate_eo_dr_pair(cube: CubieCube, eo_axis: str, dr_axis: str) -> None:
    if eo_axis not in EO_AXES:
        raise ValueError(f"Invalid EO axis {eo_axis!r}. Expected one of {EO_AXES}.")
    if dr_axis not in DR_AXES:
        raise ValueError(f"Invalid DR axis {dr_axis!r}. Expected one of {DR_AXES}.")
    if eo_axis == dr_axis:
        raise ValueError(f"EO axis {eo_axis!r} and DR axis {dr_axis!r} must be orthogonal.")
    if not is_eo(cube, eo_axis):
        raise ValueError(f"Cube does not have EO solved on axis {eo_axis!r}.")


def eo_to_dr_distance(cube: CubieCube, eo_axis: str = "FB", dr_axis: str = "UD") -> int:
    """Return the exact minimum normal-side HTM to reach DR on ``dr_axis`` from EO on ``eo_axis``."""
    _validate_eo_dr_pair(cube, eo_axis, dr_axis)
    co_adj, comb_to_idx, ecomb_adj, dist = _get_eo_to_dr_tables()
    rc = cube.conjugate(_EO_DR_ROTATIONS[(eo_axis, dr_axis)])
    co0, ec0 = _eo_dr_coords(rc, comb_to_idx)
    return _eo_to_dr_distance_canonical(co0, ec0, co_adj, ecomb_adj, dist)


def find_optimal_drs(
    cube: CubieCube,
    eo_axis: str = "FB",
    dr_axis: str = "UD",
    include_inverse: bool = True,
    include_niss: bool = True,
    max_solutions: int | None = 3,
    max_extra_moves: int = 0,
    max_niss_prefix: int = 2,
    max_target_htm: int | None = None,
) -> dict:
    """Find exact optimal (and optionally near-optimal) EO->DR sequences."""
    _validate_eo_dr_pair(cube, eo_axis, dr_axis)
    if max_solutions is not None and max_solutions < 1:
        raise ValueError("max_solutions must be at least 1.")
    if max_extra_moves < 0:
        raise ValueError("max_extra_moves must be >= 0.")
    sol_limit = 10**9 if max_solutions is None else max_solutions

    co_adj, comb_to_idx, ecomb_adj, dist = _get_eo_to_dr_tables()
    rot = _EO_DR_ROTATIONS[(eo_axis, dr_axis)]
    fmap = _EO_DR_FACE_MAPS[(eo_axis, dr_axis)]
    rc = cube.conjugate(rot)
    rc_inv = rc.inverse()

    co_n, ec_n = _eo_dr_coords(rc, comb_to_idx)
    normal_htm = _eo_to_dr_distance_canonical(co_n, ec_n, co_adj, ecomb_adj, dist)
    if include_inverse:
        co_i, ec_i = _eo_dr_coords(rc_inv, comb_to_idx)
        inverse_htm = _eo_to_dr_distance_canonical(co_i, ec_i, co_adj, ecomb_adj, dist)
    else:
        co_i, ec_i = 0, 0
        inverse_htm = normal_htm

    if normal_htm == 0:
        return {
            "eo_axis": eo_axis,
            "dr_axis": dr_axis,
            "optimal_htm": 0,
            "optimal_normal_htm": 0,
            "optimal_inverse_htm": 0,
            "solutions": (
                []
                if (max_target_htm is not None and max_target_htm < 0)
                else [
                    {
                        "side": "normal",
                        "normal_moves": "",
                        "inverse_moves": "",
                        "niss_notation": "",
                        "htm": 0,
                    }
                ]
            ),
        }

    def _fmt(idx_seq: list[int]) -> str:
        return format_moves(
            [Move(fmap[_EO_FB_MOVES[i].face], _EO_FB_MOVES[i].power) for i in idx_seq]
        )

    best_htm = min(normal_htm, inverse_htm) if include_inverse else normal_htm

    # Check short NISS prefixes (<= min(max_niss_prefix, (best_htm - 1) // 2)) that improve best_htm.
    max_pref = (
        min(max_niss_prefix, (best_htm - 1) // 2)
        if (include_niss and include_inverse and best_htm >= 3 and max_niss_prefix >= 1)
        else 0
    )

    if max_target_htm is not None and best_htm > max_target_htm:
        if max_pref == 0:
            return {
                "eo_axis": eo_axis,
                "dr_axis": dr_axis,
                "optimal_htm": best_htm,
                "optimal_normal_htm": normal_htm,
                "optimal_inverse_htm": inverse_htm,
                "solutions": [],
            }
        if max_niss_prefix == 1:
            possible = False
            for base in (rc, rc_inv):
                for m_i in range(14):
                    oc, oe = _eo_dr_coords(base.compose(_EO_FB_MOVE_CUBES[m_i]).inverse(), comb_to_idx)
                    if dist[oc * 495 + oe] <= max_target_htm - 1:
                        possible = True
                        break
                if possible:
                    break
            if not possible:
                return {
                    "eo_axis": eo_axis,
                    "dr_axis": dr_axis,
                    "optimal_htm": best_htm,
                    "optimal_normal_htm": normal_htm,
                    "optimal_inverse_htm": inverse_htm,
                    "solutions": [],
                }

    def _tighten_with_niss(base: CubieCube) -> None:
        nonlocal best_htm

        def dfs(
            cur: CubieCube,
            k: int,
            target_k: int,
            last_face: str,
            last_axis: str,
            last_order: int,
        ) -> None:
            nonlocal best_htm
            if k == target_k:
                other = cur.inverse()
                oc, oe = _eo_dr_coords(other, comb_to_idx)
                rem_bound = best_htm - target_k - 1
                if rem_bound >= 0 and dist[oc * 495 + oe] <= rem_bound:
                    for td in range(dist[oc * 495 + oe], rem_bound + 1):
                        if _search_eo_to_dr_canonical(oc, oe, td, 1, co_adj, ecomb_adj, dist):
                            best_htm = target_k + td
                            break
                return
            for m_i in range(14):
                face = _EO_FB_FACES[m_i]
                if face == last_face:
                    continue
                ax = _EO_FB_AXES[m_i]
                order = _EO_FB_FACE_ORDER[m_i]
                if ax == last_axis and order < last_order:
                    continue
                dfs(cur.compose(_EO_FB_MOVE_CUBES[m_i]), k + 1, target_k, face, ax, order)

        for tk in range(1, max_pref + 1):
            if tk * 2 >= best_htm:
                break
            dfs(base, 0, tk, "", "", -1)

    if max_pref >= 1:
        _tighten_with_niss(rc)
        _tighten_with_niss(rc_inv)

    solutions: list[dict] = []
    seen_keys: set[tuple[str, str]] = set()

    def _add_solution(
        side: str,
        normal_str: str,
        inverse_str: str,
        htm: int,
        niss_notation: str | None = None,
    ) -> None:
        key = (normal_str, inverse_str)
        if key in seen_keys or len(solutions) >= sol_limit:
            return
        seen_keys.add(key)
        if niss_notation is not None:
            niss_str = niss_notation
        else:
            parts = []
            if normal_str:
                parts.append(normal_str)
            if inverse_str:
                parts.append(f"({inverse_str})")
            niss_str = " ".join(parts)
        solutions.append(
            {
                "side": side,
                "normal_moves": normal_str,
                "inverse_moves": inverse_str,
                "niss_notation": niss_str,
                "htm": htm,
            }
        )

    upper_d = best_htm + max_extra_moves
    if max_target_htm is not None:
        upper_d = min(upper_d, max_target_htm)

    for target_d in range(best_htm, upper_d + 1):
        rem = sol_limit - len(solutions)
        if rem <= 0:
            break
        reserve_niss = (
            (max_solutions is not None)
            and include_niss
            and include_inverse
            and max_extra_moves > 0
            and sol_limit >= 6
            and target_d >= 3
            and max_niss_prefix >= 1
        )
        std_budget = max(1, rem // 2) if reserve_niss else rem
        both_sides = (normal_htm <= target_d) and (include_inverse and inverse_htm <= target_d)
        n_before = len(solutions)
        if normal_htm <= target_d:
            norm_budget = max(1, (std_budget + 1) // 2) if both_sides else std_budget
            for seq in _search_eo_to_dr_canonical(
                co_n, ec_n, target_d, norm_budget, co_adj, ecomb_adj, dist
            ):
                _add_solution("normal", _fmt(seq), "", target_d)

        left_std = std_budget - (len(solutions) - n_before)
        if include_inverse and inverse_htm <= target_d and left_std > 0:
            for seq in _search_eo_to_dr_canonical(
                co_i, ec_i, target_d, left_std, co_adj, ecomb_adj, dist
            ):
                _add_solution("inverse", "", _fmt(seq), target_d)

        if (
            include_niss
            and include_inverse
            and target_d >= 3
            and max_niss_prefix >= 1
            and len(solutions) < sol_limit
        ):
            if max_niss_prefix == 1:
                niss_cands: list[tuple[int, bool, int, int, int]] = []
                for prefix_is_normal, base in ((True, rc), (False, rc_inv)):
                    for m_i in range(14):
                        other = base.compose(_EO_FB_MOVE_CUBES[m_i]).inverse()
                        oc, oe = _eo_dr_coords(other, comb_to_idx)
                        lb = dist[oc * 495 + oe]
                        if lb <= target_d - 1:
                            niss_cands.append((lb, prefix_is_normal, m_i, oc, oe))
                niss_cands.sort(key=lambda item: item[0])
                need = target_d - 1
                for _lb, prefix_is_normal, m_i, oc, oe in niss_cands:
                    if len(solutions) >= sol_limit:
                        break
                    comp_limit = (
                        sol_limit - len(solutions)
                        if max_solutions is None
                        else min(2, sol_limit - len(solutions))
                    )
                    comps = _search_eo_to_dr_canonical(
                        oc,
                        oe,
                        need,
                        comp_limit,
                        co_adj,
                        ecomb_adj,
                        dist,
                    )
                    if not comps:
                        continue
                    p_str = _fmt([m_i])
                    for comp in comps:
                        c_str = _fmt(comp)
                        if prefix_is_normal:
                            _add_solution("niss", p_str, c_str, target_d, f"{p_str} ({c_str})")
                        else:
                            _add_solution("niss", c_str, p_str, target_d, f"({p_str}) {c_str}")
            else:
                collect_pref = min(max_niss_prefix, (target_d - 1) // 2)

                def _collect_niss(base: CubieCube, prefix_is_normal: bool) -> None:
                    path: list[int] = []

                    def dfs(
                        cur: CubieCube,
                        k: int,
                        target_k: int,
                        last_face: str,
                        last_axis: str,
                        last_order: int,
                    ) -> None:
                        if len(solutions) >= sol_limit:
                            return
                        if k == target_k:
                            other = cur.inverse()
                            oc, oe = _eo_dr_coords(other, comb_to_idx)
                            need = target_d - target_k
                            if dist[oc * 495 + oe] <= need:
                                comps = _search_eo_to_dr_canonical(
                                    oc,
                                    oe,
                                    need,
                                    sol_limit - len(solutions),
                                    co_adj,
                                    ecomb_adj,
                                    dist,
                                )
                                p_str = _fmt(path)
                                for comp in comps:
                                    c_str = _fmt(comp)
                                    if prefix_is_normal:
                                        _add_solution(
                                            "niss", p_str, c_str, target_d, f"{p_str} ({c_str})"
                                        )
                                    else:
                                        _add_solution(
                                            "niss", c_str, p_str, target_d, f"({p_str}) {c_str}"
                                        )
                            return
                        for m_i in range(14):
                            face = _EO_FB_FACES[m_i]
                            if face == last_face:
                                continue
                            ax = _EO_FB_AXES[m_i]
                            order = _EO_FB_FACE_ORDER[m_i]
                            if ax == last_axis and order < last_order:
                                continue
                            path.append(m_i)
                            dfs(cur.compose(_EO_FB_MOVE_CUBES[m_i]), k + 1, target_k, face, ax, order)
                            path.pop()
                            if len(solutions) >= sol_limit:
                                return

                    for tk in range(1, collect_pref + 1):
                        dfs(base, 0, tk, "", "", -1)

                _collect_niss(rc, True)
                if len(solutions) < sol_limit:
                    _collect_niss(rc_inv, False)

    return {
        "eo_axis": eo_axis,
        "dr_axis": dr_axis,
        "optimal_htm": best_htm,
        "optimal_normal_htm": normal_htm,
        "optimal_inverse_htm": inverse_htm,
        "solutions": solutions,
    }


# ---------------------------------------------------------------------------
# FMCbot full 3x3 solver (EO -> DR -> HTR -> Finish with NISS & triggers)
# ---------------------------------------------------------------------------

def _ud_dr_right_coset(cube: CubieCube) -> tuple[tuple[int, ...], tuple[int, ...], tuple[int, ...]]:
    e_in = tuple(1 if cube.ep[i] >= 8 else 0 for i in range(12))
    return (cube.co, cube.eo, e_in)


def _dr_htr_idx_ud(
    rc: CubieCube,
    key_to_h: dict[tuple[int, ...], tuple[int, ...]],
    c_map: dict[tuple[int, ...], int],
    e_map: dict[tuple[int, ...], int],
) -> int:
    return c_map[_corner_coset_rep(rc.cp, key_to_h)] * _DR_HTR_EDGE_COUNT + e_map[
        _edge_coset_rep(rc.ep)
    ]


@lru_cache(maxsize=1)
def _get_dr_breaking_htr_triggers() -> dict[int, tuple[tuple[Move, ...], ...]]:
    """Precompute 7-move DR-breaking HTR triggers (e.g. R U R' F2 L D' L') for UD DR.

    Pairs 3-move side-UD-side prefixes/suffixes around a half turn via exact
    G_DR(UD) right-coset matching. Keeps up to 2 triggers per DR->HTR coset
    where the 7-move trigger matches or beats normal-side DR->HTR distance.
    """
    key_to_h, c_map, _, e_map, _, htr_dist = _get_dr_to_htr_tables()
    qt_side = [m for m in ALL_MOVES if m.axis in ("FB", "RL") and m.is_quarter_turn]
    ud_qt = [m for m in ALL_MOVES if m.axis == "UD" and m.is_quarter_turn]

    seqs3: list[tuple[tuple[Move, ...], CubieCube]] = []
    by_sig3: dict[
        tuple[tuple[int, ...], tuple[int, ...], tuple[int, ...]],
        list[tuple[tuple[Move, ...], CubieCube]],
    ] = {}
    for m1 in qt_side:
        c1 = MOVE_CUBES[m1]
        for m2 in ud_qt:
            c2 = c1.compose(MOVE_CUBES[m2])
            for m3 in qt_side:
                if m3.axis != m1.axis:
                    continue
                c3 = c2.compose(MOVE_CUBES[m3])
                seq = (m1, m2, m3)
                seqs3.append((seq, c3))
                by_sig3.setdefault(_ud_dr_right_coset(c3), []).append((seq, c3))

    triggers: dict[int, list[tuple[Move, ...]]] = {}
    seen_seqs: set[tuple[Move, ...]] = set()
    for seq_a, c_a in seqs3:
        for mid in HALF_TURN_MOVES:
            if mid.face == seq_a[-1].face:
                continue
            c_am = c_a.compose(MOVE_CUBES[mid])
            matches = by_sig3.get(_ud_dr_right_coset(c_am))
            if not matches:
                continue
            for seq_bi, c_bi in matches:
                seq_b = tuple(m.inverse() for m in reversed(seq_bi))
                if mid.face == seq_b[0].face:
                    continue
                full_c = c_am.compose(c_bi.inverse())
                if not is_dr(full_c, "UD") or is_htr(full_c):
                    continue
                inv_c = full_c.inverse()
                idx = _dr_htr_idx_ud(inv_c, key_to_h, c_map, e_map)
                if 7 <= htr_dist[idx]:
                    full_seq = seq_a + (mid,) + seq_b
                    if full_seq in seen_seqs:
                        continue
                    lst = triggers.setdefault(idx, [])
                    if len(lst) < 2:
                        seen_seqs.add(full_seq)
                        lst.append(full_seq)

    return {idx: tuple(lst) for idx, lst in triggers.items()}


def _find_dr_breaking_htrs(
    dr_cube: CubieCube,
    axis: str = "UD",
    max_total_htm: int = 8,
    max_solutions: int = 6,
) -> list[dict]:
    """Find DR-breaking HTR triggers (7 HTM direct or 8 HTM with 1-move DR/NISS setup)."""
    if max_total_htm < 7 or max_solutions < 1:
        return []

    key_to_h, c_map, _, e_map, _, _ = _get_dr_to_htr_tables()
    triggers = _get_dr_breaking_htr_triggers()
    rot = DR_ROTATIONS[axis]
    fmap = _DR_AXIS_FACE_MAPS[axis]
    rc = dr_cube.conjugate(rot)
    rc_inv = rc.inverse()

    def _map_moves(seq: tuple[Move, ...]) -> str:
        return format_moves([Move(fmap[m.face], m.power) for m in seq])

    solutions: list[dict] = []
    seen: set[tuple[str, str]] = set()

    def _add(side: str, normal_str: str, inverse_str: str, niss_str: str, htm: int) -> None:
        key = (normal_str, inverse_str)
        if key in seen or len(solutions) >= max_solutions:
            return
        seen.add(key)
        solutions.append(
            {
                "axis": axis,
                "side": side,
                "normal_moves": normal_str,
                "inverse_moves": inverse_str,
                "niss_notation": niss_str,
                "htm": htm,
                "is_dr_breaking": True,
            }
        )

    for side, base in (("normal", rc), ("inverse", rc_inv)):
        idx = _dr_htr_idx_ud(base, key_to_h, c_map, e_map)
        for trig in triggers.get(idx, ()):
            s = _map_moves(trig)
            if side == "normal":
                _add("normal", s, "", s, 7)
            else:
                _add("inverse", "", s, f"({s})", 7)

    if max_total_htm >= 8 and len(solutions) < max_solutions:
        for side, base in (("normal", rc), ("inverse", rc_inv)):
            for m_i, m_move in enumerate(_DR_UD_MOVES):
                nxt = base.compose(_DR_UD_MOVE_CUBES[m_i])
                idx_s = _dr_htr_idx_ud(nxt, key_to_h, c_map, e_map)
                for trig in triggers.get(idx_s, ()):
                    if trig[0].face == m_move.face:
                        continue
                    s = _map_moves((m_move,) + trig)
                    if side == "normal":
                        _add("normal", s, "", s, 8)
                    else:
                        _add("inverse", "", s, f"({s})", 8)
                nxt_inv = nxt.inverse()
                idx_n = _dr_htr_idx_ud(nxt_inv, key_to_h, c_map, e_map)
                for trig in triggers.get(idx_n, ()):
                    ps = _map_moves((m_move,))
                    ts = _map_moves(trig)
                    if side == "normal":
                        _add("niss", ps, ts, f"{ps} ({ts})", 8)
                    else:
                        _add("niss", ts, ps, f"({ps}) {ts}", 8)

    return solutions


def _solve_best_htr_finish(
    htr_cube: CubieCube,
    max_bound: int = 16,
    allow_htr_breaking: bool = True,
    max_dr_break_bound: int = 7,
) -> dict | None:
    """Solve an HTR state using half turns, or a strictly shorter HTR-breaking DR finish."""
    pure = _solve_htr_finish_bounded(htr_cube, max_bound=max_bound)
    best: dict | None = {**pure, "is_htr_breaking": False} if pure is not None else None

    if allow_htr_breaking:
        dr_cap = min(max_bound, max_dr_break_bound)
        if best is not None:
            dr_cap = min(dr_cap, int(best["htm"]) - 1)
        if dr_cap >= 1:
            for ax in DR_AXES:
                cand = _solve_dr_finish_bounded(htr_cube, axis=ax, max_bound=dr_cap)
                if cand is not None:
                    best = {
                        **cand,
                        "is_htr_breaking": any(
                            not m.is_half_turn for m in parse_moves(cand["moves"])
                        ),
                    }
                    dr_cap = int(cand["htm"]) - 1
                    if dr_cap < 1:
                        break

    return best


_ROT_Y1: CubieCube = ROT_Y
_ROT_Y3: CubieCube = ROT_Y.compose(ROT_Y).compose(ROT_Y)
_Y_ROTS: tuple[CubieCube, ...] = (CubieCube.solved(), _ROT_Y1, _ROT_Y2, _ROT_Y3)
_HTR_UD_MOVE_INDICES: tuple[int, ...] = tuple(
    i for i, m in enumerate(_DR_UD_MOVES) if m.is_half_turn
)


def _y_rotate_moves_on_axis(
    moves: Sequence[Move],
    axis: str,
    center_rot: int,
) -> list[Move]:
    """Rotate a sequence of moves by ``center_rot`` quarter turns around ``axis``."""
    if center_rot == 0:
        return list(moves)
    inv_fmap = _DR_AXIS_INV_FACE_MAPS[axis]
    fmap = _DR_AXIS_FACE_MAPS[axis]
    ymap = _Y_ROT_FACE[center_rot % 4]
    return [Move(fmap[ymap[inv_fmap[m.face]]], m.power) for m in moves]


def _solve_leave_slice_any_center(
    cube: CubieCube,
    axis: str = "UD",
    max_bound: int = 9,
    center_rot: int = 0,
) -> list[Move] | None:
    """Find shortest DR sequence leaving only the DR slice and center offset ``center_rot``."""
    (
        cp_to_idx,
        cp_adj,
        cp_dist,
        ud_to_idx,
        ud_adj,
        ud_dist,
        e_to_idx,
        e_adj,
        _,
    ) = _get_dr_finish_tables()
    _, _, hc_adj, _, he_adj, htr_dist = _get_dr_to_htr_tables()
    cp_to_htr_c, _, ud_e0, ud_e1, _, e_par, _ = _get_dr_fast_tables()
    rc = cube.conjugate(DR_ROTATIONS[axis])
    inv_rot = (4 - center_rot) % 4
    rc_search = _Y_ROTS[inv_rot].compose(rc)
    c0 = cp_to_idx[rc_search.cp]
    u0 = ud_to_idx[rc_search.ep[:8]]
    e0 = e_to_idx[(rc_search.ep[8] - 8, rc_search.ep[9] - 8, rc_search.ep[10] - 8, rc_search.ep[11] - 8)]
    hc0 = cp_to_htr_c[c0]
    he0 = ud_e1[u0] if e_par[e0] else ud_e0[u0]

    h0 = max(cp_dist[c0], ud_dist[u0], htr_dist[hc0 * _DR_HTR_EDGE_COUNT + he0])
    if h0 > max_bound:
        return None
    if h0 == 0:
        return []
    fmap = _DR_AXIS_FACE_MAPS[axis]
    path: list[int] = []

    def dfs(c: int, u: int, e: int, hc: int, he: int, rem: int, lm: int) -> bool:
        cr = cp_adj[c]
        ur = ud_adj[u]
        er = e_adj[e]
        hcr = hc_adj[hc]
        her = he_adj[he]
        rem1 = rem - 1
        for m in _DR_UD_NEXT_MOVES[lm]:
            nc = cr[m]
            if cp_dist[nc] > rem1:
                continue
            nu = ur[m]
            if ud_dist[nu] > rem1:
                continue
            nhc = hcr[m]
            nhe = her[m]
            if htr_dist[nhc * _DR_HTR_EDGE_COUNT + nhe] > rem1:
                continue
            path.append(m)
            if rem1 == 0 or dfs(nc, nu, er[m], nhc, nhe, rem1, m):
                return True
            path.pop()
        return False

    for bound in range(h0, max_bound + 1):
        path.clear()
        if dfs(c0, u0, e0, hc0, he0, bound, 10):
            return [Move(fmap[_DR_UD_MOVES[m].face], _DR_UD_MOVES[m].power) for m in path]
    return None


def _solve_htr_leave_slice_ht(
    htr_cube: CubieCube,
    axis: str = "UD",
    max_bound: int = 7,
    center_rot: int = 0,
) -> list[Move] | None:
    """Fast half-turn-only leave-slice solver from HTR for ``center_rot`` in ``{0, 2}``."""
    cp_to_idx, cp_adj, cp_dist, ud_to_idx, ud_adj, ud_dist, _, _, _ = _get_dr_finish_tables()
    rc = htr_cube.conjugate(DR_ROTATIONS[axis])
    inv_rot = (4 - center_rot) % 4
    rc_s = _Y_ROTS[inv_rot].compose(rc)
    c0 = cp_to_idx[rc_s.cp]
    u0 = ud_to_idx[rc_s.ep[:8]]
    bound = max(cp_dist[c0], ud_dist[u0])
    if bound > max_bound:
        return None
    fmap = _DR_AXIS_FACE_MAPS[axis]
    path: list[int] = []

    def dfs(c: int, u: int, g: int, b: int, lf: str, la: str, lo: int) -> bool:
        hc = cp_dist[c]
        hu = ud_dist[u]
        h = hc if hc > hu else hu
        if g + h > b:
            return False
        if h == 0:
            return True
        cr = cp_adj[c]
        ur = ud_adj[u]
        for m in _HTR_UD_MOVE_INDICES:
            face = _DR_UD_FACES[m]
            if face == lf:
                continue
            ax = _DR_UD_AXES[m]
            order = _DR_UD_FACE_ORDER[m]
            if ax == la and order < lo:
                continue
            path.append(m)
            if dfs(cr[m], ur[m], g + 1, b, face, ax, order):
                return True
            path.pop()
        return False

    while bound <= max_bound:
        if dfs(c0, u0, 0, bound, "", "", -1):
            return [Move(fmap[_DR_UD_MOVES[m].face], _DR_UD_MOVES[m].power) for m in path]
        bound += 1
    return None


def _insert_slices_for_center(
    dr_cube: CubieCube,
    dr_skel: Sequence[Move],
    axis: str,
    center_rot: int,
    max_slices: int = 4,
    max_result_htm: int = 99,
) -> dict | None:
    """Insert DR-axis slice moves into ``dr_skel`` to solve ``dr_cube`` with ``center_rot``."""
    inv_fmap = _DR_AXIS_INV_FACE_MAPS[axis]
    fmap = _DR_AXIS_FACE_MAPS[axis]
    rc = dr_cube.conjugate(DR_ROTATIONS[axis])
    canonical_skel = [Move(inv_fmap[m.face], m.power) for m in dr_skel]
    length = len(canonical_skel)
    target_e = _E_SLICE_PERMS[center_rot]
    min_used = 1 if center_rot != 0 else 2

    start_e: tuple[int, int, int, int] = (
        rc.ep[8] - 8,
        rc.ep[9] - 8,
        rc.ep[10] - 8,
        rc.ep[11] - 8,
    )
    mv_e: list[tuple[int, int, int, int]] = [
        (
            MOVE_CUBES[m].ep[8] - 8,
            MOVE_CUBES[m].ep[9] - 8,
            MOVE_CUBES[m].ep[10] - 8,
            MOVE_CUBES[m].ep[11] - 8,
        )
        for m in canonical_skel
    ]
    seg: list[list[tuple[int, int, int, int]]] = [
        [(0, 1, 2, 3)] * (length + 1) for _ in range(length + 1)
    ]
    for a in range(length + 1):
        cur = (0, 1, 2, 3)
        for b in range(a, length):
            cur = _comp4(cur, mv_e[b])
            seg[a][b + 1] = cur

    best: dict | None = None
    best_htm = max_result_htm + 1
    if center_rot == 0 and _comp4(start_e, seg[0][length]) == target_e:
        simp0 = cancel_moves(dr_skel)
        if len(simp0) <= max_result_htm and dr_cube.apply_moves(simp0).is_solved():
            best_htm = len(simp0)
            best = {
                "moves": simp0,
                "htm": len(simp0),
                "annotated": format_moves(dr_skel),
                "slice_count": 0,
            }

    slice_labels = _DR_SLICE_LABELS[axis]
    chosen: list[tuple[int, int]] = []

    def _record(ins_pairs: list[tuple[int, int]]) -> None:
        nonlocal best, best_htm
        ins_map = dict(ins_pairs)
        out: list[Move] = []
        rot = 0
        for i in range(length + 1):
            s = ins_map.get(i, 0)
            if s:
                out.extend(_E_OUTER_MOVES[s])
                rot = (rot + s) % 4
            if i < length:
                mv = canonical_skel[i]
                out.append(Move(_Y_ROT_FACE[rot][mv.face], mv.power))
        simplified = cancel_moves(out)
        htm = len(simplified)
        if htm >= best_htm:
            return
        mapped = [Move(fmap[m.face], m.power) for m in simplified]
        if not dr_cube.apply_moves(mapped).is_solved():
            return
        best_htm = htm
        ann: list[str] = []
        for i in range(length + 1):
            s = ins_map.get(i, 0)
            if s:
                ann.append(f"[{slice_labels[s]}]")
            if i < length:
                ann.append(str(dr_skel[i]))
        best = {
            "moves": mapped,
            "htm": htm,
            "annotated": " ".join(ann),
            "slice_count": len(ins_pairs),
        }

    def dfs(
        prev_g: int,
        min_next_g: int,
        cur_e: tuple[int, int, int, int],
        rot: int,
        used: int,
    ) -> None:
        if used >= min_used and rot == center_rot:
            if _comp4(cur_e, seg[prev_g][length]) == target_e:
                _record(chosen)
        if used == max_slices:
            return
        for g in range(min_next_g, length + 1):
            e_at_g = _comp4(cur_e, seg[prev_g][g])
            if used == max_slices - 1:
                s_need = (center_rot - rot) % 4
                if s_need == 0:
                    continue
                if _comp4(_comp4(e_at_g, _E_SLICE_PERMS[s_need]), seg[g][length]) == target_e:
                    chosen.append((g, s_need))
                    _record(chosen)
                    chosen.pop()
            else:
                for s in (1, 2, 3):
                    chosen.append((g, s))
                    dfs(
                        g,
                        g + 1,
                        _comp4(e_at_g, _E_SLICE_PERMS[s]),
                        (rot + s) % 4,
                        used + 1,
                    )
                    chosen.pop()

    dfs(0, 0, start_e, 0, 0)
    return best


def optimize_solution_with_slices(
    scramble: str | Sequence[Move],
    linear_moves: str | Sequence[Move],
    max_slices: int = 4,
) -> dict:
    """Try inserting net-identity slices into DR segments to shorten a solved solution."""
    if max_slices < 2:
        raise ValueError("max_slices must be at least 2.")

    scramble_moves = parse_moves(scramble) if isinstance(scramble, str) else list(scramble)
    scramble_cube = CubieCube.solved().apply_moves(scramble_moves)
    cur_moves = cancel_moves(
        parse_moves(linear_moves) if isinstance(linear_moves, str) else list(linear_moves)
    )
    orig_htm = len(cur_moves)
    applied_notes: list[str] = []

    improved = True
    while improved:
        improved = False
        best_overall: tuple[list[Move], str] | None = None
        n = len(cur_moves)
        for ax in DR_AXES:
            inv_fmap = _DR_AXIS_INV_FACE_MAPS[ax]
            fmap = _DR_AXIS_FACE_MAPS[ax]
            slice_labels = _DR_SLICE_LABELS[ax]
            i = 0
            while i < n:
                if not (cur_moves[i].axis == ax or cur_moves[i].is_half_turn):
                    i += 1
                    continue
                j = i
                while j < n and (cur_moves[j].axis == ax or cur_moves[j].is_half_turn):
                    j += 1
                if j - i >= 3:
                    seg_moves = cur_moves[i:j]
                    prefix = cur_moves[:i]
                    suffix = cur_moves[j:]
                    canonical = [Move(inv_fmap[m.face], m.power) for m in seg_moves]
                    length = len(canonical)
                    mv_e = [
                        (
                            MOVE_CUBES[m].ep[8] - 8,
                            MOVE_CUBES[m].ep[9] - 8,
                            MOVE_CUBES[m].ep[10] - 8,
                            MOVE_CUBES[m].ep[11] - 8,
                        )
                        for m in canonical
                    ]
                    seg_tbl: list[list[tuple[int, int, int, int]]] = [
                        [(0, 1, 2, 3)] * (length + 1) for _ in range(length + 1)
                    ]
                    for a in range(length + 1):
                        ce = (0, 1, 2, 3)
                        for b in range(a, length):
                            ce = _comp4(ce, mv_e[b])
                            seg_tbl[a][b + 1] = ce
                    orig_e = seg_tbl[0][length]
                    chosen: list[tuple[int, int]] = []

                    def _check_rec(ins_pairs: list[tuple[int, int]]) -> None:
                        nonlocal best_overall
                        ins_map = dict(ins_pairs)
                        out: list[Move] = []
                        rot = 0
                        for k in range(length + 1):
                            s = ins_map.get(k, 0)
                            if s:
                                out.extend(_E_OUTER_MOVES[s])
                                rot = (rot + s) % 4
                            if k < length:
                                mv = canonical[k]
                                out.append(Move(_Y_ROT_FACE[rot][mv.face], mv.power))
                        mapped_seg = [Move(fmap[m.face], m.power) for m in out]
                        full_cand = cancel_moves(prefix + mapped_seg + suffix)
                        if len(full_cand) >= len(cur_moves):
                            return
                        if best_overall is not None and len(full_cand) >= len(best_overall[0]):
                            return
                        if not scramble_cube.apply_moves(full_cand).is_solved():
                            return
                        ann: list[str] = []
                        for k in range(length + 1):
                            s = ins_map.get(k, 0)
                            if s:
                                ann.append(f"[{slice_labels[s]}]")
                            if k < length:
                                ann.append(str(seg_moves[k]))
                        best_overall = (full_cand, f"{ax}: {' '.join(ann)}")

                    def dfs(
                        prev_g: int,
                        min_next_g: int,
                        cur_e: tuple[int, int, int, int],
                        rot: int,
                        used: int,
                    ) -> None:
                        if used >= 2 and rot == 0:
                            if _comp4(cur_e, seg_tbl[prev_g][length]) == orig_e:
                                _check_rec(chosen)
                        if used == max_slices:
                            return
                        for g in range(min_next_g, length + 1):
                            e_at_g = _comp4(cur_e, seg_tbl[prev_g][g])
                            if used == max_slices - 1:
                                s_need = (-rot) % 4
                                if s_need == 0:
                                    continue
                                if (
                                    _comp4(_comp4(e_at_g, _E_SLICE_PERMS[s_need]), seg_tbl[g][length])
                                    == orig_e
                                ):
                                    chosen.append((g, s_need))
                                    _check_rec(chosen)
                                    chosen.pop()
                            else:
                                for s in (1, 2, 3):
                                    chosen.append((g, s))
                                    dfs(
                                        g,
                                        g + 1,
                                        _comp4(e_at_g, _E_SLICE_PERMS[s]),
                                        (rot + s) % 4,
                                        used + 1,
                                    )
                                    chosen.pop()

                    dfs(0, 0, (0, 1, 2, 3), 0, 0)
                i = j
        if best_overall is not None:
            cur_moves = best_overall[0]
            applied_notes.append(best_overall[1])
            improved = True

    return {
        "moves": format_moves(cur_moves),
        "htm": len(cur_moves),
        "saved": orig_htm - len(cur_moves),
        "notes": applied_notes,
    }


_UD_QT_MOVE_CUBES: tuple[CubieCube, ...] = tuple(
    MOVE_CUBES[Move(f, p)] for f in ("U", "D") for p in (1, 3)
)
_UD_QT_PERMS: tuple[tuple[tuple[int, ...], tuple[int, ...]], ...] = tuple(
    (m.cp, m.ep) for m in _UD_QT_MOVE_CUBES
)


def _dr_htr_niss1_lb(
    rc_dr: CubieCube,
    key_to_h: dict[tuple[int, ...], tuple[int, ...]],
    c_map: dict[tuple[int, ...], int],
    e_map: dict[tuple[int, ...], int],
    htr_dist: list[int],
    dr_break_triggers: dict[int, tuple[tuple[Move, ...], ...]],
    allow_dr_breaking_htr: bool,
) -> int:
    """Estimate UD-conjugated DR->HTR distance including 1-QT NISS and DR-breaking caps."""
    rc_inv = rc_dr.inverse()
    idx_n = _dr_htr_idx_ud(rc_dr, key_to_h, c_map, e_map)
    idx_i = _dr_htr_idx_ud(rc_inv, key_to_h, c_map, e_map)
    h_d = min(htr_dist[idx_n], htr_dist[idx_i])
    if (
        allow_dr_breaking_htr
        and h_d > 7
        and (idx_n in dr_break_triggers or idx_i in dr_break_triggers)
    ):
        h_d = 7
    if h_d > 2:
        for base in (rc_dr, rc_inv):
            for qt in _UD_QT_MOVE_CUBES:
                d1 = 1 + htr_dist[_dr_htr_idx_ud(base.compose(qt).inverse(), key_to_h, c_map, e_map)]
                if d1 < h_d:
                    h_d = d1
    return h_d


def _dr_bounds_ud(
    rc_dr: CubieCube,
    htr_dist: list[int],
    cp_to_idx: dict[tuple[int, ...], int],
    cp_adj: list[list[int]],
    cp_dist: list[int],
    ud_to_idx: dict[tuple[int, ...], int],
    ud_adj: list[list[int]],
    ud_dist: list[int],
    e_to_idx: dict[tuple[int, ...], int],
    e_adj_f: list[list[int]],
    e_dist: list[int],
    cp_to_htr_c: list[int],
    cp_inv_idx: list[int],
    ud_e0: list[int],
    ud_e1: list[int],
    ud_inv_idx: list[int],
    e_par: list[int],
    e_inv_idx: list[int],
    dr_break_triggers: dict[int, tuple[tuple[Move, ...], ...]],
    allow_dr_breaking_htr: bool,
) -> tuple[int, int, int, int, int]:
    """Compute (fin_lb, h_d, ci0, ui0, ei0) in O(1) with triangle-inequality 1-QT skip."""
    ep0 = rc_dr.ep
    ci0 = cp_to_idx[rc_dr.cp]
    ui0 = ud_to_idx[ep0[:8]]
    ei0 = e_to_idx[(ep0[8] - 8, ep0[9] - 8, ep0[10] - 8, ep0[11] - 8)]

    d_id = cp_dist[ci0]
    u_d = ud_dist[ui0]
    if u_d > d_id:
        d_id = u_d
    e_d = e_dist[ei0]
    if e_d > d_id:
        d_id = e_d

    idx_n = cp_to_htr_c[ci0] * _DR_HTR_EDGE_COUNT + (ud_e1[ui0] if e_par[ei0] else ud_e0[ui0])
    hn = htr_dist[idx_n]

    cii0 = cp_inv_idx[ci0]
    uii0 = ud_inv_idx[ui0]
    eii0 = e_inv_idx[ei0]
    idx_i = cp_to_htr_c[cii0] * _DR_HTR_EDGE_COUNT + (ud_e1[uii0] if e_par[eii0] else ud_e0[uii0])
    hi = htr_dist[idx_i]

    h_d = hn if hn < hi else hi
    has_trig = allow_dr_breaking_htr and (idx_n in dr_break_triggers or idx_i in dr_break_triggers)
    if has_trig and h_d > 7:
        h_d = 7
    fin_lb = h_d if h_d > d_id else d_id
    if has_trig and fin_lb > 7:
        fin_lb = 7

    # By triangle inequality, 1-QT NISS cannot reduce fin_lb below d_id.
    if fin_lb > d_id and fin_lb > 3:
        for bci, bui, bei in ((ci0, ui0, ei0), (cii0, uii0, eii0)):
            cr = cp_adj[bci]
            ur = ud_adj[bui]
            er = e_adj_f[bei]
            for m in _DR_UD_QT_INDICES:
                nci = cp_inv_idx[cr[m]]
                nui = ud_inv_idx[ur[m]]
                nei = e_inv_idx[er[m]]
                h1 = htr_dist[
                    cp_to_htr_c[nci] * _DR_HTR_EDGE_COUNT
                    + (ud_e1[nui] if e_par[nei] else ud_e0[nui])
                ]
                if 1 + h1 < h_d:
                    h_d = 1 + h1
                cd1 = cp_dist[nci]
                if cd1 > h1:
                    h1 = cd1
                ud1 = ud_dist[nui]
                if ud1 > h1:
                    h1 = ud1
                ed1 = e_dist[nei]
                if ed1 > h1:
                    h1 = ed1
                if 1 + h1 < fin_lb:
                    fin_lb = 1 + h1

    return fin_lb, h_d, ci0, ui0, ei0


def _dr_full_finish_lb(
    rc_dr: CubieCube,
    key_to_h: dict[tuple[int, ...], tuple[int, ...]],
    c_map: dict[tuple[int, ...], int],
    e_map: dict[tuple[int, ...], int],
    htr_dist: list[int],
    cp_to_idx: dict[tuple[int, ...], int],
    cp_dist: list[int],
    ud_to_idx: dict[tuple[int, ...], int],
    ud_dist: list[int],
    e_to_idx: dict[tuple[int, ...], int],
    e_dist: list[int],
    dr_break_triggers: dict[int, tuple[tuple[Move, ...], ...]],
    allow_dr_breaking_htr: bool,
) -> int:
    """Admissible lower bound on entire UD-conjugated DR->solved distance (N, I, 1-QT NISS)."""
    _, cp_adj, _, _, ud_adj, _, _, e_adj_f, _ = _get_dr_finish_tables()
    cp_to_htr_c, cp_inv_idx, ud_e0, ud_e1, ud_inv_idx, e_par, e_inv_idx = _get_dr_fast_tables()
    fin_lb, _, _, _, _ = _dr_bounds_ud(
        rc_dr,
        htr_dist,
        cp_to_idx,
        cp_adj,
        cp_dist,
        ud_to_idx,
        ud_adj,
        ud_dist,
        e_to_idx,
        e_adj_f,
        e_dist,
        cp_to_htr_c,
        cp_inv_idx,
        ud_e0,
        ud_e1,
        ud_inv_idx,
        e_par,
        e_inv_idx,
        dr_break_triggers,
        allow_dr_breaking_htr,
    )
    return fin_lb


def _find_longer_htrs_with_short_finish(
    dr_cube: CubieCube,
    axis: str,
    min_d: int,
    max_d: int,
    max_fin_lb: int = 6,
    max_results: int = 10,
    node_budget: int = 6000,
) -> list[dict]:
    """Search longer DR->HTR reductions (normal, inverse, 1-QT NISS) filtered to short HTR finishes."""
    if max_d < min_d or max_d <= 0:
        return []

    key_to_h, c_map, c_adj_h, e_map, e_adj_h, htr_dist = _get_dr_to_htr_tables()
    htr_c_to_idx, _, htr_c_dist, htr_e_to_idx, _, htr_e_dist = _get_htr_tables()
    rc = dr_cube.conjugate(DR_ROTATIONS[axis])
    rc_inv = rc.inverse()
    fmap = _DR_AXIS_FACE_MAPS[axis]

    def _fmt(seq: list[int]) -> str:
        return format_moves(
            [Move(fmap[_DR_UD_MOVES[i].face], _DR_UD_MOVES[i].power) for i in seq]
        )

    results: list[dict] = []
    seen: set[tuple[str, str]] = set()
    nodes = 0

    def _check_htr_leaf(
        cp: tuple[int, ...],
        ep: tuple[int, ...],
        side: str,
        n_str: str,
        i_str: str,
        htm: int,
        niss_str: str,
    ) -> None:
        ci = htr_c_to_idx.get(cp)
        if ci is None:
            return
        ei = htr_e_to_idx.get(ep)
        if ei is None:
            return
        lb = htr_c_dist[ci] if htr_c_dist[ci] >= htr_e_dist[ei] else htr_e_dist[ei]
        if lb > max_fin_lb:
            return
        key = (n_str, i_str)
        if key in seen:
            return
        seen.add(key)
        results.append(
            {
                "axis": axis,
                "side": side,
                "normal_moves": n_str,
                "inverse_moves": i_str,
                "niss_notation": niss_str,
                "htm": htm,
                "fin_lb": lb,
                "is_long_short_fin": True,
            }
        )

    def _dfs_single(
        start_cp: tuple[int, ...],
        start_ep: tuple[int, ...],
        side: str,
        target_d: int,
        pref_str: str | None = None,
        pref_is_norm: bool = True,
    ) -> None:
        nonlocal nodes
        c0 = c_map[_corner_coset_rep(start_cp, key_to_h)]
        e0 = e_map[_edge_coset_rep(start_ep)]
        if htr_dist[c0 * _DR_HTR_EDGE_COUNT + e0] > target_d:
            return
        path: list[int] = []

        def dfs(
            cp: tuple[int, ...],
            ep: tuple[int, ...],
            ci: int,
            ei: int,
            g: int,
            lf: str,
            la: str,
            lo: int,
        ) -> None:
            nonlocal nodes
            if len(results) >= max_results or nodes >= node_budget:
                return
            nodes += 1
            h = htr_dist[ci * _DR_HTR_EDGE_COUNT + ei]
            if g + h > target_d:
                return
            if ci == 0 and ei == 0:
                if g == target_d:
                    s = _fmt(path)
                    if pref_str is None:
                        if side == "normal":
                            _check_htr_leaf(cp, ep, "normal", s, "", target_d, s)
                        else:
                            _check_htr_leaf(
                                _inv_perm(cp), _inv_perm(ep), "inverse", "", s, target_d, f"({s})"
                            )
                    elif pref_is_norm:
                        _check_htr_leaf(
                            _inv_perm(cp),
                            _inv_perm(ep),
                            "niss",
                            pref_str,
                            s,
                            target_d + 1,
                            f"{pref_str} ({s})",
                        )
                    else:
                        _check_htr_leaf(
                            cp,
                            ep,
                            "niss",
                            s,
                            pref_str,
                            target_d + 1,
                            f"({pref_str}) {s}",
                        )
                return
            rem = target_d - g
            cr = c_adj_h[ci]
            er = e_adj_h[ei]
            for m in range(10):
                if rem == 1 and m not in _DR_UD_QT_INDICES:
                    continue
                face = _DR_UD_FACES[m]
                if face == lf:
                    continue
                ax = _DR_UD_AXES[m]
                order = _DR_UD_FACE_ORDER[m]
                if ax == la and order < lo:
                    continue
                mc = _DR_UD_MOVE_CUBES[m]
                path.append(m)
                dfs(
                    tuple(cp[mc.cp[i]] for i in range(8)),
                    tuple(ep[mc.ep[i]] for i in range(12)),
                    cr[m],
                    er[m],
                    g + 1,
                    face,
                    ax,
                    order,
                )
                path.pop()
                if len(results) >= max_results or nodes >= node_budget:
                    return

        dfs(start_cp, start_ep, c0, e0, 0, "", "", -1)

    for td in range(min_d, max_d + 1):
        if len(results) >= max_results or nodes >= node_budget:
            break
        _dfs_single(rc.cp, rc.ep, "normal", td)
        _dfs_single(rc_inv.cp, rc_inv.ep, "inverse", td)
        if td >= 3:
            for pref_is_norm, base in ((True, rc), (False, rc_inv)):
                for m in _DR_UD_QT_INDICES:
                    if len(results) >= max_results or nodes >= node_budget:
                        break
                    mc = _DR_UD_MOVE_CUBES[m]
                    cp1 = tuple(base.cp[mc.cp[i]] for i in range(8))
                    ep1 = tuple(base.ep[mc.ep[i]] for i in range(12))
                    _dfs_single(
                        _inv_perm(cp1),
                        _inv_perm(ep1),
                        "niss",
                        td - 1,
                        _fmt([m]),
                        pref_is_norm,
                    )

    results.sort(key=lambda item: (item["htm"] + item["fin_lb"], item["fin_lb"], item["htm"]))
    return results


def solve_fmcbot(
    scramble: str | Sequence[Move],
    max_eos: int | None = None,
    max_drs: int | None = None,
    *,
    eo_extra_moves: int = 1,
    dr_extra_moves: int = 1,
    htr_extra_moves: int = 1,
    max_htrs_per_dr: int | None = None,
    max_niss_eos: int | None = None,
    max_niss_drs: int | None = None,
    max_eo_htm: int | None = 5,
    max_dr_total_htm: int = 12,
    short_htr_max: int = 5,
    max_short_htr_drs: int | None = None,
    long_htr_extra_moves: int = 5,
    short_finish_max_htm: int = 6,
    allow_long_dr_short_htr: bool = True,
    allow_long_htr_short_finish: bool = True,
    allow_dr_breaking_htr: bool = True,
    allow_htr_breaking_finish: bool = True,
    allow_leave_slice: bool = True,
    allow_end_slice_check: bool = True,
) -> dict:
    """Solve a scramble end-to-end with an EO -> DR -> HTR -> Finish search.

    By default, leaves EO, DR, and HTR candidate counts uncapped and uses exact
    admissible branch-and-bound pruning. Explores optimal and near-optimal EOs,
    DRs, and HTRs — including mid-phase NISS switches, DR-breaking HTR triggers
    (such as R U R' F2 L D' L'), HTR-breaking finish triggers (such as R L U2 R L
    or R L U2 F2 R L), leave-slice skeletons with center offsets + slice
    insertions, and a final end-of-solve slice insertion check.
    """
    scramble_moves = parse_moves(scramble) if isinstance(scramble, str) else list(scramble)
    s_cube = CubieCube.solved().apply_moves(scramble_moves)

    if s_cube.is_solved():
        return {
            "htm": 0,
            "raw_htm": 0,
            "cancellations": 0,
            "niss": "",
            "linear_moves": "",
            "eo_axis": None,
            "dr_axis": None,
            "htr_case": None,
            "eo_htm": 0,
            "dr_htm": 0,
            "htr_htm": 0,
            "finish_htm": 0,
            "phases": [],
            "slice_optimization": [],
            "eos_checked": 0,
            "niss_eos_checked": 0,
            "drs_checked": 0,
            "htrs_checked": 0,
        }

    def _apply_niss_phase(
        cur_norm: list[Move],
        cur_inv: list[Move],
        add_norm_str: str,
        add_inv_str: str,
    ) -> tuple[list[Move], list[Move], CubieCube]:
        new_norm = cur_norm + (parse_moves(add_norm_str) if add_norm_str else [])
        new_inv = cur_inv + (parse_moves(add_inv_str) if add_inv_str else [])
        state_cube = (
            CubieCube.solved()
            .apply_moves(invert_moves(new_inv))
            .compose(s_cube)
            .apply_moves(new_norm)
        )
        return new_norm, new_inv, state_cube

    def _eo_parts(eo: dict) -> tuple[str, str]:
        if eo["side"] == "niss":
            return eo["normal_moves"], eo["inverse_moves"]
        if eo["side"] == "normal":
            return eo["moves"], ""
        return "", eo["moves"]

    # Stage 1: Optimal + suboptimal EOs (up to max_eo_htm, standard + additive mid-EO NISS)
    use_eo_cap = max_eo_htm is not None and eo_extra_moves > 0
    include_niss_eos = max_niss_eos is None or max_niss_eos > 0
    eo_std_cap = None if max_eos is None else (60 if use_eo_cap else 10)
    eo_niss_cap = None if max_niss_eos is None else (60 if use_eo_cap else 10)
    eos = find_optimal_eos(
        s_cube,
        axes=EO_AXES,
        include_inverse=True,
        max_extra_moves=eo_extra_moves,
        max_solutions_per_axis_side=eo_std_cap,
        include_niss=include_niss_eos,
        max_niss_per_axis=eo_niss_cap,
        max_htm=max_eo_htm if use_eo_cap else None,
    )
    std_eos = [eo for eo in eos if eo["side"] != "niss"]
    niss_eos = [eo for eo in eos if eo["side"] == "niss"]
    co_adj, comb_to_idx, ecomb_adj, dr_dist = _get_eo_to_dr_tables()
    _, _, _, _, _, htr_dist = _get_dr_to_htr_tables()
    cp_to_idx, cp_adj, cp_dist, ud_to_idx, ud_adj, ud_dist, e_to_idx, e_adj_f, e_dist = (
        _get_dr_finish_tables()
    )
    cp_to_htr_c, cp_inv_idx, ud_e0, ud_e1, ud_inv_idx, e_par, e_inv_idx = _get_dr_fast_tables()
    dr_break_triggers = _get_dr_breaking_htr_triggers() if allow_dr_breaking_htr else {}

    seen_eo: set[tuple[str, tuple[int, ...], tuple[int, ...], tuple[int, ...], tuple[int, ...]]] = set()

    def _rank_eos(
        pool: list[dict],
        limit: int | None,
    ) -> list[tuple[int, int, int, dict, list[Move], list[Move], CubieCube]]:
        if limit is not None and limit <= 0:
            return []
        ranked: list[tuple[int, int, int, dict, list[Move], list[Move], CubieCube]] = []
        for eo in pool:
            eo_ax = eo["axis"]
            eo_norm_str, eo_inv_str = _eo_parts(eo)
            n1, i1, eo_cube = _apply_niss_phase([], [], eo_norm_str, eo_inv_str)
            eo_key = (eo_ax, eo_cube.cp, eo_cube.co, eo_cube.ep, eo_cube.eo)
            if eo_key in seen_eo:
                continue
            seen_eo.add(eo_key)
            eo_h = int(eo["htm"])
            lbs: list[int] = []
            for dr_ax in DR_AXES:
                if dr_ax == eo_ax:
                    continue
                rc = eo_cube.conjugate(_EO_DR_ROTATIONS[(eo_ax, dr_ax)])
                co_n, ec_n = _eo_dr_coords(rc, comb_to_idx)
                co_i, ec_i = _eo_dr_coords(rc.inverse(), comb_to_idx)
                lbs.append(eo_h + dr_dist[co_n * 495 + ec_n])
                lbs.append(eo_h + dr_dist[co_i * 495 + ec_i])
            lbs.sort()
            ranked.append((lbs[0], lbs[1], eo_h, eo, n1, i1, eo_cube))
        ranked.sort(key=lambda item: (item[0], item[1], item[2]))
        return ranked if limit is None else ranked[:limit]

    std_eo_ranked = _rank_eos(std_eos, max_eos)
    niss_eo_ranked = _rank_eos(niss_eos, max_niss_eos)
    eo_ranked = std_eo_ranked + niss_eo_ranked

    # Stage 2: EO -> DR (heavy NISS, full-DR-finish lookahead, and up to max_dr_total_htm)
    _DrItem = tuple[
        int, int, int, str, str, int, int, str, str, list[Move], list[Move], CubieCube, int, int, int, int
    ]
    dr_std_map: dict[
        tuple[str, tuple[int, ...], tuple[int, ...], tuple[int, ...], tuple[int, ...]],
        _DrItem,
    ] = {}
    dr_niss_map: dict[
        tuple[str, tuple[int, ...], tuple[int, ...], tuple[int, ...], tuple[int, ...]],
        _DrItem,
    ] = {}
    dr_short_htr_map: dict[
        tuple[str, tuple[int, ...], tuple[int, ...], tuple[int, ...], tuple[int, ...]],
        _DrItem,
    ] = {}
    all_drs_map: dict[
        tuple[str, tuple[int, ...], tuple[int, ...], tuple[int, ...], tuple[int, ...]],
        _DrItem,
    ] = {}
    include_niss_drs = max_niss_drs is None or max_niss_drs > 0
    use_long_dr_short_htr = (
        allow_long_dr_short_htr
        and dr_extra_moves > 0
        and (max_short_htr_drs is None or max_short_htr_drs > 0)
    )
    dr_sol_cap = None if max_drs is None else (16 if include_niss_drs else 10)

    def _register_dr(
        eo_ax: str,
        dr_ax: str,
        eo_htm: int,
        dr_htm: int,
        eo_step: str,
        dr_step: str,
        n2: list[Move],
        i2: list[Move],
        dr_cube: CubieCube,
        is_niss: bool,
        short_only: bool = False,
    ) -> None:
        eff_moves = len(cancel_moves(n2)) + len(cancel_moves(i2))
        if short_only and eff_moves > max_dr_total_htm:
            return
        key = (dr_ax, dr_cube.cp, dr_cube.co, dr_cube.ep, dr_cube.eo)
        ex_all = all_drs_map.get(key)
        if ex_all is not None:
            fin_lb = ex_all[0] - ex_all[1]
            h_d = ex_all[12]
            ci0, ui0, ei0 = ex_all[13], ex_all[14], ex_all[15]
        else:
            fin_lb, h_d, ci0, ui0, ei0 = _dr_bounds_ud(
                dr_cube.conjugate(DR_ROTATIONS[dr_ax]),
                htr_dist,
                cp_to_idx,
                cp_adj,
                cp_dist,
                ud_to_idx,
                ud_adj,
                ud_dist,
                e_to_idx,
                e_adj_f,
                e_dist,
                cp_to_htr_c,
                cp_inv_idx,
                ud_e0,
                ud_e1,
                ud_inv_idx,
                e_par,
                e_inv_idx,
                dr_break_triggers,
                allow_dr_breaking_htr,
            )
        fin_score = eff_moves + fin_lb
        htr_score = eff_moves + h_d
        if short_only and fin_score > 22 and h_d > short_htr_max:
            return
        item: _DrItem = (
            fin_score,
            eff_moves,
            htr_score,
            eo_ax,
            dr_ax,
            eo_htm,
            dr_htm,
            eo_step,
            dr_step,
            n2,
            i2,
            dr_cube,
            h_d,
            ci0,
            ui0,
            ei0,
        )
        if ex_all is None or (fin_score, eff_moves) < (ex_all[0], ex_all[1]):
            all_drs_map[key] = item
        if not short_only:
            target_map = dr_niss_map if is_niss else dr_std_map
            existing = target_map.get(key)
            if existing is None or (fin_score, eff_moves) < (existing[0], existing[1]):
                target_map[key] = item
        if use_long_dr_short_htr and eff_moves <= max_dr_total_htm and (fin_score <= 22 or h_d <= short_htr_max):
            ex_short = dr_short_htr_map.get(key)
            if ex_short is None or (fin_score, htr_score, eff_moves) < (
                ex_short[0],
                ex_short[2],
                ex_short[1],
            ):
                dr_short_htr_map[key] = item

    def _run_stage2(apply_target_cap: bool) -> None:
        for _lb1, _lb2, eo_htm, eo, n1, i1, eo_cube in eo_ranked:
            eo_ax = eo["axis"]
            eo_step = eo["niss_notation"]
            eo_is_niss = eo["side"] == "niss"
            dr_target_cap = (
                (max_dr_total_htm - int(eo_htm))
                if (apply_target_cap and max_drs is None)
                else None
            )
            for dr_ax in DR_AXES:
                if dr_ax == eo_ax:
                    continue
                dr_res = find_optimal_drs(
                    eo_cube,
                    eo_axis=eo_ax,
                    dr_axis=dr_ax,
                    include_inverse=True,
                    include_niss=include_niss_drs,
                    max_solutions=dr_sol_cap,
                    max_extra_moves=dr_extra_moves,
                    max_niss_prefix=1,
                    max_target_htm=dr_target_cap,
                )
                for dsol in dr_res["solutions"]:
                    dn = parse_moves(dsol["normal_moves"]) if dsol["normal_moves"] else []
                    di = parse_moves(dsol["inverse_moves"]) if dsol["inverse_moves"] else []
                    n2 = n1 + dn
                    i2 = i1 + di
                    dr_cube = (
                        CubieCube.solved()
                        .apply_moves(invert_moves(di))
                        .compose(eo_cube)
                        .apply_moves(dn)
                    )
                    _register_dr(
                        eo_ax,
                        dr_ax,
                        int(eo_htm),
                        int(dsol["htm"]),
                        eo_step,
                        dsol["niss_notation"],
                        n2,
                        i2,
                        dr_cube,
                        eo_is_niss or dsol["side"] == "niss",
                        False,
                    )
                if use_long_dr_short_htr and (max_drs is not None or dr_res["solutions"]):
                    min_extra_dr_d = dr_res["optimal_htm"] + dr_extra_moves + 1
                    max_dr_d = min(8, max_dr_total_htm - int(eo_htm))
                    if max_dr_d >= min_extra_dr_d:
                        rot = _EO_DR_ROTATIONS[(eo_ax, dr_ax)]
                        fmap = _EO_DR_FACE_MAPS[(eo_ax, dr_ax)]
                        rc = eo_cube.conjugate(rot)
                        for side_name, rbase in (("normal", rc), ("inverse", rc.inverse())):
                            cn, en = _eo_dr_coords(rbase, comb_to_idx)
                            d0 = _eo_to_dr_distance_canonical(cn, en, co_adj, ecomb_adj, dr_dist)
                            for td in range(max(d0, min_extra_dr_d), max_dr_d + 1):
                                for seq in _search_eo_to_dr_canonical(
                                    cn, en, td, 8, co_adj, ecomb_adj, dr_dist
                                ):
                                    mv_seq = [
                                        Move(fmap[_EO_FB_MOVES[i].face], _EO_FB_MOVES[i].power)
                                        for i in seq
                                    ]
                                    ms = format_moves(mv_seq)
                                    dn, di = (mv_seq, []) if side_name == "normal" else ([], mv_seq)
                                    n2 = n1 + dn
                                    i2 = i1 + di
                                    dr_cube = (
                                        CubieCube.solved()
                                        .apply_moves(invert_moves(di))
                                        .compose(eo_cube)
                                        .apply_moves(dn)
                                    )
                                    niss_s = ms if side_name == "normal" else f"({ms})"
                                    _register_dr(
                                        eo_ax,
                                        dr_ax,
                                        int(eo_htm),
                                        td,
                                        eo_step,
                                        niss_s,
                                        n2,
                                        i2,
                                        dr_cube,
                                        eo_is_niss,
                                        True,
                                    )

    _run_stage2(apply_target_cap=True)
    if not all_drs_map and max_drs is None:
        _run_stage2(apply_target_cap=False)

    merged_dr: dict[
        tuple[str, tuple[int, ...], tuple[int, ...], tuple[int, ...], tuple[int, ...]],
        _DrItem,
    ] = {}
    if max_drs is None and max_niss_drs is None and (not use_long_dr_short_htr or max_short_htr_drs is None):
        merged_dr = dict(all_drs_map)
    elif max_drs is None and max_niss_drs == 0 and (not use_long_dr_short_htr or max_short_htr_drs is None):
        merged_dr = dict(dr_std_map)
        if use_long_dr_short_htr:
            for k, item in dr_short_htr_map.items():
                if k not in merged_dr or item[0] < merged_dr[k][0]:
                    merged_dr[k] = item
    else:
        std_items = sorted(dr_std_map.values(), key=lambda x: (x[0], x[2], x[1]))
        if max_drs is not None:
            std_items = std_items[:max_drs]
        for item in std_items:
            dc = item[11]
            k = (item[4], dc.cp, dc.co, dc.ep, dc.eo)
            merged_dr[k] = item
        if include_niss_drs:
            niss_items = sorted(dr_niss_map.values(), key=lambda x: (x[0], x[2], x[1]))
            if max_niss_drs is not None:
                niss_items = niss_items[:max_niss_drs]
            for item in niss_items:
                dc = item[11]
                k = (item[4], dc.cp, dc.co, dc.ep, dc.eo)
                if k not in merged_dr or item[0] < merged_dr[k][0]:
                    merged_dr[k] = item
        if use_long_dr_short_htr:
            short_items = sorted(dr_short_htr_map.values(), key=lambda x: (x[0], x[2], x[1]))
            if max_short_htr_drs is not None:
                short_items = short_items[:max_short_htr_drs]
            for item in short_items:
                dc = item[11]
                k = (item[4], dc.cp, dc.co, dc.ep, dc.eo)
                if k not in merged_dr or item[0] < merged_dr[k][0]:
                    merged_dr[k] = item

    dr_candidates = sorted(merged_dr.values(), key=lambda item: (item[0], item[2], item[1]))
    ranked_all_drs = sorted(all_drs_map.values(), key=lambda item: (item[0], item[2], item[1]))

    # Stage 3: DR -> HTR (standard, NISS, DR-breaking triggers) -> Finish / Leave-Slice
    best: dict | None = None
    best_key: tuple[int, int] | None = None
    htrs_checked = 0
    top_candidates: list[dict] = []
    seen_top_linear: set[str] = set()
    seen_htr_finish: dict[
        tuple[tuple[int, ...], tuple[int, ...]],
        tuple[int, int, dict | None],
    ] = {}
    seen_htr_ls: dict[
        tuple[tuple[int, ...], tuple[int, ...], str, int],
        tuple[int, list[Move] | None],
    ] = {}

    def _record_candidate(cand: dict, cand_key: tuple[int, int]) -> None:
        nonlocal best, best_key
        if best_key is None or cand_key < best_key:
            best_key = cand_key
            best = cand
        lin = cand["linear_moves"]
        if (
            allow_end_slice_check
            and lin not in seen_top_linear
            and (best_key is None or cand_key[0] <= best_key[0] + 2)
        ):
            seen_top_linear.add(lin)
            top_candidates.append(cand)
            top_candidates.sort(key=lambda item: (item["htm"], item["raw_htm"]))
            if len(top_candidates) > 8:
                del top_candidates[8:]

    # Stage 3.0: Direct exact bounded DR finish (finds long HTR + short finish on N, I, and 1-QT NISS)
    use_long_htr_short_fin = allow_long_htr_short_finish and htr_extra_moves > 0

    def _try_direct_dr_finish(
        eo_ax: str,
        dr_ax: str,
        eo_htm: int,
        dr_htm: int,
        eo_step: str,
        dr_step: str,
        case_label: str,
        start_cube: CubieCube,
        fm: list[Move],
        mode: str,
        pref_mv: Move | None = None,
    ) -> None:
        cur = start_cube
        split_k = len(fm)
        if is_htr(cur):
            split_k = 0
        else:
            for idx, mv in enumerate(fm, start=1):
                cur = cur.apply_move(mv)
                if is_htr(cur):
                    split_k = idx
                    break
        htr_seq = fm[:split_k]
        fin_seq = fm[split_k:]
        has_qt_finish = any(not m.is_half_turn for m in fin_seq)
        if not allow_htr_breaking_finish and has_qt_finish:
            return
        htr_str = format_moves(htr_seq)
        fin_str = format_moves(fin_seq)
        if mode == "normal":
            htr_step = htr_str
            fin_step = fin_str
            htr_htm = len(htr_seq)
        elif mode == "inverse":
            htr_step = f"({htr_str})" if htr_str else ""
            fin_step = f"({fin_str})" if fin_str else ""
            htr_htm = len(htr_seq)
        elif mode == "niss_norm_pref":
            assert pref_mv is not None
            htr_step = f"{pref_mv} ({htr_str})" if htr_str else str(pref_mv)
            fin_step = f"({fin_str})" if fin_str else ""
            htr_htm = 1 + len(htr_seq)
        else:
            assert pref_mv is not None
            htr_step = f"({pref_mv}) {htr_str}" if htr_str else f"({pref_mv})"
            fin_step = fin_str
            htr_htm = 1 + len(htr_seq)

        lines: list[str] = []
        if eo_step:
            lines.append(f"{eo_step} // EO ({eo_ax})")
        if dr_step:
            lines.append(f"{dr_step} // DR ({dr_ax}, {case_label})")
        if htr_step:
            lines.append(f"{htr_step} // HTR")
        if fin_step:
            fin_tag = "Finish (HTR-breaking)" if has_qt_finish else "Finish"
            lines.append(f"{fin_step} // {fin_tag}")
        full_niss = "\n".join(lines)
        sol, final_cube, _ = evaluate_niss(scramble_moves, full_niss)
        if not final_cube.is_solved():
            return
        cand_key = (int(sol.canceled_htm), int(sol.raw_htm))
        _record_candidate(
            {
                "htm": int(sol.canceled_htm),
                "raw_htm": int(sol.raw_htm),
                "cancellations": int(sol.cancellations),
                "niss": full_niss,
                "linear_moves": format_moves(sol.linear_moves),
                "eo_axis": eo_ax,
                "dr_axis": dr_ax,
                "htr_case": case_label,
                "eo_htm": eo_htm,
                "dr_htm": dr_htm,
                "htr_htm": htr_htm,
                "finish_htm": len(fin_seq),
                "phases": [
                    {"name": "EO", "axis": eo_ax, "htm": eo_htm, "sequence": eo_step},
                    {
                        "name": "DR",
                        "axis": dr_ax,
                        "htm": dr_htm,
                        "case": case_label,
                        "sequence": dr_step,
                    },
                    {"name": "HTR", "htm": htr_htm, "sequence": htr_step},
                    {"name": "Finish", "htm": len(fin_seq), "sequence": fin_step},
                ],
                "slice_optimization": [],
                "eos_checked": len(eo_ranked),
                "niss_eos_checked": len(niss_eo_ranked),
                "drs_checked": len(dr_candidates),
            },
            cand_key,
        )

    # Stage 2.5: Uncapped exact coordinate-based branch-and-bound direct DR finish (N, I, 1-QT NISS)
    if use_long_htr_short_fin:
        # Pass A: normal & inverse up to bound 10
        for (
            fin_score,
            eff_moves,
            _htr_score,
            eo_ax,
            dr_ax,
            eo_htm,
            dr_htm,
            eo_step,
            dr_step,
            _n2,
            _i2,
            dr_cube,
            _hd,
            ci0,
            ui0,
            ei0,
        ) in ranked_all_drs:
            if best_key is not None and fin_score >= best_key[0]:
                break
            fin_bound = min(10, best_key[0] - eff_moves) if best_key is not None else 10
            if fin_bound < 0:
                continue
            case_label: str | None = None
            for mode_name, bci, bui, bei, base_c in (
                ("normal", ci0, ui0, ei0, dr_cube),
                ("inverse", cp_inv_idx[ci0], ud_inv_idx[ui0], e_inv_idx[ei0], dr_cube.inverse()),
            ):
                fm = _solve_dr_finish_coords(bci, bui, bei, dr_ax, fin_bound)
                if fm is not None:
                    if case_label is None:
                        case_label = htr_case(dr_cube, axis=dr_ax)["label"]
                    _try_direct_dr_finish(
                        eo_ax,
                        dr_ax,
                        eo_htm,
                        dr_htm,
                        eo_step,
                        dr_step,
                        case_label,
                        base_c,
                        fm,
                        mode_name,
                    )
                    fin_bound = min(10, best_key[0] - eff_moves) if best_key is not None else 10
                    if fin_bound < 0:
                        break

        # Pass B: deeper bound 11 (N/I) and O(1)-filtered 1-QT NISS (bound <= 10)
        for (
            fin_score,
            eff_moves,
            _htr_score,
            eo_ax,
            dr_ax,
            eo_htm,
            dr_htm,
            eo_step,
            dr_step,
            _n2,
            _i2,
            dr_cube,
            _hd,
            ci0,
            ui0,
            ei0,
        ) in ranked_all_drs:
            if best_key is not None and fin_score >= best_key[0]:
                break
            case_label = None
            cii0 = cp_inv_idx[ci0]
            uii0 = ud_inv_idx[ui0]
            eii0 = e_inv_idx[ei0]
            fin_bound = min(11, best_key[0] - eff_moves) if best_key is not None else 11
            if fin_bound >= 10:
                for mode_name, bci, bui, bei, base_c in (
                    ("normal", ci0, ui0, ei0, dr_cube),
                    ("inverse", cii0, uii0, eii0, dr_cube.inverse()),
                ):
                    fm = _solve_dr_finish_coords(bci, bui, bei, dr_ax, fin_bound)
                    if fm is not None:
                        if case_label is None:
                            case_label = htr_case(dr_cube, axis=dr_ax)["label"]
                        _try_direct_dr_finish(
                            eo_ax,
                            dr_ax,
                            eo_htm,
                            dr_htm,
                            eo_step,
                            dr_step,
                            case_label,
                            base_c,
                            fm,
                            mode_name,
                        )
                        fin_bound = min(11, best_key[0] - eff_moves) if best_key is not None else 11
                        if fin_bound < 10:
                            break
            q_bound = min(10, best_key[0] - eff_moves - 1) if best_key is not None else 10
            if q_bound >= 0 and (best_key is None or fin_score < best_key[0]):
                fmap = _DR_AXIS_FACE_MAPS[dr_ax]
                for mode_name, bci, bui, bei in (
                    ("niss_norm_pref", ci0, ui0, ei0),
                    ("niss_inv_pref", cii0, uii0, eii0),
                ):
                    cr = cp_adj[bci]
                    ur = ud_adj[bui]
                    er = e_adj_f[bei]
                    for m in _DR_UD_QT_INDICES:
                        if q_bound < 0:
                            break
                        nci = cp_inv_idx[cr[m]]
                        nui = ud_inv_idx[ur[m]]
                        nei = e_inv_idx[er[m]]
                        fm = _solve_dr_finish_coords(nci, nui, nei, dr_ax, q_bound)
                        if fm is not None:
                            if case_label is None:
                                case_label = htr_case(dr_cube, axis=dr_ax)["label"]
                            mv_ud = _DR_UD_MOVES[m]
                            qt_mv = Move(fmap[mv_ud.face], mv_ud.power)
                            base_c = dr_cube if mode_name == "niss_norm_pref" else dr_cube.inverse()
                            other = base_c.apply_move(qt_mv).inverse()
                            _try_direct_dr_finish(
                                eo_ax,
                                dr_ax,
                                eo_htm,
                                dr_htm,
                                eo_step,
                                dr_step,
                                case_label,
                                other,
                                fm,
                                mode_name,
                                pref_mv=qt_mv,
                            )
                            q_bound = (
                                min(10, best_key[0] - eff_moves - 1)
                                if best_key is not None
                                else 10
                            )

    for (
        fin_score,
        eff_moves,
        _htr_score,
        eo_ax,
        dr_ax,
        eo_htm,
        dr_htm,
        eo_step,
        dr_step,
        n2,
        i2,
        dr_cube,
        _hd,
        _ci0,
        _ui0,
        _ei0,
    ) in dr_candidates:
        if max_drs is None and best_key is not None and fin_score >= best_key[0]:
            break
        case_label = htr_case(dr_cube, axis=dr_ax)["label"]
        if max_drs is None and best_key is not None:
            max_td = min(12, best_key[0] - eff_moves - 1)
        elif best_key is not None:
            max_td = min(12, best_key[0] - eff_moves)
        else:
            max_td = 14
        if max_td < 0:
            continue
        stage25_covered = (
            max_htrs_per_dr is None
            and use_long_htr_short_fin
            and best_key is not None
            and best_key[0] - eff_moves <= 11
        )
        htr_extra = 0 if (max_htrs_per_dr is None and use_long_htr_short_fin) else htr_extra_moves
        max_dr_fin = (
            (best_key[0] - eff_moves)
            if (max_htrs_per_dr is None and best_key is not None)
            else None
        )
        htr_res = find_optimal_htrs(
            dr_cube,
            axis=dr_ax,
            include_inverse=True,
            include_niss=True,
            max_solutions=max_htrs_per_dr,
            max_extra_moves=htr_extra,
            max_target_htm=max_td,
            include_standard=not stage25_covered,
            max_dr_finish=max_dr_fin,
        )
        htr_candidates = list(htr_res["solutions"])
        if allow_dr_breaking_htr:
            htr_candidates.extend(
                _find_dr_breaking_htrs(
                    dr_cube,
                    axis=dr_ax,
                    max_total_htm=min(8, max_td),
                    max_solutions=10**9 if max_htrs_per_dr is None else 6,
                )
            )
        if use_long_htr_short_fin and max_drs is not None:
            long_min = htr_res["optimal_htm"] + 2
            long_max = min(
                12,
                htr_res["optimal_htm"] + long_htr_extra_moves,
                best_key[0] - eff_moves - 1 if best_key is not None else 12,
            )
            if long_max >= long_min and (best_key is None or eff_moves + htr_res["optimal_htm"] <= best_key[0]):
                htr_candidates.extend(
                    _find_longer_htrs_with_short_finish(
                        dr_cube,
                        dr_ax,
                        long_min,
                        long_max,
                        max_fin_lb=short_finish_max_htm,
                        max_results=10,
                        node_budget=6000,
                    )
                )

        htrs_checked += len(htr_candidates)

        for hsol in htr_candidates:
            hn = parse_moves(hsol["normal_moves"]) if hsol["normal_moves"] else []
            hi = parse_moves(hsol["inverse_moves"]) if hsol["inverse_moves"] else []
            n3 = n2 + hn
            i3 = i2 + hi
            so_far = len(cancel_moves(n3)) + len(cancel_moves(i3))
            is_long_sf = bool(hsol.get("is_long_short_fin"))
            if is_long_sf:
                max_fin = (
                    min(short_finish_max_htm, best_key[0] - so_far)
                    if best_key is not None
                    else short_finish_max_htm
                )
            elif best_key is not None:
                max_fin = min(16, best_key[0] - so_far if max_htrs_per_dr is None else best_key[0] - so_far + 1)
            else:
                max_fin = 16
            if max_fin < 0:
                continue
            htr_cube = (
                CubieCube.solved()
                .apply_moves(invert_moves(hi))
                .compose(dr_cube)
                .apply_moves(hn)
            )
            dr_fin_cap = (
                (
                    min(short_finish_max_htm if is_long_sf else 7, best_key[0] - so_far)
                    if best_key is not None
                    else (short_finish_max_htm if is_long_sf else 7)
                )
                if allow_htr_breaking_finish
                else 0
            )
            # Fast O(1) lower-bound pre-filter: HTR is in DR on UD
            if (
                cp_dist[cp_to_idx[htr_cube.cp]] > max_fin
                or ud_dist[ud_to_idx[htr_cube.ep[:8]]] > max_fin
                or e_dist[
                    e_to_idx[
                        (
                            htr_cube.ep[8] - 8,
                            htr_cube.ep[9] - 8,
                            htr_cube.ep[10] - 8,
                            htr_cube.ep[11] - 8,
                        )
                    ]
                ]
                > max_fin
            ):
                fin = None
            else:
                hkey = (htr_cube.cp, htr_cube.ep)
                cached = seen_htr_finish.get(hkey)
                if cached is not None and cached[0] >= max_fin and cached[1] >= dr_fin_cap:
                    fin = cached[2]
                else:
                    fin = _solve_best_htr_finish(
                        htr_cube,
                        max_bound=max_fin,
                        allow_htr_breaking=allow_htr_breaking_finish,
                        max_dr_break_bound=dr_fin_cap,
                    )
                    seen_htr_finish[hkey] = (max_fin, dr_fin_cap, fin)
            if fin is not None:
                htr_step = hsol["niss_notation"]
                lines: list[str] = []
                if eo_step:
                    lines.append(f"{eo_step} // EO ({eo_ax})")
                if dr_step:
                    lines.append(f"{dr_step} // DR ({dr_ax}, {case_label})")
                if htr_step:
                    htr_tag = "HTR (DR-breaking)" if hsol.get("is_dr_breaking") else "HTR"
                    lines.append(f"{htr_step} // {htr_tag}")
                if fin["moves"]:
                    fin_tag = "Finish (HTR-breaking)" if fin.get("is_htr_breaking") else "Finish"
                    lines.append(f"{fin['moves']} // {fin_tag}")
                full_niss = "\n".join(lines)
                sol, final_cube, _ = evaluate_niss(scramble_moves, full_niss)
                if final_cube.is_solved():
                    cand_key = (int(sol.canceled_htm), int(sol.raw_htm))
                    _record_candidate(
                        {
                            "htm": int(sol.canceled_htm),
                            "raw_htm": int(sol.raw_htm),
                            "cancellations": int(sol.cancellations),
                            "niss": full_niss,
                            "linear_moves": format_moves(sol.linear_moves),
                            "eo_axis": eo_ax,
                            "dr_axis": dr_ax,
                            "htr_case": case_label,
                            "eo_htm": eo_htm,
                            "dr_htm": dr_htm,
                            "htr_htm": int(hsol["htm"]),
                            "finish_htm": int(fin["htm"]),
                            "phases": [
                                {"name": "EO", "axis": eo_ax, "htm": eo_htm, "sequence": eo_step},
                                {
                                    "name": "DR",
                                    "axis": dr_ax,
                                    "htm": dr_htm,
                                    "case": case_label,
                                    "sequence": dr_step,
                                },
                                {"name": "HTR", "htm": int(hsol["htm"]), "sequence": htr_step},
                                {"name": "Finish", "htm": int(fin["htm"]), "sequence": fin["moves"]},
                            ],
                            "slice_optimization": [],
                            "eos_checked": len(eo_ranked),
                            "niss_eos_checked": len(niss_eo_ranked),
                            "drs_checked": len(dr_candidates),
                        },
                        cand_key,
                    )

            # Stage 3A: NISS HTR -> Leave Slice + Centers (0, E2) -> Slice Insertions
            if (
                allow_leave_slice
                and not hsol.get("is_dr_breaking")
                and (max_drs is not None or hsol["side"] == "niss")
            ):
                ls_max_b = 6 if max_drs is None else (short_finish_max_htm if is_long_sf else 7)
                ls_cap = min(ls_max_b, best_key[0] - so_far + 2) if best_key is not None else ls_max_b
                if ls_cap >= 1:
                    hi_inv = invert_moves(hi)
                    for crot in (0, 2):
                        ls_key = (htr_cube.cp, htr_cube.ep, dr_ax, crot)
                        ls_cached = seen_htr_ls.get(ls_key)
                        if ls_cached is not None and ls_cached[0] >= ls_cap:
                            ls_moves = ls_cached[1]
                        else:
                            ls_moves = _solve_htr_leave_slice_ht(
                                htr_cube, axis=dr_ax, max_bound=ls_cap, center_rot=crot
                            )
                            seen_htr_ls[ls_key] = (ls_cap, ls_moves)
                        if ls_moves is None:
                            continue
                        dr_skel = cancel_moves(
                            hn + ls_moves + _y_rotate_moves_on_axis(hi_inv, dr_ax, crot)
                        )
                        if best_key is not None and eff_moves + len(dr_skel) > best_key[0] + 4:
                            continue
                        max_res = best_key[0] - eff_moves + 2 if best_key is not None else 18
                        ins = _insert_slices_for_center(
                            dr_cube,
                            dr_skel,
                            axis=dr_ax,
                            center_rot=crot,
                            max_slices=3,
                            max_result_htm=max_res,
                        )
                        if ins is None or ins["slice_count"] <= 0:
                            continue
                        ins_str = format_moves(ins["moves"])
                        lines_ls: list[str] = []
                        if eo_step:
                            lines_ls.append(f"{eo_step} // EO ({eo_ax})")
                        if dr_step:
                            lines_ls.append(f"{dr_step} // DR ({dr_ax}, {case_label})")
                        lines_ls.append(
                            f"{ins_str} // Leave Slice + Insertions ({ins['annotated']})"
                        )
                        full_niss_ls = "\n".join(lines_ls)
                        sol_ls, fc_ls, _ = evaluate_niss(scramble_moves, full_niss_ls)
                        if not fc_ls.is_solved():
                            continue
                        cand_key_ls = (int(sol_ls.canceled_htm), int(sol_ls.raw_htm))
                        _record_candidate(
                            {
                                "htm": int(sol_ls.canceled_htm),
                                "raw_htm": int(sol_ls.raw_htm),
                                "cancellations": int(sol_ls.cancellations),
                                "niss": full_niss_ls,
                                "linear_moves": format_moves(sol_ls.linear_moves),
                                "eo_axis": eo_ax,
                                "dr_axis": dr_ax,
                                "htr_case": case_label,
                                "eo_htm": eo_htm,
                                "dr_htm": dr_htm,
                                "htr_htm": int(hsol["htm"]),
                                "finish_htm": int(ins["htm"]),
                                "phases": [
                                    {"name": "EO", "axis": eo_ax, "htm": eo_htm, "sequence": eo_step},
                                    {
                                        "name": "DR",
                                        "axis": dr_ax,
                                        "htm": dr_htm,
                                        "case": case_label,
                                        "sequence": dr_step,
                                    },
                                    {"name": "HTR", "htm": int(hsol["htm"]), "sequence": hsol["niss_notation"]},
                                    {"name": "Finish", "htm": int(ins["htm"]), "sequence": ins["annotated"]},
                                ],
                                "slice_optimization": [],
                                "eos_checked": len(eo_ranked),
                                "niss_eos_checked": len(niss_eo_ranked),
                                "drs_checked": len(dr_candidates),
                            },
                            cand_key_ls,
                        )

    # Stage 3B: Direct DR -> Leave Slice (normal & inverse) + All 4 Center Offsets -> Slice Insertions
    if allow_leave_slice:
        ls_dr_pool = sorted(dr_candidates, key=lambda item: (item[0], item[1]))
        if max_drs is not None:
            ls_dr_pool = ls_dr_pool[:15]
        for (
            fin_score,
            eff_moves,
            _htr_score,
            eo_ax,
            dr_ax,
            eo_htm,
            dr_htm,
            eo_step,
            dr_step,
            _n2,
            _i2,
            dr_cube,
            _hd,
            _ci0,
            _ui0,
            _ei0,
        ) in ls_dr_pool:
            if max_drs is None and best_key is not None and fin_score >= best_key[0]:
                break
            if max_drs is None and best_key is not None:
                ls_bound = min(8, best_key[0] - eff_moves - 1)
            elif best_key is not None:
                ls_bound = min(9, best_key[0] - eff_moves)
            else:
                ls_bound = 9
            if ls_bound < 1:
                continue
            case_label = htr_case(dr_cube, axis=dr_ax)["label"]
            for side_is_inv, base_dr in ((False, dr_cube), (True, dr_cube.inverse())):
                for crot in (0, 1, 2, 3):
                    ls_moves = _solve_leave_slice_any_center(
                        base_dr, axis=dr_ax, max_bound=ls_bound, center_rot=crot
                    )
                    if ls_moves is None:
                        continue
                    max_res = best_key[0] - eff_moves + 2 if best_key is not None else 18
                    ins = _insert_slices_for_center(
                        base_dr,
                        ls_moves,
                        axis=dr_ax,
                        center_rot=crot,
                        max_slices=4,
                        max_result_htm=max_res,
                    )
                    if ins is None or ins["slice_count"] <= 0:
                        continue
                    ins_str = format_moves(ins["moves"])
                    ins_step = f"({ins_str})" if side_is_inv else ins_str
                    lines_dls: list[str] = []
                    if eo_step:
                        lines_dls.append(f"{eo_step} // EO ({eo_ax})")
                    if dr_step:
                        lines_dls.append(f"{dr_step} // DR ({dr_ax}, {case_label})")
                    lines_dls.append(
                        f"{ins_step} // Leave Slice + Insertions ({ins['annotated']})"
                    )
                    full_niss_dls = "\n".join(lines_dls)
                    sol_dls, fc_dls, _ = evaluate_niss(scramble_moves, full_niss_dls)
                    if not fc_dls.is_solved():
                        continue
                    cand_key_dls = (int(sol_dls.canceled_htm), int(sol_dls.raw_htm))
                    _record_candidate(
                        {
                            "htm": int(sol_dls.canceled_htm),
                            "raw_htm": int(sol_dls.raw_htm),
                            "cancellations": int(sol_dls.cancellations),
                            "niss": full_niss_dls,
                            "linear_moves": format_moves(sol_dls.linear_moves),
                            "eo_axis": eo_ax,
                            "dr_axis": dr_ax,
                            "htr_case": case_label,
                            "eo_htm": eo_htm,
                            "dr_htm": dr_htm,
                            "htr_htm": 0,
                            "finish_htm": int(ins["htm"]),
                            "phases": [
                                {"name": "EO", "axis": eo_ax, "htm": eo_htm, "sequence": eo_step},
                                {
                                    "name": "DR",
                                    "axis": dr_ax,
                                    "htm": dr_htm,
                                    "case": case_label,
                                    "sequence": dr_step,
                                },
                                {"name": "HTR", "htm": 0, "sequence": "Leave Slice"},
                                {"name": "Finish", "htm": int(ins["htm"]), "sequence": ins["annotated"]},
                            ],
                            "slice_optimization": [],
                            "eos_checked": len(eo_ranked),
                            "niss_eos_checked": len(niss_eo_ranked),
                            "drs_checked": len(dr_candidates),
                        },
                        cand_key_dls,
                    )

    if best is None:
        raise RuntimeError("FMCbot failed to find a valid solution.")

    best["htrs_checked"] = htrs_checked

    # Stage 4: End-of-solve slice insertion check on best and top competitive candidates
    if allow_end_slice_check:
        check_pool = [best] + [c for c in top_candidates if c["linear_moves"] != best["linear_moves"]]
        for cand in check_pool:
            opt = optimize_solution_with_slices(scramble_moves, cand["linear_moves"], max_slices=3)
            if opt["saved"] > 0 and opt["htm"] < best["htm"]:
                comment_lines = [f"// {line}" for line in cand["niss"].splitlines() if line.strip()]
                notes_text = "; ".join(opt["notes"])
                comment_lines.append(f"{opt['moves']} // Slice-optimized ({notes_text})")
                opt_niss = "\n".join(comment_lines)
                sol_opt, fc_opt, _ = evaluate_niss(scramble_moves, opt_niss)
                if fc_opt.is_solved() and int(sol_opt.canceled_htm) == opt["htm"]:
                    best = {
                        **cand,
                        "htm": int(sol_opt.canceled_htm),
                        "raw_htm": int(sol_opt.raw_htm),
                        "cancellations": int(sol_opt.cancellations),
                        "niss": opt_niss,
                        "linear_moves": format_moves(sol_opt.linear_moves),
                        "slice_optimization": list(opt["notes"]),
                        "htrs_checked": htrs_checked,
                    }

    return best


def find_optimal_drs_from_scramble(
    scramble: str | Sequence[Move],
    max_eos_per_axis_side: int = 2,
    max_solutions_per_axis: int = 3,
) -> dict:
    """Find the shortest full EO + DR combinations across all optimal EOs from a scramble."""
    scramble_moves = parse_moves(scramble) if isinstance(scramble, str) else list(scramble)
    s_cube = CubieCube.solved().apply_moves(scramble_moves)

    eos = find_optimal_eos(
        s_cube,
        axes=EO_AXES,
        include_inverse=True,
        max_solutions_per_axis_side=max_eos_per_axis_side,
    )

    candidates_by_axis: dict[str, list[tuple[tuple[int, int, int, str], dict]]] = {
        ax: [] for ax in DR_AXES
    }
    seen_by_axis: dict[str, set[tuple[str, str]]] = {ax: set() for ax in DR_AXES}

    for eo in eos:
        eo_ax = eo["axis"]
        eo_norm_moves = parse_moves(eo["moves"]) if (eo["side"] == "normal" and eo["moves"]) else []
        eo_inv_moves = parse_moves(eo["moves"]) if (eo["side"] == "inverse" and eo["moves"]) else []
        eo_cube = (
            CubieCube.solved()
            .apply_moves(invert_moves(eo_inv_moves))
            .compose(s_cube)
            .apply_moves(eo_norm_moves)
        )
        eo_niss = eo["niss_notation"]
        eo_htm = int(eo["htm"])

        for dr_ax in DR_AXES:
            if dr_ax == eo_ax:
                continue
            dr_res = find_optimal_drs(
                eo_cube,
                eo_axis=eo_ax,
                dr_axis=dr_ax,
                include_inverse=True,
                include_niss=False,
                max_solutions=2,
            )
            for dsol in dr_res["solutions"]:
                dr_niss = dsol["niss_notation"]
                dr_htm = int(dsol["htm"])
                dedup_key = (eo_niss, dr_niss)
                if dedup_key in seen_by_axis[dr_ax]:
                    continue
                seen_by_axis[dr_ax].add(dedup_key)

                combined_niss = " ".join(p for p in (eo_niss, dr_niss) if p)
                sol, dr_state, _ = evaluate_niss(scramble_moves, combined_niss)
                if not is_dr(dr_state, dr_ax):
                    continue

                total_htm = int(sol.canceled_htm)
                raw_htm = eo_htm + dr_htm
                cancellations = max(0, raw_htm - total_htm)
                case_label = htr_case(dr_state, axis=dr_ax)["label"]
                htr_dist = dr_to_htr_distance(dr_state, axis=dr_ax)

                suggestion = {
                    "eo_axis": eo_ax,
                    "dr_axis": dr_ax,
                    "eo_side": eo["side"],
                    "dr_side": dsol["side"],
                    "eo_htm": eo_htm,
                    "dr_htm": dr_htm,
                    "total_htm": total_htm,
                    "raw_htm": raw_htm,
                    "cancellations": cancellations,
                    "eo_niss": eo_niss,
                    "dr_niss": dr_niss,
                    "niss_notation": combined_niss,
                    "htr_case": case_label,
                    "dr_to_htr_htm": htr_dist,
                }
                candidates_by_axis[dr_ax].append(
                    ((total_htm, htr_dist, raw_htm, combined_niss), suggestion)
                )

    by_axis: dict[str, dict] = {}
    best_solutions: list[dict] = []
    for dr_ax in DR_AXES:
        ordered = sorted(candidates_by_axis[dr_ax], key=lambda item: item[0])
        top = [item[1] for item in ordered[:max_solutions_per_axis]]
        if not top:
            continue
        by_axis[dr_ax] = {
            "dr_axis": dr_ax,
            "optimal_htm": top[0]["total_htm"],
            "solutions": top,
        }
        best_solutions.extend(top)

    best_solutions.sort(
        key=lambda item: (
            item["total_htm"],
            item["dr_to_htr_htm"],
            item["dr_axis"],
            item["niss_notation"],
        )
    )

    return {
        "optimal_any_htm": min(info["optimal_htm"] for info in by_axis.values()) if by_axis else 0,
        "by_axis": by_axis,
        "best_solutions": best_solutions,
    }
