"""Exact cubie-level 3x3 cube representation, rotations, facelet export, and cycles."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Sequence

from .moves import FACES, Move, parse_moves

CORNER_NAMES: tuple[str, ...] = (
    "URF", "UFL", "ULB", "UBR", "DFR", "DLF", "DBL", "DRB",
)
EDGE_NAMES: tuple[str, ...] = (
    "UR", "UF", "UL", "UB", "DR", "DF", "DL", "DB", "FR", "FL", "BL", "BR",
)

# Facelets in Kociemba URFDLB order (U:0..8, R:9..17, F:18..26, D:27..35, L:36..44, B:45..53).
CORNER_FACELETS: tuple[tuple[int, int, int], ...] = (
    (8, 9, 20),    # URF: U8, R0, F2
    (6, 18, 38),   # UFL: U6, F0, L2
    (0, 36, 47),   # ULB: U0, L0, B2
    (2, 45, 11),   # UBR: U2, B0, R2
    (29, 26, 15),  # DFR: D2, F8, R6
    (27, 44, 24),  # DLF: D0, L8, F6
    (33, 53, 42),  # DBL: D6, B8, L6
    (35, 17, 51),  # DRB: D8, R8, B6
)
EDGE_FACELETS: tuple[tuple[int, int], ...] = (
    (5, 10),   # UR: U5, R1
    (7, 19),   # UF: U7, F1
    (3, 37),   # UL: U3, L1
    (1, 46),   # UB: U1, B1
    (32, 16),  # DR: D5, R7
    (28, 25),  # DF: D1, F7
    (30, 43),  # DL: D3, L7
    (34, 52),  # DB: D7, B7
    (23, 12),  # FR: F5, R3
    (21, 41),  # FL: F3, L5
    (50, 39),  # BL: B5, L3
    (48, 14),  # BR: B3, R5
)
CENTER_FACELETS: tuple[tuple[int, str], ...] = (
    (4, "U"),
    (13, "R"),
    (22, "F"),
    (31, "D"),
    (40, "L"),
    (49, "B"),
)

_SOLVED_CP: tuple[int, ...] = tuple(range(8))
_SOLVED_CO: tuple[int, ...] = (0,) * 8
_SOLVED_EP: tuple[int, ...] = tuple(range(12))
_SOLVED_EO: tuple[int, ...] = (0,) * 12

_FACE_VECTORS: dict[str, tuple[int, int, int]] = {
    "R": (1, 0, 0),
    "L": (-1, 0, 0),
    "U": (0, 1, 0),
    "D": (0, -1, 0),
    "F": (0, 0, 1),
    "B": (0, 0, -1),
}
_VECTOR_FACES: dict[tuple[int, int, int], str] = {v: k for k, v in _FACE_VECTORS.items()}

_CORNER_FACE_TUPLES: tuple[tuple[str, str, str], ...] = (
    ("U", "R", "F"),
    ("U", "F", "L"),
    ("U", "L", "B"),
    ("U", "B", "R"),
    ("D", "F", "R"),
    ("D", "L", "F"),
    ("D", "B", "L"),
    ("D", "R", "B"),
)
_EDGE_FACE_TUPLES: tuple[tuple[str, str], ...] = (
    ("U", "R"),
    ("U", "F"),
    ("U", "L"),
    ("U", "B"),
    ("D", "R"),
    ("D", "F"),
    ("D", "L"),
    ("D", "B"),
    ("F", "R"),
    ("F", "L"),
    ("B", "L"),
    ("B", "R"),
)

_ROTATION_MAPS: dict[str, Callable[[int, int, int], tuple[int, int, int]]] = {
    "U": lambda x, y, z: (-z, y, x),
    "D": lambda x, y, z: (z, y, -x),
    "R": lambda x, y, z: (x, z, -y),
    "L": lambda x, y, z: (x, -z, y),
    "F": lambda x, y, z: (y, -x, z),
    "B": lambda x, y, z: (-y, x, z),
}


def perm_parity(perm: Sequence[int]) -> int:
    """Return parity of a permutation (0 = even, 1 = odd)."""
    visited = [False] * len(perm)
    parity = 0
    for i in range(len(perm)):
        if visited[i]:
            continue
        length = 0
        j = i
        while not visited[j]:
            visited[j] = True
            j = perm[j]
            length += 1
        if length > 1:
            parity ^= (length - 1) & 1
    return parity


def _find_cycles(perm: Sequence[int]) -> list[list[int]]:
    """Return all disjoint cycles of length >= 2."""
    visited = [False] * len(perm)
    cycles: list[list[int]] = []
    for start in range(len(perm)):
        if visited[start] or perm[start] == start:
            visited[start] = True
            continue
        cycle: list[int] = []
        cur = start
        while not visited[cur]:
            visited[cur] = True
            cycle.append(cur)
            cur = perm[cur]
        if len(cycle) >= 2:
            cycles.append(cycle)
    return cycles


@dataclass(frozen=True)
class CubieCube:
    """Immutable 3x3 cube state in cubie coordinates.

    Composition convention: ``a.compose(b)`` applies ``a`` first, then ``b``.
    """

    cp: tuple[int, ...] = _SOLVED_CP
    co: tuple[int, ...] = _SOLVED_CO
    ep: tuple[int, ...] = _SOLVED_EP
    eo: tuple[int, ...] = _SOLVED_EO

    @classmethod
    def solved(cls) -> CubieCube:
        return cls()

    def compose(self, other: CubieCube) -> CubieCube:
        """Return the state obtained by applying ``self`` followed by ``other``."""
        cp = tuple(self.cp[other.cp[i]] for i in range(8))
        co = tuple((self.co[other.cp[i]] + other.co[i]) % 3 for i in range(8))
        ep = tuple(self.ep[other.ep[i]] for i in range(12))
        eo = tuple((self.eo[other.ep[i]] + other.eo[i]) % 2 for i in range(12))
        return CubieCube(cp, co, ep, eo)

    def inverse(self) -> CubieCube:
        """Return the inverse permutation/orientation state."""
        inv_cp = [0] * 8
        inv_co = [0] * 8
        for i in range(8):
            c = self.cp[i]
            inv_cp[c] = i
            inv_co[c] = (-self.co[i]) % 3
        inv_ep = [0] * 12
        inv_eo = [0] * 12
        for i in range(12):
            e = self.ep[i]
            inv_ep[e] = i
            inv_eo[e] = self.eo[i]
        return CubieCube(tuple(inv_cp), tuple(inv_co), tuple(inv_ep), tuple(inv_eo))

    def conjugate(self, rot: CubieCube) -> CubieCube:
        """Return ``rot^-1 · self · rot``."""
        return rot.inverse().compose(self).compose(rot)

    def apply_move(self, move: Move) -> CubieCube:
        return self.compose(MOVE_CUBES[move])

    def apply_moves(self, moves: str | Sequence[Move]) -> CubieCube:
        seq = parse_moves(moves) if isinstance(moves, str) else moves
        state = self
        for mv in seq:
            state = state.compose(MOVE_CUBES[mv])
        return state

    def is_solved(self) -> bool:
        return (
            self.cp == _SOLVED_CP
            and self.co == _SOLVED_CO
            and self.ep == _SOLVED_EP
            and self.eo == _SOLVED_EO
        )

    def is_valid(self) -> bool:
        """Check physical solvability invariants (bijections, sums, parity)."""
        if len(self.cp) != 8 or len(self.co) != 8 or len(self.ep) != 12 or len(self.eo) != 12:
            return False
        if set(self.cp) != set(range(8)) or set(self.ep) != set(range(12)):
            return False
        if any(o not in (0, 1, 2) for o in self.co) or any(o not in (0, 1) for o in self.eo):
            return False
        if sum(self.co) % 3 != 0:
            return False
        if sum(self.eo) % 2 != 0:
            return False
        return perm_parity(self.cp) == perm_parity(self.ep)

    def to_facelets(self) -> str:
        """Export a 54-character Kociemba URFDLB facelet string."""
        facelets = [""] * 54
        for idx, color in CENTER_FACELETS:
            facelets[idx] = color
        for slot in range(8):
            cubie = self.cp[slot]
            orient = self.co[slot]
            slot_idxs = CORNER_FACELETS[slot]
            cubie_colors = _CORNER_FACE_TUPLES[cubie]
            for k in range(3):
                facelets[slot_idxs[k]] = cubie_colors[(k - orient) % 3]
        for slot in range(12):
            cubie = self.ep[slot]
            orient = self.eo[slot]
            slot_idxs = EDGE_FACELETS[slot]
            cubie_colors = _EDGE_FACE_TUPLES[cubie]
            for k in range(2):
                facelets[slot_idxs[k]] = cubie_colors[(k - orient) % 2]
        return "".join(facelets)

    def to_dict(self) -> dict:
        return {
            "cp": list(self.cp),
            "co": list(self.co),
            "ep": list(self.ep),
            "eo": list(self.eo),
            "facelets": self.to_facelets(),
            "is_solved": self.is_solved(),
        }

    def skeleton_summary(self) -> dict:
        """Report remaining cycles, twisted corners, flipped edges, and FMC label."""
        c_cycles = _find_cycles(self.cp)
        e_cycles = _find_cycles(self.ep)
        twisted = [i for i in range(8) if self.cp[i] == i and self.co[i] != 0]
        flipped = [i for i in range(12) if self.ep[i] == i and self.eo[i] != 0]

        parts: list[str] = []
        if c_cycles:
            parts.append("".join(f"{len(cyc)}c" for cyc in sorted(c_cycles, key=len, reverse=True)))
        if twisted:
            parts.append(f"{len(twisted)}t")
        if e_cycles:
            parts.append("".join(f"{len(cyc)}e" for cyc in sorted(e_cycles, key=len, reverse=True)))
        if flipped:
            parts.append(f"{len(flipped)}f")

        label = " ".join(parts) if parts else "Solved"
        unsolved_corners = sum(1 for i in range(8) if self.cp[i] != i or self.co[i] != 0)
        unsolved_edges = sum(1 for i in range(12) if self.ep[i] != i or self.eo[i] != 0)
        return {
            "label": label,
            "unsolved_corners": unsolved_corners,
            "unsolved_edges": unsolved_edges,
            "corner_cycles": [[CORNER_NAMES[i] for i in cyc] for cyc in c_cycles],
            "edge_cycles": [[EDGE_NAMES[i] for i in cyc] for cyc in e_cycles],
            "twisted_corners": [CORNER_NAMES[i] for i in twisted],
            "flipped_edges": [EDGE_NAMES[i] for i in flipped],
        }


def _build_rotation_cube(rot_name: str) -> CubieCube:
    """Derive a whole-cube 90-degree rotation CubieCube from 3D geometry."""
    fn = _ROTATION_MAPS[rot_name]
    cp, co = [0] * 8, [0] * 8
    ep, eo = [0] * 12, [0] * 12
    for src, faces in enumerate(_CORNER_FACE_TUPLES):
        img = tuple(_VECTOR_FACES[fn(*_FACE_VECTORS[f])] for f in faces)
        img_set = set(img)
        for dst, dfaces in enumerate(_CORNER_FACE_TUPLES):
            if img_set == set(dfaces):
                cp[dst] = src
                co[dst] = dfaces.index(img[0])
                break
    for src, faces in enumerate(_EDGE_FACE_TUPLES):
        img = tuple(_VECTOR_FACES[fn(*_FACE_VECTORS[f])] for f in faces)
        img_set = set(img)
        for dst, dfaces in enumerate(_EDGE_FACE_TUPLES):
            if img_set == set(dfaces):
                ep[dst] = src
                eo[dst] = dfaces.index(img[0])
                break
    return CubieCube(tuple(cp), tuple(co), tuple(ep), tuple(eo))


# Basic 90-degree clockwise outer-face turns (exact 3D-derived tables).
_BASE_MOVES: dict[str, CubieCube] = {
    "U": CubieCube(
        cp=(3, 0, 1, 2, 4, 5, 6, 7),
        co=(0, 0, 0, 0, 0, 0, 0, 0),
        ep=(3, 0, 1, 2, 4, 5, 6, 7, 8, 9, 10, 11),
        eo=(0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0),
    ),
    "D": CubieCube(
        cp=(0, 1, 2, 3, 5, 6, 7, 4),
        co=(0, 0, 0, 0, 0, 0, 0, 0),
        ep=(0, 1, 2, 3, 5, 6, 7, 4, 8, 9, 10, 11),
        eo=(0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0),
    ),
    "R": CubieCube(
        cp=(4, 1, 2, 0, 7, 5, 6, 3),
        co=(2, 0, 0, 1, 1, 0, 0, 2),
        ep=(8, 1, 2, 3, 11, 5, 6, 7, 4, 9, 10, 0),
        eo=(0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0),
    ),
    "L": CubieCube(
        cp=(0, 2, 6, 3, 4, 1, 5, 7),
        co=(0, 1, 2, 0, 0, 2, 1, 0),
        ep=(0, 1, 10, 3, 4, 5, 9, 7, 8, 2, 6, 11),
        eo=(0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0),
    ),
    "F": CubieCube(
        cp=(1, 5, 2, 3, 0, 4, 6, 7),
        co=(1, 2, 0, 0, 2, 1, 0, 0),
        ep=(0, 9, 2, 3, 4, 8, 6, 7, 1, 5, 10, 11),
        eo=(0, 1, 0, 0, 0, 1, 0, 0, 1, 1, 0, 0),
    ),
    "B": CubieCube(
        cp=(0, 1, 3, 7, 4, 5, 2, 6),
        co=(0, 0, 1, 2, 0, 0, 2, 1),
        ep=(0, 1, 2, 11, 4, 5, 6, 10, 8, 9, 3, 7),
        eo=(0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 1, 1),
    ),
}

MOVE_CUBES: dict[Move, CubieCube] = {}
for _face in FACES:
    _m1 = _BASE_MOVES[_face]
    _m2 = _m1.compose(_m1)
    _m3 = _m2.compose(_m1)
    MOVE_CUBES[Move(_face, 1)] = _m1
    MOVE_CUBES[Move(_face, 2)] = _m2
    MOVE_CUBES[Move(_face, 3)] = _m3

# Whole-cube 90-degree rotations following standard WCA directions (x=R, y=U, z=F).
ROT_X: CubieCube = _build_rotation_cube("R")
ROT_Y: CubieCube = _build_rotation_cube("U")
ROT_Z: CubieCube = _build_rotation_cube("F")
