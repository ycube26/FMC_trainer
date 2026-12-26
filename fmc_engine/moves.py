"""Outer-face move algebra, parsing, inversion, cancellation, and metrics."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

FACES: tuple[str, ...] = ("U", "D", "R", "L", "F", "B")
OPPOSITE_FACE: dict[str, str] = {
    "U": "D",
    "D": "U",
    "R": "L",
    "L": "R",
    "F": "B",
    "B": "F",
}
FACE_AXIS: dict[str, str] = {
    "U": "UD",
    "D": "UD",
    "R": "RL",
    "L": "RL",
    "F": "FB",
    "B": "FB",
}
AXIS_FACES: dict[str, tuple[str, str]] = {
    "UD": ("U", "D"),
    "RL": ("R", "L"),
    "FB": ("F", "B"),
}


class MoveParseError(ValueError):
    """Raised when a move token cannot be parsed as a valid outer-face turn."""


@dataclass(frozen=True)
class Move:
    """An outer-face Rubik's Cube turn in standard WCA notation."""

    face: str
    power: int  # 1 = 90 deg CW, 2 = 180 deg, 3 = 90 deg CCW

    def __post_init__(self) -> None:
        if self.face not in FACES:
            raise ValueError(f"Invalid move face: {self.face!r}. Expected one of {FACES}.")
        if self.power not in (1, 2, 3):
            raise ValueError(f"Invalid move power: {self.power!r}. Expected 1, 2, or 3.")

    def __str__(self) -> str:
        if self.power == 1:
            return self.face
        if self.power == 2:
            return f"{self.face}2"
        return f"{self.face}'"

    def inverse(self) -> Move:
        return Move(self.face, (4 - self.power) % 4)

    @property
    def axis(self) -> str:
        return FACE_AXIS[self.face]

    @property
    def is_half_turn(self) -> bool:
        return self.power == 2

    @property
    def is_quarter_turn(self) -> bool:
        return self.power in (1, 3)

    @property
    def qtm(self) -> int:
        return 2 if self.power == 2 else 1


def parse_move(token: str) -> Move:
    """Parse a single outer-face move token such as 'R', 'R2', 'R\'', or 'R2\''."""
    cleaned = token.strip()
    if not cleaned:
        raise MoveParseError("Empty move token.")
    face = cleaned[0]
    suffix = cleaned[1:]
    if face not in FACES:
        raise MoveParseError(f"Invalid move token {token!r}: unknown face {face!r}.")
    if suffix == "":
        return Move(face, 1)
    if suffix in ("2", "2'"):
        return Move(face, 2)
    if suffix == "'":
        return Move(face, 3)
    raise MoveParseError(f"Invalid move token {token!r}: unrecognized suffix {suffix!r}.")


def parse_moves(text: str) -> list[Move]:
    """Parse a whitespace-separated sequence of outer-face moves."""
    if not text or not text.strip():
        return []
    return [parse_move(tok) for tok in text.split()]


def format_moves(moves: Sequence[Move]) -> str:
    """Format a sequence of moves as a space-separated WCA notation string."""
    return " ".join(str(m) for m in moves)


def invert_moves(moves: Sequence[Move]) -> list[Move]:
    """Return the inverse move sequence."""
    return [m.inverse() for m in reversed(moves)]


def cancel_moves(moves: Sequence[Move]) -> list[Move]:
    """Simplify a move sequence by canceling same-axis moves to a fixpoint.

    Opposite faces on the same axis commute (e.g., U D U' -> D), and combining
    adjacent faces can expose further cancellations (e.g., F R U U' R' F' -> []).
    """
    current = list(moves)
    while True:
        simplified: list[Move] = []
        i = 0
        n = len(current)
        while i < n:
            axis = current[i].axis
            f0, f1 = AXIS_FACES[axis]
            p0 = 0
            p1 = 0
            while i < n and current[i].axis == axis:
                mv = current[i]
                if mv.face == f0:
                    p0 = (p0 + mv.power) % 4
                else:
                    p1 = (p1 + mv.power) % 4
                i += 1
            if p0 != 0:
                simplified.append(Move(f0, p0))
            if p1 != 0:
                simplified.append(Move(f1, p1))
        if len(simplified) == len(current) and simplified == current:
            return simplified
        current = simplified


def count_htm(moves: Sequence[Move], canceled: bool = False) -> int:
    """Count moves in Half Turn Metric (HTM)."""
    seq = cancel_moves(moves) if canceled else moves
    return len(seq)


def count_qtm(moves: Sequence[Move], canceled: bool = False) -> int:
    """Count moves in Quarter Turn Metric (QTM)."""
    seq = cancel_moves(moves) if canceled else moves
    return sum(m.qtm for m in seq)


ALL_MOVES: tuple[Move, ...] = tuple(
    Move(face, power) for face in FACES for power in (1, 2, 3)
)
HALF_TURN_MOVES: tuple[Move, ...] = tuple(Move(face, 2) for face in FACES)
