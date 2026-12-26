"""Exact commutator and slice insertion finder for FMC skeletons."""

from __future__ import annotations

from functools import lru_cache
from typing import Callable, Sequence

from .cube import MOVE_CUBES, CubieCube
from .moves import (
    ALL_MOVES,
    HALF_TURN_MOVES,
    Move,
    cancel_moves,
    format_moves,
    invert_moves,
    parse_moves,
)
from .niss import parse_niss
from .solvers import (
    find_optimal_double_slice_insertions,
    find_optimal_slice_insertions,
)
from .subgroups import DR_AXES, is_dr, is_htr

_SOLVED_CP: tuple[int, ...] = tuple(range(8))
_SOLVED_CO: tuple[int, ...] = (0,) * 8
_SOLVED_EP: tuple[int, ...] = tuple(range(12))
_SOLVED_EO: tuple[int, ...] = (0,) * 12

_OPP_QT_PAIRS: tuple[tuple[Move, Move], ...] = (
    (Move("R", 1), Move("L", 3)),
    (Move("R", 3), Move("L", 1)),
    (Move("U", 1), Move("D", 3)),
    (Move("U", 3), Move("D", 1)),
    (Move("F", 1), Move("B", 3)),
    (Move("F", 3), Move("B", 1)),
)


def _is_pure_3c(cube: CubieCube) -> bool:
    if cube.ep != _SOLVED_EP or any(cube.eo):
        return False
    moved = [i for i in range(8) if cube.cp[i] != i or cube.co[i] != 0]
    return len(moved) == 3 and all(cube.cp[i] != i for i in moved)


def _is_pure_3e(cube: CubieCube) -> bool:
    if cube.cp != _SOLVED_CP or any(cube.co):
        return False
    moved = [i for i in range(12) if cube.ep[i] != i or cube.eo[i] != 0]
    return len(moved) == 3 and all(cube.ep[i] != i for i in moved)


def _is_pure_2e2e(cube: CubieCube) -> bool:
    if cube.cp != _SOLVED_CP or any(cube.co):
        return False
    moved = [i for i in range(12) if cube.ep[i] != i or cube.eo[i] != 0]
    return len(moved) == 4 and all(cube.ep[i] != i and cube.ep[cube.ep[i]] == i for i in moved)


def _find_nontrivial_cycles(perm: tuple[int, ...]) -> list[list[int]]:
    seen = [False] * len(perm)
    cycles: list[list[int]] = []
    for start in range(len(perm)):
        if seen[start] or perm[start] == start:
            continue
        cyc: list[int] = []
        cur = start
        while not seen[cur]:
            seen[cur] = True
            cyc.append(cur)
            cur = perm[cur]
        cycles.append(cyc)
    return cycles


@lru_cache(maxsize=1)
def _get_3c_table() -> dict[tuple[tuple[int, ...], tuple[int, ...]], tuple[tuple[Move, ...], ...]]:
    """Lazily build shortest corner 3-cycle commutator lookup table (all 1,008 states)."""
    table: dict[tuple[tuple[int, ...], tuple[int, ...]], list[tuple[Move, ...]]] = {}

    def _add(cube: CubieCube, seq: Sequence[Move]) -> bool:
        if not _is_pure_3c(cube):
            return False
        sc = tuple(cancel_moves(seq))
        key = (cube.cp, cube.co)
        existing = table.get(key)
        if existing is None or len(sc) < len(existing[0]):
            table[key] = [sc]
            return True
        if len(sc) == len(existing[0]) and len(existing) < 6 and sc not in existing:
            existing.append(sc)
        return False

    inserts_3: list[tuple[tuple[Move, Move, Move], CubieCube, CubieCube]] = []
    for x in ALL_MOVES:
        xi = x.inverse()
        mx, mxi = MOVE_CUBES[x], MOVE_CUBES[xi]
        for y in ALL_MOVES:
            if y.axis == x.axis:
                continue
            ca = mx.compose(MOVE_CUBES[y]).compose(mxi)
            inserts_3.append(((x, y, xi), ca, ca.inverse()))

    for seq_a, ca, cai in inserts_3:
        inv_a = tuple(invert_moves(seq_a))
        for b in ALL_MOVES:
            if b.face == seq_a[0].face or b.face == seq_a[1].face:
                continue
            bi = b.inverse()
            mb, mbi = MOVE_CUBES[b], MOVE_CUBES[bi]
            c1 = ca.compose(mb).compose(cai).compose(mbi)
            if _is_pure_3c(c1):
                _add(c1, seq_a + (b,) + inv_a + (bi,))
            c2 = mb.compose(ca).compose(mbi).compose(cai)
            if _is_pure_3c(c2):
                _add(c2, (b,) + seq_a + (bi,) + inv_a)

    # Expand via 1-move conjugates until all 1,008 pure 3c states are covered.
    frontier = list(table.keys())
    while len(table) < 1008 and frontier:
        nxt: list[tuple[tuple[int, ...], tuple[int, ...]]] = []
        for key in frontier:
            cube = CubieCube(cp=key[0], co=key[1], ep=_SOLVED_EP, eo=_SOLVED_EO)
            for seq in list(table[key])[:3]:
                for x in ALL_MOVES:
                    xi = x.inverse()
                    conj_c = MOVE_CUBES[x].compose(cube).compose(MOVE_CUBES[xi])
                    conj_s = tuple(cancel_moves((x,) + seq + (xi,)))
                    if len(conj_s) > 13:
                        continue
                    if _add(conj_c, conj_s):
                        nxt.append((conj_c.cp, conj_c.co))
        frontier = nxt

    return {k: tuple(v) for k, v in table.items()}


@lru_cache(maxsize=1)
def _get_3e_table() -> dict[tuple[tuple[int, ...], tuple[int, ...]], tuple[tuple[Move, ...], ...]]:
    """Lazily build shortest edge 3-cycle commutator lookup table (all 1,760 states)."""
    table: dict[tuple[tuple[int, ...], tuple[int, ...]], list[tuple[Move, ...]]] = {}

    def _add(cube: CubieCube, seq: Sequence[Move]) -> bool:
        if not _is_pure_3e(cube):
            return False
        sc = tuple(cancel_moves(seq))
        key = (cube.ep, cube.eo)
        existing = table.get(key)
        if existing is None or len(sc) < len(existing[0]):
            table[key] = [sc]
            return True
        if len(sc) == len(existing[0]) and len(existing) < 4 and sc not in existing:
            existing.append(sc)
        return False

    for a, b in _OPP_QT_PAIRS:
        ab = MOVE_CUBES[a].compose(MOVE_CUBES[b])
        abi = MOVE_CUBES[a.inverse()].compose(MOVE_CUBES[b.inverse()])
        for c1 in ALL_MOVES:
            if c1.axis == a.axis:
                continue
            m1 = ab.compose(MOVE_CUBES[c1]).compose(abi)
            for c2 in ALL_MOVES:
                if c2.axis == a.axis:
                    continue
                m2 = m1.compose(MOVE_CUBES[c2])
                if _is_pure_3e(m2):
                    _add(m2, (a, b, c1, a.inverse(), b.inverse(), c2))
                    s_rot = (c2, a, b, c1, a.inverse(), b.inverse())
                    c_rot = CubieCube.solved().apply_moves(s_rot)
                    if _is_pure_3e(c_rot):
                        _add(c_rot, s_rot)

    frontier = list(table.keys())
    while len(table) < 1760 and frontier:
        nxt: list[tuple[tuple[int, ...], tuple[int, ...]]] = []
        for key in frontier:
            cube = CubieCube(cp=_SOLVED_CP, co=_SOLVED_CO, ep=key[0], eo=key[1])
            for seq in list(table[key])[:2]:
                for x in ALL_MOVES:
                    xi = x.inverse()
                    conj_c = MOVE_CUBES[x].compose(cube).compose(MOVE_CUBES[xi])
                    conj_s = tuple(cancel_moves((x,) + seq + (xi,)))
                    if len(conj_s) > 14:
                        continue
                    if _add(conj_c, conj_s):
                        nxt.append((conj_c.ep, conj_c.eo))
        frontier = nxt

    return {k: tuple(v) for k, v in table.items()}


@lru_cache(maxsize=1)
def _get_2e2e_table() -> dict[tuple[tuple[int, ...], tuple[int, ...]], tuple[tuple[Move, ...], ...]]:
    """Lazily build shortest pure 2e2e algorithm table (6-move seeds + 1-2 move conjugates)."""
    table: dict[tuple[tuple[int, ...], tuple[int, ...]], list[tuple[Move, ...]]] = {}

    def _add(cube: CubieCube, seq: Sequence[Move]) -> bool:
        if not _is_pure_2e2e(cube):
            return False
        sc = tuple(cancel_moves(seq))
        if len(sc) > 10:
            return False
        key = (cube.ep, cube.eo)
        existing = table.get(key)
        if existing is None or len(sc) < len(existing[0]):
            table[key] = [sc]
            return True
        if len(sc) == len(existing[0]) and len(existing) < 4 and sc not in existing:
            existing.append(sc)
        return False

    # (h1 h2)^3 for orthogonal half turns (e.g., U2 R2 U2 R2 U2 R2)
    for h1 in HALF_TURN_MOVES:
        for h2 in HALF_TURN_MOVES:
            if h2.axis == h1.axis:
                continue
            seq = (h1, h2, h1, h2, h1, h2)
            _add(CubieCube.solved().apply_moves(seq), seq)

    # Slice-based 2e2e swaps: M2/E2/S2 conjugated by half turns (e.g., R2 L2 U2 R2 L2 U2)
    m2_pairs = (
        (Move("R", 2), Move("L", 2)),
        (Move("U", 2), Move("D", 2)),
        (Move("F", 2), Move("B", 2)),
    )
    for a, b in m2_pairs:
        for h in HALF_TURN_MOVES:
            if h.axis == a.axis:
                continue
            seq = (a, b, h, a, b, h)
            _add(CubieCube.solved().apply_moves(seq), seq)

    frontier = list(table.keys())
    for _depth in range(2):
        nxt: list[tuple[tuple[int, ...], tuple[int, ...]]] = []
        for key in frontier:
            cube = CubieCube(cp=_SOLVED_CP, co=_SOLVED_CO, ep=key[0], eo=key[1])
            for seq in list(table[key])[:2]:
                for x in ALL_MOVES:
                    xi = x.inverse()
                    conj_c = MOVE_CUBES[x].compose(cube).compose(MOVE_CUBES[xi])
                    conj_s = tuple(cancel_moves((x,) + seq + (xi,)))
                    if len(conj_s) > 10:
                        continue
                    if _add(conj_c, conj_s):
                        nxt.append((conj_c.ep, conj_c.eo))
        frontier = nxt

    return {k: tuple(v) for k, v in table.items()}


def _conjugated_remainders(remainder: CubieCube, skel_moves: list[Move]) -> list[CubieCube]:
    """Compute E_0..E_L where inserting A at index i gives remainder E_i.compose(A)."""
    length = len(skel_moves)
    states: list[CubieCube] = [remainder] * (length + 1)
    cur = remainder
    for i in range(length - 1, -1, -1):
        mv = skel_moves[i]
        cur = MOVE_CUBES[mv].compose(cur).compose(MOVE_CUBES[mv.inverse()])
        states[i] = cur
    return states


def _annotate_step(skel_moves: list[Move], index: int, marker: str = "[@1]") -> str:
    parts = [str(m) for m in skel_moves[:index]] + [marker] + [str(m) for m in skel_moves[index:]]
    return " ".join(parts)


def _search_single_insertion(
    skel_moves: list[Move],
    remainder: CubieCube,
    table: dict[tuple[tuple[int, ...], tuple[int, ...]], tuple[tuple[Move, ...], ...]],
    key_fn: Callable[[CubieCube], tuple[tuple[int, ...], tuple[int, ...]]],
    ins_type: str,
    max_candidates: int = 24,
) -> list[dict]:
    """Find best single insertions from ``table`` across all positions in ``skel_moves``."""
    skel_htm = len(skel_moves)
    e_states = _conjugated_remainders(remainder, skel_moves)
    candidates: list[dict] = []
    seen_moves: set[str] = set()

    for idx, e_cube in enumerate(e_states):
        target_key = key_fn(e_cube.inverse())
        algs = table.get(target_key)
        if not algs:
            continue
        prefix = skel_moves[:idx]
        suffix = skel_moves[idx:]
        for alg in algs:
            combined = cancel_moves(prefix + list(alg) + suffix)
            moves_str = format_moves(combined)
            if moves_str in seen_moves:
                continue
            seen_moves.add(moves_str)
            htm = len(combined)
            alg_htm = len(alg)
            cancellations = skel_htm + alg_htm - htm
            candidates.append(
                {
                    "htm": htm,
                    "delta": htm - skel_htm,
                    "cancellations": cancellations,
                    "moves_list": combined,
                    "moves": moves_str,
                    "annotated": _annotate_step(skel_moves, idx, f"[{ins_type}]"),
                    "insertions": [
                        {
                            "index": idx,
                            "type": ins_type,
                            "alg": format_moves(alg),
                            "alg_htm": alg_htm,
                            "cancellations": cancellations,
                            "step_annotated": _annotate_step(skel_moves, idx, f"[{ins_type}]"),
                        }
                    ],
                }
            )

    candidates.sort(key=lambda item: (item["htm"], -item["cancellations"], item["moves"]))
    return candidates[:max_candidates]


def _extract_3c_reductions(e_cube: CubieCube) -> list[tuple[tuple[int, ...], tuple[int, ...]]]:
    """Generate pure 3c keys (cp, co) that reduce 5c, 2c2c, or 2t remainders to a single 3c."""
    if e_cube.ep != _SOLVED_EP or any(e_cube.eo):
        return []
    cycles = _find_nontrivial_cycles(e_cube.cp)
    twisted = [i for i in range(8) if e_cube.cp[i] == i and e_cube.co[i] != 0]
    keys: list[tuple[tuple[int, ...], tuple[int, ...]]] = []
    seen: set[tuple[tuple[int, ...], tuple[int, ...]]] = set()

    def _push(u: int, v: int, w: int, co_u: int, co_v: int) -> None:
        cp = list(range(8))
        cp[u] = v
        cp[v] = w
        cp[w] = u
        co = [0] * 8
        co[u] = co_u % 3
        co[v] = co_v % 3
        co[w] = (-(co_u + co_v)) % 3
        key = (tuple(cp), tuple(co))
        if key not in seen:
            seen.add(key)
            keys.append(key)

    def _target_for_slot(slot: int) -> int:
        return e_cube.cp.index(slot)

    # 5c -> 3c (solve 2 consecutive corners u, v in the 5-cycle)
    if len(cycles) == 1 and len(cycles[0]) == 5 and not twisted:
        cyc = cycles[0]
        for u in cyc:
            v = _target_for_slot(u)
            w = _target_for_slot(v)
            _push(u, v, w, -e_cube.co[v], -e_cube.co[w])
        return keys

    # 2c2c -> 3c (solve one swapped pair + break into the other pair)
    if len(cycles) == 2 and len(cycles[0]) == 2 and len(cycles[1]) == 2 and not twisted:
        (a, b), (c, d) = cycles[0], cycles[1]
        for u, v, w in ((a, b, c), (b, a, c), (c, d, a), (d, c, a)):
            co_u = (-e_cube.co[v]) % 3
            for co_v in (0, 1, 2):
                _push(u, v, w, co_u, co_v)
        return keys

    # 2t -> 3c (cycle the two twisted corners with any solved corner)
    if not cycles and len(twisted) == 2:
        u, v = twisted
        solved_slots = [i for i in range(8) if i not in twisted]
        for w in solved_slots:
            _push(u, v, w, -e_cube.co[v], 0)
            _push(v, u, w, -e_cube.co[u], 0)
        return keys

    return keys


def _extract_3e_reductions(e_cube: CubieCube) -> list[tuple[tuple[int, ...], tuple[int, ...]]]:
    """Generate pure 3e keys (ep, eo) that reduce 5e, 2e2e, or 2f remainders to a single 3e."""
    if e_cube.cp != _SOLVED_CP or any(e_cube.co):
        return []
    cycles = _find_nontrivial_cycles(e_cube.ep)
    flipped = [i for i in range(12) if e_cube.ep[i] == i and e_cube.eo[i] != 0]
    keys: list[tuple[tuple[int, ...], tuple[int, ...]]] = []
    seen: set[tuple[tuple[int, ...], tuple[int, ...]]] = set()

    def _push(u: int, v: int, w: int, eo_u: int, eo_v: int) -> None:
        ep = list(range(12))
        ep[u] = v
        ep[v] = w
        ep[w] = u
        eo = [0] * 12
        eo[u] = eo_u & 1
        eo[v] = eo_v & 1
        eo[w] = (eo_u ^ eo_v) & 1
        key = (tuple(ep), tuple(eo))
        if key not in seen:
            seen.add(key)
            keys.append(key)

    def _target_for_slot(slot: int) -> int:
        return e_cube.ep.index(slot)

    # 5e -> 3e
    if len(cycles) == 1 and len(cycles[0]) == 5 and not flipped:
        cyc = cycles[0]
        for u in cyc:
            v = _target_for_slot(u)
            w = _target_for_slot(v)
            _push(u, v, w, e_cube.eo[v], e_cube.eo[w])
        return keys

    # 2e2e -> 3e
    if len(cycles) == 2 and len(cycles[0]) == 2 and len(cycles[1]) == 2 and not flipped:
        (a, b), (c, d) = cycles[0], cycles[1]
        for u, v, w in ((a, b, c), (b, a, c), (c, d, a), (d, c, a)):
            eo_u = e_cube.eo[v] & 1
            for eo_v in (0, 1):
                _push(u, v, w, eo_u, eo_v)
        return keys

    # 2f -> 3e
    if not cycles and len(flipped) == 2:
        u, v = flipped
        solved_slots = [i for i in range(12) if i not in flipped]
        for w in solved_slots:
            _push(u, v, w, e_cube.eo[v], 0)
            _push(v, u, w, e_cube.eo[u], 0)
        return keys

    return keys


def _search_two_stage_reduction(
    scramble_cube: CubieCube,
    skel_moves: list[Move],
    remainder: CubieCube,
    first_table: dict[tuple[tuple[int, ...], tuple[int, ...]], tuple[tuple[Move, ...], ...]],
    extract_fn: Callable[[CubieCube], list[tuple[tuple[int, ...], tuple[int, ...]]]],
    first_type: str,
    second_table: dict[tuple[tuple[int, ...], tuple[int, ...]], tuple[tuple[Move, ...], ...]],
    second_key_fn: Callable[[CubieCube], tuple[tuple[int, ...], tuple[int, ...]]],
    second_type: str,
    beam_width: int = 24,
) -> list[dict]:
    """Search two-insertion solutions by reducing step 1 into a pure step 2 cycle."""
    orig_htm = len(skel_moves)
    e_states = _conjugated_remainders(remainder, skel_moves)
    inter_candidates: list[tuple[int, int, int, tuple[Move, ...], list[Move], CubieCube]] = []
    seen_inter: set[tuple[Move, ...]] = set()

    for idx, e_cube in enumerate(e_states):
        red_keys = extract_fn(e_cube)
        if not red_keys:
            continue
        prefix = skel_moves[:idx]
        suffix = skel_moves[idx:]
        for rkey in red_keys:
            algs = first_table.get(rkey)
            if not algs:
                continue
            for alg in algs:
                inter_moves = cancel_moves(prefix + list(alg) + suffix)
                ikey = tuple(inter_moves)
                if ikey in seen_inter:
                    continue
                seen_inter.add(ikey)
                inter_rem = scramble_cube.apply_moves(inter_moves)
                alg_htm = len(alg)
                canc = orig_htm + alg_htm - len(inter_moves)
                inter_candidates.append((len(inter_moves), -canc, idx, alg, inter_moves, inter_rem))

    inter_candidates.sort(key=lambda item: (item[0], item[1]))
    results: list[dict] = []
    seen_final: set[str] = set()

    for _inter_htm, _neg_c, idx1, alg1, inter_moves, inter_rem in inter_candidates[:beam_width]:
        step2_hits = _search_single_insertion(
            inter_moves,
            inter_rem,
            second_table,
            second_key_fn,
            second_type,
            max_candidates=4,
        )
        alg1_htm = len(alg1)
        canc1 = orig_htm + alg1_htm - len(inter_moves)
        step1_ann = _annotate_step(skel_moves, idx1, f"[{first_type}]")
        for hit in step2_hits:
            moves_str = hit["moves"]
            if moves_str in seen_final:
                continue
            seen_final.add(moves_str)
            total_htm = hit["htm"]
            total_canc = canc1 + hit["cancellations"]
            ins1 = {
                "index": idx1,
                "type": first_type,
                "alg": format_moves(alg1),
                "alg_htm": alg1_htm,
                "cancellations": canc1,
                "step_annotated": step1_ann,
            }
            ins2 = hit["insertions"][0]
            results.append(
                {
                    "htm": total_htm,
                    "delta": total_htm - orig_htm,
                    "cancellations": total_canc,
                    "moves_list": hit["moves_list"],
                    "moves": moves_str,
                    "annotated": f"{step1_ann}  →  {ins2['step_annotated']}",
                    "insertions": [ins1, ins2],
                }
            )

    results.sort(key=lambda item: (item["htm"], -item["cancellations"], item["moves"]))
    return results


def _search_3c_3e_pair(
    scramble_cube: CubieCube,
    skel_moves: list[Move],
    remainder: CubieCube,
    first_is_corner: bool,
    beam_width: int = 16,
) -> list[dict]:
    """Search two-insertion solutions for a combined 3c + 3e remainder."""
    table_3c = _get_3c_table()
    table_3e = _get_3e_table()
    if first_is_corner:
        first_table, first_type = table_3c, "3c"
        second_table, second_type = table_3e, "3e"
        first_target = lambda e: (e.inverse().cp, e.inverse().co)
        second_key = lambda c: (c.ep, c.eo)
    else:
        first_table, first_type = table_3e, "3e"
        second_table, second_type = table_3c, "3c"
        first_target = lambda e: (e.inverse().ep, e.inverse().eo)
        second_key = lambda c: (c.cp, c.co)

    orig_htm = len(skel_moves)
    e_states = _conjugated_remainders(remainder, skel_moves)
    inter_candidates: list[tuple[int, int, int, tuple[Move, ...], list[Move], CubieCube]] = []
    seen_inter: set[tuple[Move, ...]] = set()

    for idx, e_cube in enumerate(e_states):
        algs = first_table.get(first_target(e_cube))
        if not algs:
            continue
        prefix = skel_moves[:idx]
        suffix = skel_moves[idx:]
        for alg in algs:
            inter_moves = cancel_moves(prefix + list(alg) + suffix)
            ikey = tuple(inter_moves)
            if ikey in seen_inter:
                continue
            seen_inter.add(ikey)
            inter_rem = scramble_cube.apply_moves(inter_moves)
            alg_htm = len(alg)
            canc = orig_htm + alg_htm - len(inter_moves)
            inter_candidates.append((len(inter_moves), -canc, idx, alg, inter_moves, inter_rem))

    inter_candidates.sort(key=lambda item: (item[0], item[1]))
    results: list[dict] = []
    seen_final: set[str] = set()

    for _inter_htm, _neg_c, idx1, alg1, inter_moves, inter_rem in inter_candidates[:beam_width]:
        step2_hits = _search_single_insertion(
            inter_moves,
            inter_rem,
            second_table,
            second_key,
            second_type,
            max_candidates=4,
        )
        alg1_htm = len(alg1)
        canc1 = orig_htm + alg1_htm - len(inter_moves)
        step1_ann = _annotate_step(skel_moves, idx1, f"[{first_type}]")
        for hit in step2_hits:
            moves_str = hit["moves"]
            if moves_str in seen_final:
                continue
            seen_final.add(moves_str)
            total_htm = hit["htm"]
            ins1 = {
                "index": idx1,
                "type": first_type,
                "alg": format_moves(alg1),
                "alg_htm": alg1_htm,
                "cancellations": canc1,
                "step_annotated": step1_ann,
            }
            ins2 = hit["insertions"][0]
            results.append(
                {
                    "htm": total_htm,
                    "delta": total_htm - orig_htm,
                    "cancellations": canc1 + hit["cancellations"],
                    "moves_list": hit["moves_list"],
                    "moves": moves_str,
                    "annotated": f"{step1_ann}  →  {ins2['step_annotated']}",
                    "insertions": [ins1, ins2],
                }
            )

    results.sort(key=lambda item: (item["htm"], -item["cancellations"], item["moves"]))
    return results


def _collect_slice_insertion_candidates(
    scramble_cube: CubieCube,
    skel_moves: list[Move],
    remainder: CubieCube,
    max_solutions: int,
) -> list[dict]:
    """Check DR single-slice and double-slice insertion solvers when applicable."""
    summary = remainder.skeleton_summary()
    if summary["unsolved_corners"] != 0:
        return []
    skel_htm = len(skel_moves)
    results: list[dict] = []

    for ax in DR_AXES:
        if not is_dr(scramble_cube, ax) or not all(
            m.axis == ax or m.is_half_turn for m in skel_moves
        ):
            continue
        single_best: int | None = None
        try:
            s_res = find_optimal_slice_insertions(
                scramble_cube, skel_moves, axis=ax, max_slices=4, max_solutions=max_solutions
            )
            single_best = s_res.get("optimal_htm")
            for item in s_res.get("solutions", []):
                m_list = parse_moves(item["moves"])
                results.append(
                    {
                        "htm": int(item["htm"]),
                        "delta": int(item["delta"]),
                        "cancellations": max(0, skel_htm + int(item["slice_count"]) - int(item["htm"])),
                        "moves_list": m_list,
                        "moves": item["moves"],
                        "annotated": item["annotated"],
                        "insertions": [
                            {
                                "index": 0,
                                "type": f"Slice ({ax})",
                                "alg": item["annotated"],
                                "alg_htm": int(item["slice_count"]),
                                "cancellations": max(
                                    0, skel_htm + int(item["slice_count"]) - int(item["htm"])
                                ),
                                "step_annotated": item["annotated"],
                            }
                        ],
                    }
                )
        except (ValueError, RuntimeError):
            pass

        if is_htr(remainder):
            try:
                d_res = find_optimal_double_slice_insertions(
                    scramble_cube, skel_moves, axis=ax, max_slices=5, max_solutions=max_solutions
                )
                d_best = d_res.get("optimal_htm")
                if d_best is not None and (single_best is None or d_best <= single_best):
                    for item in d_res.get("solutions", []):
                        m_list = parse_moves(item["moves"])
                        results.append(
                            {
                                "htm": int(item["htm"]),
                                "delta": int(item["delta"]),
                                "cancellations": max(
                                    0, skel_htm + int(item["slice_count"]) - int(item["htm"])
                                ),
                                "moves_list": m_list,
                                "moves": item["moves"],
                                "annotated": item["annotated"],
                                "insertions": [
                                    {
                                        "index": 0,
                                        "type": f"Double Slice ({ax})",
                                        "alg": item["annotated"],
                                        "alg_htm": int(item["slice_count"]),
                                        "cancellations": max(
                                            0,
                                            skel_htm + int(item["slice_count"]) - int(item["htm"]),
                                        ),
                                        "step_annotated": item["annotated"],
                                    }
                                ],
                            }
                        )
            except (ValueError, RuntimeError):
                pass

    return results


def find_optimal_insertions(
    scramble: str | Sequence[Move],
    skeleton: str,
    max_solutions: int = 5,
) -> dict:
    """Find optimal commutator and slice insertions for a scramble and skeleton (linear or NISS)."""
    if max_solutions < 1:
        raise ValueError("max_solutions must be at least 1.")

    scramble_moves = parse_moves(scramble) if isinstance(scramble, str) else list(scramble)
    scramble_str = format_moves(scramble_moves)
    parsed = parse_niss(skeleton)
    skel_moves = list(parsed.linear_moves)
    skel_str = format_moves(skel_moves)
    skel_htm = len(skel_moves)

    scramble_cube = CubieCube.solved().apply_moves(scramble_moves)
    remainder = scramble_cube.apply_moves(skel_moves)
    summary = remainder.skeleton_summary()
    label = summary["label"]

    if remainder.is_solved():
        return {
            "scramble": scramble_str,
            "skeleton": skel_str,
            "skeleton_htm": skel_htm,
            "remaining_label": "Solved",
            "is_already_solved": True,
            "supported": True,
            "message": "Skeleton already solves the cube — no insertions needed.",
            "optimal_htm": skel_htm,
            "optimal_delta": 0,
            "solutions": [],
        }

    c_cycles = _find_nontrivial_cycles(remainder.cp)
    e_cycles = _find_nontrivial_cycles(remainder.ep)
    twisted = [i for i in range(8) if remainder.cp[i] == i and remainder.co[i] != 0]
    flipped = [i for i in range(12) if remainder.ep[i] == i and remainder.eo[i] != 0]

    raw_candidates: list[dict] = []
    supported = True
    message = ""

    # Pure corner remainders (edges solved)
    if not e_cycles and not flipped:
        if len(c_cycles) == 1 and len(c_cycles[0]) == 3 and not twisted:
            raw_candidates.extend(
                _search_single_insertion(
                    skel_moves,
                    remainder,
                    _get_3c_table(),
                    lambda c: (c.cp, c.co),
                    "3c",
                )
            )
        elif (
            (len(c_cycles) == 1 and len(c_cycles[0]) == 5 and not twisted)
            or (
                len(c_cycles) == 2
                and len(c_cycles[0]) == 2
                and len(c_cycles[1]) == 2
                and not twisted
            )
            or (not c_cycles and len(twisted) == 2)
        ):
            table_3c = _get_3c_table()
            sub_label = "5c" if len(c_cycles) == 1 else ("2c2c" if len(c_cycles) == 2 else "2t")
            raw_candidates.extend(
                _search_two_stage_reduction(
                    scramble_cube,
                    skel_moves,
                    remainder,
                    table_3c,
                    _extract_3c_reductions,
                    f"3c ({sub_label}→3c)",
                    table_3c,
                    lambda c: (c.cp, c.co),
                    "3c",
                )
            )
        else:
            supported = False
            message = f"Corner remainder '{label}' is not yet supported (supports 3c, 5c, 2c2c, 2t)."

    # Pure edge remainders (corners solved)
    elif not c_cycles and not twisted:
        if len(e_cycles) == 1 and len(e_cycles[0]) == 3 and not flipped:
            raw_candidates.extend(
                _search_single_insertion(
                    skel_moves,
                    remainder,
                    _get_3e_table(),
                    lambda c: (c.ep, c.eo),
                    "3e",
                )
            )
        elif (
            len(e_cycles) == 2
            and len(e_cycles[0]) == 2
            and len(e_cycles[1]) == 2
            and not flipped
        ):
            raw_candidates.extend(
                _search_single_insertion(
                    skel_moves,
                    remainder,
                    _get_2e2e_table(),
                    lambda c: (c.ep, c.eo),
                    "2e2e",
                )
            )
            table_3e = _get_3e_table()
            raw_candidates.extend(
                _search_two_stage_reduction(
                    scramble_cube,
                    skel_moves,
                    remainder,
                    table_3e,
                    _extract_3e_reductions,
                    "3e (2e2e→3e)",
                    table_3e,
                    lambda c: (c.ep, c.eo),
                    "3e",
                )
            )
        elif (len(e_cycles) == 1 and len(e_cycles[0]) == 5 and not flipped) or (
            not e_cycles and len(flipped) == 2
        ):
            table_3e = _get_3e_table()
            sub_label = "5e" if len(e_cycles) == 1 else "2f"
            raw_candidates.extend(
                _search_two_stage_reduction(
                    scramble_cube,
                    skel_moves,
                    remainder,
                    table_3e,
                    _extract_3e_reductions,
                    f"3e ({sub_label}→3e)",
                    table_3e,
                    lambda c: (c.ep, c.eo),
                    "3e",
                )
            )
        else:
            supported = False
            message = f"Edge remainder '{label}' is not yet supported (supports 3e, 2e2e, 5e, 2f, or DR slices)."

        # Also check DR single-slice / double-slice insertions when applicable
        raw_candidates.extend(
            _collect_slice_insertion_candidates(scramble_cube, skel_moves, remainder, max_solutions)
        )
        if raw_candidates and not supported:
            supported = True
            message = ""

    # Combined 3c + 3e remainder
    elif (
        len(c_cycles) == 1
        and len(c_cycles[0]) == 3
        and not twisted
        and len(e_cycles) == 1
        and len(e_cycles[0]) == 3
        and not flipped
    ):
        raw_candidates.extend(
            _search_3c_3e_pair(scramble_cube, skel_moves, remainder, first_is_corner=True)
        )
        raw_candidates.extend(
            _search_3c_3e_pair(scramble_cube, skel_moves, remainder, first_is_corner=False)
        )
    else:
        supported = False
        message = (
            f"Remaining case '{label}' is not yet supported "
            "(supports 3c, 5c, 2c2c, 2t, 3e, 2e2e, 5e, 2f, 3c 3e, and DR slice insertions)."
        )

    # Strictly verify every candidate solves the scramble and deduplicate by final moves.
    verified: list[dict] = []
    seen_moves: set[str] = set()
    for cand in raw_candidates:
        moves_str = cand["moves"]
        if moves_str in seen_moves:
            continue
        if not scramble_cube.apply_moves(cand["moves_list"]).is_solved():
            continue
        seen_moves.add(moves_str)
        verified.append(
            {
                "htm": int(cand["htm"]),
                "delta": int(cand["delta"]),
                "cancellations": int(cand["cancellations"]),
                "moves": moves_str,
                "annotated": cand["annotated"],
                "insertions": cand["insertions"],
            }
        )

    verified.sort(key=lambda item: (item["htm"], -item["cancellations"], item["moves"]))
    solutions = verified[:max_solutions]

    if supported and not solutions:
        message = f"No insertion solution found for remaining case '{label}'."
    elif solutions:
        message = f"Found {len(solutions)} optimal insertion(s) for '{label}'."

    return {
        "scramble": scramble_str,
        "skeleton": skel_str,
        "skeleton_htm": skel_htm,
        "remaining_label": label,
        "is_already_solved": False,
        "supported": supported,
        "message": message,
        "optimal_htm": solutions[0]["htm"] if solutions else None,
        "optimal_delta": solutions[0]["delta"] if solutions else None,
        "solutions": solutions,
    }
