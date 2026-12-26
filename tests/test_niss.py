import random
import unittest

from fmc_engine.cube import CubieCube
from fmc_engine.moves import ALL_MOVES, format_moves
from fmc_engine.niss import NissParseError, evaluate_niss, parse_niss, trace_niss


class TestNiss(unittest.TestCase):
    def test_parse_multiline_with_comments(self):
        text = """
        R U // EO on FB
        (F' D2) # switch to inverse
        L2 B'
        """
        sol = parse_niss(text)
        self.assertEqual(format_moves(sol.normal_moves), "R U L2 B'")
        self.assertEqual(format_moves(sol.inverse_moves), "F' D2")
        self.assertEqual(format_moves(sol.raw_linear_moves), "R U L2 B' D2 F")
        self.assertEqual(sol.raw_htm, 6)
        self.assertEqual(sol.canceled_htm, 6)
        self.assertEqual(sol.step_htm, 6)
        self.assertEqual(sol.cancellations, 0)
        self.assertTrue(sol.is_wca_legal_length)
        self.assertEqual(sol.tokens[0].comment, "EO on FB")
        self.assertEqual(sol.tokens[2].side, "inverse")
        self.assertEqual(sol.tokens[2].comment, "switch to inverse")

    def test_seam_cancellations(self):
        sol = parse_niss("R U (U)")
        self.assertEqual(format_moves(sol.raw_linear_moves), "R U U'")
        self.assertEqual(format_moves(sol.linear_moves), "R")
        self.assertEqual(sol.raw_htm, 3)
        self.assertEqual(sol.canceled_htm, 1)
        self.assertEqual(sol.step_htm, 3)
        self.assertEqual(sol.cancellations, 2)

    def test_parse_errors(self):
        for bad in ("(R U", "R U)", "(R (U))", "(X)", "R Q"):
            with self.assertRaises(NissParseError):
                parse_niss(bad)

    def test_linear_equivalence_and_inverse_duality(self):
        rng = random.Random(1234)
        for _ in range(25):
            scr = [rng.choice(ALL_MOVES) for _ in range(15)]
            norm = [rng.choice(ALL_MOVES) for _ in range(5)]
            inv = [rng.choice(ALL_MOVES) for _ in range(4)]
            niss_text = f"{format_moves(norm)} ({format_moves(inv)})"
            sol, n_state, i_state = evaluate_niss(scr, niss_text)

            self.assertEqual(n_state.inverse(), i_state)

            linear_state = (
                CubieCube.solved().apply_moves(scr).apply_moves(sol.linear_moves)
            )
            # NISS state equals linear state conjugated by I: S · N · I^-1
            # vs I^-1 · S · N! When n_state is solved, both are solved!
            # Check exact relation: I · n_state · I^-1 == S · N · I^-1 == linear_state.
            i_cube = CubieCube.solved().apply_moves(sol.inverse_moves)
            self.assertEqual(i_cube.compose(n_state).compose(i_cube.inverse()), linear_state)

    def test_solved_check_via_niss(self):
        scramble = "R U2 F' D L2 B'"
        # Split inverse of scramble across normal and inverse sides!
        # Full solution: B L2 D' F U2 R'
        sol, n_state, i_state = evaluate_niss(scramble, "B L2 D' (R U2 F')")
        self.assertTrue(n_state.is_solved())
        self.assertTrue(i_state.is_solved())
        self.assertEqual(sol.canceled_htm, 6)

    def test_trace_niss(self):
        scramble = "R U F"
        niss_text = "F' (R U)"
        steps = trace_niss(scramble, niss_text)
        self.assertEqual(len(steps), 4)  # step 0 + 3 moves
        self.assertEqual(steps[0]["step_index"], 0)
        self.assertIsNone(steps[0]["move"])
        self.assertFalse(steps[0]["is_solved"])
        self.assertTrue(steps[-1]["is_solved"])
        self.assertEqual(steps[-1]["side"], "inverse")
        self.assertEqual(steps[-1]["active_facelets"], steps[-1]["inverse_facelets"])


if __name__ == "__main__":
    unittest.main()
