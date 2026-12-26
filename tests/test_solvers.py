import random
import unittest

from fmc_engine.cube import CubieCube
from fmc_engine.moves import ALL_MOVES, HALF_TURN_MOVES, parse_moves
from fmc_engine.niss import evaluate_niss
from fmc_engine.scrambles import generate_leave_slice_drill, generate_wca_fmc_scramble
from fmc_engine.solvers import (
    dr_to_htr_distance,
    eo_distance,
    eo_to_dr_distance,
    find_optimal_double_slice_insertions,
    find_optimal_drs,
    find_optimal_drs_from_scramble,
    find_optimal_eos,
    find_optimal_htrs,
    find_optimal_slice_insertions,
    htr_case,
    optimize_solution_with_slices,
    solve_double_slice,
    solve_dr_finish,
    solve_fmcbot,
    solve_htr_finish,
    solve_leave_slice,
)
from fmc_engine.subgroups import DR_AXES, EO_AXES, is_dr, is_eo, is_htr


class TestSolvers(unittest.TestCase):
    def test_eo_solver_all_axes_normal_and_inverse(self):
        scrambles = [
            "R' U' F R2 U2 R2 F2 D2 L2 D B2 D' R' D F' U' L' B2 D F D2 L' U2 R' U' F",
            "R' U' F D2 R2 F2 D F2 R2 U2 L2 D2 R2 F' R' F2 U' L U2 R2 B' R U' R' U' F",
            "F R U L D B R' U2 F' L D2",
        ]
        for scr in scrambles:
            cube = CubieCube.solved().apply_moves(scr)
            eos = find_optimal_eos(
                cube, axes=EO_AXES, include_inverse=True, max_solutions_per_axis_side=3
            )
            self.assertGreater(len(eos), 0)
            for axis in EO_AXES:
                expected_d = eo_distance(cube, axis)
                normal_eos = [e for e in eos if e["axis"] == axis and e["side"] == "normal"]
                inv_eos = [e for e in eos if e["axis"] == axis and e["side"] == "inverse"]
                self.assertGreater(len(normal_eos), 0)
                self.assertGreater(len(inv_eos), 0)
                for item in normal_eos:
                    self.assertEqual(item["htm"], expected_d)
                    self.assertTrue(is_eo(cube.apply_moves(item["moves"]), axis))
                for item in inv_eos:
                    self.assertEqual(item["htm"], eo_distance(cube.inverse(), axis))
                    self.assertTrue(is_eo(cube.inverse().apply_moves(item["moves"]), axis))

    def test_htr_finish_solver_random_states(self):
        rng = random.Random(2026)
        solved_res = solve_htr_finish(CubieCube.solved())
        self.assertEqual(solved_res["htm"], 0)
        self.assertEqual(solved_res["moves"], "")

        for _ in range(20):
            cube = CubieCube.solved()
            for _ in range(30):
                cube = cube.apply_move(rng.choice(HALF_TURN_MOVES))
            self.assertTrue(is_htr(cube))
            res = solve_htr_finish(cube)
            moves = parse_moves(res["moves"])
            self.assertEqual(len(moves), res["htm"])
            self.assertTrue(all(m.is_half_turn for m in moves))
            self.assertTrue(cube.apply_moves(moves).is_solved())

    def test_htr_solver_rejects_non_htr(self):
        non_htr = CubieCube.solved().apply_moves("R")
        with self.assertRaises(ValueError):
            solve_htr_finish(non_htr)

    def test_eo_already_solved(self):
        cube = CubieCube.solved()
        self.assertEqual(eo_distance(cube, "FB"), 0)
        eos = find_optimal_eos(cube, axes=("FB",), include_inverse=False)
        self.assertEqual(eos[0]["htm"], 0)
        self.assertEqual(eos[0]["moves"], "")

    def test_dr_to_htr_all_axes_and_validation(self):
        rng = random.Random(2027)
        for axis in DR_AXES:
            pool = [m for m in ALL_MOVES if m.axis == axis or m.is_half_turn]
            cube = CubieCube.solved()
            for _ in range(25):
                cube = cube.apply_move(rng.choice(pool))
            self.assertTrue(is_dr(cube, axis))

            d_norm = dr_to_htr_distance(cube, axis=axis)
            res = find_optimal_htrs(
                cube,
                axis=axis,
                include_inverse=True,
                include_niss=True,
                max_solutions=5,
            )
            self.assertEqual(res["axis"], axis)
            self.assertEqual(res["optimal_normal_htm"], d_norm)
            self.assertEqual(res["optimal_inverse_htm"], dr_to_htr_distance(cube.inverse(), axis=axis))
            self.assertLessEqual(res["optimal_htm"], min(res["optimal_normal_htm"], res["optimal_inverse_htm"]))
            self.assertGreater(len(res["solutions"]), 0)

            for item in res["solutions"]:
                sol, normal_state, _ = evaluate_niss([], item["niss_notation"])
                # Apply cube as scramble equivalent: I^-1 * cube * N
                n_cube = CubieCube.solved().apply_moves(sol.normal_moves)
                i_cube = CubieCube.solved().apply_moves(sol.inverse_moves)
                final_state = i_cube.inverse().compose(cube).compose(n_cube)
                self.assertTrue(is_htr(final_state), f"{axis}: {item} did not reach HTR")
                self.assertEqual(sol.step_htm, item["htm"])
                self.assertEqual(item["htm"], res["optimal_htm"])
                self.assertTrue(
                    all(t.move.axis == axis or t.move.is_half_turn for t in sol.tokens),
                    f"{axis}: {item} used non-DR move",
                )

        # Already HTR returns 0
        htr_cube = CubieCube.solved().apply_moves("U2 R2 F2")
        self.assertEqual(dr_to_htr_distance(htr_cube, "UD"), 0)
        res0 = find_optimal_htrs(htr_cube, axis="UD")
        self.assertEqual(res0["optimal_htm"], 0)
        self.assertEqual(res0["solutions"][0]["niss_notation"], "")

        # Rejects non-DR state and invalid axis
        non_dr = CubieCube.solved().apply_moves("R")
        with self.assertRaises(ValueError):
            dr_to_htr_distance(non_dr, "UD")
        with self.assertRaises(ValueError):
            find_optimal_htrs(non_dr, axis="UD")
        with self.assertRaises(ValueError):
            dr_to_htr_distance(CubieCube.solved(), "XY")

    def test_dr_to_htr_niss_strictly_improves_and_exactness(self):
        pool = [m for m in ALL_MOVES if m.axis == "UD" or m.is_half_turn]
        rng = random.Random(42)

        # Brute-force optimality check for shallow DR states (depth <= 4)
        def has_htr_within(cube: CubieCube, max_len: int) -> bool:
            def reach(base: CubieCube, max_d: int) -> list[CubieCube]:
                out = [base]
                frontier = [base]
                for _ in range(max_d):
                    nxt = []
                    for st in frontier:
                        for m in pool:
                            nxt.append(st.apply_move(m))
                    out.extend(nxt)
                    frontier = nxt
                return out

            for n_len in range(max_len + 1):
                i_len = max_len - n_len
                if n_len > 2 and i_len > 2:
                    continue
                for n_state in reach(CubieCube.solved(), n_len):
                    base = cube.compose(n_state)
                    for i_state in reach(CubieCube.solved(), i_len):
                        if is_htr(i_state.inverse().compose(base)):
                            return True
            return False

        checked_shallow = 0
        for _ in range(200):
            cube = CubieCube.solved()
            for _ in range(rng.randint(1, 5)):
                cube = cube.apply_move(rng.choice(pool))
            if is_htr(cube):
                continue
            res = find_optimal_htrs(cube, axis="UD", include_inverse=True, include_niss=True)
            opt = res["optimal_htm"]
            if 2 <= opt <= 4:
                self.assertFalse(
                    has_htr_within(cube, opt - 1),
                    f"Found shorter HTR than {opt}!",
                )
                checked_shallow += 1
                if checked_shallow >= 5:
                    break
        self.assertGreaterEqual(checked_shallow, 3)

        # Verify NISS strictly beats min(normal, inverse) on a real DR state
        found_niss_win = False
        for _ in range(100):
            cube = CubieCube.solved()
            for _ in range(25):
                cube = cube.apply_move(rng.choice(pool))
            if is_htr(cube):
                continue
            no_niss = find_optimal_htrs(cube, axis="UD", include_inverse=True, include_niss=False)
            with_niss = find_optimal_htrs(cube, axis="UD", include_inverse=True, include_niss=True)
            if with_niss["optimal_htm"] < no_niss["optimal_htm"]:
                found_niss_win = True
                self.assertEqual(with_niss["solutions"][0]["side"], "niss")
                break
        self.assertTrue(found_niss_win)

    def test_dr_finish_solver_all_axes_and_validation(self):
        solved_res = solve_dr_finish(CubieCube.solved(), axis="UD")
        self.assertEqual(solved_res["htm"], 0)
        self.assertEqual(solved_res["moves"], "")

        non_dr = CubieCube.solved().apply_moves("R")
        with self.assertRaises(ValueError):
            solve_dr_finish(non_dr, axis="UD")
        with self.assertRaises(ValueError):
            solve_dr_finish(CubieCube.solved(), axis="XY")

        rng = random.Random(2028)
        for axis in DR_AXES:
            pool = [m for m in ALL_MOVES if m.axis == axis or m.is_half_turn]
            for _ in range(5):
                cube = CubieCube.solved()
                for _ in range(rng.randint(8, 10)):
                    cube = cube.apply_move(rng.choice(pool))
                self.assertTrue(is_dr(cube, axis))
                res = solve_dr_finish(cube, axis=axis)
                moves = parse_moves(res["moves"])
                self.assertEqual(len(moves), res["htm"])
                self.assertTrue(
                    all(m.axis == axis or m.is_half_turn for m in moves),
                    f"{axis}: {res['moves']} used non-DR move",
                )
                self.assertTrue(cube.apply_moves(moves).is_solved())

        # Brute-force optimality check on shallow UD DR states (optimal htm <= 4)
        ud_pool = [m for m in ALL_MOVES if m.axis == "UD" or m.is_half_turn]

        def can_solve_within(cube: CubieCube, max_len: int) -> bool:
            if max_len == 0:
                return cube.is_solved()
            if cube.is_solved():
                return True
            for m in ud_pool:
                if can_solve_within(cube.apply_move(m), max_len - 1):
                    return True
            return False

        checked = 0
        for _ in range(50):
            cube = CubieCube.solved()
            for _ in range(rng.randint(2, 4)):
                cube = cube.apply_move(rng.choice(ud_pool))
            if cube.is_solved():
                continue
            res = solve_dr_finish(cube, axis="UD")
            if 1 <= res["htm"] <= 3:
                self.assertFalse(can_solve_within(cube, res["htm"] - 1))
                checked += 1
                if checked >= 5:
                    break
        self.assertGreaterEqual(checked, 3)

    def test_leave_slice_and_slice_insertion_all_axes(self):
        rng = random.Random(2029)
        expected_slice = {"UD": "E", "FB": "S", "RL": "M"}

        # Validation errors
        with self.assertRaises(ValueError):
            solve_leave_slice(CubieCube.solved().apply_moves("R"), axis="UD")
        with self.assertRaises(RuntimeError):
            solve_leave_slice(CubieCube.solved(), axis="UD", max_bound=1)
        with self.assertRaises(ValueError):
            find_optimal_slice_insertions(CubieCube.solved(), "", axis="UD")
        with self.assertRaises(ValueError):
            find_optimal_slice_insertions(CubieCube.solved().apply_moves("R"), "", axis="UD")

        for axis in DR_AXES:
            pool = [m for m in ALL_MOVES if m.axis == axis or m.is_half_turn]
            tested = 0
            for _ in range(100):
                cube = CubieCube.solved()
                for _ in range(16):
                    cube = cube.apply_move(rng.choice(pool))
                if cube.is_solved() or not is_dr(cube, axis):
                    continue
                try:
                    ls = solve_leave_slice(cube, axis=axis, max_bound=12)
                except RuntimeError:
                    continue
                skel_moves = parse_moves(ls["moves"])
                self.assertEqual(len(skel_moves), ls["htm"])
                self.assertTrue(all(m.axis == axis or m.is_half_turn for m in skel_moves))

                after = cube.apply_moves(skel_moves)
                self.assertTrue(is_dr(after, axis))
                self.assertFalse(after.is_solved())
                summary = after.skeleton_summary()
                self.assertEqual(summary["unsolved_corners"], 0)
                self.assertIn(summary["label"], ("3e", "2e2e"))

                ins = find_optimal_slice_insertions(
                    cube, ls["moves"], axis=axis, max_slices=4, max_solutions=5
                )
                self.assertEqual(ins["slice_name"], expected_slice[axis])
                self.assertGreater(len(ins["solutions"]), 0)
                for item in ins["solutions"]:
                    sol_moves = parse_moves(item["moves"])
                    self.assertEqual(len(sol_moves), item["htm"])
                    self.assertEqual(item["delta"], item["htm"] - ls["htm"])
                    self.assertIn(f"[{expected_slice[axis]}", item["annotated"])
                    self.assertTrue(all(m.axis == axis or m.is_half_turn for m in sol_moves))
                    self.assertTrue(cube.apply_moves(sol_moves).is_solved())
                tested += 1
                if tested >= 3:
                    break
            self.assertGreaterEqual(tested, 2, f"Not enough test cases for {axis}")

    def test_double_slice_and_insertion_all_axes(self):
        rng = random.Random(2031)
        expected_slice = {"UD": "E", "FB": "S", "RL": "M"}

        # Validation errors
        with self.assertRaises(ValueError):
            solve_double_slice(CubieCube.solved().apply_moves("R"), axis="UD")
        with self.assertRaises(RuntimeError):
            solve_double_slice(CubieCube.solved(), axis="UD", max_bound=1)
        with self.assertRaises(ValueError):
            find_optimal_double_slice_insertions(CubieCube.solved(), "", axis="UD")
        with self.assertRaises(ValueError):
            find_optimal_double_slice_insertions(CubieCube.solved(), "", axis="UD", max_slices=1)

        for axis in DR_AXES:
            pool = [m for m in ALL_MOVES if m.axis == axis or m.is_half_turn]
            tested = 0
            for _ in range(250):
                cube = CubieCube.solved()
                for _ in range(20):
                    cube = cube.apply_move(rng.choice(pool))
                if cube.is_solved() or is_htr(cube) or not is_dr(cube, axis):
                    continue
                try:
                    ds = solve_double_slice(cube, axis=axis, max_bound=12)
                except RuntimeError:
                    continue
                ins = find_optimal_double_slice_insertions(
                    cube, ds["moves"], axis=axis, max_slices=5, max_solutions=5
                )
                if not ins["solutions"]:
                    continue
                skel_moves = parse_moves(ds["moves"])
                self.assertEqual(len(skel_moves), ds["htm"])
                self.assertTrue(all(m.axis == axis or m.is_half_turn for m in skel_moves))
                self.assertEqual(ds["dr_slice_name"], expected_slice[axis])
                self.assertNotEqual(ds["other_slice_name"], ds["dr_slice_name"])
                self.assertEqual(ins["dr_slice_name"], ds["dr_slice_name"])
                self.assertEqual(ins["other_slice_name"], ds["other_slice_name"])

                after = cube.apply_moves(skel_moves)
                self.assertTrue(is_htr(after))
                self.assertFalse(after.is_solved())
                summary = after.skeleton_summary()
                self.assertEqual(summary["unsolved_corners"], 0)
                for item in ins["solutions"]:
                    sol_moves = parse_moves(item["moves"])
                    self.assertEqual(len(sol_moves), item["htm"])
                    self.assertEqual(item["delta"], item["htm"] - ds["htm"])
                    self.assertTrue(all(m.axis == axis or m.is_half_turn for m in sol_moves))
                    self.assertTrue(cube.apply_moves(sol_moves).is_solved())
                tested += 1
                if tested >= 2:
                    break
            self.assertGreaterEqual(tested, 1, f"Not enough double-slice test cases for {axis}")

    def test_leave_slice_and_double_slice_centers_e2_all_axes(self):
        rng = random.Random(2033)
        expected_slice = {"UD": "E", "FB": "S", "RL": "M"}

        for axis in DR_AXES:
            pool = [m for m in ALL_MOVES if m.axis == axis or m.is_half_turn]
            expected_offset = f"{expected_slice[axis]}2"
            ls_tested = 0
            ds_tested = 0
            for _ in range(300):
                cube = CubieCube.solved()
                for _ in range(20):
                    cube = cube.apply_move(rng.choice(pool))
                if cube.is_solved() or is_htr(cube) or not is_dr(cube, axis):
                    continue
                if ls_tested < 2:
                    try:
                        ls = solve_leave_slice(cube, axis=axis, max_bound=13, centers_e2=True)
                    except RuntimeError:
                        ls = None
                    if ls is not None:
                        self.assertTrue(ls["centers_e2"])
                        self.assertEqual(ls["center_offset"], expected_offset)
                        self.assertTrue(ls["remaining_label"].endswith(f"+ {expected_offset}"))
                        ins = find_optimal_slice_insertions(
                            cube, ls["moves"], axis=axis, max_slices=4, max_solutions=5
                        )
                        self.assertTrue(ins["centers_e2"])
                        self.assertEqual(ins["center_offset"], expected_offset)
                        self.assertGreater(len(ins["solutions"]), 0)
                        for item in ins["solutions"]:
                            sol_moves = parse_moves(item["moves"])
                            self.assertEqual(len(sol_moves), item["htm"])
                            self.assertTrue(all(m.axis == axis or m.is_half_turn for m in sol_moves))
                            self.assertTrue(cube.apply_moves(sol_moves).is_solved())
                        ls_tested += 1
                if ds_tested < 2:
                    try:
                        ds = solve_double_slice(cube, axis=axis, max_bound=12, centers_e2=True)
                    except RuntimeError:
                        ds = None
                    if ds is not None:
                        ins = find_optimal_double_slice_insertions(
                            cube, ds["moves"], axis=axis, max_slices=5, max_solutions=5
                        )
                        if ins["solutions"]:
                            self.assertTrue(ds["centers_e2"])
                            self.assertEqual(ds["center_offset"], expected_offset)
                            self.assertTrue(ds["remaining_label"].endswith(f"+ {expected_offset}"))
                            self.assertTrue(ins["centers_e2"])
                            self.assertEqual(ins["center_offset"], expected_offset)
                            for item in ins["solutions"]:
                                sol_moves = parse_moves(item["moves"])
                                self.assertEqual(len(sol_moves), item["htm"])
                                self.assertTrue(all(m.axis == axis or m.is_half_turn for m in sol_moves))
                                self.assertTrue(cube.apply_moves(sol_moves).is_solved())
                            ds_tested += 1
                if ls_tested >= 2 and ds_tested >= 2:
                    break
            self.assertGreaterEqual(ls_tested, 1, f"Not enough leave-slice E2 cases for {axis}")
            self.assertGreaterEqual(ds_tested, 1, f"Not enough double-slice E2 cases for {axis}")

    def test_eo_to_dr_all_axis_pairs_and_niss(self):
        rng = random.Random(2035)
        # Validation errors
        with self.assertRaises(ValueError):
            eo_to_dr_distance(CubieCube.solved(), eo_axis="FB", dr_axis="FB")
        with self.assertRaises(ValueError):
            eo_to_dr_distance(CubieCube.solved().apply_moves("F"), eo_axis="FB", dr_axis="UD")
        self.assertEqual(eo_to_dr_distance(CubieCube.solved(), eo_axis="FB", dr_axis="UD"), 0)
        already = find_optimal_drs(CubieCube.solved(), eo_axis="FB", dr_axis="UD")
        self.assertEqual(already["optimal_htm"], 0)
        self.assertEqual(already["solutions"][0]["niss_notation"], "")

        for eo_ax in EO_AXES:
            eo_pool = [m for m in ALL_MOVES if not (m.axis == eo_ax and m.is_quarter_turn)]
            for dr_ax in DR_AXES:
                if dr_ax == eo_ax:
                    continue
                cube = CubieCube.solved()
                for _ in range(10):
                    cube = cube.apply_move(rng.choice(eo_pool))
                self.assertTrue(is_eo(cube, eo_ax))
                res = find_optimal_drs(
                    cube, eo_axis=eo_ax, dr_axis=dr_ax, include_inverse=True, include_niss=True, max_solutions=3
                )
                self.assertEqual(res["eo_axis"], eo_ax)
                self.assertEqual(res["dr_axis"], dr_ax)
                d_norm = eo_to_dr_distance(cube, eo_axis=eo_ax, dr_axis=dr_ax)
                self.assertEqual(res["optimal_normal_htm"], d_norm)
                self.assertLessEqual(res["optimal_htm"], d_norm)
                self.assertGreater(len(res["solutions"]), 0)
                for item in res["solutions"]:
                    sol, _, _ = evaluate_niss("", item["niss_notation"])
                    # Verify directly by composing scramble + niss moves on cube
                    n_c = CubieCube.solved().apply_moves(item["normal_moves"])
                    i_c = CubieCube.solved().apply_moves(item["inverse_moves"])
                    final = i_c.inverse().compose(cube).compose(n_c)
                    self.assertTrue(is_dr(final, dr_ax), (eo_ax, dr_ax, item))
                    self.assertEqual(len(sol.tokens), res["optimal_htm"])

    def test_htr_case_classification(self):
        self.assertEqual(htr_case(CubieCube.solved(), "UD")["label"], "0c0 0e")
        self.assertEqual(htr_case(CubieCube.solved().apply_moves("U"), "UD")["label"], "4a1 4e")
        self.assertEqual(htr_case(CubieCube.solved().apply_moves("U R2 U"), "UD")["label"], "4b2 2e")
        self.assertEqual(
            htr_case(CubieCube.solved().apply_moves("U R2 U F2 U"), "UD")["label"],
            "2c3 2e",
        )

        # Validation
        with self.assertRaises(ValueError):
            htr_case(CubieCube.solved().apply_moves("R"), "UD")
        with self.assertRaises(ValueError):
            htr_case(CubieCube.solved(), "XY")

        # Half-turn invariance and multi-axis consistency
        rng = random.Random(2030)
        base = CubieCube.solved().apply_moves("U R2 U F2 U")
        for _ in range(15):
            cur = base.apply_move(rng.choice(HALF_TURN_MOVES))
            self.assertEqual(htr_case(cur, "UD")["label"], "2c3 2e")

        for axis in DR_AXES:
            pool = [m for m in ALL_MOVES if m.axis == axis or m.is_half_turn]
            cube = CubieCube.solved()
            for _ in range(20):
                cube = cube.apply_move(rng.choice(pool))
            info = htr_case(cube, axis)
            self.assertEqual(info["axis"], axis)
            self.assertEqual(info["label"], f"{info['corner_subset']} {info['bad_edges']}e")
            # Half turns preserve exact HTR case
            after_ht = cube.apply_move(rng.choice(HALF_TURN_MOVES))
            self.assertEqual(htr_case(after_ht, axis)["label"], info["label"])

        # Inverse duality: 4a3 <-> 4b3 and 4a4 <-> 4b4
        seen_pairs: set[tuple[str, str]] = set()
        ud_pool = [m for m in ALL_MOVES if m.axis == "UD" or m.is_half_turn]
        for _ in range(400):
            cube = CubieCube.solved()
            for _ in range(20):
                cube = cube.apply_move(rng.choice(ud_pool))
            c_n = htr_case(cube, "UD")["corner_subset"]
            c_i = htr_case(cube.inverse(), "UD")["corner_subset"]
            if c_n in ("4a3", "4a4"):
                seen_pairs.add((c_n, c_i))
        self.assertIn(("4a3", "4b3"), seen_pairs)
        self.assertIn(("4a4", "4b4"), seen_pairs)

    def test_solve_fmcbot_solves_scrambles(self):
        solved_bot = solve_fmcbot("")
        self.assertEqual(solved_bot["htm"], 0)
        self.assertEqual(solved_bot["linear_moves"], "")
        self.assertEqual(solved_bot["niss"], "")

        strictly_shorter = False
        for seed in (0, 1, 2):
            scramble = generate_wca_fmc_scramble(seed=seed)
            opt_only = solve_fmcbot(
                scramble,
                max_eos=12,
                max_drs=8,
                eo_extra_moves=0,
                dr_extra_moves=0,
                htr_extra_moves=0,
                max_htrs_per_dr=2,
                max_niss_eos=0,
                max_niss_drs=0,
                allow_dr_breaking_htr=False,
                allow_htr_breaking_finish=False,
                allow_leave_slice=False,
                allow_end_slice_check=False,
            )
            bot = solve_fmcbot(scramble)
            self.assertGreater(bot["htm"], 0)
            self.assertLessEqual(bot["htm"], 26)
            self.assertLessEqual(bot["htm"], opt_only["htm"])
            if bot["htm"] < opt_only["htm"]:
                strictly_shorter = True
            sol, final_cube, _ = evaluate_niss(scramble, bot["niss"])
            self.assertTrue(final_cube.is_solved())
            self.assertEqual(sol.canceled_htm, bot["htm"])
            self.assertTrue(
                CubieCube.solved().apply_moves(scramble).apply_moves(bot["linear_moves"]).is_solved()
            )
            self.assertIn(bot["eo_axis"], EO_AXES)
            self.assertIn(bot["dr_axis"], DR_AXES)
            self.assertNotEqual(bot["eo_axis"], bot["dr_axis"])
            self.assertEqual(len(bot["phases"]), 4)
        self.assertTrue(strictly_shorter)

        # Verify seed=8 benefits from mid-EO / mid-HTR NISS
        scr8 = generate_wca_fmc_scramble(seed=8)
        bot8 = solve_fmcbot(scr8)
        self.assertLessEqual(bot8["htm"], 22)
        sol8, fc8, _ = evaluate_niss(scr8, bot8["niss"])
        self.assertTrue(fc8.is_solved())
        self.assertEqual(sol8.canceled_htm, bot8["htm"])

    def test_mid_phase_niss_eo_dr_htr(self):
        scramble = generate_wca_fmc_scramble(seed=8)
        s_cube = CubieCube.solved().apply_moves(scramble)
        eos = find_optimal_eos(
            s_cube,
            axes=EO_AXES,
            include_inverse=True,
            max_extra_moves=1,
            max_solutions_per_axis_side=5,
            include_niss=True,
            max_niss_per_axis=6,
        )
        niss_eos = [e for e in eos if e["side"] == "niss"]
        self.assertGreater(len(niss_eos), 0)
        for eo in eos:
            sol, st, _ = evaluate_niss(scramble, eo["niss_notation"])
            self.assertTrue(is_eo(st, eo["axis"]))
            self.assertEqual(sol.step_htm, eo["htm"])

        # Mid-DR NISS (fast 1-move prefix path)
        found_niss_dr = False
        eo_states = [
            "R U F2 D L2 B2 U' R2 D'",
            "R U' L D2 R' U2 L F2",
            "U' R2 D L B2 U R' D2",
        ]
        for eo_seq in eo_states:
            eo_cube = CubieCube.solved().apply_moves(eo_seq)
            if not is_eo(eo_cube, "FB"):
                continue
            dr_res = find_optimal_drs(
                eo_cube,
                eo_axis="FB",
                dr_axis="UD",
                include_inverse=True,
                include_niss=True,
                max_niss_prefix=1,
                max_solutions=10,
                max_extra_moves=1,
            )
            self.assertGreater(len(dr_res["solutions"]), 0)
            for item in dr_res["solutions"]:
                _, st, _ = evaluate_niss(eo_seq, item["niss_notation"])
                self.assertTrue(is_dr(st, "UD"))
                if item["side"] == "niss":
                    found_niss_dr = True
        self.assertTrue(found_niss_dr)

        # Mid-HTR NISS and max_target_htm cap
        dr_cube = CubieCube.solved().apply_moves("U R2 U F2 U")
        htr_res = find_optimal_htrs(
            dr_cube,
            axis="UD",
            include_inverse=True,
            include_niss=True,
            max_solutions=20,
            max_extra_moves=2,
        )
        self.assertTrue(any(item["side"] == "niss" for item in htr_res["solutions"]))
        for item in htr_res["solutions"]:
            _, st, _ = evaluate_niss("U R2 U F2 U", item["niss_notation"])
            self.assertTrue(is_htr(st))

        cap = htr_res["optimal_htm"]
        capped = find_optimal_htrs(
            dr_cube,
            axis="UD",
            include_inverse=True,
            include_niss=True,
            max_solutions=20,
            max_extra_moves=2,
            max_target_htm=cap,
        )
        for item in capped["solutions"]:
            self.assertLessEqual(item["htm"], cap)

    def test_fmcbot_dr_breaking_htr_and_htr_breaking_finish_triggers(self):
        from fmc_engine.solvers import _find_dr_breaking_htrs

        # DR-breaking HTR trigger: R U R' F2 L D' L' (UD DR -> HTR in 7 HTM vs 8 optimal DR-preserving)
        dr_break_scr = "L D L' F2 R U' R'"
        ud_cube = CubieCube.solved().apply_moves(dr_break_scr)
        self.assertTrue(is_dr(ud_cube, "UD"))
        ud_opt = find_optimal_htrs(ud_cube, axis="UD", include_inverse=True, include_niss=True)
        ud_trigs = _find_dr_breaking_htrs(ud_cube, axis="UD", max_total_htm=8, max_solutions=4)
        self.assertGreater(len(ud_trigs), 0)
        self.assertEqual(ud_trigs[0]["htm"], 7)
        self.assertLess(ud_trigs[0]["htm"], ud_opt["optimal_htm"])
        _, ud_after, _ = evaluate_niss(dr_break_scr, ud_trigs[0]["niss_notation"])
        self.assertTrue(is_htr(ud_after))

        with_db = solve_fmcbot(
            dr_break_scr,
            allow_long_dr_short_htr=False,
            allow_long_htr_short_finish=False,
            allow_dr_breaking_htr=True,
            allow_htr_breaking_finish=False,
        )
        self.assertEqual(with_db["htm"], 7)
        self.assertIn("DR-breaking", with_db["niss"])
        sol_db, fc_db, _ = evaluate_niss(dr_break_scr, with_db["niss"])
        self.assertTrue(fc_db.is_solved())
        self.assertEqual(sol_db.canceled_htm, with_db["htm"])

        # Rotated axis check (FB DR conjugated from UD trigger)
        fb_scr = "L B L' D2 R F' R'"
        fb_cube = CubieCube.solved().apply_moves(fb_scr)
        self.assertTrue(is_dr(fb_cube, "FB"))
        fb_opt = find_optimal_htrs(fb_cube, axis="FB", include_inverse=True, include_niss=True)
        fb_trigs = _find_dr_breaking_htrs(fb_cube, axis="FB", max_total_htm=8, max_solutions=4)
        self.assertGreater(len(fb_trigs), 0)
        self.assertEqual(fb_trigs[0]["htm"], 7)
        self.assertLess(fb_trigs[0]["htm"], fb_opt["optimal_htm"])
        _, fb_after, _ = evaluate_niss(fb_scr, fb_trigs[0]["niss_notation"])
        self.assertTrue(is_htr(fb_after))

        # HTR-breaking finish triggers: R L U2 R L (5 vs 9) and R L U2 F2 R L (6 vs 8)
        for scr, expected_htm, min_pure_htm in (
            ("L' R' U2 L' R'", 5, 8),
            ("L' R' F2 U2 L' R'", 6, 8),
        ):
            pure_bot = solve_fmcbot(
                scr,
                max_eo_htm=None,
                max_niss_eos=0,
                allow_long_dr_short_htr=False,
                allow_long_htr_short_finish=False,
                allow_htr_breaking_finish=False,
                allow_leave_slice=False,
            )
            trig_bot = solve_fmcbot(scr, allow_htr_breaking_finish=True)
            self.assertGreaterEqual(pure_bot["htm"], min_pure_htm)
            self.assertEqual(trig_bot["htm"], expected_htm)
            self.assertLess(trig_bot["htm"], pure_bot["htm"])
            self.assertIn("HTR-breaking", trig_bot["niss"])
            sol_t, fc_t, _ = evaluate_niss(scr, trig_bot["niss"])
            self.assertTrue(fc_t.is_solved())
            self.assertEqual(sol_t.canceled_htm, trig_bot["htm"])

    def test_fmcbot_leave_slice_and_end_slice_optimization(self):
        from fmc_engine.moves import format_moves, invert_moves
        from fmc_engine.solvers import _insert_slices_for_center, _solve_leave_slice_any_center

        # End-of-solve slice optimization on a redundant-slice solution (11 -> 5 HTM)
        sol_red = "R F U D' R2 L2 F2 B2 U' D L'"
        scr_red = format_moves(invert_moves(parse_moves(sol_red)))
        opt = optimize_solution_with_slices(scr_red, sol_red, max_slices=4)
        self.assertEqual(opt["htm"], 5)
        self.assertEqual(opt["saved"], 6)
        self.assertGreaterEqual(len(opt["notes"]), 1)
        self.assertTrue(
            CubieCube.solved().apply_moves(scr_red).apply_moves(opt["moves"]).is_solved()
        )

        # Already-optimal 3-move solution stays unchanged
        opt_short = optimize_solution_with_slices("R U F", "F' U' R'", max_slices=4)
        self.assertEqual(opt_short["htm"], 3)
        self.assertEqual(opt_short["saved"], 0)

        # Generalized leave-slice + slice insertions across all 4 center offsets on all 3 axes
        for ax, dr_seq in (
            ("UD", "U R2 F2 D' L2 U2 B2 R2 D"),
            ("FB", "F R2 U2 B' L2 F2 D2 R2 B"),
            ("RL", "R U2 F2 L' D2 R2 B2 U2 L"),
        ):
            dr_cube = CubieCube.solved().apply_moves(dr_seq)
            self.assertTrue(is_dr(dr_cube, ax))
            for crot in (0, 1, 2, 3):
                ls_moves = _solve_leave_slice_any_center(
                    dr_cube, axis=ax, max_bound=10, center_rot=crot
                )
                self.assertIsNotNone(ls_moves)
                ins = _insert_slices_for_center(
                    dr_cube, ls_moves, axis=ax, center_rot=crot, max_slices=4
                )
                self.assertIsNotNone(ins)
                self.assertTrue(dr_cube.apply_moves(ins["moves"]).is_solved())

        # Full FMCbot on a leave-slice drill scramble (centers_e2=True)
        drill = generate_leave_slice_drill(axis="UD", centers_e2=True, seed=7)
        bot = solve_fmcbot(
            drill["scramble"],
            allow_leave_slice=True,
            allow_end_slice_check=True,
        )
        self.assertIn("slice_optimization", bot)
        sol_b, fc_b, _ = evaluate_niss(drill["scramble"], bot["niss"])
        self.assertTrue(fc_b.is_solved())
        self.assertEqual(sol_b.canceled_htm, bot["htm"])
        self.assertLessEqual(bot["htm"], drill["optimal_inserted_htm"])

    def test_suboptimal_dr_and_htr_max_extra_moves(self):
        eo_cube = CubieCube.solved().apply_moves("R U F2 D L2 B2 U' R2 D'")
        with self.assertRaises(ValueError):
            find_optimal_drs(eo_cube, eo_axis="FB", dr_axis="UD", max_extra_moves=-1)
        dr_res = find_optimal_drs(
            eo_cube,
            eo_axis="FB",
            dr_axis="UD",
            include_inverse=True,
            include_niss=False,
            max_solutions=10,
            max_extra_moves=1,
        )
        self.assertGreater(len(dr_res["solutions"]), 0)
        for item in dr_res["solutions"]:
            self.assertGreaterEqual(item["htm"], dr_res["optimal_htm"])
            self.assertLessEqual(item["htm"], dr_res["optimal_htm"] + 1)
            _, st, _ = evaluate_niss(
                "R U F2 D L2 B2 U' R2 D'", item["niss_notation"]
            )
            self.assertTrue(is_dr(st, "UD"))

        dr_cube = CubieCube.solved().apply_moves("U R2 U F2 U")
        with self.assertRaises(ValueError):
            find_optimal_htrs(dr_cube, axis="UD", max_extra_moves=-1)
        htr_res = find_optimal_htrs(
            dr_cube,
            axis="UD",
            include_inverse=True,
            include_niss=True,
            max_solutions=12,
            max_extra_moves=1,
        )
        self.assertGreater(len(htr_res["solutions"]), 0)
        for item in htr_res["solutions"]:
            self.assertGreaterEqual(item["htm"], htr_res["optimal_htm"])
            self.assertLessEqual(item["htm"], htr_res["optimal_htm"] + 1)
            _, st, _ = evaluate_niss("U R2 U F2 U", item["niss_notation"])
            self.assertTrue(is_htr(st))

    def test_find_optimal_drs_from_scramble(self):
        solved_res = find_optimal_drs_from_scramble("")
        self.assertEqual(solved_res["optimal_any_htm"], 0)
        self.assertEqual(set(solved_res["by_axis"].keys()), set(DR_AXES))
        for ax in DR_AXES:
            self.assertEqual(solved_res["by_axis"][ax]["optimal_htm"], 0)

        scramble = generate_wca_fmc_scramble(seed=5)
        res = find_optimal_drs_from_scramble(scramble)
        self.assertEqual(set(res["by_axis"].keys()), set(DR_AXES))
        self.assertGreaterEqual(len(res["best_solutions"]), 3)
        for item in res["best_solutions"]:
            self.assertIn(item["eo_axis"], EO_AXES)
            self.assertIn(item["dr_axis"], DR_AXES)
            self.assertNotEqual(item["eo_axis"], item["dr_axis"])
            sol, st, _ = evaluate_niss(scramble, item["niss_notation"])
            self.assertTrue(is_dr(st, item["dr_axis"]))
            self.assertEqual(sol.canceled_htm, item["total_htm"])
            self.assertGreaterEqual(item["eo_htm"], 0)
            self.assertGreaterEqual(item["dr_htm"], 0)
            self.assertTrue(item["htr_case"])

    def test_fmcbot_eo_up_to_5_and_search_breadth(self):
        scramble = generate_wca_fmc_scramble(seed=0)
        s_cube = CubieCube.solved().apply_moves(scramble)
        eos = find_optimal_eos(
            s_cube,
            axes=EO_AXES,
            include_inverse=True,
            max_solutions_per_axis_side=60,
            include_niss=True,
            max_niss_per_axis=20,
            max_htm=5,
        )
        self.assertGreater(len(eos), 50)
        self.assertTrue(any(item["htm"] == 5 for item in eos))
        self.assertTrue(all(item["htm"] <= 5 for item in eos))
        for item in eos[:25]:
            sol, st, _ = evaluate_niss(scramble, item["niss_notation"])
            self.assertTrue(is_eo(st, item["axis"]))
            self.assertEqual(sol.step_htm, item["htm"])

        bot = solve_fmcbot(scramble)
        self.assertGreater(bot["eos_checked"], 200)
        self.assertGreater(bot["drs_checked"], 500)
        self.assertIn("htrs_checked", bot)
        sol, fc, _ = evaluate_niss(scramble, bot["niss"])
        self.assertTrue(fc.is_solved())
        self.assertEqual(sol.canceled_htm, bot["htm"])

    def test_fmcbot_long_dr_short_htr_and_long_htr_short_finish(self):
        from fmc_engine.solvers import _find_longer_htrs_with_short_finish

        # Verify _find_longer_htrs_with_short_finish finds valid longer HTRs with fin_lb <= 6
        dr_scr = "R2 U R2 F2 D R2 D' L2 U2 R2"
        dr_cube = CubieCube.solved().apply_moves(dr_scr)
        self.assertTrue(is_dr(dr_cube, "UD"))
        htr_opt = find_optimal_htrs(dr_cube, axis="UD", include_inverse=True, include_niss=True)
        long_htrs = _find_longer_htrs_with_short_finish(
            dr_cube,
            axis="UD",
            min_d=htr_opt["optimal_htm"] + 1,
            max_d=htr_opt["optimal_htm"] + 4,
            max_fin_lb=6,
            max_results=8,
            node_budget=8000,
        )
        for item in long_htrs:
            self.assertLessEqual(item["fin_lb"], 6)
            self.assertTrue(item.get("is_long_short_fin"))
            _, st, _ = evaluate_niss(dr_scr, item["niss_notation"])
            self.assertTrue(is_htr(st))

        # Verify FMCbot handles a scramble with a 12m EO+DR -> short HTR and solves with 4 phases
        scr = generate_wca_fmc_scramble(seed=6)
        bot = solve_fmcbot(scr)
        sol, fc, _ = evaluate_niss(scr, bot["niss"])
        self.assertTrue(fc.is_solved())
        self.assertEqual(sol.canceled_htm, bot["htm"])
        self.assertEqual(len(bot["phases"]), 4)
        self.assertLessEqual(bot["htm"], 22)

    def test_fmcbot_heavy_niss_and_full_dr_finish_lookahead(self):
        from fmc_engine.solvers import (
            _dr_full_finish_lb,
            _get_dr_finish_tables,
            _get_dr_to_htr_tables,
        )
        from fmc_engine.scrambles import generate_dr_finish_drill

        key_to_h, c_map, _, e_map, _, htr_dist = _get_dr_to_htr_tables()
        cp_to_idx, _, cp_dist, ud_to_idx, _, ud_dist, e_to_idx, _, e_dist = _get_dr_finish_tables()
        for seed in (1, 2, 3):
            drill = generate_dr_finish_drill(axis="UD", min_finish_htm=10, max_finish_htm=13, seed=seed)
            c = CubieCube.solved().apply_moves(drill["scramble"])
            lb = _dr_full_finish_lb(
                c,
                key_to_h,
                c_map,
                e_map,
                htr_dist,
                cp_to_idx,
                cp_dist,
                ud_to_idx,
                ud_dist,
                e_to_idx,
                e_dist,
                {},
                False,
            )
            self.assertGreaterEqual(lb, 0)
            self.assertLessEqual(lb, drill["optimal_finish_htm"])

        scr = generate_wca_fmc_scramble(seed=0)
        bot = solve_fmcbot(scr)
        self.assertGreater(bot["niss_eos_checked"], 100)
        self.assertGreater(bot["eos_checked"], 200)
        self.assertGreater(bot["drs_checked"], 500)
        self.assertGreater(bot["htrs_checked"], 0)
        self.assertEqual(len(bot["phases"]), 4)
        sol, fc, _ = evaluate_niss(scr, bot["niss"])
        self.assertTrue(fc.is_solved())
        self.assertEqual(sol.canceled_htm, bot["htm"])

        # Verify None caps work across EO, DR, and HTR solvers
        s_cube = CubieCube.solved().apply_moves(scr)
        eos_uncapped = find_optimal_eos(
            s_cube,
            axes=EO_AXES,
            include_inverse=True,
            max_solutions_per_axis_side=None,
            include_niss=True,
            max_niss_per_axis=None,
            max_htm=5,
        )
        self.assertGreater(len(eos_uncapped), 200)
        eo_cube = CubieCube.solved().apply_moves("R U F2 D L2 B2 U' R2 D'")
        drs_uncapped = find_optimal_drs(
            eo_cube,
            eo_axis="FB",
            dr_axis="UD",
            include_inverse=True,
            include_niss=True,
            max_solutions=None,
            max_extra_moves=0,
        )
        self.assertGreater(len(drs_uncapped["solutions"]), 0)
        dr_cube = CubieCube.solved().apply_moves("U R2 U F2 U")
        htrs_uncapped = find_optimal_htrs(
            dr_cube,
            axis="UD",
            include_inverse=True,
            include_niss=True,
            max_solutions=None,
            max_extra_moves=0,
        )
        self.assertGreater(len(htrs_uncapped["solutions"]), 0)


if __name__ == "__main__":
    unittest.main()
