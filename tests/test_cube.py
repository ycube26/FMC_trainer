import unittest

from fmc_engine.cube import CubieCube, MOVE_CUBES, ROT_X, ROT_Y, ROT_Z
from fmc_engine.moves import ALL_MOVES, parse_moves

SOLVED_FACELETS = "UUUUUUUUURRRRRRRRRFFFFFFFFFDDDDDDDDDLLLLLLLLLBBBBBBBBB"


def _order(alg: str) -> int:
    step = CubieCube.solved().apply_moves(alg)
    cur = step
    k = 1
    while not cur.is_solved():
        cur = cur.compose(step)
        k += 1
        if k > 2000:
            raise AssertionError(f"Order exceeded 2000 for {alg}")
    return k


class TestCubieCube(unittest.TestCase):
    def test_group_orders(self):
        self.assertEqual(_order("R U"), 105)
        self.assertEqual(_order("R U R' U'"), 6)
        self.assertEqual(_order("R U2 D' B D'"), 1260)
        self.assertEqual(_order("R U R' U' R' F R2 U' R' U' R U R' F'"), 2)

    def test_rotations_order_4(self):
        for rot in (ROT_X, ROT_Y, ROT_Z):
            # Whole-cube 90-degree rotations also cycle 4 centers (odd parity),
            # so corner permutation is even (two 4-cycles) and edge permutation
            # is odd (three 4-cycles); fixed-center is_valid() is therefore False.
            self.assertEqual(set(rot.cp), set(range(8)))
            self.assertEqual(set(rot.ep), set(range(12)))
            self.assertEqual(sum(rot.co) % 3, 0)
            self.assertEqual(sum(rot.eo) % 2, 0)
            self.assertFalse(rot.is_valid())
            self.assertTrue(rot.compose(rot).compose(rot).compose(rot).is_solved())

    def test_superflip(self):
        sf = CubieCube.solved().apply_moves(
            "U R2 F B R B2 R U2 L B2 R U' D' R2 F R' L B2 U2 F2"
        )
        self.assertTrue(sf.is_valid())
        self.assertEqual(sf.cp, tuple(range(8)))
        self.assertEqual(sf.co, (0,) * 8)
        self.assertEqual(sf.ep, tuple(range(12)))
        self.assertEqual(sf.eo, (1,) * 12)
        self.assertEqual(sf.skeleton_summary()["label"], "12f")

    def test_inverse_and_validity(self):
        c = CubieCube.solved().apply_moves("R U' F2 D L' B2 R2 U D'")
        self.assertTrue(c.is_valid())
        self.assertTrue(c.compose(c.inverse()).is_solved())
        self.assertTrue(c.inverse().compose(c).is_solved())

        bad_co = CubieCube(co=(1, 0, 0, 0, 0, 0, 0, 0))
        bad_eo = CubieCube(eo=(1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0))
        bad_parity = CubieCube(cp=(1, 0, 2, 3, 4, 5, 6, 7))
        self.assertFalse(bad_co.is_valid())
        self.assertFalse(bad_eo.is_valid())
        self.assertFalse(bad_parity.is_valid())

    def test_all_move_powers_valid(self):
        for mv in ALL_MOVES:
            mc = MOVE_CUBES[mv]
            self.assertTrue(mc.is_valid(), f"{mv} invalid")
            self.assertTrue(mc.compose(MOVE_CUBES[mv.inverse()]).is_solved())

    def test_to_facelets_solved_and_single_moves(self):
        self.assertEqual(CubieCube.solved().to_facelets(), SOLVED_FACELETS)

        # U: U face unchanged, front top row (18,19,20) gets right top row (9,10,11), etc.
        u_f = CubieCube.solved().apply_moves("U").to_facelets()
        self.assertEqual(u_f[0:9], "UUUUUUUUU")
        self.assertEqual(u_f[18:21], "RRR")
        self.assertEqual(u_f[36:39], "FFF")
        self.assertEqual(u_f[45:48], "LLL")
        self.assertEqual(u_f[9:12], "BBB")

        # R: R face unchanged, F right col (20,23,26) -> U right col (2,5,8),
        # U right col -> B left col (51,48,45), B left col -> D right col (29,32,35),
        # D right col -> F right col (20,23,26).
        r_f = CubieCube.solved().apply_moves("R").to_facelets()
        self.assertEqual(r_f[9:18], "RRRRRRRRR")
        self.assertEqual([r_f[i] for i in (2, 5, 8)], ["F", "F", "F"])
        self.assertEqual([r_f[i] for i in (45, 48, 51)], ["U", "U", "U"])
        self.assertEqual([r_f[i] for i in (29, 32, 35)], ["B", "B", "B"])
        self.assertEqual([r_f[i] for i in (20, 23, 26)], ["D", "D", "D"])

        # F: F face unchanged, U bottom row (6,7,8) -> R left col (9,12,15),
        # L right col (38,41,44) -> U bottom row (6,7,8),
        # D top row (27,28,29) -> L right col (38,41,44),
        # R left col (9,12,15) -> D top row (27,28,29).
        f_f = CubieCube.solved().apply_moves("F").to_facelets()
        self.assertEqual(f_f[18:27], "FFFFFFFFF")
        self.assertEqual([f_f[i] for i in (6, 7, 8)], ["L", "L", "L"])
        self.assertEqual([f_f[i] for i in (9, 12, 15)], ["U", "U", "U"])
        self.assertEqual([f_f[i] for i in (27, 28, 29)], ["R", "R", "R"])
        self.assertEqual([f_f[i] for i in (38, 41, 44)], ["D", "D", "D"])

    def test_to_facelets_superflip(self):
        sf_f = (
            CubieCube.solved()
            .apply_moves("U R2 F B R B2 R U2 L B2 R U' D' R2 F R' L B2 U2 F2")
            .to_facelets()
        )
        # U face: corners/center U, edges are R, F, L, B respectively.
        self.assertEqual(sf_f[0:9], "UBULURUFU")
        # D face: corners/center D, edges are F, L, R, B.
        self.assertEqual(sf_f[27:36], "DFDLDRDBD")

    def test_skeleton_summary(self):
        self.assertEqual(CubieCube.solved().skeleton_summary()["label"], "Solved")

        # Niklas: pure 3-corner cycle
        niklas = CubieCube.solved().apply_moves("R U' L' U R' U' L U")
        self.assertEqual(niklas.skeleton_summary()["label"], "3c")

        # Ua-perm: pure 3-edge cycle
        ua = CubieCube.solved().apply_moves("R U' R U R U R U' R' U' R2")
        self.assertEqual(ua.skeleton_summary()["label"], "3e")

        # H-perm: 2e2e
        h = CubieCube.solved().apply_moves("R2 U2 R U2 R2 U2 R2 U2 R U2 R2")
        self.assertEqual(h.skeleton_summary()["label"], "2e2e")

        # E-perm: 2c2c
        e = CubieCube.solved().apply_moves(
            "R' U' R' D' R U' R' D R U R' D' R U R' D R2"
        )
        self.assertEqual(e.skeleton_summary()["label"], "2c2c")

    def test_to_dict(self):
        d = CubieCube.solved().to_dict()
        self.assertEqual(d["facelets"], SOLVED_FACELETS)
        self.assertTrue(d["is_solved"])
        self.assertEqual(len(d["cp"]), 8)
        self.assertEqual(len(d["ep"]), 12)


if __name__ == "__main__":
    unittest.main()
