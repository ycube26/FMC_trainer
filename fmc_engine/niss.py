"""NISS (Normal-Inverse Scramble Switch) parser, evaluator, and step tracer."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Sequence

from .cube import CubieCube
from .moves import (
    Move,
    MoveParseError,
    cancel_moves,
    format_moves,
    invert_moves,
    parse_move,
    parse_moves,
)

Side = Literal["normal", "inverse"]


class NissParseError(ValueError):
    """Raised when a NISS annotation string has invalid syntax or moves."""


@dataclass(frozen=True)
class NissToken:
    """A single move token in a NISS skeleton, annotated with its active side."""

    move: Move
    side: Side
    line: int
    comment: str = ""


@dataclass(frozen=True)
class NissSolution:
    """Parsed NISS skeleton with separated normal/inverse parts and canceled linear form."""

    tokens: tuple[NissToken, ...]
    normal_moves: tuple[Move, ...]
    inverse_moves: tuple[Move, ...]
    raw_linear_moves: tuple[Move, ...]
    linear_moves: tuple[Move, ...]
    raw_htm: int
    canceled_htm: int
    step_htm: int
    cancellations: int
    is_wca_legal_length: bool

    def to_dict(self) -> dict:
        return {
            "tokens": [
                {
                    "move": str(t.move),
                    "side": t.side,
                    "line": t.line,
                    "comment": t.comment,
                }
                for t in self.tokens
            ],
            "normal_moves": format_moves(self.normal_moves),
            "inverse_moves": format_moves(self.inverse_moves),
            "raw_linear_moves": format_moves(self.raw_linear_moves),
            "linear_moves": format_moves(self.linear_moves),
            "raw_htm": self.raw_htm,
            "canceled_htm": self.canceled_htm,
            "step_htm": self.step_htm,
            "cancellations": self.cancellations,
            "is_wca_legal_length": self.is_wca_legal_length,
        }


def _strip_comment(line: str) -> tuple[str, str]:
    """Split a line into (code, comment) supporting '//' and '#' comments."""
    idx_slash = line.find("//")
    idx_hash = line.find("#")
    indices = [i for i in (idx_slash, idx_hash) if i != -1]
    if not indices:
        return line, ""
    cut = min(indices)
    marker_len = 2 if cut == idx_slash else 1
    return line[:cut], line[cut + marker_len :].strip()


def _tokenize_line(code: str, line_num: int) -> list[str]:
    """Split a line into '(', ')', and move tokens while validating spacing."""
    out: list[str] = []
    i = 0
    n = len(code)
    while i < n:
        ch = code[i]
        if ch.isspace():
            i += 1
        elif ch in ("(", ")"):
            out.append(ch)
            i += 1
        else:
            start = i
            while i < n and not code[i].isspace() and code[i] not in ("(", ")"):
                i += 1
            out.append(code[start:i])
    return out


def parse_niss(text: str) -> NissSolution:
    """Parse standard FMC NISS notation (supports multi-line input and comments).

    Moves outside parentheses are applied on the normal scramble side; moves
    inside parentheses ``(...)`` are applied on the inverse scramble side.
    """
    tokens: list[NissToken] = []
    normal_moves: list[Move] = []
    inverse_moves: list[Move] = []
    in_parens = False

    if text:
        for line_num, raw_line in enumerate(text.splitlines(), start=1):
            code, comment = _strip_comment(raw_line)
            for piece in _tokenize_line(code, line_num):
                if piece == "(":
                    if in_parens:
                        raise NissParseError(
                            f"Nested '(' is not allowed at line {line_num}."
                        )
                    in_parens = True
                elif piece == ")":
                    if not in_parens:
                        raise NissParseError(
                            f"Unmatched ')' at line {line_num}."
                        )
                    in_parens = False
                else:
                    try:
                        mv = parse_move(piece)
                    except MoveParseError as exc:
                        raise NissParseError(f"Line {line_num}: {exc}") from exc
                    side: Side = "inverse" if in_parens else "normal"
                    tokens.append(
                        NissToken(move=mv, side=side, line=line_num, comment=comment)
                    )
                    if side == "normal":
                        normal_moves.append(mv)
                    else:
                        inverse_moves.append(mv)

    if in_parens:
        raise NissParseError("Unclosed '(' in NISS notation.")

    raw_linear = normal_moves + invert_moves(inverse_moves)
    canceled_linear = cancel_moves(raw_linear)
    raw_htm = len(raw_linear)
    canceled_htm = len(canceled_linear)
    step_htm = len(cancel_moves(normal_moves)) + len(cancel_moves(inverse_moves))

    return NissSolution(
        tokens=tuple(tokens),
        normal_moves=tuple(normal_moves),
        inverse_moves=tuple(inverse_moves),
        raw_linear_moves=tuple(raw_linear),
        linear_moves=tuple(canceled_linear),
        raw_htm=raw_htm,
        canceled_htm=canceled_htm,
        step_htm=step_htm,
        cancellations=raw_htm - canceled_htm,
        is_wca_legal_length=canceled_htm <= 80,
    )


def evaluate_niss(
    scramble: str | Sequence[Move],
    niss_text: str,
) -> tuple[NissSolution, CubieCube, CubieCube]:
    """Evaluate a NISS skeleton against a scramble.

    Returns ``(parsed_solution, normal_state, inverse_state)`` where:
      - ``normal_state = I^-1 · S · N``
      - ``inverse_state = N^-1 · S^-1 · I`` (always equals ``normal_state.inverse()``)
    """
    scramble_moves = parse_moves(scramble) if isinstance(scramble, str) else list(scramble)
    sol = parse_niss(niss_text)

    s_cube = CubieCube.solved().apply_moves(scramble_moves)
    n_cube = CubieCube.solved().apply_moves(sol.normal_moves)
    i_cube = CubieCube.solved().apply_moves(sol.inverse_moves)

    normal_state = i_cube.inverse().compose(s_cube).compose(n_cube)
    inverse_state = n_cube.inverse().compose(s_cube.inverse()).compose(i_cube)
    return sol, normal_state, inverse_state


def trace_niss(scramble: str | Sequence[Move], niss_text: str) -> list[dict]:
    """Emit step-by-step snapshots (step 0 = initial scramble) for 3D UI scrubbing."""
    from .subgroups import dr_status, eo_status, is_htr

    scramble_moves = parse_moves(scramble) if isinstance(scramble, str) else list(scramble)
    inv_scramble_moves = invert_moves(scramble_moves)
    sol = parse_niss(niss_text)

    s_cube = CubieCube.solved().apply_moves(scramble_moves)
    s_inv_cube = s_cube.inverse()

    prefix_normal: list[Move] = []
    prefix_inverse: list[Move] = []
    n_cube = CubieCube.solved()
    i_cube = CubieCube.solved()

    def _snapshot(
        step_index: int,
        move_str: str | None,
        side: Side,
        line: int,
        comment: str,
    ) -> dict:
        normal_state = i_cube.inverse().compose(s_cube).compose(n_cube)
        inverse_state = n_cube.inverse().compose(s_inv_cube).compose(i_cube)
        normal_alg = invert_moves(prefix_inverse) + scramble_moves + prefix_normal
        inverse_alg = invert_moves(prefix_normal) + inv_scramble_moves + prefix_inverse
        eo = eo_status(normal_state)
        dr = dr_status(normal_state)
        normal_facelets = normal_state.to_facelets()
        inverse_facelets = inverse_state.to_facelets()
        return {
            "step_index": step_index,
            "move": move_str,
            "side": side,
            "line": line,
            "comment": comment,
            "normal_alg": format_moves(normal_alg),
            "inverse_alg": format_moves(inverse_alg),
            "normal_facelets": normal_facelets,
            "inverse_facelets": inverse_facelets,
            "active_facelets": normal_facelets if side == "normal" else inverse_facelets,
            "is_solved": normal_state.is_solved(),
            "eo_axes": eo["solved_axes"],
            "dr_axes": dr["solved_axes"],
            "is_htr": is_htr(normal_state),
            "skeleton_label": normal_state.skeleton_summary()["label"],
        }

    steps = [_snapshot(0, None, "normal", 0, "Initial scramble")]
    for idx, tok in enumerate(sol.tokens, start=1):
        if tok.side == "normal":
            prefix_normal.append(tok.move)
            n_cube = n_cube.apply_move(tok.move)
        else:
            prefix_inverse.append(tok.move)
            i_cube = i_cube.apply_move(tok.move)
        steps.append(_snapshot(idx, str(tok.move), tok.side, tok.line, tok.comment))
    return steps
