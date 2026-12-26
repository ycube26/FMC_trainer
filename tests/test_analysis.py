import json
import unittest

from fmc_engine.analysis import analyze_position, review_solve
from fmc_engine.cube import CubieCube
from fmc_engine.moves import invert_moves
from fmc_engine.scrambles import generate_dr_drill, generate_dr_finish_drill


class TestAnalysis(unittest.TestCase):
    def test_analyze_position_json_serializable(self):
        scramble = "R' U' F R2 U2 R2 F2 D2 L2 D B2 D' R' D F' U' L' B2 D F D2 L' U2 R' U' F"
        result = analyze_position(
            scramble,
            niss_text="R U // start\n(F' D2)",
            include_eo_suggestions=True,
            include_htr_finish=True,
            include_trace=True,
        )
        # Must round-trip cleanly through JSON
        encoded = json.dumps(result)
        decoded = json.loads(encoded)

        for key in (
            "scramble",
            "solution",
            "normal_state",
            "inverse_state",
            "is_solved",
            "eo",
            "dr",
            "htr",
            "skeleton",
            "eo_suggestions",
            "trace",
        ):
            self.assertIn(key, decoded)
        self.assertEqual(len(decoded["trace"]), 5)  # step 0 + 4 moves
        self.assertGreater(len(decoded["eo_suggestions"]), 0)

    def test_analyze_htr_position_attaches_optimal_finish(self):
        result = analyze_position(
            "U2 R2 F2 D2 L2 B2",
            niss_text="",
            include_eo_suggestions=False,
            include_htr_finish=True,
        )
        self.assertTrue(result["htr"]["is_htr"])
        self.assertIn("optimal_finish", result["htr"])
        self.assertIn("optimal_finish_htm", result["htr"])
        self.assertLessEqual(result["htr"]["optimal_finish_htm"], 6)

    def test_review_solve_full_fmc_phases(self):
        drill = generate_dr_finish_drill(axis="UD", min_finish_htm=10, max_finish_htm=13, seed=7)
        rev = review_solve(drill["scramble"], drill["optimal_finish"])
        decoded = json.loads(json.dumps(rev))
        ms = decoded["milestones"]
        self.assertIsNotNone(ms["eo"])
        self.assertIsNotNone(ms["dr"])
        self.assertTrue(ms["finish"]["is_solved"])
        self.assertEqual(ms["finish"]["linear_htm"], drill["optimal_finish_htm"])
        self.assertGreater(len(decoded["insights"]), 0)
        self.assertEqual(len(decoded["analysis"]["trace"]), drill["optimal_finish_htm"] + 1)
        self.assertIsNotNone(decoded["fmcbot"])
        self.assertGreater(decoded["fmcbot"]["htm"], 0)
        self.assertGreaterEqual(len(decoded["fmcbot"]["trace"]), 2)
        self.assertTrue(any("fmcbot" in line.lower() for line in decoded["insights"]))
        score = decoded["score"]
        self.assertEqual(score["max"], 100)
        self.assertGreaterEqual(score["total"], 85)
        self.assertLessEqual(score["total"], 100)
        self.assertIn(score["grade"], {"S", "A", "B", "C", "D", "F"})
        self.assertEqual(len(score["breakdown"]), 6)
        self.assertEqual(sum(item["max_points"] for item in score["breakdown"]), 100)
        no_bot = review_solve(drill["scramble"], drill["optimal_finish"], include_fmcbot=False)
        self.assertIsNone(no_bot["fmcbot"])
        self.assertEqual(no_bot["score"]["max"], 100)
        self.assertGreaterEqual(no_bot["score"]["total"], 0)
        self.assertLessEqual(no_bot["score"]["total"], 100)
        opt_dr_sugg = decoded["optimal_dr_suggestions"]
        self.assertEqual(set(opt_dr_sugg["by_axis"].keys()), {"UD", "FB", "RL"})
        self.assertGreater(len(opt_dr_sugg["best_solutions"]), 0)
        for entry in opt_dr_sugg["best_solutions"]:
            for k in ("eo_niss", "dr_niss", "eo_axis", "dr_axis", "total_htm"):
                self.assertIn(k, entry)

        # Unsolved partial attempt
        partial = review_solve("R U F", "F'")
        self.assertFalse(partial["milestones"]["finish"]["is_solved"])
        self.assertLessEqual(partial["score"]["total"], 40)
        self.assertEqual(partial["score"]["label"], "DNF")
        self.assertEqual(partial["score"]["grade"], "F")
        self.assertIsNotNone(partial["milestones"]["finish"]["skeleton_label"])
        self.assertTrue(any("unsolved" in line.lower() for line in partial["insights"]))
        self.assertGreater(len(partial["optimal_dr_suggestions"]["best_solutions"]), 0)

        # EO-only start through DR -> verify optimal DR info is attached
        dr_drill = generate_dr_drill(axis="UD", eo_axis="FB", seed=11)
        rev_eo = review_solve(dr_drill["scramble"], "")
        ms_eo = rev_eo["milestones"]
        self.assertIsNotNone(ms_eo["eo"])
        self.assertEqual(ms_eo["eo"]["step_index"], 0)
        self.assertIn("optimal_dr_by_axis", ms_eo["eo"])
        self.assertEqual(set(ms_eo["eo"]["optimal_dr_by_axis"].keys()), {"UD", "RL"})
        self.assertIsNone(ms_eo["dr"])
        self.assertTrue(any("optimal dr:" in line.lower() for line in rev_eo["insights"]))

        opt_dr_seq = ms_eo["eo"]["optimal_dr_by_axis"]["UD"]["solutions"][0]["niss_notation"]
        rev_dr = review_solve(dr_drill["scramble"], opt_dr_seq)
        ms_dr = rev_dr["milestones"]
        self.assertIsNotNone(ms_dr["dr"])
        self.assertEqual(
            ms_dr["dr"]["optimal_eo_to_dr_htm"],
            ms_eo["eo"]["optimal_dr_by_axis"]["UD"]["optimal_htm"],
        )
        self.assertLessEqual(ms_dr["dr"]["phase_moves"], ms_dr["dr"]["optimal_eo_to_dr_htm"])
        self.assertGreater(len(ms_dr["dr"]["optimal_drs"]), 0)
        self.assertTrue(any("DR (UD): optimal" in line for line in rev_dr["insights"]))

    def test_solve_score_rewards_suboptimal_phase_enabling_short_next_phase(self):
        from fmc_engine.analysis import _compute_solve_score

        def _score_case(eo_m, eo_opt, dr_m, dr_opt, htr_m, htr_opt, fin_m, fin_opt):
            eo = {"phase_moves": eo_m, "optimal_axis_htm": eo_opt}
            dr = {
                "phase_moves": dr_m,
                "optimal_eo_to_dr_htm": dr_opt,
                "optimal_dr_to_htr_htm": htr_opt,
                "step_index": eo_m + dr_m,
            }
            htr = {"phase_moves": htr_m, "optimal_finish_htm": fin_opt, "step_index": eo_m + dr_m + htr_m}
            fin = {
                "is_solved": True,
                "is_wca_legal_length": True,
                "linear_htm": eo_m + dr_m + htr_m + fin_m,
                "cancellations": 0,
                "phase_moves": fin_m,
                "skeleton_label": "Solved",
            }
            res = _compute_solve_score(eo, dr, htr, fin, {"skeleton": {}}, {}, {"htm": 22})
            return {item["name"]: item for item in res["breakdown"]}

        # EO +2 leading to 4m DR vs 8m DR
        short_dr = _score_case(5, 3, 4, 4, 7, 7, 6, 6)
        long_dr = _score_case(5, 3, 8, 8, 7, 7, 6, 6)
        self.assertGreater(short_dr["EO"]["points"], long_dr["EO"]["points"])
        self.assertIn("4m DR", short_dr["EO"]["detail"])

        # DR +2 leading to 4m HTR vs 9m HTR
        short_htr = _score_case(4, 4, 8, 6, 4, 4, 6, 6)
        long_htr = _score_case(4, 4, 8, 6, 9, 9, 6, 6)
        self.assertGreater(short_htr["DR"]["points"], long_htr["DR"]["points"])
        self.assertIn("4m HTR", short_htr["DR"]["detail"])

        # HTR +3 leading to 3m finish vs 8m finish
        short_fin = _score_case(4, 4, 6, 6, 10, 7, 3, 3)
        long_fin = _score_case(4, 4, 6, 6, 10, 7, 8, 8)
        self.assertGreater(short_fin["HTR"]["points"], long_fin["HTR"]["points"])
        self.assertIn("3m finish", short_fin["HTR"]["detail"])

        # Bloated +5 EO with 4m DR is still penalized below 10/10
        bloated_eo = _score_case(8, 3, 4, 4, 7, 7, 6, 6)
        self.assertLess(bloated_eo["EO"]["points"], 10)
        self.assertGreater(bloated_eo["EO"]["points"], 2)

        # DR +2 with normal/long 8m HTR but short 2m finish (10m entire DR finish) vs 15m DR finish
        short_dr_fin = _score_case(4, 4, 8, 6, 8, 8, 2, 2)
        long_dr_fin = _score_case(4, 4, 8, 6, 8, 8, 7, 7)
        self.assertGreater(short_dr_fin["DR"]["points"], long_dr_fin["DR"]["points"])
        self.assertIn("10m DR finish", short_dr_fin["DR"]["detail"])

        # Direct DR finish (no HTR milestone) in 10m also credits the +2 DR
        eo_d = {"phase_moves": 4, "optimal_axis_htm": 4}
        dr_d = {"phase_moves": 8, "optimal_eo_to_dr_htm": 6, "optimal_dr_to_htr_htm": 8, "step_index": 12}
        fin_d = {
            "is_solved": True,
            "is_wca_legal_length": True,
            "linear_htm": 22,
            "cancellations": 0,
            "phase_moves": None,
            "step_index": 22,
            "skeleton_label": "Solved",
        }
        direct_res = _compute_solve_score(eo_d, dr_d, None, fin_d, {"skeleton": {}}, {}, {"htm": 22})
        direct_dr = {item["name"]: item for item in direct_res["breakdown"]}["DR"]
        self.assertGreater(direct_dr["points"], long_dr_fin["DR"]["points"])
        self.assertIn("10m DR finish", direct_dr["detail"])


if __name__ == "__main__":
    unittest.main()
