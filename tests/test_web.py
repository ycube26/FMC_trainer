import http.client
import json
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path

from fmc_web import SessionStore, compute_rolling_averages, create_server


class TestWebApp(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "sessions.db"
        self.server = create_server(host="127.0.0.1", port=0, db_path=self.db_path, quiet=True)
        self.host, self.port = self.server.server_address[:2]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)
        self._tmp.cleanup()

    def _request(self, method: str, path: str, payload: dict | bytes | None = None, headers: dict | None = None):
        conn = http.client.HTTPConnection(self.host, self.port, timeout=5)
        req_headers = dict(headers or {})
        body = None
        if isinstance(payload, dict):
            body = json.dumps(payload).encode("utf-8")
            req_headers.setdefault("Content-Type", "application/json")
        elif isinstance(payload, (bytes, bytearray)):
            body = payload
        conn.request(method, path, body=body, headers=req_headers)
        resp = conn.getresponse()
        data = resp.read()
        resp_headers = {k.lower(): v for k, v in resp.getheaders()}
        conn.close()
        return resp.status, resp_headers, data

    def test_static_assets_and_security_headers(self):
        status, headers, body = self._request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", headers["content-type"])
        self.assertEqual(headers["x-content-type-options"], "nosniff")
        self.assertEqual(headers["x-frame-options"], "DENY")
        self.assertEqual(headers["referrer-policy"], "no-referrer")
        self.assertIn(b"FMC Coach", body)
        self.assertIn(b'id="drills-menu-btn"', body)
        self.assertIn(b'id="drills-menu-label">Drills<', body)
        self.assertIn(b'id="drills-menu"', body)
        self.assertIn(b'data-mode="eo" role="menuitem" type="button">EO Drill<', body)
        self.assertIn(b'data-mode="dr" role="menuitem" type="button">DR Drill<', body)
        self.assertIn(b'data-mode="dr_finish" role="menuitem" type="button">DR Finish Drill<', body)
        self.assertIn(b'data-mode="htr_reduction" role="menuitem" type="button">HTR Drill<', body)
        self.assertIn(b'data-mode="htr_recognition" role="menuitem" type="button">HTR Recognition<', body)
        self.assertIn(b'data-mode="htr" role="menuitem" type="button">HTR Finish Drill<', body)
        self.assertIn(b'data-mode="leave_slice" role="menuitem" type="button">Leave Slice<', body)
        self.assertIn(b'data-mode="double_slice" role="menuitem" type="button">Double Slice<', body)
        self.assertLess(
            body.index(b'data-mode="htr" role="menuitem" type="button">HTR Finish Drill<'),
            body.index(b'data-mode="leave_slice" role="menuitem" type="button">Leave Slice<'),
        )
        self.assertLess(
            body.index(b'data-mode="leave_slice" role="menuitem" type="button">Leave Slice<'),
            body.index(b'data-mode="double_slice" role="menuitem" type="button">Double Slice<'),
        )
        self.assertIn(b'id="topbar-actions"', body)
        self.assertIn(b'id="timer-box"', body)
        self.assertIn(b'id="timer-minutes"', body)
        self.assertIn(b'id="timer-seconds"', body)
        self.assertIn(b'id="skeleton-metric"', body)
        self.assertIn(b'id="skeleton-metric-label"', body)
        self.assertIn(b'id="eo-hunt-panel"', body)
        self.assertIn(b"<th>Time Left</th>", body)
        self.assertIn(b"<th>Comment</th>", body)
        self.assertIn(b'data-mode="review" type="button">Solve Review<', body)
        self.assertIn(b'data-mode="resources" type="button">Resources<', body)
        self.assertIn(b'data-mode="history" type="button">History<', body)
        self.assertLess(
            body.index(b'data-mode="resources" type="button">Resources<'),
            body.index(b'data-mode="history" type="button">History<'),
        )
        self.assertIn(b'id="resources-view"', body)
        self.assertIn(b'id="resources-intro"', body)
        self.assertLess(
            body.index(b'id="resources-intro"'),
            body.index(b'id="insertion-finder-panel"'),
        )
        self.assertNotIn(b"Coming Soon", body)
        self.assertIn(b'id="resources-grid"', body)
        self.assertIn(b'id="insertion-finder-panel"', body)
        self.assertIn(b'<details id="insertion-finder-details" class="resource-bubble-details">', body)
        self.assertIn(b'id="insertion-finder-summary"', body)
        self.assertIn(b'id="if-scramble-input"', body)
        self.assertIn(b'id="if-skeleton-input"', body)
        self.assertIn(b'id="if-run-btn"', body)
        self.assertIn(b'id="fmcbot-panel"', body)
        self.assertIn(b'<details id="fmcbot-details" class="resource-bubble-details">', body)
        self.assertIn(b'id="fmcbot-summary"', body)
        self.assertIn(b'id="bot-scramble-input"', body)
        self.assertIn(b'id="bot-run-btn"', body)
        self.assertIn(b'id="bot-loading"', body)
        self.assertIn(b'id="bot-results"', body)
        self.assertIn(b'id="dr-triggers-panel"', body)
        self.assertIn(b'<details id="dr-triggers-details" class="dr-triggers-details">', body)
        self.assertIn(b'id="dr-triggers-summary"', body)
        self.assertIn(b'id="dr-triggers-body"', body)
        self.assertIn(b'id="dr-trig-search"', body)
        self.assertIn(b'id="htr-triggers-panel"', body)
        self.assertIn(b'<details id="htr-triggers-details" class="resource-bubble-details">', body)
        self.assertIn(b'id="htr-triggers-summary"', body)
        self.assertIn(b'id="htr-triggers-body"', body)
        self.assertIn(b'id="htr-trig-search"', body)
        self.assertIn(b'id="resource-embedded-sheets" class="hidden"', body)
        self.assertGreater(body.index(b'id="dr-triggers-panel"'), body.index(b'id="resources-grid"'))
        self.assertGreater(body.index(b'id="htr-triggers-panel"'), body.index(b'id="resources-grid"'))
        self.assertIn(b'id="review-view"', body)
        self.assertIn(b'id="review-loading"', body)
        self.assertIn(b'id="review-loading-title"', body)
        self.assertIn(b'id="review-loading-elapsed"', body)
        self.assertIn(b'role="status"', body)
        self.assertIn(b'id="review-score-card"', body)
        self.assertIn(b'id="review-score-value"', body)
        self.assertIn(b'id="review-score-breakdown"', body)
        self.assertIn(b'id="review-dr-panel"', body)
        self.assertIn(b"<th>EO</th>", body)
        self.assertIn(b"<th>DR</th>", body)
        self.assertIn(b'id="review-fmcbot-card"', body)
        self.assertIn(b'data-source="bot"', body)
        self.assertIn(b'id="history-mode-tabs"', body)
        self.assertIn(b'id="submit-solution-btn"', body)
        self.assertIn(b'id="submission-result"', body)
        self.assertIn(b'id="htr-recog-panel"', body)
        self.assertIn(b'id="htr-recog-corner"', body)
        self.assertIn(b'id="htr-recog-qt"', body)
        self.assertIn(b'id="htr-recog-edges"', body)
        self.assertIn(b'id="htr-recog-submit-btn"', body)
        self.assertNotIn(b'id="stat-best"', body)
        self.assertNotIn(b'id="stat-avg"', body)
        self.assertIn(b'id="history-averages-panel"', body)
        for avg_id in (
            b'id="avg-single"',
            b'id="avg-mo3"',
            b'id="avg-ao5"',
            b'id="avg-ao12"',
            b'id="avg-ao25"',
            b'id="avg-ao50"',
            b'id="avg-ao100"',
        ):
            self.assertIn(avg_id, body)
        for mode_tab in (
            b'data-history-mode="all"',
            b'data-history-mode="workbench"',
            b'data-history-mode="eo"',
            b'data-history-mode="dr"',
            b'data-history-mode="dr_finish"',
            b'data-history-mode="htr_reduction"',
            b'data-history-mode="htr_recognition"',
            b'data-history-mode="htr"',
            b'data-history-mode="leave_slice"',
            b'data-history-mode="double_slice"',
        ):
            self.assertIn(mode_tab, body)
        self.assertIn(b'<textarea id="scramble-input"', body)

        for path, expected_mime in (
            ("/static/cube3d.js", "javascript"),
            ("/static/app.js", "javascript"),
            ("/static/styles.css", "text/css"),
        ):
            s, h, asset_body = self._request("GET", path)
            self.assertEqual(s, 200, path)
            self.assertIn(expected_mime, h["content-type"])
            if path == "/static/app.js":
                self.assertIn(b"history-scramble-cell", asset_body)
                self.assertNotIn(b"row.scramble.slice(0, 26)", asset_body)
                self.assertIn(b"state.timerSeconds = savedRemaining", asset_body)
                self.assertIn(b"async function submitSolution()", asset_body)
                self.assertIn(b"edit-attempt-btn", asset_body)
                self.assertIn(b"state.editingSessionId", asset_body)
                self.assertNotIn(b'category: "EO & NISS"', asset_body)
                self.assertIn(b"resource-bubble-details", asset_body)
                self.assertIn(b'"https://333.fm/"', asset_body)
                self.assertIn(b'"333.fm"', asset_body)
                self.assertNotIn(b'"https://333.fm/tutorial"', asset_body)
                self.assertIn(b'"https://joba.me/mallard/"', asset_body)
                self.assertIn(b'"Mallard"', asset_body)
                self.assertNotIn(b'"Community Sheets & Solvers"', asset_body)
                self.assertIn(b'"https://sebastiano.tronto.net/speedcubing/slice-theory/"', asset_body)
                self.assertIn(b'"Slice Theory (Sebastiano Tronto)"', asset_body)
                self.assertIn(
                    b'"https://docs.google.com/document/d/18HQP4z5vbbk1dbvazjd5GGdaVwiiT2GXTcSAMYSUP2g/edit?tab=t.0#heading=h.ahtgwmj675bt"',
                    asset_body,
                )
                self.assertIn(b'"Leave Slice Insertions"', asset_body)
                self.assertNotIn(b'"Leave Slice & Double Slice Insertions"', asset_body)
                self.assertNotIn(b"Half-Turn & HTR-Breaking Finish Triggers", asset_body)
                self.assertIn(
                    b'"https://docs.google.com/document/d/1_NMlyPh2Ifd1E0ivos-15Sp-by-KPxoOsj9JD4pJuHI/edit?tab=t.0#heading=h.3km7zdqm21jw"',
                    asset_body,
                )
                self.assertIn(
                    b'"https://docs.google.com/document/d/1E_5wSKvQFXXZY4f3xLM76qMUrVGp9Pe7vgotS0X-T4U/edit?tab=t.0#heading=h.mvrbvvvurmu0"',
                    asset_body,
                )
                self.assertIn(b'"Domino Reduction (DR) Guide"', asset_body)
                self.assertIn(b'embeddedPanels: ["dr-triggers-panel"]', asset_body)
                self.assertIn(b'embeddedPanels: ["htr-triggers-panel"]', asset_body)
                self.assertNotIn(b"Corner/Edge Distribution Recognition", asset_body)
                # Mathematically verify all 26 <=5 move DR triggers against fmc_engine
                import re
                from fmc_engine.cube import CubieCube
                from fmc_engine.solvers import eo_to_dr_distance
                from fmc_engine.subgroups import dr_status, is_dr, is_eo

                text = asset_body.decode("utf-8")
                m = re.search(r"const DR_TRIGGERS_SHEET = (\[[\s\S]*?\n  \]);", text)
                self.assertIsNotNone(m, "DR_TRIGGERS_SHEET not found in app.js")
                triggers = json.loads(m.group(1))
                self.assertEqual(len(triggers), 26)
                for item in triggers:
                    setup_cube = CubieCube.solved().apply_moves(item["setup"])
                    self.assertTrue(is_eo(setup_cube, "FB"), item)
                    self.assertFalse(is_dr(setup_cube, "UD"), item)
                    self.assertEqual(eo_to_dr_distance(setup_cube, "FB", "UD"), item["moves"], item)
                    info = dr_status(setup_cube)["axes"]["UD"]
                    self.assertEqual(info["dr_case_label"], item["dr_case"], item)
                    self.assertEqual(info["misplaced_slice_edges"], item["e_edges"], item)
                    self.assertTrue(is_dr(setup_cube.apply_moves(item["trigger"]), "UD"), item)

                # Mathematically verify all 14 DR-breaking HTR triggers against fmc_engine
                from fmc_engine.moves import parse_moves
                from fmc_engine.solvers import find_optimal_htrs, htr_case
                from fmc_engine.subgroups import is_htr

                m_htr = re.search(r"const DR_BREAKING_HTR_TRIGGERS = (\[[\s\S]*?\n  \]);", text)
                self.assertIsNotNone(m_htr, "DR_BREAKING_HTR_TRIGGERS not found in app.js")
                htr_triggers = json.loads(m_htr.group(1))
                self.assertEqual(len(htr_triggers), 14)
                for item in htr_triggers:
                    setup_cube = CubieCube.solved().apply_moves(item["setup"])
                    self.assertTrue(is_dr(setup_cube, "UD"), item)
                    self.assertFalse(is_htr(setup_cube), item)
                    self.assertTrue(is_htr(setup_cube.apply_moves(item["trigger"])), item)
                    self.assertEqual(htr_case(setup_cube, axis="UD")["label"], item["htr_case"], item)
                    self.assertEqual(len(parse_moves(item["trigger"])), item["moves"], item)
                    opt = find_optimal_htrs(
                        setup_cube, axis="UD", include_inverse=True, include_niss=True
                    )
                    self.assertEqual(opt["optimal_htm"], item["opt_niss"], item)
                    self.assertLess(item["moves"], item["opt_niss"], item)

    def test_path_traversal_blocked(self):
        status, _, body = self._request("GET", "/static/../../fmc_coach.py")
        self.assertIn(status, (403, 404))
        self.assertNotIn(b"def main()", body)

    def test_health_endpoint(self):
        status, headers, body = self._request("GET", "/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(headers["cache-control"], "no-store")
        data = json.loads(body)
        self.assertEqual(data["status"], "ok")

    def test_analyze_endpoint_and_errors(self):
        status, _, body = self._request(
            "POST",
            "/api/analyze",
            {
                "scramble": "R' U' F R2 U2 R2 F2 D2 L2 D B2 D' R' D F' U' L' B2 D F D2 L' U2 R' U' F",
                "niss": "R U (F' D2)",
            },
        )
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertIn("trace", data)
        self.assertEqual(len(data["trace"]), 5)
        self.assertIn("bad_edge_facelets", data["eo"]["axes"]["FB"])
        self.assertIn("inverse_eo", data)
        self.assertIn("bad_edge_facelets", data["inverse_eo"]["axes"]["FB"])
        self.assertGreater(len(data["eo_suggestions"]), 0)

        # Malformed NISS returns 400
        bad_status, _, bad_body = self._request(
            "POST",
            "/api/analyze",
            {"scramble": "R U", "niss": "(R U"},
        )
        self.assertEqual(bad_status, 400)
        self.assertIn("error", json.loads(bad_body))

        # Oversized body returns 413
        big_status, _, _ = self._request(
            "POST",
            "/api/analyze",
            b"{" + b"a" * 70000 + b"}",
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(big_status, 413)

    def test_scramble_modes(self):
        for mode in ("wca", "eo", "dr", "dr_finish", "leave_slice", "double_slice", "htr_reduction", "htr_recognition", "htr"):
            status, _, body = self._request(
                "POST", "/api/scramble", {"mode": mode, "seed": 42}
            )
            self.assertEqual(status, 200, mode)
            data = json.loads(body)
            self.assertEqual(data["mode"], mode)
            self.assertTrue(data["scramble"])
            self.assertIn("analysis", data)
            self.assertIn("trace", data["analysis"])
            if mode in ("wca", "eo"):
                self.assertIn("eo_suggestions", data["analysis"])
            else:
                self.assertNotIn("eo_suggestions", data["analysis"])
            if mode == "wca":
                self.assertIsNone(data["drill"])
            else:
                self.assertIsInstance(data["drill"], dict)
            if mode == "eo":
                self.assertEqual(data["drill"]["axis"], "ALL")
                self.assertEqual(data["drill"]["axes"], ["FB", "RL", "UD"])
                self.assertEqual(set(data["drill"]["optimal_eo_by_axis"].keys()), {"FB", "RL", "UD"})
            if mode == "dr_finish":
                self.assertEqual(data["drill"]["dr_axis"], "UD")
                self.assertTrue(data["drill"]["optimal_finish"])
                self.assertGreaterEqual(data["drill"]["optimal_finish_htm"], 12)
                self.assertLessEqual(data["drill"]["optimal_finish_htm"], 15)
                self.assertEqual(data["analysis"]["dr"]["solved_axes"], ["UD"])
                self.assertFalse(data["analysis"]["htr"]["is_htr"])
            if mode == "leave_slice":
                self.assertEqual(data["drill"]["dr_axis"], "UD")
                self.assertTrue(data["drill"]["skeleton"])
                self.assertGreaterEqual(data["drill"]["skeleton_htm"], 11)
                self.assertLessEqual(data["drill"]["skeleton_htm"], 13)
                self.assertGreater(len(data["drill"]["optimal_insertions"]), 0)
                if data["drill"]["centers_e2"]:
                    self.assertEqual(data["drill"]["center_offset"], "E2")
                    self.assertTrue(data["drill"]["remaining_label"].endswith("+ E2"))
                    self.assertTrue(data["analysis"]["htr"]["is_htr"])
                else:
                    self.assertIsNone(data["drill"]["center_offset"])
                    self.assertIn(data["drill"]["remaining_label"], ("3e", "2e2e"))
                    self.assertEqual(data["analysis"]["skeleton"]["unsolved_corners"], 0)
                self.assertEqual(data["analysis"]["trace"][0]["dr_axes"], ["UD"])
                self.assertIn("UD", data["analysis"]["dr"]["solved_axes"])
                self.assertFalse(data["analysis"]["is_solved"])
                self.assertEqual(len(data["analysis"]["trace"]), data["drill"]["skeleton_htm"] + 1)
            if mode == "double_slice":
                self.assertEqual(data["drill"]["dr_axis"], "UD")
                self.assertEqual(data["drill"]["dr_slice_name"], "E")
                self.assertIn(data["drill"]["other_slice_name"], ("M", "S"))
                self.assertEqual(
                    data["drill"]["slice_names"],
                    [data["drill"]["dr_slice_name"], data["drill"]["other_slice_name"]],
                )
                self.assertTrue(data["drill"]["skeleton"])
                self.assertGreaterEqual(data["drill"]["skeleton_htm"], 10)
                self.assertLessEqual(data["drill"]["skeleton_htm"], 12)
                self.assertGreater(len(data["drill"]["optimal_insertions"]), 0)
                if data["drill"]["centers_e2"]:
                    self.assertEqual(data["drill"]["center_offset"], "E2")
                    self.assertTrue(data["drill"]["remaining_label"].endswith("+ E2"))
                else:
                    self.assertIsNone(data["drill"]["center_offset"])
                    self.assertEqual(data["analysis"]["skeleton"]["unsolved_corners"], 0)
                self.assertEqual(data["analysis"]["trace"][0]["dr_axes"], ["UD"])
                self.assertTrue(data["analysis"]["htr"]["is_htr"])
                self.assertFalse(data["analysis"]["is_solved"])
                self.assertEqual(len(data["analysis"]["trace"]), data["drill"]["skeleton_htm"] + 1)
            if mode == "htr_reduction":
                self.assertIn("dr_axis", data["drill"])
                self.assertTrue(data["drill"]["htr_case"])
                self.assertEqual(
                    data["drill"]["htr_case"],
                    data["analysis"]["htr"]["cases"]["UD"]["label"],
                )
                self.assertIn("optimal_htr_htm", data["drill"])
                self.assertGreaterEqual(data["drill"]["optimal_htr_htm"], 7)
                self.assertLessEqual(data["drill"]["optimal_htr_htm"], 10)
                self.assertGreater(len(data["drill"]["optimal_htrs"]), 0)
                self.assertTrue(data["analysis"]["dr"]["is_any_dr"])
                self.assertEqual(data["analysis"]["dr"]["solved_axes"], ["UD"])
                self.assertFalse(data["analysis"]["htr"]["is_htr"])
            if mode == "htr_recognition":
                self.assertEqual(data["drill"]["dr_axis"], "UD")
                self.assertEqual(
                    data["drill"]["htr_case"],
                    data["analysis"]["htr"]["cases"]["UD"]["label"],
                )
                self.assertTrue(data["drill"]["corner_subset"])
                self.assertIsInstance(data["drill"]["bad_edges"], int)
                self.assertIsInstance(data["drill"]["optimal_htr_htm"], int)
                self.assertEqual(data["analysis"]["dr"]["solved_axes"], ["UD"])
                self.assertFalse(data["analysis"]["htr"]["is_htr"])
            if mode == "htr":
                self.assertGreaterEqual(data["drill"]["optimal_finish_htm"], 10)
                self.assertLessEqual(data["drill"]["optimal_finish_htm"], 14)

        # Explicitly verify centers_e2=True and False overrides on both slice drills
        for slice_mode in ("leave_slice", "double_slice"):
            for use_e2 in (False, True):
                st, _, bd = self._request(
                    "POST",
                    "/api/scramble",
                    {"mode": slice_mode, "centers_e2": use_e2, "seed": 7},
                )
                self.assertEqual(st, 200, (slice_mode, use_e2))
                payload = json.loads(bd)
                self.assertEqual(payload["drill"]["centers_e2"], use_e2)
                self.assertEqual(payload["drill"]["center_offset"], "E2" if use_e2 else None)

        bad_status, _, _ = self._request("POST", "/api/scramble", {"mode": "unknown"})
        self.assertEqual(bad_status, 400)

    def test_insertions_endpoint(self):
        # 3c skeleton leaving [R' D' R, U2] to insert between U and L
        scramble = "D2 L' U2 R' D' R U2 R' D R U' F'"
        skeleton = "F U L D2"
        st, _, bd = self._request(
            "POST",
            "/api/insertions",
            {"scramble": scramble, "skeleton": skeleton, "max_solutions": 3},
        )
        self.assertEqual(st, 200)
        data = json.loads(bd)
        self.assertTrue(data["supported"])
        self.assertEqual(data["remaining_label"], "3c")
        self.assertGreater(len(data["solutions"]), 0)
        self.assertLessEqual(data["solutions"][0]["delta"], 8)

        # Validation errors return 400
        st_empty, _, _ = self._request("POST", "/api/insertions", {"scramble": "  ", "skeleton": ""})
        self.assertEqual(st_empty, 400)
        st_bad, _, _ = self._request("POST", "/api/insertions", {"scramble": "R X2", "skeleton": ""})
        self.assertEqual(st_bad, 400)

    def test_sessions_crud_and_stats(self):
        # Initially empty
        s0, _, b0 = self._request("GET", "/api/sessions")
        self.assertEqual(s0, 200)
        d0 = json.loads(b0)
        self.assertEqual(d0["stats"]["total_attempts"], 0)
        self.assertIsNone(d0["stats"]["best_htm"])

        # Save a solved attempt
        s1, _, b1 = self._request(
            "POST",
            "/api/sessions",
            {
                "mode": "workbench",
                "scramble": "R U F",
                "niss": "F' (R U)",
                "elapsed_seconds": 120,
                "remaining_seconds": 480,
            },
        )
        self.assertEqual(s1, 201)
        rec1 = json.loads(b1)
        self.assertTrue(rec1["is_solved"])
        self.assertEqual(rec1["canceled_htm"], 3)
        self.assertEqual(rec1["remaining_seconds"], 480)
        self.assertEqual(rec1["comment"], "")

        # Fetch full solve review for rec1
        sr, _, br = self._request("GET", f"/api/sessions/{rec1['id']}/review")
        self.assertEqual(sr, 200)
        dr_payload = json.loads(br)
        self.assertEqual(dr_payload["session"]["id"], rec1["id"])
        self.assertTrue(dr_payload["review"]["milestones"]["finish"]["is_solved"])
        self.assertIn("optimal_dr_by_axis", dr_payload["review"]["milestones"]["eo"])
        self.assertIn("optimal_eo_to_dr_htm", dr_payload["review"]["milestones"]["dr"])
        opt_dr_sugg = dr_payload["review"]["optimal_dr_suggestions"]
        self.assertGreater(len(opt_dr_sugg["best_solutions"]), 0)
        self.assertIn("eo_niss", opt_dr_sugg["best_solutions"][0])
        self.assertIn("dr_niss", opt_dr_sugg["best_solutions"][0])
        self.assertGreater(len(dr_payload["review"]["insights"]), 0)
        self.assertIn("trace", dr_payload["review"]["analysis"])
        self.assertIn("fmcbot", dr_payload["review"])
        self.assertLessEqual(dr_payload["review"]["fmcbot"]["htm"], 3)
        self.assertIn("trace", dr_payload["review"]["fmcbot"])
        score = dr_payload["review"]["score"]
        self.assertEqual(score["max"], 100)
        self.assertGreaterEqual(score["total"], 90)
        self.assertLessEqual(score["total"], 100)

        sr_404, _, _ = self._request("GET", "/api/sessions/999999/review")
        self.assertEqual(sr_404, 404)

        # Update comment via PATCH and confirm persistence
        sp1, _, bp1 = self._request(
            "PATCH",
            f"/api/sessions/{rec1['id']}",
            {"comment": "  Missed 2c3 on inverse  "},
        )
        self.assertEqual(sp1, 200)
        self.assertEqual(json.loads(bp1)["comment"], "Missed 2c3 on inverse")

        # Invalid comment payloads return 400; missing session returns 404
        sp_missing, _, _ = self._request("PATCH", "/api/sessions/999999", {"comment": "hi"})
        self.assertEqual(sp_missing, 404)
        sp_no_key, _, _ = self._request("PATCH", f"/api/sessions/{rec1['id']}", {})
        self.assertEqual(sp_no_key, 400)
        sp_bad_type, _, _ = self._request("PATCH", f"/api/sessions/{rec1['id']}", {"comment": 123})
        self.assertEqual(sp_bad_type, 400)
        sp_too_long, _, _ = self._request(
            "PATCH", f"/api/sessions/{rec1['id']}", {"comment": "x" * 2001}
        )
        self.assertEqual(sp_too_long, 400)

        # Save an unsolved attempt with an initial comment
        s2, _, b2 = self._request(
            "POST",
            "/api/sessions",
            {
                "mode": "eo",
                "scramble": "R U F",
                "niss": "F'",
                "elapsed_seconds": 45,
                "comment": "nice EO",
            },
        )
        self.assertEqual(s2, 201)
        rec2 = json.loads(b2)
        self.assertFalse(rec2["is_solved"])
        self.assertIsNone(rec2["remaining_seconds"])
        self.assertEqual(rec2["comment"], "nice EO")

        # Check list & stats
        sl, _, bl = self._request("GET", "/api/sessions")
        self.assertEqual(sl, 200)
        dl = json.loads(bl)
        self.assertEqual(len(dl["sessions"]), 2)
        comments_by_id = {row["id"]: row["comment"] for row in dl["sessions"]}
        remaining_by_id = {row["id"]: row["remaining_seconds"] for row in dl["sessions"]}
        self.assertEqual(comments_by_id[rec1["id"]], "Missed 2c3 on inverse")
        self.assertEqual(comments_by_id[rec2["id"]], "nice EO")
        self.assertEqual(remaining_by_id[rec1["id"]], 480)
        self.assertIsNone(remaining_by_id[rec2["id"]])
        self.assertEqual(dl["stats"]["total_attempts"], 2)
        self.assertEqual(dl["stats"]["solved_count"], 1)
        self.assertEqual(dl["stats"]["best_htm"], 3)
        self.assertEqual(dl["stats"]["avg_solved_htm"], 3.0)
        self.assertEqual(dl["mode_counts"], {"workbench": 1, "eo": 1})

        # Filter by mode via query string
        sw, _, bw = self._request("GET", "/api/sessions?mode=workbench")
        self.assertEqual(sw, 200)
        dw = json.loads(bw)
        self.assertEqual(len(dw["sessions"]), 1)
        self.assertEqual(dw["sessions"][0]["mode"], "workbench")
        self.assertEqual(dw["stats"]["total_attempts"], 1)
        self.assertEqual(dw["stats"]["solved_count"], 1)
        self.assertEqual(dw["stats"]["best_htm"], 3)
        self.assertEqual(dw["mode_counts"], {"workbench": 1, "eo": 1})

        se, _, be = self._request("GET", "/api/sessions?mode=eo")
        self.assertEqual(se, 200)
        de = json.loads(be)
        self.assertEqual(len(de["sessions"]), 1)
        self.assertEqual(de["sessions"][0]["mode"], "eo")
        self.assertEqual(de["stats"]["total_attempts"], 1)
        self.assertEqual(de["stats"]["solved_count"], 0)
        self.assertIsNone(de["stats"]["best_htm"])

        sdr, _, bdr = self._request("GET", "/api/sessions?mode=dr")
        self.assertEqual(sdr, 200)
        ddr = json.loads(bdr)
        self.assertEqual(len(ddr["sessions"]), 0)
        self.assertEqual(ddr["stats"]["total_attempts"], 0)

        sbad, _, _ = self._request("GET", "/api/sessions?mode=bogus")
        self.assertEqual(sbad, 400)

        # Clearing comment with whitespace sets it back to ""
        sp_clear, _, bp_clear = self._request(
            "PATCH", f"/api/sessions/{rec1['id']}", {"comment": "   "}
        )
        self.assertEqual(sp_clear, 200)
        self.assertEqual(json.loads(bp_clear)["comment"], "")

        # Delete first record
        sd, _, bd = self._request("DELETE", f"/api/sessions/{rec1['id']}")
        self.assertEqual(sd, 200)
        self.assertTrue(json.loads(bd)["deleted"])

        # Deleting again returns 404
        sd2, _, _ = self._request("DELETE", f"/api/sessions/{rec1['id']}")
        self.assertEqual(sd2, 404)

        # Save a dr_finish attempt
        s4, _, b4 = self._request(
            "POST",
            "/api/sessions",
            {
                "mode": "dr_finish",
                "scramble": "R2 U D2 F2",
                "niss": "F2 D2 U' R2",
                "elapsed_seconds": 25,
            },
        )
        self.assertEqual(s4, 201)
        rec4 = json.loads(b4)
        self.assertEqual(rec4["mode"], "dr_finish")
        sd4, _, _ = self._request("DELETE", f"/api/sessions/{rec4['id']}")
        self.assertEqual(sd4, 200)

        # Save a leave_slice attempt
        s5, _, b5 = self._request(
            "POST",
            "/api/sessions",
            {
                "mode": "leave_slice",
                "scramble": "R2 U D2 F2",
                "niss": "F2 D2 U' R2",
                "elapsed_seconds": 35,
            },
        )
        self.assertEqual(s5, 201)
        rec5 = json.loads(b5)
        self.assertEqual(rec5["mode"], "leave_slice")
        sd5, _, _ = self._request("DELETE", f"/api/sessions/{rec5['id']}")
        self.assertEqual(sd5, 200)

        # Save a double_slice attempt
        s6, _, b6 = self._request(
            "POST",
            "/api/sessions",
            {
                "mode": "double_slice",
                "scramble": "R2 U D2 F2",
                "niss": "F2 D2 U' R2",
                "elapsed_seconds": 40,
            },
        )
        self.assertEqual(s6, 201)
        rec6 = json.loads(b6)
        self.assertEqual(rec6["mode"], "double_slice")
        sd6, _, _ = self._request("DELETE", f"/api/sessions/{rec6['id']}")
        self.assertEqual(sd6, 200)

        # Save an htr_reduction attempt
        s3, _, b3 = self._request(
            "POST",
            "/api/sessions",
            {
                "mode": "htr_reduction",
                "scramble": "R2 U D2 F2",
                "niss": "F2 D2 U' R2",
                "elapsed_seconds": 30,
            },
        )
        self.assertEqual(s3, 201)
        rec3 = json.loads(b3)
        self.assertEqual(rec3["mode"], "htr_reduction")
        sd3, _, _ = self._request("DELETE", f"/api/sessions/{rec3['id']}")
        self.assertEqual(sd3, 200)

        # Save an htr_recognition attempt with empty NISS and grading comment
        sr_recog, _, br_recog = self._request(
            "POST",
            "/api/sessions",
            {
                "mode": "htr_recognition",
                "scramble": "R2 U F2 D L2",
                "niss": "",
                "elapsed_seconds": 18,
                "remaining_seconds": 282,
                "comment": "HTR Case: 2c3 2e | Answer: 2c3 2e (Correct)",
            },
        )
        self.assertEqual(sr_recog, 201)
        rec_recog = json.loads(br_recog)
        self.assertEqual(rec_recog["mode"], "htr_recognition")
        self.assertEqual(rec_recog["niss"], "")
        self.assertEqual(rec_recog["comment"], "HTR Case: 2c3 2e | Answer: 2c3 2e (Correct)")
        sd_recog, _, _ = self._request("DELETE", f"/api/sessions/{rec_recog['id']}")
        self.assertEqual(sd_recog, 200)

        # Edit an attempt in place via PATCH without creating a duplicate or dropping comment
        se_new, _, be_new = self._request(
            "POST",
            "/api/sessions",
            {
                "mode": "dr",
                "scramble": "R U F",
                "niss": "F'",
                "elapsed_seconds": 30,
                "remaining_seconds": 1170,
                "comment": "keep me",
            },
        )
        self.assertEqual(se_new, 201)
        rec_edit = json.loads(be_new)
        self.assertFalse(rec_edit["is_solved"])

        se_upd, _, be_upd = self._request(
            "PATCH",
            f"/api/sessions/{rec_edit['id']}",
            {
                "scramble": "R U F",
                "niss": "F' U' R'",
                "elapsed_seconds": 95,
                "remaining_seconds": 1105,
            },
        )
        self.assertEqual(se_upd, 200)
        updated = json.loads(be_upd)
        self.assertEqual(updated["id"], rec_edit["id"])
        self.assertEqual(updated["mode"], "dr")
        self.assertTrue(updated["is_solved"])
        self.assertEqual(updated["canceled_htm"], 3)
        self.assertEqual(updated["elapsed_seconds"], 95)
        self.assertEqual(updated["remaining_seconds"], 1105)
        self.assertEqual(updated["comment"], "keep me")

        # Invalid edit payloads
        se_404, _, _ = self._request(
            "PATCH", "/api/sessions/999999", {"scramble": "R", "niss": "R'"}
        )
        self.assertEqual(se_404, 404)
        se_400, _, _ = self._request(
            "PATCH", f"/api/sessions/{rec_edit['id']}", {"scramble": "R", "niss": "(R"}
        )
        self.assertEqual(se_400, 400)

        # Ensure edit did not create a duplicate row
        sl_mid, _, bl_mid = self._request("GET", "/api/sessions")
        self.assertEqual(sl_mid, 200)
        self.assertEqual(json.loads(bl_mid)["stats"]["total_attempts"], 2)

        sde, _, _ = self._request("DELETE", f"/api/sessions/{rec_edit['id']}")
        self.assertEqual(sde, 200)

        # Stats reflect deletion
        sl2, _, bl2 = self._request("GET", "/api/sessions")
        self.assertEqual(sl2, 200)
        dl2 = json.loads(bl2)
        self.assertEqual(dl2["stats"]["total_attempts"], 1)
        self.assertEqual(dl2["stats"]["solved_count"], 0)
        self.assertIsNone(dl2["stats"]["best_htm"])

    def test_legacy_db_migration_adds_comment_column(self):
        legacy_path = Path(self._tmp.name) / "legacy.db"
        conn = sqlite3.connect(str(legacy_path))
        conn.execute(
            """
            CREATE TABLE sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                mode TEXT NOT NULL,
                scramble TEXT NOT NULL,
                niss TEXT NOT NULL,
                linear_moves TEXT NOT NULL,
                canceled_htm INTEGER NOT NULL,
                is_solved INTEGER NOT NULL,
                eo_axes TEXT NOT NULL,
                dr_axes TEXT NOT NULL,
                is_htr INTEGER NOT NULL,
                skeleton_label TEXT NOT NULL,
                elapsed_seconds INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        conn.execute(
            """
            INSERT INTO sessions (
                created_at, mode, scramble, niss, linear_moves,
                canceled_htm, is_solved, eo_axes, dr_axes,
                is_htr, skeleton_label, elapsed_seconds
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "2026-01-01T00:00:00+00:00",
                "workbench",
                "R U F",
                "F' U' R'",
                "F' U' R'",
                3,
                1,
                '["FB", "RL", "UD"]',
                '["FB", "RL", "UD"]',
                1,
                "solved",
                60,
            ),
        )
        conn.commit()
        conn.close()

        store = SessionStore(legacy_path)
        listed = store.list_sessions()
        self.assertEqual(len(listed["sessions"]), 1)
        row = listed["sessions"][0]
        self.assertEqual(row["comment"], "")
        self.assertIsNone(row["remaining_seconds"])

        updated = store.update_session_comment(row["id"], "migrated note")
        self.assertIsNotNone(updated)
        self.assertEqual(updated["comment"], "migrated note")
        self.assertEqual(store.list_sessions()["sessions"][0]["comment"], "migrated note")

    def test_fmcbot_endpoint(self):
        from fmc_engine import CubieCube

        empty_status, _, empty_body = self._request("POST", "/api/fmcbot", {"scramble": ""})
        self.assertEqual(empty_status, 400)
        self.assertIn("error", json.loads(empty_body))

        bad_status, _, bad_body = self._request("POST", "/api/fmcbot", {"scramble": "R X2 U"})
        self.assertEqual(bad_status, 400)
        self.assertIn("error", json.loads(bad_body))

        scr = "L D L' F2 R U' R'"
        status, _, body = self._request("POST", "/api/fmcbot", {"scramble": scr})
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertEqual(data["scramble"], scr)
        self.assertEqual(data["htm"], 7)
        self.assertTrue(
            CubieCube.solved().apply_moves(scr).apply_moves(data["linear_moves"]).is_solved()
        )
        for key in ("eos_checked", "drs_checked", "htrs_checked", "solve_seconds", "phases"):
            self.assertIn(key, data)
        self.assertIsInstance(data["solve_seconds"], (int, float))
        self.assertGreaterEqual(data["solve_seconds"], 0)

    def test_history_rolling_averages(self):
        # 1) Direct unit tests for compute_rolling_averages math and DNF trim thresholds
        self.assertEqual(
            compute_rolling_averages([]),
            {
                "unit": "htm",
                "count": 0,
                "single": {"best": None, "current": None},
                "mo3": {"best": None, "current": None},
                "ao5": {"best": None, "current": None},
                "ao12": {"best": None, "current": None},
                "ao25": {"best": None, "current": None},
                "ao50": {"best": None, "current": None},
                "ao100": {"best": None, "current": None},
            },
        )

        # Single / mo3 / ao5 with DNF distinguishing best vs current
        vals = [20, 22, 24, 30, 18, None]
        res = compute_rolling_averages(vals, unit="htm")
        self.assertEqual(res["single"], {"best": 18, "current": "DNF"})
        self.assertEqual(res["mo3"], {"best": 22.0, "current": "DNF"})
        # Windows for ao5: [20,22,24,30,18] -> drop 18,30 -> mean(20,22,24)=22.0
        # [22,24,30,18,None] -> drop 18,None -> mean(22,24,30)=25.33
        self.assertEqual(res["ao5"], {"best": 22.0, "current": 25.33})
        self.assertEqual(res["ao12"], {"best": None, "current": None})

        # Exact DNF trim thresholds: 0/1/1/2/3/5 allowed, +1 -> DNF
        for key, size, trim in (
            ("mo3", 3, 0),
            ("ao5", 5, 1),
            ("ao12", 12, 1),
            ("ao25", 25, 2),
            ("ao50", 50, 3),
            ("ao100", 100, 5),
        ):
            ok_vals = [10] * (size - trim) + [None] * trim
            self.assertEqual(compute_rolling_averages(ok_vals)[key]["current"], 10.0, key)
            dnf_vals = [10] * (size - trim - 1) + [None] * (trim + 1)
            self.assertEqual(compute_rolling_averages(dnf_vals)[key]["current"], "DNF", key)

        # 2) HTTP endpoint tests across modes, verifying 'all' omits averages and ao100 ignores limit=50
        def fake_analysis(
            htm: int,
            *,
            solved: bool = False,
            eo: list[str] | None = None,
            dr: list[str] | None = None,
            htr: bool = False,
        ) -> dict:
            return {
                "scramble": "R U F",
                "solution": {"linear_moves": "R U F", "canceled_htm": htm},
                "eo": {"solved_axes": eo or []},
                "dr": {"solved_axes": dr or []},
                "htr": {"is_htr": htr},
                "is_solved": solved,
                "skeleton": {"label": "Solved" if solved else "Unsolved"},
            }

        # Insert 105 workbench attempts (oldest 100 are 20..24 repeating, newest 5 are 30)
        for i in range(100):
            self.server.store.add_session(
                mode="workbench",
                scramble="R U F",
                niss="R",
                analysis=fake_analysis(20 + (i % 5), solved=True),
                elapsed_seconds=60,
            )
        for _ in range(5):
            self.server.store.add_session(
                mode="workbench",
                scramble="R U F",
                niss="R",
                analysis=fake_analysis(30, solved=True),
                elapsed_seconds=60,
            )

        # 'all' tab (both default and explicit mode=all) must return averages=None
        st_def, _, bd_def = self._request("GET", "/api/sessions?limit=50")
        self.assertEqual(st_def, 200)
        self.assertIsNone(json.loads(bd_def)["stats"]["averages"])

        st_all, _, bd_all = self._request("GET", "/api/sessions?limit=50&mode=all")
        self.assertEqual(st_all, 200)
        self.assertIsNone(json.loads(bd_all)["stats"]["averages"])

        # 'workbench' with limit=50 must still compute ao100 over all 105 rows
        st_wb, _, bd_wb = self._request("GET", "/api/sessions?limit=50&mode=workbench")
        self.assertEqual(st_wb, 200)
        wb_data = json.loads(bd_wb)
        self.assertEqual(len(wb_data["sessions"]), 50)
        wb_avg = wb_data["stats"]["averages"]
        self.assertIsNotNone(wb_avg)
        self.assertEqual(wb_avg["unit"], "htm")
        self.assertEqual(wb_avg["count"], 105)
        self.assertEqual(wb_avg["single"], {"best": 20, "current": 30})
        self.assertEqual(wb_avg["mo3"]["current"], 30.0)
        self.assertEqual(wb_avg["ao5"]["current"], 30.0)
        # First 100 values: 20 of each 20..24 -> trim 5 lowest (20s) & 5 highest (24s) -> mean = 22.0
        self.assertEqual(wb_avg["ao100"]["best"], 22.0)
        # Last 100 values: 19 of 20, 19 of 21, 19 of 22, 19 of 23, 19 of 24, 5 of 30
        # trim 5 lowest (20s) and 5 highest (30s) -> 14*20 + 19*(21+22+23+24) = 280 + 1710 = 1990 / 90 = 22.11
        self.assertEqual(wb_avg["ao100"]["current"], 22.11)

        # Stage drills: EO uses eo_axes, DR uses dr_axes, HTR Drill uses is_htr
        for htm, axes in ((4, ["FB"]), (5, ["RL"]), (3, []), (4, ["UD"])):
            self.server.store.add_session(
                mode="eo", scramble="R", niss="R", analysis=fake_analysis(htm, eo=axes)
            )
        _, _, bd_eo = self._request("GET", "/api/sessions?mode=eo")
        eo_avg = json.loads(bd_eo)["stats"]["averages"]
        self.assertEqual(eo_avg["single"], {"best": 4, "current": 4})
        self.assertEqual(eo_avg["mo3"], {"best": "DNF", "current": "DNF"})

        for htm, axes in ((9, ["UD"]), (11, ["UD"]), (8, ["UD"])):
            self.server.store.add_session(
                mode="dr", scramble="R", niss="R", analysis=fake_analysis(htm, dr=axes)
            )
        _, _, bd_dr = self._request("GET", "/api/sessions?mode=dr")
        dr_avg = json.loads(bd_dr)["stats"]["averages"]
        self.assertEqual(dr_avg["single"], {"best": 8, "current": 8})
        self.assertEqual(dr_avg["mo3"], {"best": 9.33, "current": 9.33})

        for htm, is_htr in ((7, True), (9, True), (5, False)):
            self.server.store.add_session(
                mode="htr_reduction", scramble="R", niss="R", analysis=fake_analysis(htm, htr=is_htr)
            )
        _, _, bd_htr = self._request("GET", "/api/sessions?mode=htr_reduction")
        htr_avg = json.loads(bd_htr)["stats"]["averages"]
        self.assertEqual(htr_avg["single"], {"best": 7, "current": "DNF"})
        self.assertEqual(htr_avg["mo3"], {"best": "DNF", "current": "DNF"})

        # htr_recognition uses elapsed_seconds when "(Correct)" is in comment, else DNF
        for secs, label in ((15, "Correct"), (12, "Incorrect"), (21, "Correct"), (18, "Correct")):
            self.server.store.add_session(
                mode="htr_recognition",
                scramble="R",
                niss="",
                analysis=fake_analysis(0, solved=False),
                elapsed_seconds=secs,
                comment=f"HTR Case: 2c3 2e | Answer: 2c3 2e ({label})",
            )
        _, _, bd_recog = self._request("GET", "/api/sessions?mode=htr_recognition")
        recog_avg = json.loads(bd_recog)["stats"]["averages"]
        self.assertEqual(recog_avg["unit"], "seconds")
        self.assertEqual(recog_avg["single"], {"best": 15, "current": 18})
        self.assertEqual(recog_avg["mo3"], {"best": "DNF", "current": "DNF"})


if __name__ == "__main__":
    unittest.main()
