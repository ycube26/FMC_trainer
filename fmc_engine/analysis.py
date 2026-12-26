"""High-level JSON-serializable analysis API for the FMC web backend and CLI."""

from __future__ import annotations

from .cube import EDGE_FACELETS, EDGE_NAMES, CubieCube
from .moves import format_moves, parse_moves
from .niss import NissToken, evaluate_niss, parse_niss, trace_niss
from .solvers import (
    eo_distance,
    find_optimal_drs,
    find_optimal_drs_from_scramble,
    find_optimal_eos,
    find_optimal_htrs,
    htr_case,
    solve_fmcbot,
    solve_htr_finish,
)
from .subgroups import DR_AXES, EO_AXES, dr_status, eo_status, htr_status, is_htr

_EDGE_NAME_TO_FACELETS: dict[str, list[int]] = {
    EDGE_NAMES[i]: list(EDGE_FACELETS[i]) for i in range(12)
}


def _enrich_eo_facelets(eo: dict) -> dict:
    """Attach exact 0..53 facelet indices for misoriented edges on each axis."""
    for info in eo["axes"].values():
        indices: list[int] = []
        for edge_name in info["bad_edges"]:
            indices.extend(_EDGE_NAME_TO_FACELETS[edge_name])
        info["bad_edge_facelets"] = indices
    return eo


def analyze_position(
    scramble: str,
    niss_text: str = "",
    include_eo_suggestions: bool = True,
    include_htr_finish: bool = True,
    include_trace: bool = False,
) -> dict:
    """Analyze a scramble plus optional NISS skeleton and return JSON-safe results."""
    scramble_moves = parse_moves(scramble)
    scramble_cube = CubieCube.solved().apply_moves(scramble_moves)
    solution, normal_state, inverse_state = evaluate_niss(scramble_moves, niss_text)

    eo = _enrich_eo_facelets(eo_status(normal_state))
    inverse_eo = _enrich_eo_facelets(eo_status(inverse_state))
    dr = dr_status(normal_state)
    htr = htr_status(normal_state)
    htr_cases = {ax: htr_case(normal_state, axis=ax) for ax in dr["solved_axes"]}
    htr["cases"] = htr_cases
    htr["case_label"] = htr_cases[dr["solved_axes"][0]]["label"] if dr["solved_axes"] else None
    if include_htr_finish and htr["is_htr"]:
        finish = solve_htr_finish(normal_state)
        htr["optimal_finish"] = finish["moves"]
        htr["optimal_finish_htm"] = finish["htm"]

    payload: dict = {
        "scramble": format_moves(scramble_moves),
        "solution": solution.to_dict(),
        "normal_state": normal_state.to_dict(),
        "inverse_state": inverse_state.to_dict(),
        "is_solved": normal_state.is_solved(),
        "eo": eo,
        "inverse_eo": inverse_eo,
        "dr": dr,
        "htr": htr,
        "skeleton": normal_state.skeleton_summary(),
    }

    if include_eo_suggestions:
        payload["eo_suggestions"] = find_optimal_eos(scramble_cube)

    if include_trace:
        payload["trace"] = trace_niss(scramble_moves, niss_text)

    return payload


def _format_token_slice(tokens: list[NissToken]) -> str:
    """Format a slice of NissTokens into readable NISS notation."""
    if not tokens:
        return ""
    parts: list[str] = []
    i = 0
    n = len(tokens)
    while i < n:
        if tokens[i].side == "inverse":
            inv_group: list[str] = []
            while i < n and tokens[i].side == "inverse":
                inv_group.append(str(tokens[i].move))
                i += 1
            parts.append(f"({' '.join(inv_group)})")
        else:
            parts.append(str(tokens[i].move))
            i += 1
    return " ".join(parts)


# Typical FMC phase movecount averages used for lookahead setup credit.
_AVG_EO_HTM = 4.5  # 4-5 moves
_AVG_DR_HTM = 6.5  # 6-7 moves
_AVG_HTR_HTM = 7.5  # 7-8 moves
_AVG_FINISH_HTM = 6.5  # 6-7 moves
_AVG_DR_FINISH_HTM = _AVG_HTR_HTM + _AVG_FINISH_HTM  # 14.0 moves (entire DR -> solved)


def _score_phase_with_lookahead(
    diff: int,
    penalty_per_move: float,
    next_moves: int | None,
    next_avg: float,
    next_name: str,
    opt_htm: int,
    phase_moves: int,
    extra_lookaheads: tuple[tuple[int | None, float, str], ...] = (),
) -> tuple[int, str]:
    """Score a phase out of 10, offsetting extra moves when the next phase(s) beat average."""
    if diff <= 0:
        return 10, f"Optimal ({phase_moves} HTM)"
    base_pts = max(2, round(10 - penalty_per_move * diff))
    best_pts = base_pts
    best_label = ""
    candidates = ((next_moves, next_avg, next_name),) + extra_lookaheads
    for cand_moves, cand_avg, cand_name in candidates:
        if cand_moves is None:
            continue
        saved = max(0.0, cand_avg - cand_moves)
        eff_diff = max(0.0, diff - saved)
        cand_pts = min(10, max(2, round(10 - penalty_per_move * eff_diff)))
        if cand_pts > best_pts:
            best_pts = cand_pts
            best_label = f"{cand_moves}m {cand_name}"
    if best_pts > base_pts:
        return best_pts, f"+{diff} vs opt {opt_htm}, {best_label} (+{best_pts - base_pts})"
    return best_pts, f"+{diff} vs opt {opt_htm}"


def _compute_solve_score(
    eo_milestone: dict | None,
    dr_milestone: dict | None,
    htr_milestone: dict | None,
    finish_milestone: dict,
    analysis: dict,
    optimal_dr_suggestions: dict,
    fmcbot_data: dict | None,
) -> dict:
    """Compute a transparent 0-100 FMC solve score across 6 weighted categories."""
    is_solved = bool(finish_milestone["is_solved"])
    is_wca_legal = bool(finish_milestone["is_wca_legal_length"])
    linear_htm = int(finish_milestone["linear_htm"])
    cancellations = int(finish_milestone["cancellations"])
    ref_htm = int(fmcbot_data["htm"]) if fmcbot_data is not None else 22
    delta = linear_htm - ref_htm

    # 1. Movecount (50 pts)
    bonus = 0
    if not is_solved:
        mc_pts = 0
        mc_detail = "Unsolved"
    elif not is_wca_legal:
        mc_pts = 10
        mc_detail = f"{linear_htm} HTM (over 80)"
    else:
        if delta <= 0:
            mc_pts = 50
            if delta < 0:
                bonus = min(2, -delta)
        elif delta <= 4:
            mc_pts = round(50 - 2.0 * delta)
        elif delta <= 10:
            mc_pts = round(42 - 2.5 * (delta - 4))
        elif delta <= 20:
            mc_pts = round(27 - 1.5 * (delta - 10))
        else:
            mc_pts = max(5, round(12 - 0.5 * (delta - 20)))
        ref_label = "FMCbot" if fmcbot_data is not None else "22 HTM ref"
        if delta < 0:
            mc_detail = f"{linear_htm} vs {ref_htm} ({ref_label}, {delta})"
        elif delta == 0:
            mc_detail = f"{linear_htm} vs {ref_htm} ({ref_label}, tied)"
        else:
            mc_detail = f"{linear_htm} vs {ref_htm} ({ref_label}, +{delta})"

    # 2. Completion (10 pts)
    if is_solved and is_wca_legal:
        comp_pts = 10
        comp_detail = "Solved (WCA legal)"
    elif is_solved:
        comp_pts = 4
        comp_detail = "Solved (>80 HTM)"
    else:
        skel = analysis.get("skeleton", {})
        rem_pieces = int(skel.get("unsolved_corners", 0)) + int(skel.get("unsolved_edges", 0))
        if rem_pieces <= 4:
            comp_pts = 4
        elif rem_pieces <= 8:
            comp_pts = 2
        else:
            comp_pts = 0
        comp_detail = f"DNF ({finish_milestone['skeleton_label']})"

    # 3. EO (10 pts)
    if eo_milestone is not None:
        eo_moves = int(eo_milestone["phase_moves"])
        eo_opt = int(eo_milestone["optimal_axis_htm"])
        eo_diff = max(0, eo_moves - eo_opt)
        next_dr_moves = int(dr_milestone["phase_moves"]) if dr_milestone is not None else None
        eo_pts, eo_detail = _score_phase_with_lookahead(
            diff=eo_diff,
            penalty_per_move=2.0,
            next_moves=next_dr_moves,
            next_avg=_AVG_DR_HTM,
            next_name="DR",
            opt_htm=eo_opt,
            phase_moves=eo_moves,
        )
    elif is_solved:
        eo_pts = round(mc_pts / 50 * 10)
        eo_detail = "Direct solve"
    else:
        eo_pts = 0
        eo_detail = "Not reached"

    # 4. DR (10 pts)
    if dr_milestone is not None:
        dr_step = int(dr_milestone["step_index"])
        next_htr_moves = int(htr_milestone["phase_moves"]) if htr_milestone is not None else None
        if is_solved:
            fin_step = finish_milestone.get("step_index")
            if fin_step is not None:
                dr_finish_moves: int | None = min(
                    max(0, int(fin_step) - dr_step),
                    max(0, linear_htm - dr_step),
                )
            else:
                dr_finish_moves = max(0, linear_htm - dr_step)
        else:
            dr_finish_moves = None
        dr_extra = ((dr_finish_moves, _AVG_DR_FINISH_HTM, "DR finish"),)
        opt_eo_dr = dr_milestone.get("optimal_eo_to_dr_htm")
        if isinstance(opt_eo_dr, int):
            dr_moves = int(dr_milestone["phase_moves"])
            dr_diff = max(0, dr_moves - opt_eo_dr)
            dr_pts, dr_detail = _score_phase_with_lookahead(
                diff=dr_diff,
                penalty_per_move=2.0,
                next_moves=next_htr_moves,
                next_avg=_AVG_HTR_HTM,
                next_name="HTR",
                opt_htm=opt_eo_dr,
                phase_moves=dr_moves,
                extra_lookaheads=dr_extra,
            )
        else:
            opt_any_dr = optimal_dr_suggestions.get("optimal_any_htm")
            if isinstance(opt_any_dr, int):
                dr_diff = max(0, dr_step - opt_any_dr)
                dr_pts, dr_detail = _score_phase_with_lookahead(
                    diff=dr_diff,
                    penalty_per_move=2.0,
                    next_moves=next_htr_moves,
                    next_avg=_AVG_HTR_HTM,
                    next_name="HTR",
                    opt_htm=opt_any_dr,
                    phase_moves=dr_step,
                    extra_lookaheads=dr_extra,
                )
            else:
                dr_pts = 8
                dr_detail = f"Reached ({dr_milestone['phase_moves']} HTM)"
    elif is_solved:
        dr_pts = round(mc_pts / 50 * 10)
        dr_detail = "Direct solve"
    else:
        dr_pts = 0
        dr_detail = "Not reached"

    # 5. HTR (10 pts)
    if htr_milestone is not None:
        if dr_milestone is not None:
            htr_moves = int(htr_milestone["phase_moves"])
            htr_opt = int(dr_milestone["optimal_dr_to_htr_htm"])
            htr_diff = max(0, htr_moves - htr_opt)
            next_fin_moves = (
                int(finish_milestone["phase_moves"])
                if (is_solved and finish_milestone["phase_moves"] is not None)
                else None
            )
            htr_pts, htr_detail = _score_phase_with_lookahead(
                diff=htr_diff,
                penalty_per_move=1.5,
                next_moves=next_fin_moves,
                next_avg=_AVG_FINISH_HTM,
                next_name="finish",
                opt_htm=htr_opt,
                phase_moves=htr_moves,
            )
        else:
            htr_pts = 10 if int(htr_milestone["step_index"]) == 0 else 8
            htr_detail = "Reached"
    elif is_solved:
        htr_pts = round(mc_pts / 50 * 10)
        htr_detail = "Direct solve"
    else:
        htr_pts = 0
        htr_detail = "Not reached"

    # 6. Finish (10 pts)
    if is_solved:
        if htr_milestone is not None and htr_milestone.get("optimal_finish_htm") is not None:
            opt_fin = int(htr_milestone["optimal_finish_htm"])
            fin_moves = int(finish_milestone["phase_moves"] or 0)
            fin_diff = max(0, fin_moves - opt_fin)
            canc_bonus = min(2, cancellations)
            fin_pts = min(10, max(2, round(10 - 1.5 * fin_diff)) + canc_bonus)
            fin_detail = (
                f"Optimal ({fin_moves} HTM)"
                if fin_diff == 0
                else f"+{fin_diff} vs opt {opt_fin}"
            )
            if canc_bonus > 0:
                fin_detail += f", -{cancellations} canc."
        else:
            fin_pts = round(mc_pts / 50 * 10)
            fin_detail = (
                f"-{cancellations} canc." if cancellations > 0 else f"{linear_htm} HTM"
            )
    else:
        fin_pts = 0
        fin_detail = "DNF"

    raw_total = mc_pts + comp_pts + eo_pts + dr_pts + htr_pts + fin_pts + bonus
    if not is_solved:
        total = min(40, max(0, raw_total))
        grade, label, tone = "F", "DNF", "danger"
    else:
        total = min(100, max(0, raw_total))
        if total >= 95:
            grade, label, tone = "S", "Masterclass", "ok"
        elif total >= 85:
            grade, label, tone = "A", "Excellent", "ok"
        elif total >= 75:
            grade, label, tone = "B", "Strong", "ok"
        elif total >= 60:
            grade, label, tone = "C", "Solid", "warn"
        elif total >= 40:
            grade, label, tone = "D", "Developing", "warn"
        else:
            grade, label, tone = "F", "Needs Work", "danger"

    return {
        "total": total,
        "max": 100,
        "grade": grade,
        "label": label,
        "tone": tone,
        "reference_htm": ref_htm,
        "breakdown": [
            {"name": "Movecount", "points": mc_pts, "max_points": 50, "detail": mc_detail},
            {"name": "Completion", "points": comp_pts, "max_points": 10, "detail": comp_detail},
            {"name": "EO", "points": eo_pts, "max_points": 10, "detail": eo_detail},
            {"name": "DR", "points": dr_pts, "max_points": 10, "detail": dr_detail},
            {"name": "HTR", "points": htr_pts, "max_points": 10, "detail": htr_detail},
            {"name": "Finish", "points": fin_pts, "max_points": 10, "detail": fin_detail},
        ],
    }


def review_solve(
    scramble: str,
    niss_text: str = "",
    *,
    include_fmcbot: bool = True,
) -> dict:
    """Analyze a saved full solve phase-by-phase (EO -> DR -> HTR -> Finish) with optimal comparisons."""
    analysis = analyze_position(
        scramble,
        niss_text=niss_text,
        include_eo_suggestions=True,
        include_htr_finish=False,
        include_trace=True,
    )
    scramble_moves = parse_moves(scramble)
    s_cube = CubieCube.solved().apply_moves(scramble_moves)
    sol = parse_niss(niss_text)
    tokens = sol.tokens

    n_cube = CubieCube.solved()
    i_cube = CubieCube.solved()

    eo_idx: int | None = None
    eo_axes: list[str] = []
    eo_cube: CubieCube | None = None
    dr_idx: int | None = None
    dr_axes: list[str] = []
    dr_cube: CubieCube | None = None
    htr_idx: int | None = None
    htr_cube: CubieCube | None = None
    solved_idx: int | None = None

    def _inspect(step_idx: int, state: CubieCube) -> None:
        nonlocal eo_idx, eo_axes, eo_cube, dr_idx, dr_axes, dr_cube, htr_idx, htr_cube, solved_idx
        if eo_idx is None:
            e = eo_status(state)
            if e["solved_axes"]:
                eo_idx = step_idx
                eo_axes = list(e["solved_axes"])
                eo_cube = state
        if dr_idx is None:
            d = dr_status(state)
            if d["solved_axes"]:
                dr_idx = step_idx
                dr_axes = list(d["solved_axes"])
                dr_cube = state
        if htr_idx is None and is_htr(state):
            htr_idx = step_idx
            htr_cube = state
        if solved_idx is None and state.is_solved():
            solved_idx = step_idx

    _inspect(0, s_cube)
    for idx, tok in enumerate(tokens, start=1):
        if tok.side == "normal":
            n_cube = n_cube.apply_move(tok.move)
        else:
            i_cube = i_cube.apply_move(tok.move)
        _inspect(idx, i_cube.inverse().compose(s_cube).compose(n_cube))

    sol_dict = analysis["solution"]
    is_solved = bool(analysis["is_solved"])
    finish_idx = solved_idx if solved_idx is not None else len(tokens)

    dr_milestone: dict | None = None
    primary_dr_axis: str | None = None
    if dr_idx is not None and dr_cube is not None:
        primary_dr_axis = dr_axes[0]
        dr_start = eo_idx if eo_idx is not None else 0
        opt_htr_info = find_optimal_htrs(
            dr_cube, axis=primary_dr_axis, include_inverse=True, max_solutions=3
        )
        dr_milestone = {
            "step_index": dr_idx,
            "axes": dr_axes,
            "primary_axis": primary_dr_axis,
            "phase_moves": dr_idx - dr_start,
            "sequence": _format_token_slice(tokens[dr_start:dr_idx]),
            "htr_case": htr_case(dr_cube, axis=primary_dr_axis)["label"],
            "optimal_dr_to_htr_htm": int(opt_htr_info["optimal_htm"]),
            "optimal_htrs": opt_htr_info["solutions"],
        }

    eo_milestone: dict | None = None
    if eo_idx is not None and eo_cube is not None:
        primary_eo_axis = eo_axes[0]
        if primary_dr_axis is not None:
            for ax in eo_axes:
                if ax != primary_dr_axis:
                    primary_eo_axis = ax
                    break
        opt_axis = eo_distance(s_cube, primary_eo_axis)
        opt_any = min(eo_distance(s_cube, ax) for ax in EO_AXES)
        optimal_dr_by_axis: dict[str, dict] = {}
        for d_ax in DR_AXES:
            if d_ax == primary_eo_axis:
                continue
            optimal_dr_by_axis[d_ax] = find_optimal_drs(
                eo_cube,
                eo_axis=primary_eo_axis,
                dr_axis=d_ax,
                include_inverse=True,
                include_niss=True,
                max_solutions=3,
            )
        eo_milestone = {
            "step_index": eo_idx,
            "axes": eo_axes,
            "primary_axis": primary_eo_axis,
            "phase_moves": eo_idx,
            "sequence": _format_token_slice(tokens[:eo_idx]),
            "optimal_axis_htm": opt_axis,
            "optimal_any_htm": opt_any,
            "optimal_dr_by_axis": optimal_dr_by_axis,
            "optimal_dr_any_htm": min(info["optimal_htm"] for info in optimal_dr_by_axis.values()),
        }
        if dr_milestone is not None and primary_dr_axis is not None:
            dr_opt = optimal_dr_by_axis.get(primary_dr_axis)
            if dr_opt is None:
                for alt_eo in eo_axes:
                    if alt_eo != primary_dr_axis:
                        dr_opt = find_optimal_drs(
                            eo_cube,
                            eo_axis=alt_eo,
                            dr_axis=primary_dr_axis,
                            include_inverse=True,
                            include_niss=True,
                            max_solutions=3,
                        )
                        break
            if dr_opt is not None:
                dr_milestone["optimal_eo_to_dr_htm"] = int(dr_opt["optimal_htm"])
                dr_milestone["optimal_drs"] = dr_opt["solutions"]

    htr_milestone: dict | None = None
    if htr_idx is not None and htr_cube is not None:
        htr_start = dr_idx if dr_idx is not None else 0
        opt_finish_htm: int | None = None
        opt_finish: str | None = None
        try:
            finish_info = solve_htr_finish(htr_cube)
            opt_finish_htm = int(finish_info["htm"])
            opt_finish = str(finish_info["moves"])
        except (ValueError, RuntimeError):
            pass
        htr_milestone = {
            "step_index": htr_idx,
            "phase_moves": htr_idx - htr_start,
            "sequence": _format_token_slice(tokens[htr_start:htr_idx]),
            "optimal_finish_htm": opt_finish_htm,
            "optimal_finish": opt_finish,
        }

    finish_milestone = {
        "step_index": finish_idx,
        "is_solved": is_solved,
        "linear_htm": int(sol_dict["canceled_htm"]),
        "raw_htm": int(sol_dict["raw_htm"]),
        "cancellations": int(sol_dict["cancellations"]),
        "phase_moves": (finish_idx - htr_idx) if htr_idx is not None else None,
        "sequence": _format_token_slice(tokens[htr_idx:finish_idx]) if htr_idx is not None else "",
        "linear_moves": sol_dict["linear_moves"],
        "skeleton_label": analysis["skeleton"]["label"],
        "is_wca_legal_length": bool(sol_dict["is_wca_legal_length"]),
    }

    insights: list[str] = []
    if eo_milestone is not None:
        diff = eo_milestone["phase_moves"] - eo_milestone["optimal_axis_htm"]
        if diff <= 0:
            insights.append(
                f"EO ({eo_milestone['primary_axis']}): optimal in {eo_milestone['phase_moves']} move(s)."
            )
        else:
            insights.append(
                f"EO ({eo_milestone['primary_axis']}): {eo_milestone['phase_moves']} moves "
                f"(+{diff} vs optimal {eo_milestone['optimal_axis_htm']} on {eo_milestone['primary_axis']}; "
                f"best axis is {eo_milestone['optimal_any_htm']} HTM)."
            )
    else:
        best_eo = min(eo_distance(s_cube, ax) for ax in EO_AXES)
        insights.append(f"EO not reached in this attempt (shortest EO from scramble: {best_eo} HTM).")

    if dr_milestone is not None:
        opt_dr_htm = dr_milestone.get("optimal_eo_to_dr_htm")
        if isinstance(opt_dr_htm, int):
            diff = dr_milestone["phase_moves"] - opt_dr_htm
            if diff <= 0:
                insights.append(
                    f"DR ({dr_milestone['primary_axis']}): optimal in {dr_milestone['phase_moves']} move(s) "
                    f"after EO (case {dr_milestone['htr_case']}; optimal DR→HTR is {dr_milestone['optimal_dr_to_htr_htm']} HTM)."
                )
            else:
                best_dr_seq = ""
                if dr_milestone.get("optimal_drs"):
                    best_dr_seq = f" — e.g. {dr_milestone['optimal_drs'][0]['niss_notation']}"
                insights.append(
                    f"DR ({dr_milestone['primary_axis']}): {dr_milestone['phase_moves']} moves after EO "
                    f"(+{diff} vs optimal {opt_dr_htm} HTM{best_dr_seq}; "
                    f"case {dr_milestone['htr_case']}; optimal DR→HTR is {dr_milestone['optimal_dr_to_htr_htm']} HTM)."
                )
        else:
            insights.append(
                f"DR ({dr_milestone['primary_axis']}): reached in {dr_milestone['phase_moves']} move(s) after EO "
                f"(case {dr_milestone['htr_case']}; optimal DR→HTR is {dr_milestone['optimal_dr_to_htr_htm']} HTM)."
            )
    elif eo_milestone is not None:
        dr_parts = []
        for d_ax, info in eo_milestone["optimal_dr_by_axis"].items():
            sample = info["solutions"][0]["niss_notation"] if info["solutions"] else ""
            if sample:
                dr_parts.append(f"{d_ax} in {info['optimal_htm']} HTM — e.g. {sample}")
            else:
                dr_parts.append(f"{d_ax} in {info['optimal_htm']} HTM")
        insights.append(
            f"DR not reached after {eo_milestone['primary_axis']} EO "
            f"(optimal DR: {'; '.join(dr_parts)})."
        )

    if htr_milestone is not None and dr_milestone is not None:
        diff = htr_milestone["phase_moves"] - dr_milestone["optimal_dr_to_htr_htm"]
        if diff <= 0:
            insights.append(
                f"DR→HTR: optimal in {htr_milestone['phase_moves']} move(s)."
            )
        else:
            best_seq = ""
            if dr_milestone["optimal_htrs"]:
                best_seq = f" — e.g. {dr_milestone['optimal_htrs'][0]['niss_notation']}"
            insights.append(
                f"DR→HTR: {htr_milestone['phase_moves']} moves "
                f"(+{diff} vs optimal {dr_milestone['optimal_dr_to_htr_htm']} HTM{best_seq})."
            )
    elif htr_milestone is not None:
        insights.append(f"HTR reached at move {htr_milestone['step_index']}.")
    elif dr_milestone is not None:
        insights.append(
            f"HTR not reached after DR (optimal DR→HTR is {dr_milestone['optimal_dr_to_htr_htm']} HTM)."
        )

    if htr_milestone is not None and htr_milestone["optimal_finish_htm"] is not None:
        if is_solved and finish_milestone["phase_moves"] is not None:
            diff = finish_milestone["phase_moves"] - htr_milestone["optimal_finish_htm"]
            if diff <= 0:
                insights.append(
                    f"HTR finish: optimal in {finish_milestone['phase_moves']} move(s)."
                )
            else:
                insights.append(
                    f"HTR finish: {finish_milestone['phase_moves']} moves "
                    f"(+{diff} vs optimal {htr_milestone['optimal_finish_htm']} HTM: "
                    f"{htr_milestone['optimal_finish']})."
                )
        elif not is_solved:
            insights.append(
                f"Optimal half-turn finish from HTR: {htr_milestone['optimal_finish']} "
                f"({htr_milestone['optimal_finish_htm']} HTM)."
            )

    if finish_milestone["cancellations"] > 0:
        insights.append(
            f"NISS linearization saved {finish_milestone['cancellations']} move(s) "
            f"({finish_milestone['raw_htm']} raw → {finish_milestone['linear_htm']} HTM)."
        )
    if not is_solved:
        insights.append(f"Attempt ended unsolved ({finish_milestone['skeleton_label']}).")
    elif not finish_milestone["is_wca_legal_length"]:
        insights.append("Solved, but exceeds the WCA 80-move limit.")

    fmcbot_data: dict | None = None
    if include_fmcbot:
        bot = solve_fmcbot(scramble_moves)
        bot["trace"] = trace_niss(scramble_moves, bot["niss"])
        fmcbot_data = bot
        bot_htm = bot["htm"]
        if is_solved:
            user_htm = finish_milestone["linear_htm"]
            delta = user_htm - bot_htm
            if delta < 0:
                insights.append(
                    f"FMCbot solved this scramble in {bot_htm} HTM — you beat FMCbot by {-delta} HTM!"
                )
            elif delta == 0:
                insights.append(
                    f"FMCbot solved this scramble in {bot_htm} HTM — tied with your solve!"
                )
            else:
                insights.append(
                    f"FMCbot solved this scramble in {bot_htm} HTM (+{delta} vs your {user_htm} HTM)."
                )
        else:
            insights.append(f"FMCbot solved this scramble in {bot_htm} HTM.")

    optimal_dr_suggestions = find_optimal_drs_from_scramble(scramble_moves)
    score_data = _compute_solve_score(
        eo_milestone=eo_milestone,
        dr_milestone=dr_milestone,
        htr_milestone=htr_milestone,
        finish_milestone=finish_milestone,
        analysis=analysis,
        optimal_dr_suggestions=optimal_dr_suggestions,
        fmcbot_data=fmcbot_data,
    )

    return {
        "scramble": analysis["scramble"],
        "niss": niss_text,
        "analysis": analysis,
        "milestones": {
            "eo": eo_milestone,
            "dr": dr_milestone,
            "htr": htr_milestone,
            "finish": finish_milestone,
        },
        "insights": insights,
        "optimal_dr_suggestions": optimal_dr_suggestions,
        "fmcbot": fmcbot_data,
        "score": score_data,
    }
