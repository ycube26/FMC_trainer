import unittest

from fmc_engine.cube import CubieCube
from fmc_engine.moves import cancel_moves, parse_moves
from fmc_engine.niss import evaluate_niss
from fmc_engine.scrambles import (
    generate_double_slice_drill,
    generate_dr_drill,
    generate_dr_finish_drill,
    generate_eo_drill,
    generate_htr_drill,
    generate_htr_recognition_drill,
    generate_htr_reduction_drill,
    generate_leave_slice_drill,
    generate_wca_fmc_scramble,
)
from fmc_engine.solvers import dr_to_htr_distance, eo_distance, htr_case
from fmc_engine.subgroups import DR_AXES, dr_status, eo_status, is_dr, is_eo, is_htr


class TestScrambles(unittest.TestCase):
    def test_wca_fmc_scramble_format_and_no_cancellations(self):
        for seed in range(10):
            s = generate_wca_fmc_scramble(inner_length=18, seed=seed)
            self.assertTrue(s.startswith("R' U' F "))
            self.assertTrue(s.endswith(" R' U' F"))
            moves = parse_moves(s)
            self.assertEqual(len(moves), 24)
            self.assertEqual(len(cancel_moves(moves)), len(moves))

    def test_eo_drill_generator(self):
        drill = generate_eo_drill(axis="RL", min_depth=3, max_depth=5, seed=42)
        cube = CubieCube.solved().apply_moves(drill["scramble"])
        d = eo_distance(cube, "RL")
        self.assertEqual(d, drill["optimal_eo_htm"])
        self.assertGreaterEqual(d, 3)
        self.assertLessEqual(d, 5)
        self.assertEqual(len(drill["bad_edges"]), len(drill["bad_edges"]))
        self.assertGreater(len(drill["optimal_eos"]), 0)

    def test_eo_drill_all_axes(self):
        drill = generate_eo_drill(seed=42)
        cube = CubieCube.solved().apply_moves(drill["scramble"])
        self.assertEqual(drill["axis"], "ALL")
        self.assertEqual(drill["axes"], ["FB", "RL", "UD"])
        self.assertEqual(set(drill["optimal_eo_by_axis"].keys()), {"FB", "RL", "UD"})
        dists = []
        for ax in ("FB", "RL", "UD"):
            d = eo_distance(cube, ax)
            self.assertEqual(d, drill["optimal_eo_by_axis"][ax])
            self.assertGreaterEqual(d, 1)
            dists.append(d)
        self.assertEqual(min(dists), drill["optimal_eo_htm"])
        self.assertGreaterEqual(drill["optimal_eo_htm"], 3)
        self.assertLessEqual(drill["optimal_eo_htm"], 5)
        self.assertEqual({item["axis"] for item in drill["optimal_eos"]}, {"FB", "RL", "UD"})

    def test_dr_drill_generator(self):
        single_eo_count = 0
        for seed in range(50):
            drill = generate_dr_drill(axis="UD", eo_axis="FB", seed=seed)
            cube = CubieCube.solved().apply_moves(drill["scramble"])
            self.assertTrue(is_eo(cube, "FB"))
            self.assertFalse(dr_status(cube)["is_any_dr"])
            if eo_status(cube)["solved_axes"] == ["FB"]:
                single_eo_count += 1
        self.assertGreaterEqual(single_eo_count, 45)

    def test_dr_finish_drill_generator(self):
        for axis in DR_AXES:
            drill = generate_dr_finish_drill(
                axis=axis, min_finish_htm=12, max_finish_htm=15, seed=42
            )
            cube = CubieCube.solved().apply_moves(drill["scramble"])
            self.assertTrue(is_dr(cube, axis))
            self.assertFalse(is_htr(cube))
            self.assertEqual(drill["dr_axis"], axis)
            self.assertGreaterEqual(drill["optimal_finish_htm"], 12)
            self.assertLessEqual(drill["optimal_finish_htm"], 15)
            finish_moves = parse_moves(drill["optimal_finish"])
            self.assertEqual(len(finish_moves), drill["optimal_finish_htm"])
            self.assertTrue(all(m.axis == axis or m.is_half_turn for m in finish_moves))
            self.assertTrue(cube.apply_moves(finish_moves).is_solved())

    def test_leave_slice_drill_generator(self):
        expected_slice = {"UD": "E", "FB": "S", "RL": "M"}
        for axis in DR_AXES:
            for use_e2 in (False, True):
                drill = generate_leave_slice_drill(
                    axis=axis,
                    min_skeleton_htm=11,
                    max_skeleton_htm=13,
                    max_insertion_delta=2,
                    centers_e2=use_e2,
                    seed=42,
                )
                cube = CubieCube.solved().apply_moves(drill["scramble"])
                self.assertTrue(is_dr(cube, axis))
                self.assertFalse(is_htr(cube))
                self.assertEqual(drill["dr_axis"], axis)
                self.assertEqual(drill["slice_name"], expected_slice[axis])
                self.assertEqual(drill["centers_e2"], use_e2)
                self.assertGreaterEqual(drill["skeleton_htm"], 11)
                self.assertLessEqual(drill["skeleton_htm"], 13)
                self.assertLessEqual(drill["optimal_delta"], 2)
                self.assertGreater(len(drill["optimal_insertions"]), 0)

                after_skel = cube.apply_moves(drill["skeleton"])
                self.assertFalse(after_skel.is_solved())
                if use_e2:
                    expected_offset = f"{expected_slice[axis]}2"
                    self.assertEqual(drill["center_offset"], expected_offset)
                    self.assertTrue(drill["remaining_label"].endswith(f"+ {expected_offset}"))
                    self.assertTrue(is_htr(after_skel))
                else:
                    self.assertIsNone(drill["center_offset"])
                    self.assertEqual(after_skel.skeleton_summary()["unsolved_corners"], 0)
                    self.assertIn(after_skel.skeleton_summary()["label"], ("3e", "2e2e"))

                for item in drill["optimal_insertions"]:
                    moves = parse_moves(item["moves"])
                    self.assertEqual(len(moves), drill["optimal_inserted_htm"])
                    self.assertTrue(all(m.axis == axis or m.is_half_turn for m in moves))
                    self.assertTrue(cube.apply_moves(moves).is_solved())

    def test_double_slice_drill_generator(self):
        expected_slice = {"UD": "E", "FB": "S", "RL": "M"}
        slice_edges = {
            "E": {8, 9, 10, 11},
            "S": {0, 2, 4, 6},
            "M": {1, 3, 5, 7},
        }
        for axis in DR_AXES:
            for use_e2 in (False, True):
                drill = generate_double_slice_drill(
                    axis=axis,
                    min_skeleton_htm=10,
                    max_skeleton_htm=12,
                    max_insertion_delta=3,
                    centers_e2=use_e2,
                    seed=42,
                )
                cube = CubieCube.solved().apply_moves(drill["scramble"])
                self.assertTrue(is_dr(cube, axis))
                self.assertFalse(is_htr(cube))
                self.assertEqual(drill["dr_axis"], axis)
                self.assertEqual(drill["dr_slice_name"], expected_slice[axis])
                self.assertNotEqual(drill["other_slice_name"], drill["dr_slice_name"])
                self.assertEqual(
                    drill["slice_names"],
                    [drill["dr_slice_name"], drill["other_slice_name"]],
                )
                self.assertEqual(drill["centers_e2"], use_e2)
                self.assertGreaterEqual(drill["skeleton_htm"], 10)
                self.assertLessEqual(drill["skeleton_htm"], 12)
                self.assertLessEqual(drill["optimal_delta"], 3)
                self.assertGreater(len(drill["optimal_insertions"]), 0)

                after_skel = cube.apply_moves(drill["skeleton"])
                self.assertFalse(after_skel.is_solved())
                self.assertTrue(is_htr(after_skel))
                if use_e2:
                    expected_offset = f"{expected_slice[axis]}2"
                    self.assertEqual(drill["center_offset"], expected_offset)
                    self.assertTrue(drill["remaining_label"].endswith(f"+ {expected_offset}"))
                else:
                    self.assertIsNone(drill["center_offset"])
                    self.assertEqual(after_skel.skeleton_summary()["unsolved_corners"], 0)
                    unsolved_e = {i for i in range(12) if after_skel.ep[i] != i}
                    s_dr = slice_edges[drill["dr_slice_name"]]
                    s_other = slice_edges[drill["other_slice_name"]]
                    s_third = next(v for k, v in slice_edges.items() if k not in drill["slice_names"])
                    self.assertTrue(unsolved_e & s_dr)
                    self.assertTrue(unsolved_e & s_other)
                    self.assertFalse(unsolved_e & s_third)

                for item in drill["optimal_insertions"]:
                    moves = parse_moves(item["moves"])
                    self.assertEqual(len(moves), drill["optimal_inserted_htm"])
                    self.assertTrue(all(m.axis == axis or m.is_half_turn for m in moves))
                    self.assertTrue(cube.apply_moves(moves).is_solved())

    def test_slice_drills_centers_e2_half_the_time(self):
        ls_e2 = sum(
            1 for seed in range(20) if generate_leave_slice_drill(axis="UD", seed=seed)["centers_e2"]
        )
        ds_e2 = sum(
            1 for seed in range(20) if generate_double_slice_drill(axis="UD", seed=seed)["centers_e2"]
        )
        self.assertGreaterEqual(ls_e2, 5)
        self.assertLessEqual(ls_e2, 15)
        self.assertGreaterEqual(ds_e2, 5)
        self.assertLessEqual(ds_e2, 15)

    def test_htr_drill_generator(self):
        drill = generate_htr_drill(min_finish_htm=10, max_finish_htm=14, seed=42)
        cube = CubieCube.solved().apply_moves(drill["scramble"])
        self.assertTrue(is_htr(cube))
        self.assertGreaterEqual(drill["optimal_finish_htm"], 10)
        self.assertLessEqual(drill["optimal_finish_htm"], 14)
        finish_moves = parse_moves(drill["optimal_finish"])
        self.assertTrue(all(m.is_half_turn for m in finish_moves))
        self.assertTrue(cube.apply_moves(finish_moves).is_solved())

    def test_htr_reduction_drill_generator(self):
        for axis in DR_AXES:
            drill = generate_htr_reduction_drill(axis=axis, min_depth=7, max_depth=10, seed=42)
            cube = CubieCube.solved().apply_moves(drill["scramble"])
            self.assertTrue(is_dr(cube, axis))
            self.assertFalse(is_htr(cube))
            self.assertEqual(drill["dr_axis"], axis)
            self.assertGreaterEqual(drill["optimal_htr_htm"], 7)
            self.assertLessEqual(drill["optimal_htr_htm"], 10)
            self.assertGreater(len(drill["optimal_htrs"]), 0)
            for item in drill["optimal_htrs"]:
                sol, normal_state, _ = evaluate_niss(drill["scramble"], item["niss_notation"])
                self.assertTrue(is_htr(normal_state))
                self.assertEqual(sol.step_htm, drill["optimal_htr_htm"])
                self.assertTrue(
                    all(t.move.axis == axis or t.move.is_half_turn for t in sol.tokens)
                )

    def test_htr_recognition_drill_generator(self):
        for axis in DR_AXES:
            drill = generate_htr_recognition_drill(axis=axis, seed=42)
            cube = CubieCube.solved().apply_moves(drill["scramble"])
            self.assertTrue(is_dr(cube, axis))
            self.assertEqual(dr_status(cube)["solved_axes"], [axis])
            self.assertFalse(is_htr(cube))
            self.assertEqual(drill["dr_axis"], axis)
            case = htr_case(cube, axis=axis)
            self.assertEqual(drill["htr_case"], case["label"])
            self.assertEqual(drill["corner_subset"], case["corner_subset"])
            self.assertEqual(drill["bad_edges"], case["bad_edges"])
            self.assertEqual(drill["optimal_htr_htm"], dr_to_htr_distance(cube, axis=axis))


if __name__ == "__main__":
    unittest.main()
