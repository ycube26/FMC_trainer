"""Tests for the Pyodide static GitHub Pages export and JS/Python parity."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from fmc_engine import export_static_site
from fmc_engine.export_static import PROJECT_ROOT
from fmc_web.storage import compute_rolling_averages

_JSC_PATH = Path("/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc")


class TestStaticExport(unittest.TestCase):
    def test_export_static_site_bundle_hygiene_and_zip_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "dist"
            info = export_static_site(output_dir=out, project_root=PROJECT_ROOT)
            self.assertGreaterEqual(info["engine_files"], 9)
            self.assertGreater(info["zip_bytes"], 10_000)

            self.assertTrue((out / "index.html").is_file())
            self.assertTrue((out / ".nojekyll").is_file())
            for fn in ("styles.css", "cube3d.js", "static_api.js", "fmc_worker.js", "app.js", "fmc_engine.zip"):
                self.assertTrue((out / "static" / fn).is_file(), fn)

            # No loose .py files, doc/, scripts/, or tests/ leaked into dist/.
            all_files = [p for p in out.rglob("*") if p.is_file()]
            self.assertFalse([p for p in all_files if p.suffix == ".py"])
            self.assertFalse((out / "doc").exists())
            self.assertFalse((out / "tests").exists())

            # Subpath-safe relative URLs only.
            html = (out / "index.html").read_text(encoding="utf-8")
            self.assertNotIn('href="/static/', html)
            self.assertNotIn('src="/static/', html)
            self.assertIn("window.FMC_STATIC_MODE = true;", html)
            self.assertIn('src="static/static_api.js"', html)
            self.assertIn("static-engine-banner", html)
            self.assertIn("static-storage-panel", html)
            self.assertIn('id="home-link" class="home-link" href="../"', html)
            self.assertIn("← YC's Cubing Tools", html)

            # Every $('...') static DOM ID lookup in app.js must exist in index.html.
            app_js = (out / "static" / "app.js").read_text(encoding="utf-8")
            js_ids = set(re.findall(r'\$\("([^"]+)"\)', app_js))
            html_ids = set(re.findall(r'id="([^"]+)"', html))
            missing = js_ids - html_ids
            self.assertEqual(missing, set(), f"Missing DOM IDs in index.html: {missing}")

            # Verify fmc_engine.zip contains every fmc_engine/*.py file and imports cleanly.
            zip_path = out / "static" / "fmc_engine.zip"
            expected_names = sorted(f"fmc_engine/{p.name}" for p in (PROJECT_ROOT / "fmc_engine").glob("*.py"))
            with zipfile.ZipFile(zip_path, "r") as zf:
                self.assertEqual(sorted(zf.namelist()), expected_names)

            probe = subprocess.run(
                [
                    sys.executable,
                    "-c",
                    (
                        "import sys; "
                        f"sys.path = [{str(zip_path)!r}] + [p for p in sys.path if 'FMC_coach' not in p]; "
                        "import fmc_engine; "
                        "res = fmc_engine.analyze_position('R U R\\' U\\'', ''); "
                        "assert 'solution' in res and res['eo']['solved_axes'] is not None; "
                        "print('ZIP_IMPORT_OK')"
                    ),
                ],
                capture_output=True,
                text=True,
                cwd=tmp,
                check=False,
            )
            self.assertEqual(probe.returncode, 0, f"zipimport failed:\n{probe.stdout}\n{probe.stderr}")
            self.assertIn("ZIP_IMPORT_OK", probe.stdout)

    @unittest.skipUnless(_JSC_PATH.is_file(), "JavaScriptCore (jsc) not available")
    def test_static_api_js_parity_and_worker_syntax(self):
        cases = [
            ("empty", [], "htm"),
            ("single", [28], "htm"),
            ("mo3", [28, 30, 32], "htm"),
            ("ao5_clean", [25, 30, 28, 32, 27], "htm"),
            ("ao5_1dnf", [25, None, 28, 32, 27], "htm"),
            ("ao5_2dnf", [25, None, None, 32, 27], "htm"),
            ("ao12", [24, 26, 28, 25, 30, 27, 29, 23, 31, 26, 28, 24], "htm"),
            ("htr_recog", [12, 15, None, 10, 18], "seconds"),
        ]
        expected_avgs = [
            (label, values, unit, compute_rolling_averages(values, unit=unit))
            for label, values, unit in cases
        ]

        static_api_path = PROJECT_ROOT / "fmc_web" / "static" / "static_api.js"
        worker_path = PROJECT_ROOT / "fmc_web" / "static" / "fmc_worker.js"
        payload = {"expected_avgs": expected_avgs}

        with tempfile.TemporaryDirectory() as tmp:
            data_path = Path(tmp) / "input.json"
            data_path.write_text(json.dumps(payload), encoding="utf-8")
            script_path = Path(tmp) / "check.js"
            script_path.write_text(
                f"""
                load({json.dumps(str(static_api_path))});
                // Verify fmc_worker.js parses without syntax errors (stub Worker globals).
                globalThis.self = {{ postMessage: () => {{}}, onmessage: null }};
                globalThis.importScripts = () => {{}};
                load({json.dumps(str(worker_path))});

                const input = JSON.parse(readFile({json.dumps(str(data_path))}));
                const api = FMCStaticAPI;
                const intr = api._internals;

                // 1) Rolling average parity.
                for (const [label, values, unit, expected] of input.expected_avgs) {{
                  const got = intr.computeRollingAverages(values, unit);
                  if (JSON.stringify(got) !== JSON.stringify(expected)) {{
                    throw new Error("Rolling avg mismatch (" + label + "): got=" + JSON.stringify(got) + " expected=" + JSON.stringify(expected));
                  }}
                }}

                // 2) Mock worker CRUD + review + export/reset/import round-trip.
                const fakeAnalysis = (scramble, niss) => ({{
                  scramble,
                  is_solved: true,
                  eo: {{ solved_axes: ["FB"] }},
                  dr: {{ solved_axes: ["UD"] }},
                  htr: {{ is_htr: true }},
                  skeleton: {{ label: "Solved" }},
                  solution: {{ linear_moves: niss || "R U R' U'", canceled_htm: 4 }},
                }});
                intr.setWorkerHandler((action, p) => {{
                  if (action === "analyze_summary") return fakeAnalysis(p.scramble, p.niss);
                  if (action === "review") return {{ score: 92, scramble: p.scramble, niss: p.niss }};
                  throw new Error("Unexpected action: " + action);
                }});

                let done = false;
                let failure = null;
                (async () => {{
                  const h = await api.handle("/api/health");
                  if (h.status !== "ok") throw new Error("health mismatch");

                  const created = await api.handle("/api/sessions", {{
                    method: "POST",
                    body: JSON.stringify({{
                      mode: "eo",
                      scramble: "R U R' U'",
                      niss: "U R U' R'",
                      elapsed_seconds: 42,
                      remaining_seconds: 558,
                      comment: "clean EO",
                    }}),
                  }});
                  if (created.id !== 1 || created.canceled_htm !== 4) throw new Error("create mismatch");

                  const listAll = await api.handle("/api/sessions?limit=50");
                  if (listAll.sessions.length !== 1 || listAll.stats.solved_count !== 1) {{
                    throw new Error("listAll mismatch");
                  }}

                  const listEo = await api.handle("/api/sessions?limit=50&mode=eo");
                  if (!listEo.stats.averages || listEo.stats.averages.single.best !== 4) {{
                    throw new Error("listEo averages mismatch");
                  }}

                  const patchedC = await api.handle("/api/sessions/1", {{
                    method: "PATCH",
                    body: JSON.stringify({{ comment: "updated note" }}),
                  }});
                  if (patchedC.comment !== "updated note") throw new Error("patch comment mismatch");

                  const patchedFull = await api.handle("/api/sessions/1", {{
                    method: "PATCH",
                    body: JSON.stringify({{ scramble: "R U", niss: "U' R'", elapsed_seconds: 50, remaining_seconds: 550 }}),
                  }});
                  if (patchedFull.scramble !== "R U" || patchedFull.comment !== "updated note") {{
                    throw new Error("patch full mismatch");
                  }}

                  const rev = await api.handle("/api/sessions/1/review");
                  if (rev.review.score !== 92 || rev.session.id !== 1) throw new Error("review mismatch");

                  const backup = api.exportData();
                  api.resetData();
                  const listEmpty = await api.handle("/api/sessions?limit=50");
                  if (listEmpty.sessions.length !== 0) throw new Error("reset failed");

                  const imp = api.importData(backup);
                  if (imp.imported_sessions !== 1) throw new Error("import count mismatch");

                  const del = await api.handle("/api/sessions/1", {{ method: "DELETE" }});
                  if (!del.deleted) throw new Error("delete failed");

                  print("FMC_STATIC_PARITY_OK");
                  done = true;
                }})().catch((e) => {{ failure = e; done = true; }});
                while (!done) {{ drainMicrotasks(); }}
                if (failure) throw failure;
                """,
                encoding="utf-8",
            )
            res = subprocess.run(
                [str(_JSC_PATH), str(script_path)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, f"jsc failed:\nSTDOUT: {res.stdout}\nSTDERR: {res.stderr}")
            self.assertIn("FMC_STATIC_PARITY_OK", res.stdout)


if __name__ == "__main__":
    unittest.main()
