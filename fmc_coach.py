#!/usr/bin/env python3
"""
FMC Coach - A training application for Fewest Moves Challenge.

Provides study resources, technique references, interactive EO/DR/HTR drills,
and JSON position analysis powered by the pure-Python `fmc_engine` package.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from fmc_engine import (
    CubieCube,
    MoveParseError,
    NissParseError,
    analyze_position,
    dr_status,
    eo_status,
    evaluate_niss,
    generate_double_slice_drill,
    generate_dr_drill,
    generate_dr_finish_drill,
    generate_eo_drill,
    generate_htr_drill,
    generate_htr_reduction_drill,
    generate_leave_slice_drill,
    generate_wca_fmc_scramble,
    htr_case,
    htr_status,
    is_dr,
    parse_moves,
)

BASE_DIR = Path(__file__).resolve().parent
DOC_DIR = BASE_DIR / "doc"

FMC_TUTORIAL_PATH = DOC_DIR / "fmc_tutorial_ENG.pdf"
DOMINO_REDUCTION_PATH = DOC_DIR / "A_Domino_Reduction_Guide.pdf"
ADVANCED_DR_TUTORIAL_PATH = DOC_DIR / "domino_reduction_tutorial.md"

FMC_TECHNIQUES = {
    "beginner": [
        "Block Building",
        "Inverse Scramble",
        "NISS (Normal-Inverse Scramble Switch)",
        "Edge Orientation (EO)",
    ],
    "intermediate": [
        "Skeleton and Insertions",
        "Premoves",
        "Pseudo Blocks",
        "Partial Edge Control",
    ],
    "advanced": [
        "Domino Reduction",
        "Advanced Insertions",
        "Multiple Skeletons",
        "Optimal Commutators",
        "Half Turn Reduction (HTR)",
        "Slice Insertions",
    ],
}

TECHNIQUE_TIPS = {
    "Block Building": "Look for pre-made pairs and try to preserve them while building larger blocks.",
    "Inverse Scramble": "If you can't find a good start, try the inverse scramble for more options.",
    "NISS (Normal-Inverse Scramble Switch)": "Switch between normal and inverse solves using parentheses (...) to find the most efficient continuation.",
    "Edge Orientation (EO)": "Orienting edges early reduces bad-edge count and leads to more efficient DR/F2L continuations.",
    "Skeleton and Insertions": "Leave a few pieces unsolved and insert commutators at the optimal position for cancellations.",
    "Premoves": "Apply moves before the scramble to create better block-building opportunities.",
    "Pseudo Blocks": "Build blocks that aren't properly aligned with the centers for more options.",
    "Partial Edge Control": "Control some edges during F2L to make the last layer easier.",
    "Domino Reduction": "Reduce the cube to <U, D, R2, L2, F2, B2> (or an equivalent axis) so only half turns are needed on the other two axes.",
    "Advanced Insertions": "Insert multiple algorithms to solve multiple cycles efficiently.",
    "Multiple Skeletons": "Create several different skeletons and choose the one with the best insertion.",
    "Optimal Commutators": "Learn to create optimal commutators on the fly for corner and edge cycles.",
    "Half Turn Reduction (HTR)": "Reduce the cube to <U2, D2, R2, L2, F2, B2>, where every turn is a 180-degree half turn.",
    "Slice Insertions": "Insert slice moves to solve edge cycles while preserving the rest of the solution.",
}


def display_welcome() -> None:
    print("\n" + "=" * 80)
    print("Welcome to FMC Coach — Your training companion for Fewest Moves Challenge")
    print("=" * 80)
    print("\nFMC (Fewest Moves Challenge) is an official WCA event where participants")
    print("attempt to solve a Rubik's Cube in as few moves as possible within one hour.")
    print("=" * 80 + "\n")


def display_resources() -> None:
    print("\nAvailable Learning Resources:")
    print("----------------------------")
    print(f"1. FMC Tutorial (English): {FMC_TUTORIAL_PATH}")
    print(f"2. Domino Reduction Guide: {DOMINO_REDUCTION_PATH}")
    print(f"3. Advanced Domino Reduction Tutorial: {ADVANCED_DR_TUTORIAL_PATH}")
    print("4. Hitchhiker's Guide to FMC (Online resource)")
    print("\nTo open a resource, use: python3 fmc_coach.py --resource <number>")


def display_techniques(level: str | None = None) -> None:
    print("\nFMC Techniques:")
    print("--------------")
    if level and level in FMC_TECHNIQUES:
        print(f"\n{level.capitalize()} Level Techniques:")
        for i, technique in enumerate(FMC_TECHNIQUES[level], 1):
            print(f"{i}. {technique}")
    else:
        for lvl, techniques in FMC_TECHNIQUES.items():
            print(f"\n{lvl.capitalize()} Level:")
            for i, technique in enumerate(techniques, 1):
                print(f"{i}. {technique}")


def display_technique_info(technique: str) -> None:
    for level, techniques in FMC_TECHNIQUES.items():
        if technique in techniques:
            print(f"\nTechnique: {technique} ({level.capitalize()} Level)")
            print("-" * (len(technique) + len(level) + 15))
            print(f"\n{TECHNIQUE_TIPS.get(technique, 'No tips available for this technique.')}")
            return
    print(f"\nTechnique '{technique}' not found. Please check the spelling.")


def _open_target(target: str) -> None:
    if sys.platform == "darwin":
        subprocess.run(["open", target], check=False)
    elif sys.platform == "win32":
        os.startfile(target)  # type: ignore[attr-defined]
    else:
        subprocess.run(["xdg-open", target], check=False)


def open_resource(resource_num: int) -> None:
    resource_map = {
        1: ("FMC Tutorial", FMC_TUTORIAL_PATH),
        2: ("Domino Reduction Guide", DOMINO_REDUCTION_PATH),
        3: ("Advanced Domino Reduction Tutorial", ADVANCED_DR_TUTORIAL_PATH),
    }
    if resource_num in resource_map:
        label, path = resource_map[resource_num]
        if path.exists():
            _open_target(str(path))
            print(f"\nOpened {label} at {path}")
        else:
            print(f"\nError: Could not find {label} at {path}")
    elif resource_num == 4:
        url = "https://docs.google.com/document/d/16nu10y1JkUmVDC11c1h_ULzAl4Vze7zR/edit?tab=t.0#heading=h.jr3jiry9pomo"
        _open_target(url)
        print("\nOpened Hitchhiker's Guide to FMC in your browser")
    else:
        print(f"\nError: Invalid resource number {resource_num}. Choose 1, 2, 3, or 4.")


def _format_elapsed(seconds: float) -> str:
    clamped = max(0, int(round(seconds)))
    return f"{clamped // 60:02d}:{clamped % 60:02d}"


def _resolve_limit(custom_minutes: float | None, default_minutes: float) -> float:
    return default_minutes if custom_minutes is None else custom_minutes


def _report_time(elapsed_s: float, limit_min: float) -> None:
    limit_s = limit_min * 60.0
    status = " (over time limit)" if elapsed_s > limit_s else ""
    print(f"Time: {_format_elapsed(elapsed_s)} / {_format_elapsed(limit_s)}{status}")


def eo_practice(time_limit_minutes: float | None = None) -> None:
    """Interactive all-axis EO drill: find as many EOs as possible across FB, RL, and UD."""
    limit_min = _resolve_limit(time_limit_minutes, 10.0)
    drill = generate_eo_drill(axis="ALL", min_depth=3, max_depth=5)
    dists = drill["optimal_eo_by_axis"]
    opt_summary = ", ".join(f"{ax} {dists[ax]}" for ax in ("FB", "RL", "UD"))
    print("\n=== Edge Orientation (EO) Practice — All Axes ===")
    print(f"Scramble: {drill['scramble']}")
    print(f"Optimal normal lengths: {opt_summary} HTM")
    print("Goal: Find as many EOs as possible across FB, RL, and UD (normal & inverse).")
    print(f"Time limit: {limit_min:g} min | Enter one EO per line (blank line or 'done' to finish).")

    found: list[dict] = []
    seen_keys: set[str] = set()
    t0 = time.monotonic()
    while True:
        try:
            user_input = input("EO > ").strip()
        except EOFError:
            break
        if not user_input or user_input.lower() == "done":
            break
        try:
            sol, normal_state, _ = evaluate_niss(drill["scramble"], user_input)
        except (MoveParseError, NissParseError) as exc:
            print(f"  Invalid solution: {exc}")
            continue
        eo = eo_status(normal_state)
        solved_axes = eo["solved_axes"]
        if not solved_axes:
            counts = ", ".join(
                f"{ax}: {eo['axes'][ax]['bad_edge_count']}" for ax in ("FB", "RL", "UD")
            )
            print(f"  Not EO ({counts} bad edges)")
            continue
        key = " ".join(
            f"({t.move})" if t.side == "inverse" else str(t.move) for t in sol.tokens
        )
        if not key:
            print("  Enter at least one move.")
            continue
        if key in seen_keys:
            print("  Duplicate EO (already logged).")
            continue
        seen_keys.add(key)
        found.append({"axes": solved_axes, "htm": sol.canceled_htm, "niss": user_input})
        print(f"  Logged #{len(found)}: {'/'.join(solved_axes)} EO ({sol.canceled_htm} HTM)")

    elapsed = time.monotonic() - t0
    axis_counts = {ax: sum(1 for item in found if ax in item["axes"]) for ax in ("FB", "RL", "UD")}
    print(
        f"\nFound {len(found)} EO(s) — FB: {axis_counts['FB']} | RL: {axis_counts['RL']} | UD: {axis_counts['UD']}"
    )
    _report_time(elapsed, limit_min)

    print("\nSample optimal EOs (all axes, normal & inverse):")
    shown_per_axis = {"FB": 0, "RL": 0, "UD": 0}
    for item in drill["optimal_eos"]:
        ax = item["axis"]
        if shown_per_axis[ax] >= 2:
            continue
        shown_per_axis[ax] += 1
        print(f"  - [{ax} / {item['side']}] {item['niss_notation']} ({item['htm']} HTM)")


def dr_practice(time_limit_minutes: float | None = None) -> None:
    """Interactive DR / full-solve practice with real subgroup and NISS verification."""
    limit_min = _resolve_limit(time_limit_minutes, 20.0)
    drill = generate_dr_drill(axis="UD", eo_axis="FB", walk_length=22)
    print("\n=== Domino Reduction (DR) Practice ===")
    print(f"Scramble: {drill['scramble']}")
    orth_axes = [ax for ax in ("UD", "RL", "FB") if ax != drill["eo_axis"]]
    case_summary = " | ".join(
        f"{ax}: {drill['dr_status']['axes'][ax]['dr_case_label']}"
        for ax in orth_axes
    )
    print(f"Hint: EO is already solved on {drill['eo_axis']}. Reduce to DR on {drill['dr_axis']} (DR cases: {case_summary}).")
    print(f"Time limit: {limit_min:g} min | NISS syntax supported — wrap inverse moves in parentheses.")

    t0 = time.monotonic()
    user_input = input("Enter your DR sequence (or full solution): ").strip()
    elapsed = time.monotonic() - t0
    try:
        sol, normal_state, _ = evaluate_niss(drill["scramble"], user_input)
    except (MoveParseError, NissParseError) as exc:
        print(f"Invalid solution: {exc}")
        return

    dr = dr_status(normal_state)
    eo = eo_status(normal_state)
    htr = htr_status(normal_state)
    print(
        f"\nRaw HTM: {sol.raw_htm} | Canceled HTM: {sol.canceled_htm} "
        f"(cancellations: {sol.cancellations})"
    )
    _report_time(elapsed, limit_min)
    print(f"Linear solution: { ' '.join(str(m) for m in sol.linear_moves) }")
    print(f"Solved: {normal_state.is_solved()} | EO axes: {eo['solved_axes']} | DR axes: {dr['solved_axes']} | HTR: {htr['is_htr']}")
    case_parts = []
    for ax in orth_axes:
        info = dr["axes"][ax]
        label = "DR" if info["is_dr"] else (
            info["dr_case_label"]
            or f"{info['bad_corner_count']}c{info['bad_dr_edge_count']}e"
        )
        case_parts.append(f"{ax}: {label}")
    print(f"DR cases: {' | '.join(case_parts)}")


def dr_finish_drill(time_limit_minutes: float | None = None) -> None:
    """Interactive DR finish drill: solve a DR-solved state using DR moves."""
    limit_min = _resolve_limit(time_limit_minutes, 25.0)
    drill = generate_dr_finish_drill(axis="UD", min_finish_htm=12, max_finish_htm=15)
    print("\n=== DR Finish Drill ===")
    print(f"Scramble: {drill['scramble']}")
    print(f"DR axis: {drill['dr_axis']} | Optimal DR finish: {drill['optimal_finish_htm']} HTM | Time limit: {limit_min:g} min")
    print("Goal: Solve the cube using DR moves only. NISS syntax supported — wrap inverse moves in (...).")

    t0 = time.monotonic()
    user_input = input("Enter your DR finish: ").strip()
    elapsed = time.monotonic() - t0
    try:
        sol, normal_state, _ = evaluate_niss(drill["scramble"], user_input)
    except (MoveParseError, NissParseError) as exc:
        print(f"Invalid solution: {exc}")
        return

    dr_axis = drill["dr_axis"]
    only_dr = all(t.move.axis == dr_axis or t.move.is_half_turn for t in sol.tokens)
    solved = normal_state.is_solved()

    if solved and only_dr and sol.canceled_htm <= drill["optimal_finish_htm"]:
        verdict = "OPTIMAL DR FINISH!"
    elif solved and only_dr:
        verdict = "SOLVED (DR Finish)"
    elif solved:
        verdict = f"SOLVED (left {dr_axis} DR)"
    else:
        verdict = f"NOT SOLVED ({normal_state.skeleton_summary()['label']})"

    print(
        f"\nResult: {verdict} | Linear HTM: {sol.canceled_htm} "
        f"(optimal: {drill['optimal_finish_htm']} HTM)"
    )
    _report_time(elapsed, limit_min)
    print(f"Optimal DR finish: {drill['optimal_finish']}")


def leave_slice_drill(time_limit_minutes: float | None = None) -> None:
    """Interactive Leave-Slice insertion drill from a DR scramble + pre-generated skeleton."""
    limit_min = _resolve_limit(time_limit_minutes, 5.0)
    drill = generate_leave_slice_drill(
        axis="UD", min_skeleton_htm=11, max_skeleton_htm=13, max_insertion_delta=2
    )
    delta_sign = "+" if drill["optimal_delta"] >= 0 else ""
    print("\n=== Leave Slice Insertion Drill ===")
    print(f"Scramble: {drill['scramble']}")
    center_info = f" | Centers: off by {drill['center_offset']}" if drill["centers_e2"] else ""
    print(f"DR axis: {drill['dr_axis']} | Slice: {drill['slice_name']}-slice ({drill['remaining_label']}){center_info} | Time limit: {limit_min:g} min")
    print(f"Skeleton ({drill['skeleton_htm']} HTM): {drill['skeleton']}")
    print(
        f"Optimal slice insertion: {drill['optimal_inserted_htm']} HTM "
        f"({delta_sign}{drill['optimal_delta']})"
    )
    print(f"Goal: Edit the skeleton with {drill['slice_name']}-slice insertions (outer-face moves) to solve the cube.")

    t0 = time.monotonic()
    user_input = input("Enter your full solved sequence: ").strip()
    elapsed = time.monotonic() - t0
    try:
        sol, normal_state, _ = evaluate_niss(drill["scramble"], user_input)
    except (MoveParseError, NissParseError) as exc:
        print(f"Invalid solution: {exc}")
        return

    dr_axis = drill["dr_axis"]
    only_dr = all(t.move.axis == dr_axis or t.move.is_half_turn for t in sol.tokens)
    solved = normal_state.is_solved()
    user_delta = sol.canceled_htm - drill["skeleton_htm"]
    user_sign = "+" if user_delta >= 0 else ""

    if solved and only_dr and sol.canceled_htm <= drill["optimal_inserted_htm"]:
        verdict = "OPTIMAL SLICE INSERTION!"
    elif solved and only_dr:
        verdict = "SOLVED (Suboptimal)"
    elif solved:
        verdict = f"SOLVED (left {dr_axis} DR)"
    else:
        verdict = f"NOT SOLVED ({normal_state.skeleton_summary()['label']})"

    print(
        f"\nResult: {verdict} | Linear HTM: {sol.canceled_htm} ({user_sign}{user_delta}) "
        f"| Optimal: {drill['optimal_inserted_htm']} HTM"
    )
    _report_time(elapsed, limit_min)
    print("Optimal slice insertion(s):")
    for item in drill["optimal_insertions"][:5]:
        d_sign = "+" if item["delta"] >= 0 else ""
        print(f"  - {item['annotated']}  ->  {item['moves']} ({item['htm']} HTM, {d_sign}{item['delta']})")


def double_slice_drill(time_limit_minutes: float | None = None) -> None:
    """Interactive Double-Slice insertion drill from a DR scramble + pre-generated skeleton."""
    limit_min = _resolve_limit(time_limit_minutes, 10.0)
    drill = generate_double_slice_drill(
        axis="UD", min_skeleton_htm=10, max_skeleton_htm=12, max_insertion_delta=3
    )
    delta_sign = "+" if drill["optimal_delta"] >= 0 else ""
    slices_label = " + ".join(drill["slice_names"])
    print("\n=== Double Slice Insertion Drill ===")
    print(f"Scramble: {drill['scramble']}")
    center_info = f" | Centers: off by {drill['center_offset']}" if drill["centers_e2"] else ""
    print(f"DR axis: {drill['dr_axis']} | Slices: {slices_label} ({drill['remaining_label']}){center_info} | Time limit: {limit_min:g} min")
    print(f"Skeleton ({drill['skeleton_htm']} HTM): {drill['skeleton']}")
    print(
        f"Optimal double-slice insertion: {drill['optimal_inserted_htm']} HTM "
        f"({delta_sign}{drill['optimal_delta']})"
    )
    print(f"Goal: Edit the skeleton with {slices_label}-slice insertions (outer-face moves) to solve the cube.")

    t0 = time.monotonic()
    user_input = input("Enter your full solved sequence: ").strip()
    elapsed = time.monotonic() - t0
    try:
        sol, normal_state, _ = evaluate_niss(drill["scramble"], user_input)
    except (MoveParseError, NissParseError) as exc:
        print(f"Invalid solution: {exc}")
        return

    dr_axis = drill["dr_axis"]
    only_dr = all(t.move.axis == dr_axis or t.move.is_half_turn for t in sol.tokens)
    solved = normal_state.is_solved()
    user_delta = sol.canceled_htm - drill["skeleton_htm"]
    user_sign = "+" if user_delta >= 0 else ""

    if solved and only_dr and sol.canceled_htm <= drill["optimal_inserted_htm"]:
        verdict = "OPTIMAL DOUBLE-SLICE INSERTION!"
    elif solved and only_dr:
        verdict = "SOLVED (Suboptimal)"
    elif solved:
        verdict = f"SOLVED (left {dr_axis} DR)"
    else:
        verdict = f"NOT SOLVED ({normal_state.skeleton_summary()['label']})"

    print(
        f"\nResult: {verdict} | Linear HTM: {sol.canceled_htm} ({user_sign}{user_delta}) "
        f"| Optimal: {drill['optimal_inserted_htm']} HTM"
    )
    _report_time(elapsed, limit_min)
    print("Optimal double-slice insertion(s):")
    for item in drill["optimal_insertions"][:5]:
        d_sign = "+" if item["delta"] >= 0 else ""
        print(f"  - {item['annotated']}  ->  {item['moves']} ({item['htm']} HTM, {d_sign}{item['delta']})")


def htr_drill(time_limit_minutes: float | None = None) -> None:
    """Interactive HTR drill: find an optimal HTR from a DR-solved state."""
    limit_min = _resolve_limit(time_limit_minutes, 10.0)
    drill = generate_htr_reduction_drill(axis="UD", min_depth=7, max_depth=10)
    print("\n=== HTR Drill (Optimal HTR from DR) ===")
    print(f"Scramble: {drill['scramble']}")
    print(f"DR axis: {drill['dr_axis']} | HTR case: {drill['htr_case']} | Optimal HTR: {drill['optimal_htr_htm']} HTM | Time limit: {limit_min:g} min")
    print("Goal: Reach HTR using DR moves only. NISS syntax supported — wrap inverse moves in (...).")

    t0 = time.monotonic()
    user_input = input("Enter your HTR sequence: ").strip()
    elapsed = time.monotonic() - t0
    try:
        sol, normal_state, _ = evaluate_niss(drill["scramble"], user_input)
    except (MoveParseError, NissParseError) as exc:
        print(f"Invalid solution: {exc}")
        return

    htr = htr_status(normal_state)
    dr_axis = drill["dr_axis"]
    only_dr = all(t.move.axis == dr_axis or t.move.is_half_turn for t in sol.tokens)

    if htr["is_htr"] and only_dr and sol.step_htm <= drill["optimal_htr_htm"]:
        verdict = "OPTIMAL HTR!"
    elif htr["is_htr"] and not only_dr:
        verdict = f"HTR (left {dr_axis} DR)"
    elif htr["is_htr"]:
        verdict = "SUBOPTIMAL HTR"
    elif htr["is_fake_htr"]:
        verdict = "FAKE HTR"
    else:
        verdict = "NOT HTR"

    print(f"\nResult: {verdict} | Your moves: {sol.step_htm} HTM (optimal: {drill['optimal_htr_htm']} HTM)")
    if not htr["is_htr"] and is_dr(normal_state, dr_axis):
        print(f"HTR case: {htr_case(normal_state, axis=dr_axis)['label']}")
    _report_time(elapsed, limit_min)
    print(f"Optimal HTRs ({drill['optimal_htr_htm']} HTM, normal={drill['optimal_normal_htm']}, inverse={drill['optimal_inverse_htm']}):")
    for item in drill["optimal_htrs"][:5]:
        print(f"  - [{item['side']}] {item['niss_notation']} ({item['htm']} HTM)")


def htr_practice(time_limit_minutes: float | None = None) -> None:
    """Dedicated HTR half-turn finish drill with optimal finish comparison."""
    limit_min = _resolve_limit(time_limit_minutes, 10.0)
    drill = generate_htr_drill(min_finish_htm=10, max_finish_htm=14)
    print("\n=== Half Turn Reduction (HTR) Finish Practice ===")
    print("Goal: Solve from HTR state using only half turns (U2, D2, R2, L2, F2, B2).")
    print(f"Scramble: {drill['scramble']}")
    print(f"Time limit: {limit_min:g} min")

    t0 = time.monotonic()
    user_input = input("Enter your HTR finish: ").strip()
    elapsed = time.monotonic() - t0
    try:
        moves = parse_moves(user_input)
    except MoveParseError as exc:
        print(f"Invalid move notation: {exc}")
        return

    non_half = [str(m) for m in moves if not m.is_half_turn]
    cube = CubieCube.solved().apply_moves(drill["scramble"]).apply_moves(moves)
    solved = cube.is_solved()

    print(f"\nHalf-turn only: {'YES' if not non_half else 'NO (invalid: ' + ', '.join(non_half) + ')'}")
    print(f"Cube solved: {'YES' if solved else 'NO (' + cube.skeleton_summary()['label'] + ')'}")
    print(f"Your HTM: {len(moves)} | Optimal HTM: {drill['optimal_finish_htm']}")
    _report_time(elapsed, limit_min)
    print(f"Optimal finish: {drill['optimal_finish']}")


def practice_session(time_limit_minutes: float | None = None) -> None:
    """Full scramble FMC practice session using real NISS and subgroup analysis."""
    limit_min = _resolve_limit(time_limit_minutes, 60.0)
    scramble = generate_wca_fmc_scramble()
    print("\n=== FMC Full Scramble Practice ===")
    print(f"Scramble: {scramble}")
    print(f"You have {limit_min:g} minutes. Enter your solution in standard or NISS notation.")
    t0 = time.monotonic()
    user_input = input("Enter your solution: ").strip()
    elapsed = time.monotonic() - t0
    try:
        result = analyze_position(
            scramble,
            user_input,
            include_eo_suggestions=True,
            include_htr_finish=True,
        )
    except (MoveParseError, NissParseError) as exc:
        print(f"Invalid input: {exc}")
        return

    sol = result["solution"]
    print(f"\nSolved: {result['is_solved']} | Linear HTM: {sol['canceled_htm']} (raw: {sol['raw_htm']}, canceled: {sol['cancellations']})")
    _report_time(elapsed, limit_min)
    print(f"WCA <=80 HTM: {sol['is_wca_legal_length']}")
    print(f"EO axes: {result['eo']['solved_axes']} | DR axes: {result['dr']['solved_axes']} | HTR: {result['htr']['is_htr']}")
    print(f"Skeleton: {result['skeleton']['label']}")
    if result["htr"]["is_htr"] and not result["is_solved"]:
        print(f"Optimal HTR finish ({result['htr']['optimal_finish_htm']} HTM): {result['htr']['optimal_finish']}")


def run_analyze(scramble: str, niss_text: str) -> None:
    result = analyze_position(
        scramble,
        niss_text,
        include_eo_suggestions=True,
        include_htr_finish=True,
        include_trace=False,
    )
    print(json.dumps(result, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(
        description="FMC Coach — Training application for Fewest Moves Challenge"
    )
    parser.add_argument("--resource", type=int, choices=[1, 2, 3, 4], help="Open a learning resource (1-4)")
    parser.add_argument(
        "--techniques",
        choices=["beginner", "intermediate", "advanced", "all"],
        help="Display techniques by difficulty level",
    )
    parser.add_argument("--technique-info", type=str, help="Display information about a specific technique")
    parser.add_argument("--practice", action="store_true", help="Start a full FMC scramble practice session")
    parser.add_argument("--eo-practice", action="store_true", help="Start a dedicated EO practice session")
    parser.add_argument("--dr-practice", action="store_true", help="Start a dedicated DR practice session")
    parser.add_argument("--dr-finish-drill", action="store_true", help="Start a DR finish drill (solve a DR scramble using DR moves)")
    parser.add_argument("--htr-drill", action="store_true", help="Start an HTR drill (find optimal HTR from a DR scramble)")
    parser.add_argument("--htr-practice", action="store_true", help="Start a dedicated HTR finish practice session")
    parser.add_argument("--leave-slice-drill", action="store_true", help="Start a leave-slice insertion drill from a DR scramble")
    parser.add_argument("--double-slice-drill", action="store_true", help="Start a double-slice insertion drill from a DR scramble")
    parser.add_argument(
        "--time",
        type=float,
        default=None,
        help="Custom time limit in minutes for CLI practice/drills",
    )
    parser.add_argument(
        "--analyze",
        nargs=2,
        metavar=("SCRAMBLE", "NISS"),
        help="Analyze a scramble and NISS skeleton and output JSON",
    )
    parser.add_argument(
        "--export-static",
        nargs="?",
        const="dist",
        default=None,
        metavar="DIR",
        help="Export a static Pyodide web bundle for GitHub Pages (default: dist)",
    )
    parser.add_argument("--web", action="store_true", help="Launch the local 3D web workbench")
    parser.add_argument("--host", default="127.0.0.1", help="Web server bind address (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765, help="Web server port (default: 8765)")
    parser.add_argument("--no-open", action="store_true", help="Do not automatically open the browser with --web")

    args = parser.parse_args()

    if len(sys.argv) == 1:
        display_welcome()
        display_resources()
        display_techniques()
        return

    if args.time is not None and args.time <= 0:
        parser.error("--time must be a positive number of minutes.")

    if args.resource:
        open_resource(args.resource)
    if args.techniques:
        display_techniques(None if args.techniques == "all" else args.techniques)
    if args.technique_info:
        display_technique_info(args.technique_info)
    if args.practice:
        practice_session(args.time)
    if args.eo_practice:
        eo_practice(args.time)
    if args.dr_practice:
        dr_practice(args.time)
    if args.dr_finish_drill:
        dr_finish_drill(args.time)
    if args.htr_drill:
        htr_drill(args.time)
    if args.htr_practice:
        htr_practice(args.time)
    if args.leave_slice_drill:
        leave_slice_drill(args.time)
    if args.double_slice_drill:
        double_slice_drill(args.time)
    if args.analyze is not None:
        run_analyze(args.analyze[0], args.analyze[1])
    if args.export_static is not None:
        from fmc_engine import export_static_site

        info = export_static_site(output_dir=args.export_static)
        zip_kb = info["zip_bytes"] / 1024
        total_kb = info["total_bytes"] / 1024
        print(
            f"Exported static site to {info['output_dir']}: "
            f"{info['engine_files']} engine modules ({zip_kb:.1f} KB zip, {total_kb:.1f} KB total)"
        )
        print(f"Preview locally: python3 -m http.server -d {info['output_dir']} 8000")
    if args.web:
        from fmc_web import run_server

        run_server(host=args.host, port=args.port, open_browser=not args.no_open)


if __name__ == "__main__":
    main()
