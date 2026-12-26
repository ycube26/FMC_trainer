/* Classic Web Worker running the unmodified Python fmc_engine inside Pyodide. */
"use strict";

const PYODIDE_INDEX_URL = "https://cdn.jsdelivr.net/pyodide/v0.27.5/full/";

const PYTHON_BOOTSTRAP = `
import json
import time

from fmc_engine import (
    MoveParseError,
    NissParseError,
    analyze_position,
    find_optimal_insertions,
    generate_double_slice_drill,
    generate_dr_drill,
    generate_dr_finish_drill,
    generate_eo_drill,
    generate_htr_drill,
    generate_htr_recognition_drill,
    generate_htr_reduction_drill,
    generate_leave_slice_drill,
    generate_wca_fmc_scramble,
    review_solve,
    solve_fmcbot,
)


def _fmc_dispatch(action: str, payload_json: str) -> str:
    body = json.loads(payload_json or "{}")
    if not isinstance(body, dict):
        raise ValueError("Request payload must be a JSON object.")

    if action == "analyze":
        scramble = body.get("scramble", "")
        niss = body.get("niss", "")
        if not isinstance(scramble, str) or not isinstance(niss, str):
            raise ValueError("'scramble' and 'niss' must be strings.")
        result = analyze_position(
            scramble,
            niss_text=niss,
            include_eo_suggestions=bool(body.get("include_eo_suggestions", True)),
            include_htr_finish=bool(body.get("include_htr_finish", True)),
            include_trace=bool(body.get("include_trace", True)),
        )
        return json.dumps(result)

    if action == "analyze_summary":
        scramble = body.get("scramble", "")
        niss = body.get("niss", "")
        if not isinstance(scramble, str) or not isinstance(niss, str):
            raise ValueError("'scramble' and 'niss' must be strings.")
        result = analyze_position(
            scramble,
            niss_text=niss,
            include_eo_suggestions=False,
            include_htr_finish=False,
            include_trace=False,
        )
        return json.dumps(result)

    if action == "insertions":
        scramble = body.get("scramble", "")
        skeleton = body.get("skeleton", "")
        if not isinstance(scramble, str) or not isinstance(skeleton, str):
            raise ValueError("'scramble' and 'skeleton' must be strings.")
        if not scramble.strip():
            raise ValueError("'scramble' cannot be empty.")
        max_solutions = max(1, min(10, int(body.get("max_solutions", 5))))
        result = find_optimal_insertions(
            scramble,
            skeleton,
            max_solutions=max_solutions,
        )
        return json.dumps(result)

    if action == "fmcbot":
        scramble = body.get("scramble", "")
        if not isinstance(scramble, str):
            raise ValueError("'scramble' must be a string.")
        if not scramble.strip():
            raise ValueError("'scramble' cannot be empty.")
        t0 = time.perf_counter()
        result = solve_fmcbot(scramble)
        result["scramble"] = scramble.strip()
        result["solve_seconds"] = round(time.perf_counter() - t0, 2)
        return json.dumps(result)

    if action == "review":
        scramble = body.get("scramble", "")
        niss = body.get("niss", "")
        if not isinstance(scramble, str) or not isinstance(niss, str):
            raise ValueError("'scramble' and 'niss' must be strings.")
        result = review_solve(scramble, niss)
        return json.dumps(result)

    if action == "scramble":
        mode = str(body.get("mode", "wca")).strip().lower()
        seed = body.get("seed", None)
        if seed is not None:
            seed = int(seed)
        drill = None
        initial_niss = ""
        if mode == "wca":
            scramble = generate_wca_fmc_scramble(
                inner_length=int(body.get("inner_length", 18)), seed=seed
            )
        elif mode == "eo":
            drill = generate_eo_drill(
                axis=str(body.get("axis", "ALL")),
                min_depth=int(body.get("min_depth", 3)),
                max_depth=int(body.get("max_depth", 5)),
                seed=seed,
            )
            scramble = drill["scramble"]
        elif mode == "dr":
            drill = generate_dr_drill(
                axis=str(body.get("axis", "UD")),
                eo_axis=str(body.get("eo_axis", "FB")),
                walk_length=int(body.get("walk_length", 22)),
                seed=seed,
            )
            scramble = drill["scramble"]
        elif mode == "dr_finish":
            drill = generate_dr_finish_drill(
                axis=str(body.get("axis", "UD")),
                min_finish_htm=int(body.get("min_finish_htm", 12)),
                max_finish_htm=int(body.get("max_finish_htm", 15)),
                seed=seed,
            )
            scramble = drill["scramble"]
        elif mode == "leave_slice":
            raw_e2 = body.get("centers_e2", None)
            drill = generate_leave_slice_drill(
                axis=str(body.get("axis", "UD")),
                min_skeleton_htm=int(body.get("min_skeleton_htm", 11)),
                max_skeleton_htm=int(body.get("max_skeleton_htm", 13)),
                max_insertion_delta=int(body.get("max_insertion_delta", 2)),
                centers_e2=None if raw_e2 is None else bool(raw_e2),
                seed=seed,
            )
            scramble = drill["scramble"]
            initial_niss = drill["skeleton"]
        elif mode == "double_slice":
            raw_e2 = body.get("centers_e2", None)
            drill = generate_double_slice_drill(
                axis=str(body.get("axis", "UD")),
                min_skeleton_htm=int(body.get("min_skeleton_htm", 10)),
                max_skeleton_htm=int(body.get("max_skeleton_htm", 12)),
                max_insertion_delta=int(body.get("max_insertion_delta", 3)),
                centers_e2=None if raw_e2 is None else bool(raw_e2),
                seed=seed,
            )
            scramble = drill["scramble"]
            initial_niss = drill["skeleton"]
        elif mode == "htr_reduction":
            drill = generate_htr_reduction_drill(
                axis=str(body.get("axis", "UD")),
                min_depth=int(body.get("min_depth", 7)),
                max_depth=int(body.get("max_depth", 10)),
                seed=seed,
            )
            scramble = drill["scramble"]
        elif mode == "htr_recognition":
            drill = generate_htr_recognition_drill(
                axis=str(body.get("axis", "UD")),
                seed=seed,
            )
            scramble = drill["scramble"]
        elif mode == "htr":
            drill = generate_htr_drill(
                min_finish_htm=int(body.get("min_finish_htm", 10)),
                max_finish_htm=int(body.get("max_finish_htm", 14)),
                seed=seed,
            )
            scramble = drill["scramble"]
        else:
            raise ValueError(
                f"Invalid scramble mode {mode!r}. Expected 'wca', 'eo', 'dr', 'dr_finish', "
                "'leave_slice', 'double_slice', 'htr_reduction', 'htr_recognition', or 'htr'."
            )
        analysis = analyze_position(
            scramble,
            niss_text=initial_niss,
            include_eo_suggestions=mode in ("wca", "eo"),
            include_htr_finish=True,
            include_trace=True,
        )
        return json.dumps({
            "mode": mode,
            "drill": drill,
            "scramble": scramble,
            "analysis": analysis,
        })

    raise ValueError(f"Unknown worker action: {action!r}")
`;

let pyodidePromise = null;
let dispatchFn = null;

function cleanErrorMessage(err) {
  const raw = err && err.message ? String(err.message) : String(err);
  const lines = raw
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
  if (lines.length === 0) return "Solver engine error.";
  const last = lines[lines.length - 1];
  return last.replace(/^[A-Za-z_][\w.]*Error:\s*/, "") || last;
}

async function ensurePyodide() {
  if (!pyodidePromise) {
    pyodidePromise = (async () => {
      self.postMessage({
        type: "status",
        state: "loading",
        message: "Loading Python runtime (Pyodide)…",
      });
      importScripts(PYODIDE_INDEX_URL + "pyodide.js");
      const pyodide = await loadPyodide({ indexURL: PYODIDE_INDEX_URL });

      self.postMessage({
        type: "status",
        state: "loading",
        message: "Loading fmc_engine…",
      });
      const resp = await fetch("./fmc_engine.zip");
      if (!resp.ok) {
        throw new Error(`Failed to fetch fmc_engine.zip (${resp.status}).`);
      }
      const zipBuffer = await resp.arrayBuffer();
      pyodide.unpackArchive(zipBuffer, "zip");
      await pyodide.runPythonAsync(PYTHON_BOOTSTRAP);
      dispatchFn = pyodide.globals.get("_fmc_dispatch");

      self.postMessage({
        type: "status",
        state: "ready",
        message: "Python solver engine ready",
      });
      return pyodide;
    })().catch((err) => {
      pyodidePromise = null;
      dispatchFn = null;
      const msg = cleanErrorMessage(err);
      self.postMessage({
        type: "status",
        state: "error",
        message: `Failed to load Python engine: ${msg}`,
      });
      throw err;
    });
  }
  return pyodidePromise;
}

self.onmessage = async (event) => {
  const msg = event.data || {};
  if (msg.type === "init") {
    try {
      await ensurePyodide();
    } catch (_err) {
      // Status event already emitted.
    }
    return;
  }

  const { id, action, payload } = msg;
  if (id === undefined || !action) return;

  try {
    await ensurePyodide();
    const jsonOut = dispatchFn(String(action), JSON.stringify(payload || {}));
    const data = JSON.parse(jsonOut);
    self.postMessage({ id, ok: true, data });
  } catch (err) {
    self.postMessage({ id, ok: false, error: cleanErrorMessage(err) });
  }
};
