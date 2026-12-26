import unittest

from fmc_engine.moves import (
    Move,
    MoveParseError,
    cancel_moves,
    count_htm,
    count_qtm,
    format_moves,
    invert_moves,
    parse_move,
    parse_moves,
)


class TestMoves(unittest.TestCase):
    def test_parse_and_format(self):
        self.assertEqual(str(parse_move("R")), "R")
        self.assertEqual(str(parse_move("R2")), "R2")
        self.assertEqual(str(parse_move("R2'")), "R2")
        self.assertEqual(str(parse_move("F'")), "F'")
        seq = parse_moves("R U2 F' L2 D B'")
        self.assertEqual(format_moves(seq), "R U2 F' L2 D B'")
        self.assertEqual(parse_moves(""), [])
        self.assertEqual(parse_moves("   "), [])

    def test_parse_errors(self):
        for bad in ("", "X", "R3", "RR", "r", "M", "U22", "F''"):
            with self.assertRaises(MoveParseError):
                parse_move(bad)

    def test_inverse_and_properties(self):
        m1 = Move("R", 1)
        m2 = Move("U", 2)
        m3 = Move("F", 3)
        self.assertEqual(m1.inverse(), Move("R", 3))
        self.assertEqual(m2.inverse(), Move("U", 2))
        self.assertEqual(m3.inverse(), Move("F", 1))
        self.assertTrue(m2.is_half_turn)
        self.assertFalse(m2.is_quarter_turn)
        self.assertTrue(m1.is_quarter_turn)
        self.assertEqual(m1.qtm, 1)
        self.assertEqual(m2.qtm, 2)

        seq = parse_moves("R U2 F' D")
        self.assertEqual(format_moves(invert_moves(seq)), "D' F U2 R'")

    def test_cancellations(self):
        self.assertEqual(cancel_moves(parse_moves("R R'")), [])
        self.assertEqual(cancel_moves(parse_moves("R R")), [Move("R", 2)])
        self.assertEqual(cancel_moves(parse_moves("R R R")), [Move("R", 3)])
        self.assertEqual(cancel_moves(parse_moves("R R2 R")), [])
        self.assertEqual(format_moves(cancel_moves(parse_moves("U D U'"))), "D")
        self.assertEqual(format_moves(cancel_moves(parse_moves("F R U U' R' F'"))), "")
        self.assertEqual(
            format_moves(cancel_moves(parse_moves("R U D' U' L R' L'"))),
            "R D' R'",
        )
        self.assertEqual(
            format_moves(cancel_moves(parse_moves("R U U' L R' L'"))),
            "",
        )

    def test_metrics(self):
        seq = parse_moves("R U2 R' U U'")
        self.assertEqual(count_htm(seq, canceled=False), 5)
        self.assertEqual(count_htm(seq, canceled=True), 3)
        self.assertEqual(count_qtm(seq, canceled=False), 6)
        self.assertEqual(count_qtm(seq, canceled=True), 4)


if __name__ == "__main__":
    unittest.main()
