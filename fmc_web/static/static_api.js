/* Client-side API shim for static GitHub Pages builds of FMC Coach (Pyodide worker + localStorage). */
(function () {
  "use strict";

  const root = typeof window !== "undefined" ? window : globalThis;
  const STORAGE_KEY = "fmc_coach_sessions_v1";
  const APP_VERSION = "0.3.0";
  const MAX_COMMENT_LENGTH = 2000;

  const VALID_MODES = new Set([
    "workbench",
    "mock",
    "eo",
    "dr",
    "dr_finish",
    "leave_slice",
    "double_slice",
    "htr_reduction",
    "htr_recognition",
    "htr",
  ]);

  const ROLLING_SPECS = [
    ["mo3", 3, 0],
    ["ao5", 5, 1],
    ["ao12", 12, 1],
    ["ao25", 25, 2],
    ["ao50", 50, 3],
    ["ao100", 100, 5],
  ];

  const SESSION_ID_RE = /^\/api\/sessions\/(\d+)$/;
  const SESSION_REVIEW_RE = /^\/api\/sessions\/(\d+)\/review$/;

  function round2(x) {
    return Math.round(x * 100) / 100;
  }

  /* ---- Rolling averages (mirrors fmc_web/storage.py) ---- */

  function extractModeMetric(mode, row) {
    if (mode === "eo") {
      return Array.isArray(row.eo_axes) && row.eo_axes.length > 0 ? Math.trunc(Number(row.canceled_htm)) : null;
    }
    if (mode === "dr") {
      return Array.isArray(row.dr_axes) && row.dr_axes.length > 0 ? Math.trunc(Number(row.canceled_htm)) : null;
    }
    if (mode === "htr_reduction") {
      return row.is_htr ? Math.trunc(Number(row.canceled_htm)) : null;
    }
    if (mode === "htr_recognition") {
      return String(row.comment || "").includes("(Correct)")
        ? Math.trunc(Number(row.elapsed_seconds))
        : null;
    }
    return row.is_solved ? Math.trunc(Number(row.canceled_htm)) : null;
  }

  function windowAverage(win, trim) {
    const finite = win.filter((v) => v !== null && v !== undefined).sort((a, b) => a - b);
    const dnfCount = win.length - finite.length;
    if (dnfCount > trim) return "DNF";
    const kept = finite.slice(trim, win.length - trim);
    const sum = kept.reduce((acc, v) => acc + v, 0);
    return round2(sum / kept.length);
  }

  function computeRollingAverages(values, unit = "htm") {
    let single;
    if (!values || values.length === 0) {
      single = { best: null, current: null };
    } else {
      const last = values[values.length - 1];
      const currentSingle = last !== null && last !== undefined ? last : "DNF";
      const finiteSingles = values.filter((v) => v !== null && v !== undefined);
      const bestSingle = finiteSingles.length > 0 ? Math.min(...finiteSingles) : "DNF";
      single = { best: bestSingle, current: currentSingle };
    }

    const result = {
      unit,
      count: values ? values.length : 0,
      single,
    };

    for (const [key, size, trim] of ROLLING_SPECS) {
      if (!values || values.length < size) {
        result[key] = { best: null, current: null };
        continue;
      }
      const windows = [];
      for (let i = 0; i <= values.length - size; i++) {
        windows.push(windowAverage(values.slice(i, i + size), trim));
      }
      const currentAvg = windows[windows.length - 1];
      const finiteAvgs = windows.filter((r) => typeof r === "number");
      const bestAvg = finiteAvgs.length > 0 ? Math.min(...finiteAvgs) : "DNF";
      result[key] = { best: bestAvg, current: currentAvg };
    }

    return result;
  }

  /* ---- localStorage persistence (mirrors fmc_web/storage.py) ---- */

  function createMemoryStorage() {
    const map = Object.create(null);
    return {
      getItem: (k) => (Object.prototype.hasOwnProperty.call(map, k) ? map[k] : null),
      setItem: (k, v) => {
        map[k] = String(v);
      },
      removeItem: (k) => {
        delete map[k];
      },
    };
  }

  function detectStorage() {
    try {
      if (typeof root.localStorage !== "undefined" && root.localStorage !== null) {
        const probe = "__fmc_probe__";
        root.localStorage.setItem(probe, "1");
        root.localStorage.removeItem(probe);
        return root.localStorage;
      }
    } catch (_err) {
      // Fallback to in-memory storage (e.g., restricted private mode).
    }
    return createMemoryStorage();
  }

  let storage = detectStorage();

  function emptyStore() {
    return { version: 1, next_id: 1, sessions: [] };
  }

  function loadState() {
    try {
      const raw = storage.getItem(STORAGE_KEY);
      if (!raw) return emptyStore();
      const parsed = JSON.parse(raw);
      if (!parsed || typeof parsed !== "object" || !Array.isArray(parsed.sessions)) {
        return emptyStore();
      }
      const maxId = parsed.sessions.reduce((mx, s) => Math.max(mx, Number(s && s.id) || 0), 0);
      const nextId = Math.max(maxId + 1, Math.trunc(Number(parsed.next_id) || 1));
      return {
        version: 1,
        next_id: nextId,
        sessions: parsed.sessions,
      };
    } catch (_err) {
      return emptyStore();
    }
  }

  function saveState(st) {
    storage.setItem(STORAGE_KEY, JSON.stringify(st));
  }

  function normalizeComment(comment) {
    if (typeof comment !== "string") {
      throw new Error("'comment' must be a string.");
    }
    const clean = comment.trim();
    if (clean.length > MAX_COMMENT_LENGTH) {
      throw new Error(`Comment exceeds maximum length of ${MAX_COMMENT_LENGTH} characters.`);
    }
    return clean;
  }

  function normalizeRemaining(val) {
    if (val === null || val === undefined) return null;
    if (typeof val === "boolean") throw new Error("'remaining_seconds' must be an integer.");
    const parsed = Math.trunc(Number(val));
    if (!Number.isFinite(parsed)) throw new Error("'remaining_seconds' must be an integer.");
    return Math.max(0, parsed);
  }

  function cloneRow(row) {
    return {
      id: Number(row.id),
      created_at: String(row.created_at),
      mode: String(row.mode),
      scramble: String(row.scramble),
      niss: String(row.niss),
      linear_moves: String(row.linear_moves),
      canceled_htm: Math.trunc(Number(row.canceled_htm) || 0),
      is_solved: Boolean(row.is_solved),
      eo_axes: Array.isArray(row.eo_axes) ? row.eo_axes.slice() : [],
      dr_axes: Array.isArray(row.dr_axes) ? row.dr_axes.slice() : [],
      is_htr: Boolean(row.is_htr),
      skeleton_label: String(row.skeleton_label || ""),
      elapsed_seconds: Math.max(0, Math.trunc(Number(row.elapsed_seconds) || 0)),
      remaining_seconds: row.remaining_seconds === null || row.remaining_seconds === undefined
        ? null
        : Math.max(0, Math.trunc(Number(row.remaining_seconds) || 0)),
      comment: String(row.comment || ""),
    };
  }

  function addSession({ mode, niss, analysis, elapsed_seconds = 0, remaining_seconds = null, comment = "" }) {
    const cleanMode = String(mode || "workbench").trim().toLowerCase();
    if (!VALID_MODES.has(cleanMode)) {
      throw new Error(`Invalid mode '${mode}'.`);
    }
    const cleanComment = normalizeComment(comment);
    const elapsed = Math.max(0, Math.trunc(Number(elapsed_seconds) || 0));
    const remaining = normalizeRemaining(remaining_seconds);
    const st = loadState();
    const sol = analysis.solution;
    const record = cloneRow({
      id: st.next_id,
      created_at: new Date().toISOString(),
      mode: cleanMode,
      scramble: analysis.scramble,
      niss: String(niss || ""),
      linear_moves: sol.linear_moves,
      canceled_htm: sol.canceled_htm,
      is_solved: Boolean(analysis.is_solved),
      eo_axes: analysis.eo.solved_axes,
      dr_axes: analysis.dr.solved_axes,
      is_htr: Boolean(analysis.htr.is_htr),
      skeleton_label: analysis.skeleton.label,
      elapsed_seconds: elapsed,
      remaining_seconds: remaining,
      comment: cleanComment,
    });
    st.next_id += 1;
    st.sessions.push(record);
    saveState(st);
    return record;
  }

  function getSession(sessionId) {
    const st = loadState();
    const found = st.sessions.find((s) => Number(s.id) === Number(sessionId));
    return found ? cloneRow(found) : null;
  }

  function listSessions(limit = 50, mode = null) {
    const parsedLimit = Math.trunc(Number(limit));
    if (!Number.isFinite(parsedLimit)) {
      throw new Error("Invalid limit parameter.");
    }
    const safeLimit = Math.max(1, Math.min(500, parsedLimit));

    let cleanMode = null;
    if (mode !== null && mode !== undefined && String(mode).trim() && String(mode).trim().toLowerCase() !== "all") {
      const candidate = String(mode).trim().toLowerCase();
      if (!VALID_MODES.has(candidate)) {
        throw new Error(`Invalid mode '${mode}'.`);
      }
      cleanMode = candidate;
    }

    const st = loadState();
    const modeCounts = {};
    for (const s of st.sessions) {
      modeCounts[s.mode] = (modeCounts[s.mode] || 0) + 1;
    }

    const filteredAsc = (cleanMode === null ? st.sessions : st.sessions.filter((s) => s.mode === cleanMode))
      .slice()
      .sort((a, b) => Number(a.id) - Number(b.id));

    const totalAttempts = filteredAsc.length;
    const solvedHtms = filteredAsc.filter((s) => s.is_solved).map((s) => Math.trunc(Number(s.canceled_htm)));
    const solvedCount = solvedHtms.length;
    const bestHtm = solvedCount > 0 ? Math.min(...solvedHtms) : null;
    const avgSolvedHtm = solvedCount > 0
      ? round2(solvedHtms.reduce((acc, v) => acc + v, 0) / solvedCount)
      : null;

    let averages = null;
    if (cleanMode !== null) {
      const values = filteredAsc.map((row) => extractModeMetric(cleanMode, row));
      const unit = cleanMode === "htr_recognition" ? "seconds" : "htm";
      averages = computeRollingAverages(values, unit);
    }

    const rowsDesc = filteredAsc.slice().reverse().slice(0, safeLimit).map(cloneRow);
    return {
      sessions: rowsDesc,
      stats: {
        total_attempts: totalAttempts,
        solved_count: solvedCount,
        best_htm: bestHtm,
        avg_solved_htm: avgSolvedHtm,
        averages,
      },
      mode_counts: modeCounts,
    };
  }

  function updateSession(sessionId, { niss, analysis, elapsed_seconds = 0, remaining_seconds = null, comment = null }) {
    const st = loadState();
    const idx = st.sessions.findIndex((s) => Number(s.id) === Number(sessionId));
    if (idx === -1) return null;

    const current = st.sessions[idx];
    const nextComment = comment !== null && comment !== undefined ? normalizeComment(comment) : current.comment;
    const elapsed = Math.max(0, Math.trunc(Number(elapsed_seconds) || 0));
    const remaining = normalizeRemaining(remaining_seconds);
    const sol = analysis.solution;

    const updated = cloneRow({
      id: current.id,
      created_at: current.created_at,
      mode: current.mode,
      scramble: analysis.scramble,
      niss: String(niss || ""),
      linear_moves: sol.linear_moves,
      canceled_htm: sol.canceled_htm,
      is_solved: Boolean(analysis.is_solved),
      eo_axes: analysis.eo.solved_axes,
      dr_axes: analysis.dr.solved_axes,
      is_htr: Boolean(analysis.htr.is_htr),
      skeleton_label: analysis.skeleton.label,
      elapsed_seconds: elapsed,
      remaining_seconds: remaining,
      comment: nextComment,
    });
    st.sessions[idx] = updated;
    saveState(st);
    return updated;
  }

  function updateSessionComment(sessionId, comment) {
    const cleanComment = normalizeComment(comment);
    const st = loadState();
    const idx = st.sessions.findIndex((s) => Number(s.id) === Number(sessionId));
    if (idx === -1) return null;
    st.sessions[idx] = cloneRow(Object.assign({}, st.sessions[idx], { comment: cleanComment }));
    saveState(st);
    return st.sessions[idx];
  }

  function deleteSession(sessionId) {
    const st = loadState();
    const nextSessions = st.sessions.filter((s) => Number(s.id) !== Number(sessionId));
    if (nextSessions.length === st.sessions.length) return false;
    st.sessions = nextSessions;
    saveState(st);
    return true;
  }

  function exportData() {
    return JSON.stringify(loadState(), null, 2);
  }

  function importData(rawText) {
    let parsed;
    try {
      parsed = JSON.parse(String(rawText));
    } catch (_err) {
      throw new Error("Invalid JSON backup file.");
    }
    if (!parsed || typeof parsed !== "object" || !Array.isArray(parsed.sessions)) {
      throw new Error("Backup JSON must contain a 'sessions' array.");
    }

    const seenIds = new Set();
    let maxId = 0;
    const normalized = [];
    for (const raw of parsed.sessions) {
      if (!raw || typeof raw !== "object") continue;
      let id = Math.trunc(Number(raw.id) || 0);
      if (id <= 0 || seenIds.has(id)) {
        id = maxId + 1;
      }
      seenIds.add(id);
      if (id > maxId) maxId = id;
      const mode = String(raw.mode || "workbench").trim().toLowerCase();
      const safeMode = VALID_MODES.has(mode) ? mode : "workbench";
      normalized.push(cloneRow({
        id,
        created_at: raw.created_at || new Date().toISOString(),
        mode: safeMode,
        scramble: String(raw.scramble || ""),
        niss: String(raw.niss || ""),
        linear_moves: String(raw.linear_moves || ""),
        canceled_htm: raw.canceled_htm,
        is_solved: Boolean(raw.is_solved),
        eo_axes: Array.isArray(raw.eo_axes) ? raw.eo_axes : [],
        dr_axes: Array.isArray(raw.dr_axes) ? raw.dr_axes : [],
        is_htr: Boolean(raw.is_htr),
        skeleton_label: String(raw.skeleton_label || ""),
        elapsed_seconds: raw.elapsed_seconds,
        remaining_seconds: raw.remaining_seconds,
        comment: String(raw.comment || "").slice(0, MAX_COMMENT_LENGTH),
      }));
    }

    const next = {
      version: 1,
      next_id: maxId + 1,
      sessions: normalized,
    };
    saveState(next);
    return { imported_sessions: normalized.length };
  }

  function resetData() {
    saveState(emptyStore());
  }

  /* ---- Web Worker RPC client ---- */

  let worker = null;
  let nextRpcId = 1;
  let pending = new Map();
  let statusListeners = [];
  let customWorkerHandler = null;
  let lastStatus = { state: "idle", message: "" };

  function emitStatus(info) {
    lastStatus = info;
    for (const cb of statusListeners) {
      try {
        cb(info);
      } catch (_err) {
        // Ignore listener errors.
      }
    }
  }

  function onStatus(cb) {
    if (typeof cb !== "function") return;
    statusListeners.push(cb);
    if (lastStatus.state !== "idle") {
      cb(lastStatus);
    }
  }

  function ensureWorker() {
    if (worker) return worker;
    worker = new Worker("static/fmc_worker.js");
    worker.onmessage = (event) => {
      const msg = event.data || {};
      if (msg.type === "status") {
        emitStatus({ state: msg.state, message: msg.message || "" });
        return;
      }
      const entry = pending.get(msg.id);
      if (!entry) return;
      pending.delete(msg.id);
      if (msg.ok) entry.resolve(msg.data);
      else entry.reject(new Error(msg.error || "Solver engine error."));
    };
    worker.onerror = (event) => {
      const message = event && event.message ? event.message : "Worker crashed.";
      emitStatus({ state: "error", message });
      for (const entry of pending.values()) {
        entry.reject(new Error(message));
      }
      pending.clear();
    };
    return worker;
  }

  function callWorker(action, payload) {
    if (customWorkerHandler) {
      return Promise.resolve().then(() => customWorkerHandler(action, payload || {}));
    }
    const w = ensureWorker();
    const id = nextRpcId++;
    return new Promise((resolve, reject) => {
      pending.set(id, { resolve, reject });
      w.postMessage({ id, action, payload: payload || {} });
    });
  }

  function init() {
    if (customWorkerHandler) return;
    const w = ensureWorker();
    w.postMessage({ type: "init" });
  }

  function restartWorker() {
    if (worker) {
      worker.terminate();
      worker = null;
    }
    for (const entry of pending.values()) {
      entry.reject(new Error("Solver cancelled."));
    }
    pending.clear();
    emitStatus({ state: "loading", message: "Restarting Python solver engine…" });
    init();
  }

  /* ---- API Router (mirrors fmc_web/server.py) ---- */

  function parseQuery(qs) {
    const out = Object.create(null);
    if (!qs) return out;
    for (const part of qs.split("&")) {
      if (!part) continue;
      const eq = part.indexOf("=");
      const k = decodeURIComponent(eq === -1 ? part : part.slice(0, eq));
      const v = decodeURIComponent((eq === -1 ? "" : part.slice(eq + 1)).replace(/\+/g, " "));
      if (!out[k]) out[k] = [];
      out[k].push(v);
    }
    return out;
  }

  async function handle(url, options = {}) {
    const method = String(options.method || "GET").toUpperCase();
    const cleaned = String(url).replace(/^\/+/, "");
    const qIdx = cleaned.indexOf("?");
    const path = "/" + (qIdx === -1 ? cleaned : cleaned.slice(0, qIdx));
    const qs = parseQuery(qIdx === -1 ? "" : cleaned.slice(qIdx + 1));
    const body = options.body ? JSON.parse(options.body) : {};

    if (method === "GET" && path === "/api/health") {
      return { status: "ok", version: APP_VERSION, mode: "static-pyodide" };
    }

    if (method === "GET" && path === "/api/sessions") {
      const limit = qs.limit ? Number(qs.limit[0]) : 50;
      const mode = qs.mode ? qs.mode[0] : null;
      return listSessions(limit, mode);
    }

    const reviewMatch = SESSION_REVIEW_RE.exec(path);
    if (method === "GET" && reviewMatch) {
      const sessionId = Number(reviewMatch[1]);
      const session = getSession(sessionId);
      if (!session) throw new Error("Session not found");
      const review = await callWorker("review", {
        scramble: session.scramble,
        niss: session.niss,
      });
      return { session, review };
    }

    if (method === "POST" && path === "/api/analyze") {
      return await callWorker("analyze", body);
    }

    if (method === "POST" && path === "/api/insertions") {
      return await callWorker("insertions", body);
    }

    if (method === "POST" && path === "/api/fmcbot") {
      return await callWorker("fmcbot", body);
    }

    if (method === "POST" && path === "/api/scramble") {
      return await callWorker("scramble", body);
    }

    if (method === "POST" && path === "/api/sessions") {
      const scramble = body.scramble !== undefined ? body.scramble : "";
      const niss = body.niss !== undefined ? body.niss : "";
      const comment = body.comment !== undefined ? body.comment : "";
      if (typeof scramble !== "string" || typeof niss !== "string") {
        throw new Error("'scramble' and 'niss' must be strings.");
      }
      if (typeof comment !== "string") {
        throw new Error("'comment' must be a string.");
      }
      const remaining = normalizeRemaining(body.remaining_seconds);
      const analysis = await callWorker("analyze_summary", { scramble, niss });
      return addSession({
        mode: body.mode || "workbench",
        niss,
        analysis,
        elapsed_seconds: body.elapsed_seconds || 0,
        remaining_seconds: remaining,
        comment,
      });
    }

    const idMatch = SESSION_ID_RE.exec(path);
    if (method === "PATCH" && idMatch) {
      const sessionId = Number(idMatch[1]);
      if ("scramble" in body || "niss" in body) {
        if (typeof body.scramble !== "string" || typeof body.niss !== "string") {
          throw new Error("'scramble' and 'niss' must be strings.");
        }
        if (body.comment !== undefined && body.comment !== null && typeof body.comment !== "string") {
          throw new Error("'comment' must be a string.");
        }
        const remaining = normalizeRemaining(body.remaining_seconds);
        const analysis = await callWorker("analyze_summary", {
          scramble: body.scramble,
          niss: body.niss,
        });
        const updated = updateSession(sessionId, {
          niss: body.niss,
          analysis,
          elapsed_seconds: body.elapsed_seconds || 0,
          remaining_seconds: remaining,
          comment: body.comment !== undefined ? body.comment : null,
        });
        if (!updated) throw new Error("Session not found");
        return updated;
      }
      if (!("comment" in body) || typeof body.comment !== "string") {
        throw new Error("Provide 'comment' or ('scramble' and 'niss') to update.");
      }
      const updated = updateSessionComment(sessionId, body.comment);
      if (!updated) throw new Error("Session not found");
      return updated;
    }

    if (method === "DELETE" && idMatch) {
      const sessionId = Number(idMatch[1]);
      const deleted = deleteSession(sessionId);
      if (!deleted) throw new Error("Session not found");
      return { deleted: true, id: sessionId };
    }

    throw new Error(`Not found: ${method} ${path}`);
  }

  root.FMCStaticAPI = {
    handle,
    init,
    onStatus,
    restartWorker,
    exportData,
    importData,
    resetData,
    _internals: {
      computeRollingAverages,
      extractModeMetric,
      setWorkerHandler: (fn) => {
        customWorkerHandler = fn;
      },
      setStorage: (s) => {
        storage = s;
      },
      loadState,
    },
  };
})();
