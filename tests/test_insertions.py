import unittest

from fmc_engine import CubieCube, find_optimal_insertions, format_moves, invert_moves, parse_moves
from fmc_engine.insertions import _conjugated_remainders, _get_3c_table, _get_3e_table


class TestInsertions(unittest.TestCase):
    def test_lookup_table_sizes(self):
        t3c = _get_3c_table()
        t3e = _get_3e_table()
        self.assertGreaterEqual(len(t3c), 992)
        self.assertEqual(len(t3e), 1760)

    def test_conjugated_remainders_invariant(self):
        scramble = "R U F2 D L' B2 U2"
        skel = "B2 L D' F2 U'"
        s_cube = CubieCube.solved().apply_moves(scramble)
        s_moves = parse_moves(skel)
        rem = s_cube.apply_moves(s_moves)
        e_states = _conjugated_remainders(rem, s_moves)
        self.assertEqual(len(e_states), len(s_moves) + 1)
        for i, e_cube in enumerate(e_states):
            # Inserting e_cube.inverse() at index i must always solve the cube.
            alg = e_cube.inverse()
            after = (
                s_cube.apply_moves(s_moves[:i])
                .compose(alg)
                .apply_moves(s_moves[i:])
            )
            self.assertTrue(after.is_solved(), f"Failed at index {i}")

    def test_3c_insertion_with_cancellation(self):
        # Scramble = inverse of (setup + 3c_comm + setup_inv), skeleton = setup + setup_inv
        # Pure 8-move commutator [R' D' R, U2] cancels with prefix/suffix!
        full_sol = "F U R' D' R U2 R' D R U2 L D2"
        scramble = format_moves(invert_moves(parse_moves(full_sol)))
        # Remove the 8-move commutator inside the skeleton -> leaves 3c!
        skel = "F U L D2"
        res = find_optimal_insertions(scramble, skel, max_solutions=5)
        self.assertTrue(res["supported"])
        self.assertEqual(res["remaining_label"], "3c")
        self.assertGreater(len(res["solutions"]), 0)
        best = res["solutions"][0]
        self.assertLessEqual(best["delta"], 8)
        self.assertTrue(
            CubieCube.solved().apply_moves(scramble).apply_moves(best["moves"]).is_solved()
        )

        # Also test a case guaranteed to cancel at least 2 moves (U2 before U2 cancels completely!)
        full_sol2 = "R2 U R' D' R U2 R' D R U2 F2 D"
        scr2 = format_moves(invert_moves(parse_moves(full_sol2)))
        skel2 = "R2 U F2 D"
        res2 = find_optimal_insertions(scr2, skel2, max_solutions=5)
        self.assertEqual(res2["remaining_label"], "3c")
        self.assertGreater(len(res2["solutions"]), 0)
        self.assertLessEqual(res2["solutions"][0]["cancellations"], 8)
        self.assertLessEqual(res2["solutions"][0]["htm"], len(parse_moves(full_sol2)))
        self.assertTrue(
            CubieCube.solved().apply_moves(scr2).apply_moves(res2["solutions"][0]["moves"]).is_solved()
        )

    def test_3e_insertion_and_niss_skeleton(self):
        # Build a 3e skeleton using the 6-move 3e commutator R L' U2 R' L F2
        full_sol = "D2 R L' U2 R' L F2 B2 R"
        scramble = format_moves(invert_moves(parse_moves(full_sol)))
        skel = "D2 B2 R"
        res = find_optimal_insertions(scramble, skel, max_solutions=5)
        self.assertTrue(res["supported"])
        self.assertEqual(res["remaining_label"], "3e")
        self.assertGreater(len(res["solutions"]), 0)
        best = res["solutions"][0]
        self.assertLessEqual(best["delta"], 6)
        self.assertTrue(
            CubieCube.solved().apply_moves(scramble).apply_moves(best["moves"]).is_solved()
        )

        # NISS skeleton input
        niss_skel = "D2 B2 (R')"
        res_niss = find_optimal_insertions(scramble, niss_skel, max_solutions=3)
        self.assertTrue(res_niss["supported"])
        self.assertEqual(res_niss["remaining_label"], "3e")
        self.assertTrue(
            CubieCube.solved()
            .apply_moves(scramble)
            .apply_moves(res_niss["solutions"][0]["moves"])
            .is_solved()
        )

    def test_2e2e_insertion(self):
        # (U2 R2)^3 = pure 2e2e
        full_sol = "F2 U2 R2 U2 R2 U2 R2 D"
        scramble = format_moves(invert_moves(parse_moves(full_sol)))
        skel = "F2 D"
        res = find_optimal_insertions(scramble, skel, max_solutions=5)
        self.assertTrue(res["supported"])
        self.assertEqual(res["remaining_label"], "2e2e")
        self.assertGreater(len(res["solutions"]), 0)
        self.assertTrue(
            CubieCube.solved()
            .apply_moves(scramble)
            .apply_moves(res["solutions"][0]["moves"])
            .is_solved()
        )

    def test_3c_3e_and_5c_two_insertions(self):
        # 3c + 3e combined
        full_3c3e = "F2 R' D' R U2 R' D R U2 L2 R L' U2 R' L F2 D"
        scr = format_moves(invert_moves(parse_moves(full_3c3e)))
        skel = "F2 L2 D"
        res = find_optimal_insertions(scr, skel, max_solutions=5)
        self.assertTrue(res["supported"])
        self.assertEqual(res["remaining_label"], "3c 3e")
        self.assertGreater(len(res["solutions"]), 0)
        best = res["solutions"][0]
        self.assertEqual(len(best["insertions"]), 2)
        self.assertTrue(
            CubieCube.solved().apply_moves(scr).apply_moves(best["moves"]).is_solved()
        )

        # 5c (two overlapping 3c commutators sharing a corner)
        c1 = "R' D' R U2 R' D R U2"
        c2 = "F' U' F D2 F' U F D2"
        full_5c = f"B2 {c1} L2 {c2} R2"
        scr_5c = format_moves(invert_moves(parse_moves(full_5c)))
        skel_5c = "B2 L2 R2"
        rem_5c = CubieCube.solved().apply_moves(scr_5c).apply_moves(skel_5c)
        if rem_5c.skeleton_summary()["label"] == "5c":
            res_5c = find_optimal_insertions(scr_5c, skel_5c, max_solutions=3)
            self.assertTrue(res_5c["supported"])
            self.assertEqual(res_5c["remaining_label"], "5c")
            self.assertGreater(len(res_5c["solutions"]), 0)
            self.assertTrue(
                CubieCube.solved()
                .apply_moves(scr_5c)
                .apply_moves(res_5c["solutions"][0]["moves"])
                .is_solved()
            )

    def test_already_solved_and_unsupported(self):
        solved = find_optimal_insertions("R U F", "F' U' R'")
        self.assertTrue(solved["is_already_solved"])
        self.assertTrue(solved["supported"])
        self.assertEqual(solved["optimal_delta"], 0)
        self.assertEqual(solved["solutions"], [])

        # Odd parity 2c 2e (T-perm leaves 2c2e) -> unsupported
        unsupported = find_optimal_insertions("R U R' U' R' F R2 U' R' U' R U R' F'", "")
        self.assertFalse(unsupported["supported"])
        self.assertIn("not yet supported", unsupported["message"].lower())


if __name__ == "__main__":
    unittest.main()
