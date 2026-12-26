import random
import unittest

from fmc_engine.cube import CubieCube
from fmc_engine.moves import ALL_MOVES, HALF_TURN_MOVES, Move
from fmc_engine.subgroups import (
    DR_AXES,
    EO_AXES,
    _get_htr_tables,
    bad_edges,
    dr_status,
    eo_status,
    htr_status,
    is_dr,
    is_eo,
    is_htr,
)


class TestSubgroups(unittest.TestCase):
    def test_eo_invariance_and_breaking_all_axes(self):
        for axis in EO_AXES:
            solved = CubieCube.solved()
            self.assertTrue(is_eo(solved, axis))
            for mv in ALL_MOVES:
                after = solved.apply_move(mv)
                if mv.axis == axis and mv.is_quarter_turn:
                    self.assertFalse(is_eo(after, axis), f"{mv} should break EO {axis}")
                    self.assertEqual(len(bad_edges(after, axis)), 4)
                else:
                    self.assertTrue(is_eo(after, axis), f"{mv} should preserve EO {axis}")

    def test_eo_bad_edges_unrotated_names(self):
        self.assertEqual(
            set(bad_edges(CubieCube.solved().apply_moves("F"), "FB")),
            {"UF", "DF", "FR", "FL"},
        )
        self.assertEqual(
            set(bad_edges(CubieCube.solved().apply_moves("R"), "RL")),
            {"UR", "DR", "FR", "BR"},
        )
        self.assertEqual(
            set(bad_edges(CubieCube.solved().apply_moves("U"), "UD")),
            {"UR", "UF", "UL", "UB"},
        )

    def test_eo_status_schema(self):
        st = eo_status(CubieCube.solved().apply_moves("F"))
        self.assertEqual(set(st["solved_axes"]), {"RL", "UD"})
        self.assertTrue(st["is_any_eo"])
        self.assertEqual(st["axes"]["FB"]["bad_edge_count"], 4)

    def test_dr_invariance_all_axes(self):
        for axis in DR_AXES:
            solved = CubieCube.solved()
            self.assertTrue(is_dr(solved, axis))
            for mv in ALL_MOVES:
                after = solved.apply_move(mv)
                if mv.axis == axis or mv.is_half_turn:
                    self.assertTrue(is_dr(after, axis), f"{mv} should preserve DR {axis}")
                else:
                    self.assertFalse(is_dr(after, axis), f"{mv} should break DR {axis}")

    def test_dr_equivalence_with_eo_and_co(self):
        rng = random.Random(7)
        for _ in range(100):
            c = CubieCube.solved()
            for _ in range(25):
                c = c.apply_move(rng.choice(ALL_MOVES))
            expected_ud = all(o == 0 for o in c.co) and is_eo(c, "FB") and is_eo(c, "RL")
            self.assertEqual(is_dr(c, "UD"), expected_ud)
            st = dr_status(c)
            self.assertEqual("UD" in st["solved_axes"], expected_ud)

    def test_htr_table_sizes_and_invariance(self):
        c_to_idx, _, c_dist, e_to_idx, _, e_dist = _get_htr_tables()
        self.assertEqual(len(c_to_idx), 96)
        self.assertEqual(len(e_to_idx), 6912)
        self.assertEqual(max(c_dist), 4)
        self.assertEqual(max(e_dist), 8)

        solved = CubieCube.solved()
        self.assertTrue(is_htr(solved))
        for mv in ALL_MOVES:
            after = solved.apply_move(mv)
            if mv.is_half_turn:
                self.assertTrue(is_htr(after), f"{mv} should preserve HTR")
            else:
                self.assertFalse(is_htr(after), f"{mv} should break HTR")

        # Random HTR walk stays in HTR
        rng = random.Random(99)
        cur = solved
        for _ in range(40):
            cur = cur.apply_move(rng.choice(HALF_TURN_MOVES))
            self.assertTrue(is_htr(cur))

    def test_fake_htr_detection(self):
        # Swap 2 corners in Tetrad A (URF=0, ULB=2) and 2 edges in E-slice (FR=8, FL=9).
        # Valid cube (both permutations odd -> even total parity), co=0, eo=0,
        # all 3 DR axes solved, corners in their own tetrads, edges in their own slices,
        # BUT odd E-slice parity means it is NOT solvable with half turns alone (fake HTR)!
        cp = (2, 1, 0, 3, 4, 5, 6, 7)
        ep = (0, 1, 2, 3, 4, 5, 6, 7, 9, 8, 10, 11)
        fake = CubieCube(cp=cp, co=(0,) * 8, ep=ep, eo=(0,) * 12)
        self.assertTrue(fake.is_valid())
        st = htr_status(fake)
        self.assertTrue(st["all_three_dr"])
        self.assertTrue(st["corners_in_tetrads"])
        self.assertTrue(st["edges_in_slices"])
        self.assertFalse(st["edge_slice_parity_even"])
        self.assertFalse(st["is_htr"])
        self.assertTrue(st["is_fake_htr"])

    def test_dr_case_label_counts_both_slice_and_ud_edges(self):
        solved_info = dr_status(CubieCube.solved())["axes"]["UD"]
        self.assertEqual(solved_info["dr_case_label"], "DR")
        self.assertEqual(solved_info["bad_dr_edge_count"], 0)

        r_info = dr_status(CubieCube.solved().apply_moves("R"))["axes"]["UD"]
        self.assertEqual(r_info["bad_corner_count"], 4)
        self.assertEqual(r_info["misplaced_slice_edges"], 2)
        self.assertEqual(r_info["bad_dr_edge_count"], 4)
        self.assertEqual(r_info["dr_case_label"], "4c4e")

        rur_info = dr_status(CubieCube.solved().apply_moves("R U R'"))["axes"]["UD"]
        self.assertEqual(rur_info["misplaced_slice_edges"], 1)
        self.assertEqual(rur_info["bad_dr_edge_count"], 2)
        self.assertEqual(rur_info["dr_case_label"], f"{rur_info['bad_corner_count']}c2e")


if __name__ == "__main__":
    unittest.main()
