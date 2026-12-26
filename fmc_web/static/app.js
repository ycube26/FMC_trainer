/* Frontend controller for the FMC Coach local 3D workbench. */
(function () {
  "use strict";

  const TIMER_STORAGE_KEY = "fmc_coach_timer_durations_v1";
  const MIN_TIMER_SECONDS = 1;
  const MAX_TIMER_SECONDS = 10800;
  const DEFAULT_MODE_DURATIONS = {
    workbench: 3600,
    eo: 600,
    dr: 1200,
    dr_finish: 1500,
    leave_slice: 300,
    double_slice: 600,
    htr_reduction: 600,
    htr_recognition: 120,
    htr: 600,
  };

  // Add links by setting `url` (e.g. "https://...") or appending new objects here.
  const RESOURCE_SECTIONS = [
    {
      category: "Domino Reduction (DR)",
      description: "≤5 move DR trigger sheet and Domino Reduction guides.",
      embeddedPanels: ["dr-triggers-panel"],
      items: [
        {
          title: "Domino Reduction (DR) Guide",
          description: "Comprehensive Domino Reduction guide covering DR concepts, cases, and techniques.",
          tag: "Guide",
          url: "https://docs.google.com/document/d/1E_5wSKvQFXXZY4f3xLM76qMUrVGp9Pe7vgotS0X-T4U/edit?tab=t.0#heading=h.mvrbvvvurmu0",
        },
      ],
    },
    {
      category: "Half Turn Reduction (HTR) & Triggers",
      description: "HTR subset recognition, quarter-turn counting, and DR-breaking trigger sheets.",
      embeddedPanels: ["htr-triggers-panel"],
      items: [
        {
          title: "HTR Subset Guide (2c3, 4a1, 4a2, 4b2…)",
          description: "Recognizing corner subsets, bad-edge counts, and shortest HTR paths.",
          tag: "Guide",
          url: "https://docs.google.com/document/d/1_NMlyPh2Ifd1E0ivos-15Sp-by-KPxoOsj9JD4pJuHI/edit?tab=t.0#heading=h.3km7zdqm21jw",
        },
      ],
    },
    {
      category: "Finishes & Slice Insertions",
      description: "Slice theory, leave-slice insertions, and finish guides.",
      items: [
        {
          title: "Slice Theory (Sebastiano Tronto)",
          description: "Comprehensive guide to DR slice theory, leave-slice insertions, and cancellations.",
          tag: "Guide",
          url: "https://sebastiano.tronto.net/speedcubing/slice-theory/",
        },
        {
          title: "Leave Slice Insertions",
          description: "Finding optimal slice insertions and center-offset cancellations.",
          tag: "Guide",
          url: "https://docs.google.com/document/d/18HQP4z5vbbk1dbvazjd5GGdaVwiiT2GXTcSAMYSUP2g/edit?tab=t.0#heading=h.ahtgwmj675bt",
        },
      ],
    },
    {
      category: "General Guides & External Tools",
      description: "Comprehensive FMC walkthroughs, study materials, and community solvers.",
      items: [
        {
          title: "333.fm",
          description: "Online FMC practice platform, tutorials, leaderboards, and community resources.",
          tag: "Platform",
          url: "https://333.fm/",
        },
        {
          title: "Mallard",
          description: "Web-based EO, DR, HTR, and finish solver for FMC analysis.",
          tag: "Solver",
          url: "https://joba.me/mallard/",
        },
      ],
    },
  ];

  // All 26 irreducible <=5 move DR triggers (EO FB -> DR UD), verified against fmc_engine.
  const DR_TRIGGERS_SHEET = [
    { "moves": 1, "dr_case": "4c4e", "e_edges": 2, "trigger": "R", "setup": "R'", "alts": ["R'", "L", "L'"], "name": "Conjugate & Solve" },
    { "moves": 2, "dr_case": "8c8e", "e_edges": 4, "trigger": "R L'", "setup": "L R'", "alts": ["R L"], "name": "Double Quarter Turn" },
    { "moves": 3, "dr_case": "3c2e", "e_edges": 1, "trigger": "R U R'", "setup": "R U' R'", "alts": ["R U' R'", "R D R'", "R D' R'"], "name": "F2L" },
    { "moves": 3, "dr_case": "4c2e", "e_edges": 1, "trigger": "R U2 R'", "setup": "R U2 R'", "alts": ["R F2 R'", "R D2 R'", "R B2 R'"], "name": "Column & Bar" },
    { "moves": 3, "dr_case": "4c6e", "e_edges": 3, "trigger": "R U2 L'", "setup": "L U2 R'", "alts": ["R F2 L'", "R D2 L'", "R B2 L'"], "name": "Opposite Column & Bar" },
    { "moves": 3, "dr_case": "7c8e", "e_edges": 4, "trigger": "R U L'", "setup": "L U' R'", "alts": ["R U' L'", "R D L'", "R D' L'"], "name": "Opposite F2L" },
    { "moves": 4, "dr_case": "0c4e", "e_edges": 2, "trigger": "R U2 D2 L'", "setup": "L D2 U2 R'", "alts": ["R F2 B2 L'"], "name": "Break & Solve (R E2 L')" },
    { "moves": 4, "dr_case": "3c6e", "e_edges": 3, "trigger": "R U D2 L'", "setup": "L D2 U' R'", "alts": ["R U2 D L'", "R U' D2 L'"], "name": "Opposite U/D2" },
    { "moves": 4, "dr_case": "5c4e", "e_edges": 2, "trigger": "R F2 U R'", "setup": "R U' F2 R'", "alts": ["R U F2 R'", "R F2 U' R'"], "name": "F2 + U (same face)" },
    { "moves": 4, "dr_case": "5c6e", "e_edges": 3, "trigger": "R F2 U L'", "setup": "L U' F2 R'", "alts": ["R U F2 L'", "R F2 U' L'"], "name": "F2 + U (opp. face)" },
    { "moves": 4, "dr_case": "6c4e", "e_edges": 2, "trigger": "R U D R'", "setup": "R D' U' R'", "alts": ["R U' D' R'"], "name": "Same-dir U D (same face)" },
    { "moves": 4, "dr_case": "6c4e", "e_edges": 2, "trigger": "R U D' R'", "setup": "R D U' R'", "alts": ["R U' D R'"], "name": "Opp-dir U D' (same face)" },
    { "moves": 4, "dr_case": "6c6e", "e_edges": 3, "trigger": "R U R L'", "setup": "L R' U' R'", "alts": ["R U R' L'", "R U' R L'"], "name": "Double R/L + U" },
    { "moves": 4, "dr_case": "6c8e", "e_edges": 4, "trigger": "R U D L'", "setup": "L D' U' R'", "alts": ["R U' D' L'"], "name": "Same-dir U D (opp. face)" },
    { "moves": 4, "dr_case": "6c8e", "e_edges": 4, "trigger": "R U D' L'", "setup": "L D U' R'", "alts": ["R U' D L'"], "name": "Opp-dir U D' (opp. face)" },
    { "moves": 4, "dr_case": "7c4e", "e_edges": 2, "trigger": "R U D2 R'", "setup": "R D2 U' R'", "alts": ["R U2 D R'", "R U' D2 R'"], "name": "Same-face U/D2" },
    { "moves": 4, "dr_case": "8c4e", "e_edges": 2, "trigger": "R U2 D2 R'", "setup": "R D2 U2 R'", "alts": ["R F2 B2 R'"], "name": "E2 Conjugate (R E2 R')" },
    { "moves": 5, "dr_case": "0c2e", "e_edges": 1, "trigger": "R U2 F2 U2 R'", "setup": "R U2 F2 U2 R'", "alts": ["R F2 U2 F2 R'", "R D2 F2 D2 R'"], "name": "2e Slice Setup" },
    { "moves": 5, "dr_case": "2c0e", "e_edges": 0, "trigger": "R U L2 U' R'", "setup": "R U L2 U' R'", "alts": ["R U' L2 U R'", "R D L2 D' R'"], "name": "Fake Swap" },
    { "moves": 5, "dr_case": "2c2e", "e_edges": 1, "trigger": "R U2 R U2 R'", "setup": "R U2 R' U2 R'", "alts": ["R U2 R' U2 R'", "R U' F2 U R'", "R F2 R F2 R'"], "name": "2c2e Standard" },
    { "moves": 5, "dr_case": "2c4e", "e_edges": 2, "trigger": "R U2 R F2 R'", "setup": "R F2 R' U2 R'", "alts": ["R F2 R' U2 R'", "R F2 R D2 R'"], "name": "2c4e Standard" },
    { "moves": 5, "dr_case": "3c4e", "e_edges": 2, "trigger": "R U R U R'", "setup": "R U' R' U' R'", "alts": ["R U' R' U' R'", "R U F2 U2 R'", "R U R F2 R'"], "name": "3c4e Sune-style" },
    { "moves": 5, "dr_case": "5c8e", "e_edges": 4, "trigger": "R U R2 D L'", "setup": "L D' R2 U' R'", "alts": ["R D R2 U L'", "R U' R2 D' L'"], "name": "5c8e R2 Bridge" },
    { "moves": 5, "dr_case": "6c6e", "e_edges": 3, "trigger": "R U' F2 D' R'", "setup": "R D F2 U R'", "alts": ["R D F2 U R'", "R U L U R'"], "name": "6c6e F2 / U-L Bridge" },
    { "moves": 5, "dr_case": "7c6e", "e_edges": 3, "trigger": "R F2 R U R'", "setup": "R U' R' F2 R'", "alts": ["R U' R' F2 R'", "R D F2 U2 R'"], "name": "7c6e F2-R-U" },
    { "moves": 5, "dr_case": "8c6e", "e_edges": 3, "trigger": "R U2 F2 D2 R'", "setup": "R D2 F2 U2 R'", "alts": ["R D2 F2 U2 R'", "R U2 F2 U2 L'"], "name": "8c6e Double-Half" }
  ];

  // Canonical 7m irreducible DR-breaking HTR triggers (all 10 orbits) + 4 key 8m 1-QT setups (UD DR -> HTR).
  const DR_BREAKING_HTR_TRIGGERS = [
    { "moves": 7, "htr_case": "2c4 4e", "trigger": "R U R' F2 L D' L'", "setup": "L D L' F2 R U' R'", "opt_niss": 8, "opt_linear": "9 / 9", "alts": ["R D R' B2 L U' L'"], "name": "Classic opposite-layer F2/B2 trigger (saves 2 linear, 1 NISS)" },
    { "moves": 7, "htr_case": "2c4 4e", "trigger": "R U R' F2 L D' L", "setup": "L' D L' F2 R U' R'", "opt_niss": 8, "opt_linear": "9 / 8", "alts": ["R D R' B2 L U' L"], "name": "Opposite-layer flipped-finish variant (L' ↔ L)" },
    { "moves": 7, "htr_case": "2c4 2e", "trigger": "R U R' B2 R U' R'", "setup": "R U R' B2 R U' R'", "opt_niss": 8, "opt_linear": "8 / 8", "alts": ["R D R' F2 R D' R'"], "name": "Same-side B2 conjugate (self-inverse)" },
    { "moves": 7, "htr_case": "2c4 2e", "trigger": "R U R' B2 R U' R", "setup": "R' U R' B2 R U' R'", "opt_niss": 8, "opt_linear": "8 / 9", "alts": ["R D R' F2 R D' R"], "name": "Same-side B2 flipped-finish variant (R' ↔ R)" },
    { "moves": 7, "htr_case": "2c4 2e", "trigger": "R U' R F2 R' U R'", "setup": "R U' R F2 R' U R'", "opt_niss": 8, "opt_linear": "9 / 9", "alts": ["R D' R B2 R' D R'"], "name": "Inverted-twist F2 conjugate (self-inverse, saves 2 linear)" },
    { "moves": 7, "htr_case": "2c4 2e", "trigger": "R U L' U2 R U' L'", "setup": "L U R' U2 L U' R'", "opt_niss": 8, "opt_linear": "8 / 8", "alts": ["R D L' D2 R D' L'"], "name": "U-layer cross-side U2 trigger" },
    { "moves": 7, "htr_case": "2c4 2e", "trigger": "R U L' U2 R U' L", "setup": "L' U R' U2 L U' R'", "opt_niss": 8, "opt_linear": "8 / 8", "alts": ["R D L' D2 R D' L"], "name": "U-layer cross-side flipped-finish variant (L' ↔ L)" },
    { "moves": 7, "htr_case": "2c4 2e", "trigger": "R U' L U2 R' U L'", "setup": "L U' R U2 L' U R'", "opt_niss": 8, "opt_linear": "8 / 8", "alts": ["R D' L D2 R' D L'"], "name": "U-layer opposite-twist cross-side trigger" },
    { "moves": 7, "htr_case": "2c4 0e", "trigger": "R U L' D2 L U' R'", "setup": "R U L' D2 L U' R'", "opt_niss": 8, "opt_linear": "8 / 8", "alts": ["R D L' U2 L D' R'"], "name": "Opposite-side D2 conjugate (0 bad edges, self-inverse)" },
    { "moves": 7, "htr_case": "2c4 0e", "trigger": "R U L' D2 L U' R", "setup": "R' U L' D2 L U' R'", "opt_niss": 8, "opt_linear": "8 / 8", "alts": ["R D L' U2 L D' R"], "name": "Opposite-side D2 flipped-finish variant (R' ↔ R)" },
    { "moves": 8, "htr_case": "4b5 4e", "trigger": "U R U R' F2 L D' L'", "setup": "L D L' F2 R U' R' U'", "opt_niss": 9, "opt_linear": "10 / 9", "alts": ["U' R D R' B2 L U' L'"], "name": "1-QT setup into classic 2c4 4e trigger" },
    { "moves": 8, "htr_case": "4b5 4e", "trigger": "U R' U' R B2 L' D L'", "setup": "L D' L B2 R' U R U'", "opt_niss": 9, "opt_linear": "10 / 10", "alts": ["D R' D' R F2 L' U L'"], "name": "1-QT setup into opposite-layer trigger (saves 2 linear both sides)" },
    { "moves": 8, "htr_case": "2c5 4e", "trigger": "U R' U R' B2 R U' R'", "setup": "R U R' B2 R U' R U'", "opt_niss": 9, "opt_linear": "10 / 10", "alts": ["D R' D R' F2 R D' R'"], "name": "1-QT setup into same-side B2 trigger (saves 2 linear both sides)" },
    { "moves": 8, "htr_case": "2c5 2e", "trigger": "U R' U R' F2 L D' L'", "setup": "L D L' F2 R U' R U'", "opt_niss": 9, "opt_linear": "9 / 10", "alts": ["D R' D R' B2 L U' L'"], "name": "1-QT setup into opposite-layer F2 trigger" }
  ];

  function clampTimerSeconds(secs) {
    return Math.max(MIN_TIMER_SECONDS, Math.min(MAX_TIMER_SECONDS, Math.round(secs)));
  }

  function loadSavedDurations() {
    const merged = { ...DEFAULT_MODE_DURATIONS };
    try {
      const raw = window.localStorage.getItem(TIMER_STORAGE_KEY);
      if (!raw) return merged;
      const parsed = JSON.parse(raw);
      if (!parsed || typeof parsed !== "object") return merged;
      for (const [mode, val] of Object.entries(parsed)) {
        const num = Number(val);
        if (Number.isFinite(num) && num > 0 && mode in DEFAULT_MODE_DURATIONS) {
          merged[mode] = clampTimerSeconds(num);
        }
      }
    } catch {
      // Ignore storage errors (e.g., private browsing restrictions)
    }
    return merged;
  }

  function saveDurations(map) {
    try {
      window.localStorage.setItem(TIMER_STORAGE_KEY, JSON.stringify(map));
    } catch {
      // Ignore storage errors
    }
  }

  const state = {
    mode: "workbench",
    historyMode: "all",
    drill: null,
    analysis: null,
    stepIndex: 0,
    viewSide: "auto",
    eoHighlightAxis: "",
    modeDurations: loadSavedDurations(),
    timerDurationSeconds: 3600,
    timerSeconds: 3600,
    timerRunning: false,
    timerHandle: null,
    playing: false,
    playHandle: null,
    analyzeTimer: null,
    htrRevealed: false,
    htrReductionRevealed: false,
    htrRecogRevealed: false,
    htrRecogLastResult: null,
    htrRecogStats: { correct: 0, total: 0, streak: 0 },
    drFinishRevealed: false,
    sliceInsertionRevealed: false,
    foundEos: [],
    editingSessionId: null,
    reviewFilter: "all",
    reviewSessions: [],
    reviewSelectedId: null,
    reviewData: null,
    reviewReplaySource: "user",
    reviewStepIndex: 0,
    reviewViewSide: "auto",
    reviewPlaying: false,
    reviewPlayHandle: null,
    reviewLoading: false,
    reviewLoadingStartMs: 0,
    reviewLoadingTimer: null,
    reviewRequestToken: 0,
    botLoadingTimer: null,
    botLoadingStartMs: 0,
    botRequestToken: 0,
    botLastResult: null,
    drTriggerFilter: "all",
    htrTriggerFilter: "all",
  };

  const MODE_LABELS = {
    workbench: "Workbench",
    mock: "Mock",
    eo: "EO Drill",
    dr: "DR Drill",
    dr_finish: "DR Finish Drill",
    leave_slice: "Leave Slice",
    double_slice: "Double Slice",
    htr_reduction: "HTR Drill",
    htr_recognition: "HTR Recognition",
    htr: "HTR Finish Drill",
  };

  const DRILL_MODES = new Set([
    "eo",
    "dr",
    "dr_finish",
    "htr_reduction",
    "htr_recognition",
    "htr",
    "leave_slice",
    "double_slice",
  ]);

  function formatSignedDelta(n) {
    return n >= 0 ? `+${n}` : String(n);
  }

  const AXIS_FACES = {
    UD: ["U", "D"],
    FB: ["F", "B"],
    RL: ["R", "L"],
  };

  function isDrMove(moveStr, drAxis) {
    if (!moveStr) return false;
    if (moveStr.endsWith("2")) return true;
    return (AXIS_FACES[drAxis] || []).includes(moveStr[0]);
  }

  const els = {};
  let cubeView = null;
  let reviewCubeView = null;

  function $(id) {
    return document.getElementById(id);
  }

  function escapeHtml(text) {
    return String(text)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function resizeScrambleInput() {
    if (!els.scrambleInput) return;
    els.scrambleInput.style.height = "auto";
    if (els.scrambleInput.scrollHeight > 0) {
      els.scrambleInput.style.height = `${els.scrambleInput.scrollHeight}px`;
    }
  }

  function showToast(message) {
    els.toast.textContent = message;
    els.toast.classList.remove("hidden");
    window.clearTimeout(showToast._t);
    showToast._t = window.setTimeout(() => els.toast.classList.add("hidden"), 2200);
  }

  function formatTimer(seconds) {
    const clamped = Math.max(0, Math.floor(seconds));
    const m = Math.floor(clamped / 60);
    const s = clamped % 60;
    return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  }

  function activeTimerMode() {
    return state.mode === "history" || state.mode === "review" ? "workbench" : state.mode;
  }

  function syncTimerDurationInputs(totalSeconds) {
    const clamped = Math.max(0, Math.floor(totalSeconds));
    if (els.timerMinutes) {
      els.timerMinutes.value = String(Math.floor(clamped / 60));
    }
    if (els.timerSeconds) {
      els.timerSeconds.value = String(clamped % 60);
    }
  }

  function stopTimer() {
    state.timerRunning = false;
    if (state.timerHandle) {
      window.clearInterval(state.timerHandle);
      state.timerHandle = null;
    }
  }

  function updateTimerDisplay() {
    els.timerDisplay.textContent = formatTimer(state.timerSeconds);
    els.timerDisplay.classList.toggle("timer-expired", state.timerSeconds <= 0);
    els.timerToggle.textContent = state.timerRunning ? "Pause" : "Start";
  }

  function applyDurationForMode(mode) {
    stopTimer();
    const targetMode = mode === "history" || mode === "review" ? "workbench" : mode;
    const secs =
      state.modeDurations[targetMode] ||
      DEFAULT_MODE_DURATIONS[targetMode] ||
      3600;
    state.timerDurationSeconds = secs;
    state.timerSeconds = secs;
    syncTimerDurationInputs(secs);
    updateTimerDisplay();
  }

  function commitTimerDurationInputs() {
    if (!els.timerMinutes && !els.timerSeconds) return;
    const mins = els.timerMinutes?.value.trim() === "" ? 0 : Number(els.timerMinutes?.value ?? 0);
    const secs = els.timerSeconds?.value.trim() === "" ? 0 : Number(els.timerSeconds?.value ?? 0);
    if (!Number.isFinite(mins) || !Number.isFinite(secs) || mins < 0 || secs < 0 || mins * 60 + secs <= 0) {
      syncTimerDurationInputs(state.timerDurationSeconds);
      return;
    }
    const totalSecs = clampTimerSeconds(mins * 60 + secs);
    const mode = activeTimerMode();
    state.modeDurations[mode] = totalSecs;
    saveDurations(state.modeDurations);
    stopTimer();
    state.timerDurationSeconds = totalSecs;
    state.timerSeconds = totalSecs;
    syncTimerDurationInputs(totalSecs);
    updateTimerDisplay();
    showToast(`Timer set to ${formatTimer(totalSecs)} for ${MODE_LABELS[mode] || mode}`);
  }

  function toggleTimer() {
    if (state.timerRunning) {
      stopTimer();
    } else {
      if (state.timerSeconds <= 0) {
        state.timerSeconds = state.timerDurationSeconds;
      }
      state.timerRunning = true;
      state.timerHandle = window.setInterval(() => {
        if (state.timerSeconds > 0) {
          state.timerSeconds -= 1;
          updateTimerDisplay();
        } else {
          stopTimer();
          updateTimerDisplay();
          showToast(`Time's up! (${formatTimer(state.timerDurationSeconds)} elapsed)`);
        }
      }, 1000);
    }
    updateTimerDisplay();
  }

  function resetTimer() {
    stopTimer();
    state.timerSeconds = state.timerDurationSeconds;
    updateTimerDisplay();
  }

  const IS_STATIC = Boolean(window.FMC_STATIC_MODE && window.FMCStaticAPI);

  async function apiJson(url, options) {
    if (IS_STATIC) {
      return await window.FMCStaticAPI.handle(url, options);
    }
    const resp = await fetch(url, options);
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      throw new Error(data.error || `Request failed (${resp.status})`);
    }
    return data;
  }

  function stopPlayback() {
    if (state.playHandle) {
      window.clearInterval(state.playHandle);
      state.playHandle = null;
    }
    state.playing = false;
    els.stepPlay.textContent = "Play";
  }

  function togglePlayback() {
    const trace = state.analysis?.trace || [];
    if (trace.length <= 1) return;
    if (state.playing) {
      stopPlayback();
      return;
    }
    if (state.stepIndex >= trace.length - 1) {
      state.stepIndex = 0;
    }
    state.playing = true;
    els.stepPlay.textContent = "Pause";
    state.playHandle = window.setInterval(() => {
      const steps = state.analysis?.trace || [];
      if (state.stepIndex >= steps.length - 1) {
        stopPlayback();
        return;
      }
      state.stepIndex += 1;
      renderCubeAndTimeline();
    }, 480);
  }

  function setError(message) {
    if (!message) {
      els.errorBanner.textContent = "";
      els.errorBanner.classList.add("hidden");
    } else {
      els.errorBanner.textContent = message;
      els.errorBanner.classList.remove("hidden");
    }
  }

  function showsEoSuggestions(mode) {
    return mode === "workbench" || mode === "eo";
  }

  async function runAnalyze(snapToEnd) {
    const scramble = els.scrambleInput.value.trim();
    const niss = els.nissInput.value;
    if (!scramble) {
      setError("");
      return false;
    }
    try {
      const data = await apiJson("/api/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          scramble,
          niss,
          include_eo_suggestions: showsEoSuggestions(state.mode),
          include_htr_finish: true,
          include_trace: true,
        }),
      });
      setError("");
      state.analysis = data;
      const maxIdx = Math.max(0, (data.trace?.length || 1) - 1);
      if (snapToEnd || state.stepIndex > maxIdx) {
        state.stepIndex = maxIdx;
      }
      state.htrRevealed = false;
      renderAll();
      return true;
    } catch (err) {
      setError(err.message);
      return false;
    }
  }

  function scheduleAnalyze() {
    window.clearTimeout(state.analyzeTimer);
    state.analyzeTimer = window.setTimeout(() => runAnalyze(true), 160);
  }

  function setEditingSessionId(id) {
    state.editingSessionId = id ?? null;
    if (els.saveSessionBtn) {
      els.saveSessionBtn.textContent =
        state.editingSessionId !== null ? "Save Changes" : "Save Attempt";
    }
  }

  async function loadScrambleForMode(mode) {
    stopPlayback();
    setEditingSessionId(null);
    clearSubmissionResult();
    const apiMode = mode === "workbench" ? "wca" : mode;
    const payload = { mode: apiMode };
    if (apiMode === "eo") {
      payload.axis = "ALL";
      payload.min_depth = 3;
      payload.max_depth = 5;
    } else if (apiMode === "dr") {
      payload.axis = "UD";
      payload.eo_axis = "FB";
    } else if (apiMode === "dr_finish") {
      payload.axis = "UD";
      payload.min_finish_htm = 12;
      payload.max_finish_htm = 15;
    } else if (apiMode === "leave_slice") {
      payload.axis = "UD";
      payload.min_skeleton_htm = 11;
      payload.max_skeleton_htm = 13;
    } else if (apiMode === "double_slice") {
      payload.axis = "UD";
      payload.min_skeleton_htm = 10;
      payload.max_skeleton_htm = 12;
    } else if (apiMode === "htr_reduction") {
      payload.axis = "UD";
      payload.min_depth = 7;
      payload.max_depth = 10;
    } else if (apiMode === "htr_recognition") {
      payload.axis = "UD";
    } else if (apiMode === "htr") {
      payload.min_finish_htm = 10;
      payload.max_finish_htm = 14;
    }

    state.drill = null;
    state.foundEos = [];
    state.htrReductionRevealed = false;
    state.htrRecogRevealed = false;
    state.htrRecogLastResult = null;
    state.drFinishRevealed = false;
    state.sliceInsertionRevealed = false;
    if (els.htrRecogCorner) els.htrRecogCorner.value = "";
    if (els.htrRecogQt) els.htrRecogQt.value = "";
    if (els.htrRecogEdges) els.htrRecogEdges.value = "";
    try {
      const data = await apiJson("/api/scramble", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      state.drill = data.drill;
      state.analysis = data.analysis;
      state.htrRevealed = false;
      state.htrReductionRevealed = false;
      state.htrRecogRevealed = false;
      state.htrRecogLastResult = null;
      state.drFinishRevealed = false;
      state.sliceInsertionRevealed = false;
      els.scrambleInput.value = data.scramble;
      resizeScrambleInput();
      if ((apiMode === "leave_slice" || apiMode === "double_slice") && data.drill?.skeleton) {
        els.nissInput.value = data.drill.skeleton;
        state.stepIndex = Math.max(0, (data.analysis?.trace?.length || 1) - 1);
      } else {
        els.nissInput.value = "";
        state.stepIndex = 0;
      }
      if (apiMode === "eo" && data.drill?.axis && data.drill.axis !== "ALL") {
        state.eoHighlightAxis = data.drill.axis;
      } else {
        state.eoHighlightAxis = "";
      }
      if (els.eoSuggestionsPanel) {
        els.eoSuggestionsPanel.open = apiMode !== "eo";
      }
      syncHighlightButtons();
      resetTimer();
      setError("");
      renderAll();
      if (apiMode === "htr_recognition" && els.htrRecogCorner) {
        els.htrRecogCorner.focus();
      }
    } catch (err) {
      const msg = err.message.includes("Invalid scramble mode")
        ? `${err.message} Restart the local fmc_coach.py --web server to load the latest drill modes.`
        : err.message;
      setError(msg);
      showToast(msg);
      renderDrillBanner();
      renderSummaryAndDiagnostics();
    }
  }

  function syncHighlightButtons() {
    document.querySelectorAll(".hl-btn").forEach((btn) => {
      btn.classList.toggle("active", (btn.dataset.axis || "") === state.eoHighlightAxis);
    });
  }

  function renderDrillBanner() {
    const banner = els.drillBanner;
    if (state.mode === "workbench" || state.mode === "history" || !state.drill) {
      banner.classList.add("hidden");
      return;
    }
    banner.classList.remove("hidden");
    els.resetSkeletonBtn.classList.toggle(
      "hidden",
      !((state.mode === "leave_slice" || state.mode === "double_slice") && Boolean(state.drill?.skeleton))
    );
    const a = state.analysis;
    let passed = false;
    let statusText = "In Progress";
    let statusClass = "badge-warn";
    if (state.mode === "eo") {
      const distMap = state.drill.optimal_eo_by_axis;
      const optSummary = distMap
        ? ["FB", "RL", "UD"]
            .filter((ax) => typeof distMap[ax] === "number")
            .map((ax) => `${ax} ${distMap[ax]}`)
            .join(", ") + " HTM"
        : `${state.drill.optimal_eo_htm} HTM`;
      els.drillTitle.textContent = "EO Drill — All Axes";
      els.drillGoal.textContent = `Find as many EOs as possible across all three axes (FB, RL, UD — normal & inverse). Optimal normal: ${optSummary}.`;
      const foundCount = state.foundEos.length;
      if (foundCount > 0) {
        statusText = `${foundCount} EO${foundCount === 1 ? "" : "s"} found`;
        statusClass = "badge-ok";
      } else if (a?.eo?.solved_axes?.length) {
        statusText = `EO on ${a.eo.solved_axes.join("/")}`;
        statusClass = "badge-ok";
      } else {
        statusText = "0 EOs found";
        statusClass = "badge-warn";
      }
    } else if (state.mode === "dr") {
      const axis = state.drill.dr_axis;
      els.drillTitle.textContent = `DR Drill — ${axis} axis`;
      els.drillGoal.textContent = `EO is solved on ${state.drill.eo_axis}. Reduce to Domino Reduction on ${axis}.`;
      passed = Boolean(a?.dr?.axes?.[axis]?.is_dr);
      statusText = passed ? "Passed!" : "In Progress";
      statusClass = passed ? "badge-ok" : "badge-warn";
    } else if (state.mode === "dr_finish") {
      const axis = state.drill.dr_axis;
      const optHtm = state.drill.optimal_finish_htm;
      els.drillTitle.textContent = `DR Finish Drill — ${axis} DR`;
      els.drillGoal.textContent = `Solve from ${axis} DR using DR moves only (NISS allowed). Optimal finish: ${optHtm} HTM.`;
      const tokens = a?.solution?.tokens || [];
      const onlyDr = tokens.every((t) => isDrMove(t.move, axis));
      const linearHtm = a?.solution?.canceled_htm ?? 0;
      const stepHtm = a?.solution?.step_htm ?? linearHtm;
      if (a?.is_solved && onlyDr && linearHtm <= optHtm) {
        statusText = `Optimal! (${linearHtm} HTM)`;
        statusClass = "badge-ok";
      } else if (a?.is_solved && onlyDr) {
        statusText = `Passed! (${linearHtm} / ${optHtm} HTM)`;
        statusClass = "badge-ok";
      } else if (a?.is_solved && !onlyDr) {
        statusText = "Solved (Left DR)";
        statusClass = "badge-warn";
      } else if (a?.htr?.is_htr) {
        statusText = `In HTR (${stepHtm} HTM)`;
        statusClass = "badge-warn";
      }
    } else if (state.mode === "leave_slice") {
      const axis = state.drill.dr_axis;
      const optHtm = state.drill.optimal_inserted_htm;
      const centerNote = state.drill.centers_e2
        ? ` (centers off by ${state.drill.center_offset})`
        : "";
      els.drillTitle.textContent = `Leave Slice Insertion — ${axis} DR (${state.drill.slice_name}-slice, ${state.drill.remaining_label})`;
      els.drillGoal.textContent = `Edit the pre-generated ${state.drill.skeleton_htm}-move skeleton${centerNote} using ${state.drill.slice_name}-slice insertions to solve the cube. Optimal insertion: ${optHtm} HTM (${formatSignedDelta(state.drill.optimal_delta)}).`;
      const tokens = a?.solution?.tokens || [];
      const onlyDr = tokens.every((t) => isDrMove(t.move, axis));
      const linearHtm = a?.solution?.canceled_htm ?? 0;
      const userDelta = linearHtm - state.drill.skeleton_htm;
      const atInitialSkeleton =
        els.nissInput.value.trim() === state.drill.skeleton &&
        els.scrambleInput.value.trim() === state.drill.scramble;
      if (a?.is_solved && onlyDr && linearHtm <= optHtm) {
        statusText = `Optimal! (${linearHtm} HTM, ${formatSignedDelta(userDelta)})`;
        statusClass = "badge-ok";
      } else if (a?.is_solved && onlyDr) {
        statusText = `Solved (${linearHtm} / ${optHtm} HTM)`;
        statusClass = "badge-ok";
      } else if (a?.is_solved && !onlyDr) {
        statusText = "Solved (Left DR)";
        statusClass = "badge-warn";
      } else if (atInitialSkeleton && a?.dr?.axes?.[axis]?.is_dr) {
        statusText = `Leave Slice (${state.drill.remaining_label})`;
        statusClass = "badge-warn";
      } else if (a?.skeleton?.unsolved_corners === 0 && a?.dr?.axes?.[axis]?.is_dr) {
        statusText = `Leave Slice (${a.skeleton.label})`;
        statusClass = "badge-warn";
      } else if (a?.htr?.is_htr && a?.dr?.axes?.[axis]?.is_dr) {
        statusText = `In HTR (${a.skeleton.label})`;
        statusClass = "badge-warn";
      }
    } else if (state.mode === "double_slice") {
      const axis = state.drill.dr_axis;
      const optHtm = state.drill.optimal_inserted_htm;
      const slicesLabel = (state.drill.slice_names || []).join(" + ");
      const slicesAnd = (state.drill.slice_names || []).join(" & ");
      const centerNote = state.drill.centers_e2
        ? ` (centers off by ${state.drill.center_offset})`
        : "";
      els.drillTitle.textContent = `Double Slice Insertion — ${axis} DR (${slicesLabel} slices, ${state.drill.remaining_label})`;
      els.drillGoal.textContent = `Edit the pre-generated ${state.drill.skeleton_htm}-move skeleton${centerNote} using ${slicesAnd}-slice insertions to solve the cube. Optimal insertion: ${optHtm} HTM (${formatSignedDelta(state.drill.optimal_delta)}).`;
      const tokens = a?.solution?.tokens || [];
      const onlyDr = tokens.every((t) => isDrMove(t.move, axis));
      const linearHtm = a?.solution?.canceled_htm ?? 0;
      const userDelta = linearHtm - state.drill.skeleton_htm;
      const atInitialSkeleton =
        els.nissInput.value.trim() === state.drill.skeleton &&
        els.scrambleInput.value.trim() === state.drill.scramble;
      if (a?.is_solved && onlyDr && linearHtm <= optHtm) {
        statusText = `Optimal! (${linearHtm} HTM, ${formatSignedDelta(userDelta)})`;
        statusClass = "badge-ok";
      } else if (a?.is_solved && onlyDr) {
        statusText = `Solved (${linearHtm} / ${optHtm} HTM)`;
        statusClass = "badge-ok";
      } else if (a?.is_solved && !onlyDr) {
        statusText = "Solved (Left DR)";
        statusClass = "badge-warn";
      } else if (atInitialSkeleton && a?.dr?.axes?.[axis]?.is_dr) {
        statusText = `Double Slice (${state.drill.remaining_label})`;
        statusClass = "badge-warn";
      } else if (a?.skeleton?.unsolved_corners === 0 && a?.dr?.axes?.[axis]?.is_dr) {
        statusText = `Double Slice (${a.skeleton.label})`;
        statusClass = "badge-warn";
      } else if (a?.htr?.is_htr && a?.dr?.axes?.[axis]?.is_dr) {
        statusText = `In HTR (${a.skeleton.label})`;
        statusClass = "badge-warn";
      }
    } else if (state.mode === "htr_reduction") {
      const axis = state.drill.dr_axis;
      const optHtm = state.drill.optimal_htr_htm;
      els.drillTitle.textContent = `HTR Drill — ${axis} DR`;
      els.drillGoal.textContent = `DR is solved on ${axis}. Find an optimal HTR in ${optHtm} HTM using DR moves (NISS allowed).`;
      const tokens = a?.solution?.tokens || [];
      const onlyDr = tokens.every((t) => isDrMove(t.move, axis));
      const stepHtm = a?.solution?.step_htm ?? a?.solution?.canceled_htm ?? 0;
      if (a?.htr?.is_htr && onlyDr && stepHtm <= optHtm) {
        statusText = `Optimal HTR! (${stepHtm} HTM)`;
        statusClass = "badge-ok";
      } else if (a?.htr?.is_htr && !onlyDr) {
        statusText = "HTR (Left DR)";
        statusClass = "badge-warn";
      } else if (a?.htr?.is_htr) {
        statusText = `HTR (${stepHtm} / ${optHtm} HTM)`;
        statusClass = "badge-warn";
      } else if (a?.htr?.is_fake_htr) {
        statusText = "Fake HTR";
        statusClass = "badge-warn";
      }
    } else if (state.mode === "htr_recognition") {
      const axis = state.drill.dr_axis || "UD";
      els.drillTitle.textContent = `HTR Recognition — ${axis} DR`;
      els.drillGoal.textContent = `Scramble is in ${axis} DR. Inspect the cube, select the corner case, quarter turn count, and edges not in HTR, then click Submit.`;
      if (state.htrRecogRevealed && state.htrRecogLastResult) {
        if (state.htrRecogLastResult.correct) {
          statusText = "Correct!";
          statusClass = "badge-ok";
        } else {
          statusText = `Incorrect — ${state.htrRecogLastResult.actual}`;
          statusClass = "badge-danger";
        }
      } else {
        statusText = "In Progress";
        statusClass = "badge-warn";
      }
    } else if (state.mode === "htr") {
      els.drillTitle.textContent = "HTR Finish Drill";
      els.drillGoal.textContent = `Solve using only half turns (U2, D2, R2, L2, F2, B2). Optimal finish: ${state.drill.optimal_finish_htm} HTM.`;
      const onlyHalf = (a?.solution?.tokens || []).every((t) => t.move.endsWith("2"));
      passed = Boolean(a?.is_solved && onlyHalf);
      statusText = passed ? "Passed!" : "In Progress";
      statusClass = passed ? "badge-ok" : "badge-warn";
    }
    els.drillStatusBadge.textContent = statusText;
    els.drillStatusBadge.className = `badge ${statusClass}`;
  }

  function renderCubeAndTimeline() {
    const a = state.analysis;
    if (!a) return;
    const trace = a.trace || [];
    const maxIdx = Math.max(0, trace.length - 1);
    const step = trace[state.stepIndex] || trace[0];
    if (!step) return;

    const effectiveSide = state.viewSide === "auto" ? step.side : state.viewSide;
    const facelets = effectiveSide === "inverse" ? step.inverse_facelets : step.normal_facelets;

    let highlighted = [];
    if (state.eoHighlightAxis) {
      if (state.stepIndex === maxIdx) {
        const eoMap = effectiveSide === "inverse" ? a.inverse_eo : a.eo;
        highlighted = eoMap?.axes?.[state.eoHighlightAxis]?.bad_edge_facelets || [];
        const count = highlighted.length / 2;
        els.hlNote.textContent = count === 0 ? `${state.eoHighlightAxis}: 0 bad` : `${count} bad (${state.eoHighlightAxis})`;
      } else {
        els.hlNote.textContent = "Jump to final step for overlay";
      }
    } else {
      els.hlNote.textContent = "";
    }

    cubeView.setFacelets(facelets, highlighted);
    els.activeSidePill.textContent = effectiveSide === "inverse" ? "Inverse" : "Normal";
    els.activeSidePill.className = `badge ${effectiveSide === "inverse" ? "badge-inverse" : "badge-normal"}`;

    els.stepCounter.textContent = `Step ${state.stepIndex} / ${maxIdx}`;
    els.stepSlider.max = String(maxIdx);
    els.stepSlider.value = String(state.stepIndex);

    els.traceChips.innerHTML = "";
    trace.forEach((item, idx) => {
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = `move-chip ${item.side} ${idx === state.stepIndex ? "active" : ""}`;
      chip.textContent = idx === 0 ? "Scramble" : item.side === "inverse" ? `(${item.move})` : item.move;
      chip.addEventListener("click", () => {
        stopPlayback();
        state.stepIndex = idx;
        renderCubeAndTimeline();
      });
      els.traceChips.appendChild(chip);
    });
  }

  function formatDrCase(info) {
    if (!info) return "—";
    if (info.is_dr) return "DR ✓";
    return (
      info.dr_case_label ||
      `${info.bad_corner_count}c${info.bad_dr_edge_count ?? info.misplaced_slice_edges * 2}e`
    );
  }

  function renderSummaryAndDiagnostics() {
    const a = state.analysis;
    if (!a) return;
    const sol = a.solution;

    els.metricHtm.textContent = String(sol.canceled_htm);
    els.metricRaw.textContent = `${sol.raw_htm} / -${sol.cancellations}`;
    els.skeletonMetric.classList.toggle("hidden", state.mode === "eo");
    if (state.mode === "eo") {
      els.skeletonLabel.textContent = "—";
    } else if (state.mode === "dr") {
      const eoAxis = state.drill?.eo_axis || "FB";
      const drAxes = ["UD", "RL", "FB"].filter((ax) => ax !== eoAxis);
      els.skeletonMetricLabel.textContent = "DR Cases";
      els.skeletonLabel.textContent = drAxes
        .map((ax) => `${ax}: ${formatDrCase(a.dr?.axes?.[ax])}`)
        .join(" · ");
    } else if (state.mode === "htr_reduction") {
      const drAxis = state.drill?.dr_axis || "UD";
      els.skeletonMetricLabel.textContent = "HTR Case";
      if (a.htr?.is_htr) {
        els.skeletonLabel.textContent = "HTR ✓";
      } else if (a.htr?.cases?.[drAxis]?.label) {
        const label = a.htr.cases[drAxis].label;
        els.skeletonLabel.textContent = a.htr?.is_fake_htr ? `${label} (fake)` : label;
      } else {
        els.skeletonLabel.textContent = "Left DR";
      }
    } else {
      els.skeletonMetricLabel.textContent = "Skeleton";
      if (
        (state.mode === "leave_slice" || state.mode === "double_slice") &&
        state.drill?.centers_e2 &&
        els.nissInput.value.trim() === state.drill.skeleton &&
        els.scrambleInput.value.trim() === state.drill.scramble
      ) {
        els.skeletonLabel.textContent = state.drill.remaining_label;
      } else {
        els.skeletonLabel.textContent = a.skeleton.label;
      }
    }
    els.linearMoves.textContent = sol.linear_moves || "(empty)";

    els.badgeWca.textContent = sol.is_wca_legal_length ? "WCA ≤80" : "Over 80 HTM";
    els.badgeWca.className = `badge ${sol.is_wca_legal_length ? "badge-ok" : "badge-danger"}`;
    els.badgeSolved.classList.toggle("hidden", !a.is_solved);
    els.badgeSolved.className = a.is_solved ? "badge badge-ok" : "badge hidden";

    // EO chips
    els.eoChips.innerHTML = "";
    const badParts = [];
    for (const axis of ["FB", "RL", "UD"]) {
      const info = a.eo.axes[axis];
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = `axis-chip ${info.is_eo ? "solved" : ""} ${state.eoHighlightAxis === axis ? "highlighted" : ""}`;
      chip.textContent = info.is_eo ? `${axis} ✓` : `${axis}: ${info.bad_edge_count}`;
      chip.addEventListener("click", () => {
        state.eoHighlightAxis = state.eoHighlightAxis === axis ? "" : axis;
        syncHighlightButtons();
        renderCubeAndTimeline();
        renderSummaryAndDiagnostics();
      });
      els.eoChips.appendChild(chip);
      if (!info.is_eo) {
        badParts.push(`${axis}: ${info.bad_edges.join(", ")}`);
      }
    }
    els.eoDetail.textContent = badParts.length ? badParts.join(" · ") : "All three EO axes solved!";

    // DR chips
    els.drChips.innerHTML = "";
    const drNotes = [];
    for (const axis of ["UD", "FB", "RL"]) {
      const info = a.dr.axes[axis];
      const chip = document.createElement("span");
      chip.className = `axis-chip ${info.is_dr ? "solved" : ""}`;
      chip.textContent = info.is_dr ? `${axis} DR ✓` : `${axis}: ${formatDrCase(info)}`;
      els.drChips.appendChild(chip);
      if (!info.is_dr && info.eo_axes_solved.length) {
        drNotes.push(`${axis} (${info.eo_axes_solved.join("+")} EO ready)`);
      }
    }
    els.drDetail.textContent = a.dr.is_any_dr
      ? `DR solved on: ${a.dr.solved_axes.join(", ")}`
      : drNotes.length
      ? `Active EO: ${drNotes.join(", ")}`
      : "No orthogonal EO solved yet.";

    // HTR
    const h = a.htr;
    if (h.is_htr) {
      els.htrBadge.textContent = "True HTR ✓";
      els.htrBadge.className = "badge badge-ok";
    } else if (h.is_fake_htr) {
      els.htrBadge.textContent = "Fake HTR";
      els.htrBadge.className = "badge badge-warn";
    } else {
      els.htrBadge.textContent = "Not HTR";
      els.htrBadge.className = "badge";
    }

    const checks = [
      ["3-axis DR", h.all_three_dr],
      ["Corner Tetrads", h.corners_in_tetrads],
      ["Corner HTR", h.corners_in_htr_subgroup],
      ["Edges in Slices", h.edges_in_slices],
      ["Slice Parity Even", h.edge_slice_parity_even],
    ];
    els.htrChecks.innerHTML = checks
      .map(
        ([label, ok]) =>
          `<span class="badge ${ok ? "badge-ok" : ""}">${escapeHtml(label)}: ${ok ? "✓" : "×"}</span>`
      )
      .join("");

    if (
      state.mode === "dr_finish" &&
      state.drill?.optimal_finish &&
      els.scrambleInput.value.trim() === state.drill.scramble
    ) {
      els.drFinishSpoiler.classList.remove("hidden");
      els.drFinishText.textContent = `${state.drill.optimal_finish} (${state.drill.optimal_finish_htm} HTM)`;
      els.drFinishText.classList.toggle("hidden", !state.drFinishRevealed);
      els.revealDrFinishBtn.textContent = state.drFinishRevealed
        ? "Hide Optimal DR Finish"
        : "Reveal Optimal DR Finish";
    } else {
      els.drFinishSpoiler.classList.add("hidden");
    }

    if (
      (state.mode === "leave_slice" || state.mode === "double_slice") &&
      state.drill?.optimal_insertions?.length &&
      els.scrambleInput.value.trim() === state.drill.scramble
    ) {
      els.sliceInsertionSpoiler.classList.remove("hidden");
      const best = state.drill.optimal_insertions[0];
      els.sliceInsertionText.textContent = `${best.annotated}  →  ${best.moves} (${best.htm} HTM, ${formatSignedDelta(best.delta)})`;
      els.sliceInsertionText.classList.toggle("hidden", !state.sliceInsertionRevealed);
      els.revealSliceInsertionBtn.textContent = state.sliceInsertionRevealed
        ? "Hide Optimal Slice Insertion"
        : "Reveal Optimal Slice Insertion";
    } else {
      els.sliceInsertionSpoiler.classList.add("hidden");
    }

    if (
      state.mode === "htr_reduction" &&
      state.drill?.optimal_htrs?.length &&
      els.scrambleInput.value.trim() === state.drill.scramble
    ) {
      els.htrReductionSpoiler.classList.remove("hidden");
      const preview = state.drill.optimal_htrs
        .slice(0, 3)
        .map((s) => s.niss_notation || "(already HTR)")
        .join("  |  ");
      els.htrReductionText.textContent = `${preview} (${state.drill.optimal_htr_htm} HTM)`;
      els.htrReductionText.classList.toggle("hidden", !state.htrReductionRevealed);
      els.revealHtrReductionBtn.textContent = state.htrReductionRevealed
        ? "Hide Optimal HTR"
        : "Reveal Optimal HTR";
    } else {
      els.htrReductionSpoiler.classList.add("hidden");
    }

    if (h.is_htr && typeof h.optimal_finish_htm === "number") {
      els.htrSpoiler.classList.remove("hidden");
      els.htrFinishText.textContent = `${h.optimal_finish || "(already solved)"} (${h.optimal_finish_htm} HTM)`;
      els.htrFinishText.classList.toggle("hidden", !state.htrRevealed);
      els.revealHtrBtn.textContent = state.htrRevealed
        ? "Hide Optimal HTR Finish"
        : "Reveal Optimal HTR Finish";
    } else {
      els.htrSpoiler.classList.add("hidden");
    }

    // Optimal EO suggestions (shown only on Workbench and EO Drill)
    const showEo = showsEoSuggestions(state.mode);
    els.eoSuggestionsPanel.classList.toggle("hidden", !showEo);
    els.eoSuggestionsBody.innerHTML = "";
    renderEoHunt();
    if (!showEo) return;

    const suggestions = a.eo_suggestions || [];
    suggestions.forEach((item) => {
      const tr = document.createElement("tr");
      const sideBadge =
        item.side === "inverse"
          ? `<span class="badge badge-inverse">inverse</span>`
          : `<span class="badge badge-normal">normal</span>`;
      tr.innerHTML = `
        <td class="mono">${escapeHtml(item.axis)}</td>
        <td>${sideBadge}</td>
        <td class="mono">${escapeHtml(item.htm)}</td>
        <td class="mono">${escapeHtml(item.niss_notation || "(already EO)")}</td>
        <td><button type="button" class="btn btn-sm btn-ghost">Insert</button></td>
      `;
      tr.querySelector("button").addEventListener("click", () => {
        if (!item.niss_notation) return;
        const cur = els.nissInput.value.trim();
        els.nissInput.value = cur
          ? `${cur}\n${item.niss_notation} // EO ${item.axis}`
          : `${item.niss_notation} // EO ${item.axis}`;
        runAnalyze(true);
      });
      els.eoSuggestionsBody.appendChild(tr);
    });
  }

  function renderEoHunt() {
    if (!els.eoHuntPanel) return;
    const isEo = state.mode === "eo";
    els.eoHuntPanel.classList.toggle("hidden", !isEo);
    if (!isEo) return;

    const counts = { FB: 0, RL: 0, UD: 0 };
    state.foundEos.forEach((item) => {
      (item.axes || []).forEach((ax) => {
        if (ax in counts) counts[ax] += 1;
      });
    });
    els.eoHuntCounts.textContent = `Total: ${state.foundEos.length} · FB: ${counts.FB} · RL: ${counts.RL} · UD: ${counts.UD}`;

    const a = state.analysis;
    const solvedAxes = a?.eo?.solved_axes || [];
    const tokens = a?.solution?.tokens || [];
    const canLog = solvedAxes.length > 0 && tokens.length > 0;
    els.logEoBtn.disabled = !canLog;
    els.logEoBtn.textContent = canLog
      ? `+ Log ${solvedAxes.join("/")} EO (${a.solution.canceled_htm} HTM)`
      : "+ Log EO";
    els.clearFoundEosBtn.disabled = state.foundEos.length === 0;

    els.eoHuntList.innerHTML = "";
    if (!state.foundEos.length) {
      const empty = document.createElement("p");
      empty.className = "muted-sm";
      empty.textContent =
        "Solve EO on any axis (FB, RL, or UD) using normal or inverse moves, then click + Log EO (or press Ctrl/Cmd+Enter).";
      els.eoHuntList.appendChild(empty);
      return;
    }

    state.foundEos.forEach((item, idx) => {
      const row = document.createElement("div");
      row.className = "eo-hunt-item";

      const main = document.createElement("div");
      main.className = "eo-hunt-item-main";

      const axisBadge = document.createElement("span");
      axisBadge.className = "badge badge-ok";
      axisBadge.textContent = item.axes.join("/");
      main.appendChild(axisBadge);

      const htmBadge = document.createElement("span");
      htmBadge.className = "badge mono";
      htmBadge.textContent = `${item.htm} HTM`;
      main.appendChild(htmBadge);

      const seq = document.createElement("code");
      seq.className = "eo-hunt-seq mono";
      seq.textContent = item.niss;
      main.appendChild(seq);

      const actions = document.createElement("div");
      actions.className = "inline-actions";

      const loadBtn = document.createElement("button");
      loadBtn.type = "button";
      loadBtn.className = "btn btn-sm btn-ghost";
      loadBtn.textContent = "Load";
      loadBtn.addEventListener("click", () => {
        els.nissInput.value = item.niss;
        runAnalyze(true);
      });

      const removeBtn = document.createElement("button");
      removeBtn.type = "button";
      removeBtn.className = "btn btn-sm btn-ghost";
      removeBtn.title = "Remove EO";
      removeBtn.textContent = "×";
      removeBtn.addEventListener("click", () => {
        state.foundEos.splice(idx, 1);
        renderDrillBanner();
        renderEoHunt();
      });

      actions.appendChild(loadBtn);
      actions.appendChild(removeBtn);
      row.appendChild(main);
      row.appendChild(actions);
      els.eoHuntList.appendChild(row);
    });
  }

  function logCurrentEo() {
    if (state.mode !== "eo") return;
    const a = state.analysis;
    const solvedAxes = a?.eo?.solved_axes || [];
    const tokens = a?.solution?.tokens || [];
    if (!solvedAxes.length || !tokens.length) return;
    const key = tokens
      .map((t) => (t.side === "inverse" ? `(${t.move})` : t.move))
      .join(" ");
    if (state.foundEos.some((item) => item.key === key)) {
      showToast("EO already logged");
      return;
    }
    const niss = els.nissInput.value.trim() || key;
    const htm = a.solution.canceled_htm;
    const axes = [...solvedAxes];
    state.foundEos.push({ key, niss, htm, axes });
    els.nissInput.value = "";
    runAnalyze(true);
    showToast(`Logged ${axes.join("/")} EO (${htm} HTM)`);
  }

  function updateHtrRecogPreview() {
    if (!els.htrRecogPreview) return;
    const corner = els.htrRecogCorner?.value || "";
    const qt = els.htrRecogQt?.value || "";
    const edges = els.htrRecogEdges?.value || "";
    if (!corner && !qt && !edges) {
      els.htrRecogPreview.textContent = "—";
      return;
    }
    els.htrRecogPreview.textContent = `${corner || "?"}${qt || "?"} ${edges ? `${edges}e` : "?e"}`;
  }

  function syncHtrRecognitionLayout() {
    const isRecog = state.mode === "htr_recognition";
    if (els.htrRecogPanel) {
      els.htrRecogPanel.classList.toggle("hidden", !isRecog);
    }
    if (els.nissFieldGroup) {
      els.nissFieldGroup.classList.toggle("hidden", isRecog);
    }
    if (els.summaryCard) {
      els.summaryCard.classList.toggle("hidden", isRecog);
    }
    if (els.diagnosticsGrid) {
      els.diagnosticsGrid.classList.toggle("hidden", isRecog);
    }
    if (els.highlightBar) {
      els.highlightBar.classList.toggle("hidden", isRecog);
    }
    if (els.timelineCard) {
      els.timelineCard.classList.toggle("hidden", isRecog);
    }
    if (els.clearNissBtn) {
      els.clearNissBtn.classList.toggle("hidden", isRecog);
    }
    if (els.htrRecogScore) {
      const { correct, total, streak } = state.htrRecogStats;
      els.htrRecogScore.textContent = `Session: ${correct} / ${total} correct (streak: ${streak})`;
    }
    const locked = isRecog && state.htrRecogRevealed;
    if (els.htrRecogCorner) els.htrRecogCorner.disabled = locked;
    if (els.htrRecogQt) els.htrRecogQt.disabled = locked;
    if (els.htrRecogEdges) els.htrRecogEdges.disabled = locked;
    if (els.htrRecogSubmitBtn) els.htrRecogSubmitBtn.disabled = locked;
    updateHtrRecogPreview();
  }

  function renderAll() {
    syncHtrRecognitionLayout();
    renderDrillBanner();
    renderCubeAndTimeline();
    renderSummaryAndDiagnostics();
    renderEoHunt();
  }

  function clearSubmissionResult() {
    if (!els.submissionResult) return;
    els.submissionResult.className = "submission-result hidden";
  }

  function showSubmissionResult({ tone, badge, title, detail }) {
    if (!els.submissionResult) return;
    els.submissionResult.className = `submission-result result-${tone}`;
    els.submissionBadge.className = `badge badge-${tone}`;
    els.submissionBadge.textContent = badge;
    els.submissionTitle.textContent = title;
    els.submissionDetail.textContent = detail;
  }

  function evaluateSubmission() {
    const a = state.analysis;
    const sol = a?.solution || {};
    const tokens = sol.tokens || [];
    const linearHtm = sol.canceled_htm ?? 0;
    const stepHtm = sol.step_htm ?? linearHtm;
    const timeLeft = formatTimer(state.timerSeconds);
    const mode = state.mode;
    const drill = state.drill;

    if (mode === "workbench") {
      if (a?.is_solved && sol.is_wca_legal_length) {
        return {
          tone: "ok",
          badge: "Solved",
          title: `Solved in ${linearHtm} HTM`,
          detail: `WCA legal (≤80 HTM). Time left: ${timeLeft}.`,
        };
      }
      if (a?.is_solved) {
        return {
          tone: "warn",
          badge: "Over 80 HTM",
          title: `Solved in ${linearHtm} HTM (over WCA limit)`,
          detail: `Time left: ${timeLeft}.`,
        };
      }
      return {
        tone: "danger",
        badge: "Not Solved",
        title: `DNF — ${a?.skeleton?.label || "Unsolved"}`,
        detail: `Current length: ${linearHtm} HTM. Time left: ${timeLeft}.`,
      };
    }

    if (mode === "eo") {
      const counts = { FB: 0, RL: 0, UD: 0 };
      state.foundEos.forEach((item) => {
        (item.axes || []).forEach((ax) => {
          if (ax in counts) counts[ax] += 1;
        });
      });
      const total = state.foundEos.length;
      if (total > 0) {
        return {
          tone: "ok",
          badge: `${total} EO${total === 1 ? "" : "s"}`,
          title: `Submitted ${total} EO${total === 1 ? "" : "s"}`,
          detail: `FB: ${counts.FB} · RL: ${counts.RL} · UD: ${counts.UD}. Time left: ${timeLeft}.\nOptimal EO Suggestions expanded below.`,
        };
      }
      return {
        tone: "warn",
        badge: "0 EOs",
        title: "No valid EOs logged",
        detail: `Time left: ${timeLeft}.\nOptimal EO Suggestions expanded below.`,
      };
    }

    if (mode === "dr" && drill) {
      const drAxis = drill.dr_axis || "UD";
      const eoAxis = drill.eo_axis || "FB";
      if (a?.dr?.axes?.[drAxis]?.is_dr) {
        return {
          tone: "ok",
          badge: "DR Solved",
          title: `${drAxis} DR in ${stepHtm} HTM`,
          detail: `Time left: ${timeLeft}.`,
        };
      }
      if (a?.dr?.is_any_dr) {
        return {
          tone: "ok",
          badge: "DR Solved",
          title: `DR solved on ${a.dr.solved_axes.join(", ")} in ${stepHtm} HTM`,
          detail: `Time left: ${timeLeft}.`,
        };
      }
      const cases = ["UD", "RL", "FB"]
        .filter((ax) => ax !== eoAxis)
        .map((ax) => `${ax}: ${formatDrCase(a?.dr?.axes?.[ax])}`)
        .join(" · ");
      return {
        tone: "danger",
        badge: "Not DR",
        title: "DR not yet reached",
        detail: `Remaining cases — ${cases}. Time left: ${timeLeft}.`,
      };
    }

    if (mode === "dr_finish" && drill) {
      const axis = drill.dr_axis;
      const optHtm = drill.optimal_finish_htm;
      const onlyDr = tokens.every((t) => isDrMove(t.move, axis));
      const optLine = `Optimal DR finish: ${drill.optimal_finish} (${optHtm} HTM).`;
      if (a?.is_solved && onlyDr && linearHtm <= optHtm) {
        return {
          tone: "ok",
          badge: "Optimal",
          title: `Optimal DR finish! (${linearHtm} HTM)`,
          detail: `Time left: ${timeLeft}.\n${optLine}`,
        };
      }
      if (a?.is_solved && onlyDr) {
        return {
          tone: "ok",
          badge: "Solved",
          title: `Solved in ${linearHtm} HTM (optimal: ${optHtm})`,
          detail: `Time left: ${timeLeft}.\n${optLine}`,
        };
      }
      if (a?.is_solved) {
        return {
          tone: "warn",
          badge: "Left DR",
          title: `Solved in ${linearHtm} HTM (left ${axis} DR)`,
          detail: `Time left: ${timeLeft}.\n${optLine}`,
        };
      }
      return {
        tone: "danger",
        badge: "Not Solved",
        title: `Not solved — ${a?.skeleton?.label || "Unsolved"}`,
        detail: `Time left: ${timeLeft}.\n${optLine}`,
      };
    }

    if (mode === "htr_reduction" && drill) {
      const axis = drill.dr_axis;
      const optHtm = drill.optimal_htr_htm;
      const onlyDr = tokens.every((t) => isDrMove(t.move, axis));
      const preview = (drill.optimal_htrs || [])
        .slice(0, 3)
        .map((s) => s.niss_notation || "(already HTR)")
        .join("  |  ");
      const optLine = `Optimal HTR (${optHtm} HTM): ${preview}.`;
      if (a?.htr?.is_htr && onlyDr && stepHtm <= optHtm) {
        return {
          tone: "ok",
          badge: "Optimal HTR",
          title: `Optimal HTR! (${stepHtm} HTM)`,
          detail: `Time left: ${timeLeft}.\n${optLine}`,
        };
      }
      if (a?.htr?.is_htr && onlyDr) {
        return {
          tone: "ok",
          badge: "HTR",
          title: `HTR reached in ${stepHtm} HTM (optimal: ${optHtm})`,
          detail: `Time left: ${timeLeft}.\n${optLine}`,
        };
      }
      if (a?.htr?.is_htr) {
        return {
          tone: "warn",
          badge: "Left DR",
          title: `HTR reached (left ${axis} DR)`,
          detail: `Time left: ${timeLeft}.\n${optLine}`,
        };
      }
      if (a?.htr?.is_fake_htr) {
        return {
          tone: "warn",
          badge: "Fake HTR",
          title: "Fake HTR (not true HTR)",
          detail: `Time left: ${timeLeft}.\n${optLine}`,
        };
      }
      return {
        tone: "danger",
        badge: "Not HTR",
        title: "Not HTR yet",
        detail: `Time left: ${timeLeft}.\n${optLine}`,
      };
    }

    if (mode === "htr" && drill) {
      const optHtm = drill.optimal_finish_htm;
      const onlyHalf = tokens.every((t) => t.move.endsWith("2"));
      const optLine = `Optimal HTR finish: ${drill.optimal_finish} (${optHtm} HTM).`;
      if (a?.is_solved && onlyHalf && linearHtm <= optHtm) {
        return {
          tone: "ok",
          badge: "Optimal",
          title: `Optimal HTR finish! (${linearHtm} HTM)`,
          detail: `Time left: ${timeLeft}.\n${optLine}`,
        };
      }
      if (a?.is_solved && onlyHalf) {
        return {
          tone: "ok",
          badge: "Solved",
          title: `Solved in ${linearHtm} HTM (optimal: ${optHtm})`,
          detail: `Time left: ${timeLeft}.\n${optLine}`,
        };
      }
      if (a?.is_solved) {
        return {
          tone: "warn",
          badge: "Quarter Turns",
          title: `Solved in ${linearHtm} HTM (used non-half turns)`,
          detail: `Time left: ${timeLeft}.\n${optLine}`,
        };
      }
      return {
        tone: "danger",
        badge: "Not Solved",
        title: `Not solved — ${a?.skeleton?.label || "Unsolved"}`,
        detail: `Time left: ${timeLeft}.\n${optLine}`,
      };
    }

    if ((mode === "leave_slice" || mode === "double_slice") && drill) {
      const axis = drill.dr_axis;
      const optHtm = drill.optimal_inserted_htm;
      const onlyDr = tokens.every((t) => isDrMove(t.move, axis));
      const userDelta = linearHtm - drill.skeleton_htm;
      const best = drill.optimal_insertions?.[0];
      const optLine = best
        ? `Optimal insertion: ${best.annotated}  →  ${best.moves} (${best.htm} HTM, ${formatSignedDelta(best.delta)}).`
        : `Optimal insertion: ${optHtm} HTM.`;
      if (a?.is_solved && onlyDr && linearHtm <= optHtm) {
        return {
          tone: "ok",
          badge: "Optimal",
          title: `Optimal insertion! (${linearHtm} HTM, ${formatSignedDelta(userDelta)})`,
          detail: `Time left: ${timeLeft}.\n${optLine}`,
        };
      }
      if (a?.is_solved && onlyDr) {
        return {
          tone: "ok",
          badge: "Solved",
          title: `Solved in ${linearHtm} HTM (optimal: ${optHtm})`,
          detail: `Time left: ${timeLeft}.\n${optLine}`,
        };
      }
      if (a?.is_solved) {
        return {
          tone: "warn",
          badge: "Left DR",
          title: `Solved in ${linearHtm} HTM (left ${axis} DR)`,
          detail: `Time left: ${timeLeft}.\n${optLine}`,
        };
      }
      return {
        tone: "danger",
        badge: "Not Solved",
        title: `Not solved — ${a?.skeleton?.label || "Unsolved"}`,
        detail: `Time left: ${timeLeft}.\n${optLine}`,
      };
    }

    return {
      tone: a?.is_solved ? "ok" : "warn",
      badge: a?.is_solved ? "Solved" : "Submitted",
      title: `Submitted (${linearHtm} HTM)`,
      detail: `Time left: ${timeLeft}.`,
    };
  }

  async function saveCurrentSession(options) {
    const silent = Boolean(options && options.silent === true);
    const scramble = els.scrambleInput.value.trim();
    if (!scramble) return false;
    const elapsed = Math.max(0, state.timerDurationSeconds - state.timerSeconds);
    const remaining = Math.max(0, Math.floor(state.timerSeconds));
    const mode = state.mode === "history" ? "workbench" : state.mode;
    let niss = els.nissInput.value;
    let comment = "";
    if (mode === "eo" && state.foundEos.length > 0) {
      const counts = { FB: 0, RL: 0, UD: 0 };
      state.foundEos.forEach((item) => {
        (item.axes || []).forEach((ax) => {
          if (ax in counts) counts[ax] += 1;
        });
      });
      const summary = state.foundEos
        .map((item) => `[${item.axes.join("/")} ${item.htm}] ${item.niss}`)
        .join("; ");
      comment = `Found ${state.foundEos.length} EOs (FB: ${counts.FB}, RL: ${counts.RL}, UD: ${counts.UD}): ${summary}`.slice(0, 2000);
      if (!niss.trim()) {
        niss = state.foundEos[0].niss;
      }
    } else if (mode === "htr_recognition") {
      niss = "";
      if (state.htrRecogLastResult) {
        const { actual, answer, correct } = state.htrRecogLastResult;
        comment = `HTR Case: ${actual} | Answer: ${answer} (${correct ? "Correct" : "Incorrect"})`;
      }
    }
    try {
      const isEditing = state.editingSessionId !== null;
      const url = isEditing ? `/api/sessions/${state.editingSessionId}` : "/api/sessions";
      const payload = isEditing
        ? {
            scramble,
            niss,
            elapsed_seconds: elapsed,
            remaining_seconds: remaining,
          }
        : {
            mode,
            scramble,
            niss,
            elapsed_seconds: elapsed,
            remaining_seconds: remaining,
            comment,
          };
      if (isEditing && comment) {
        payload.comment = comment;
      }
      await apiJson(url, {
        method: isEditing ? "PATCH" : "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!silent) {
        showToast(isEditing ? "Attempt updated in history" : "Attempt saved to history");
      }
      return true;
    } catch (err) {
      setError(err.message);
      return false;
    }
  }

  async function submitHtrRecognition() {
    if (state.htrRecogRevealed) {
      els.submissionNextBtn?.focus();
      return;
    }
    const scramble = els.scrambleInput.value.trim();
    if (!scramble) {
      setError("Enter or generate a scramble first.");
      return;
    }
    const corner = els.htrRecogCorner ? els.htrRecogCorner.value : "";
    const qt = els.htrRecogQt ? els.htrRecogQt.value : "";
    const edges = els.htrRecogEdges ? els.htrRecogEdges.value : "";
    if (!corner || !qt || !edges) {
      setError("Select the corner case, quarter turn count, and edges not in HTR before submitting.");
      if (!corner) els.htrRecogCorner?.focus();
      else if (!qt) els.htrRecogQt?.focus();
      else els.htrRecogEdges?.focus();
      return;
    }
    const normalized = `${corner}${qt} ${edges}e`;

    let target = null;
    if (state.drill && scramble === state.drill.scramble && state.drill.htr_case) {
      target = {
        dr_axis: state.drill.dr_axis || "UD",
        htr_case: state.drill.htr_case,
        corner_subset: state.drill.corner_subset,
        bad_edges: state.drill.bad_edges,
        optimal_htr_htm: state.drill.optimal_htr_htm,
      };
    } else {
      const ok = await runAnalyze(true);
      if (!ok) return;
      const ax = state.analysis?.dr?.solved_axes?.[0];
      const info = ax ? state.analysis?.htr?.cases?.[ax] : null;
      if (!ax || !info || !info.label) {
        setError("Scramble is not in DR — cannot grade HTR case.");
        return;
      }
      target = {
        dr_axis: ax,
        htr_case: info.label,
        corner_subset: info.corner_subset,
        bad_edges: info.bad_edges,
        optimal_htr_htm: null,
      };
    }

    stopTimer();
    updateTimerDisplay();
    setError("");

    const correct = normalized === String(target.htr_case).toLowerCase();
    state.htrRecogRevealed = true;
    state.htrRecogLastResult = {
      answer: normalized,
      actual: target.htr_case,
      correct,
    };
    state.htrRecogStats.total += 1;
    if (correct) {
      state.htrRecogStats.correct += 1;
      state.htrRecogStats.streak += 1;
    } else {
      state.htrRecogStats.streak = 0;
    }

    renderAll();
    const saved = await saveCurrentSession({ silent: true });
    const timeLeft = formatTimer(state.timerSeconds);
    const detailParts = [
      `Your answer: ${normalized}`,
      `Subset: ${target.corner_subset} · Bad edges: ${target.bad_edges}e`,
    ];
    if (typeof target.optimal_htr_htm === "number") {
      detailParts.push(`Optimal DR→HTR (normal): ${target.optimal_htr_htm} HTM`);
    }
    detailParts.push(`Time left: ${timeLeft}.`);
    detailParts.push(saved ? "Saved to History." : "Could not save to History.");
    showSubmissionResult({
      tone: correct ? "ok" : "danger",
      badge: correct ? "Correct" : "Incorrect",
      title: correct ? `Correct! — ${target.htr_case}` : `Incorrect — Actual: ${target.htr_case}`,
      detail: detailParts.join("\n"),
    });
    showToast(correct ? `Correct! (${target.htr_case})` : `Incorrect — ${target.htr_case}`);
    els.submissionNextBtn?.focus();
  }

  async function submitSolution() {
    if (!els.scrambleInput.value.trim()) {
      showToast("Enter or generate a scramble first");
      return;
    }
    if (els.submitSolutionBtn) {
      els.submitSolutionBtn.disabled = true;
    }
    try {
      stopTimer();
      updateTimerDisplay();
      const ok = await runAnalyze(true);
      if (!ok) return;

      if (state.mode === "eo") {
        const a = state.analysis;
        const solvedAxes = a?.eo?.solved_axes || [];
        const tokens = a?.solution?.tokens || [];
        if (solvedAxes.length > 0 && tokens.length > 0) {
          const key = tokens
            .map((t) => (t.side === "inverse" ? `(${t.move})` : t.move))
            .join(" ");
          if (!state.foundEos.some((item) => item.key === key)) {
            state.foundEos.push({
              key,
              niss: els.nissInput.value.trim() || key,
              htm: a.solution.canceled_htm,
              axes: [...solvedAxes],
            });
          }
        }
        if (els.eoSuggestionsPanel) {
          els.eoSuggestionsPanel.open = true;
        }
      } else if (state.mode === "dr_finish") {
        state.drFinishRevealed = true;
      } else if (state.mode === "htr_reduction") {
        state.htrReductionRevealed = true;
      } else if (state.mode === "htr") {
        state.htrRevealed = true;
      } else if (state.mode === "leave_slice" || state.mode === "double_slice") {
        state.sliceInsertionRevealed = true;
      }

      renderAll();
      const wasEditing = state.editingSessionId !== null;
      const saved = await saveCurrentSession({ silent: true });
      const result = evaluateSubmission();
      const saveMsg = saved
        ? wasEditing
          ? "Updated in History."
          : "Saved to History."
        : "Could not save to History.";
      result.detail = `${result.detail}\n${saveMsg}`;
      showSubmissionResult(result);
      showToast(
        saved
          ? wasEditing
            ? "Solution updated in History"
            : "Solution submitted and saved"
          : "Solution submitted"
      );
    } finally {
      if (els.submitSolutionBtn) {
        els.submitSolutionBtn.disabled = false;
      }
    }
  }

  function renderHistoryCommentCell(td, row) {
    let currentComment = row.comment || "";

    function showDisplay() {
      td.innerHTML = "";
      const wrap = document.createElement("div");
      wrap.className = "history-comment-display";

      if (currentComment) {
        const textSpan = document.createElement("span");
        textSpan.className = "history-comment-text";
        textSpan.title = "Click to edit comment";
        textSpan.textContent = currentComment;
        textSpan.addEventListener("click", showEditor);

        const editBtn = document.createElement("button");
        editBtn.type = "button";
        editBtn.className = "btn btn-sm btn-ghost edit-comment-btn";
        editBtn.textContent = "Edit";
        editBtn.addEventListener("click", showEditor);

        wrap.appendChild(textSpan);
        wrap.appendChild(editBtn);
      } else {
        const addBtn = document.createElement("button");
        addBtn.type = "button";
        addBtn.className = "btn btn-sm btn-ghost edit-comment-btn history-comment-placeholder";
        addBtn.textContent = "+ Add comment";
        addBtn.addEventListener("click", showEditor);
        wrap.appendChild(addBtn);
      }

      td.appendChild(wrap);
    }

    function showEditor() {
      td.innerHTML = "";
      const editor = document.createElement("div");
      editor.className = "history-comment-editor";

      const textarea = document.createElement("textarea");
      textarea.className = "textarea history-comment-input";
      textarea.rows = 2;
      textarea.maxLength = 2000;
      textarea.placeholder = "Add a comment...";
      textarea.setAttribute("aria-label", "Attempt comment");
      textarea.value = currentComment;

      const actions = document.createElement("div");
      actions.className = "history-comment-actions";

      const saveBtn = document.createElement("button");
      saveBtn.type = "button";
      saveBtn.className = "btn btn-sm btn-primary";
      saveBtn.textContent = "Save";

      const cancelBtn = document.createElement("button");
      cancelBtn.type = "button";
      cancelBtn.className = "btn btn-sm btn-ghost";
      cancelBtn.textContent = "Cancel";

      async function save() {
        textarea.disabled = true;
        saveBtn.disabled = true;
        cancelBtn.disabled = true;
        try {
          const updated = await apiJson(`/api/sessions/${row.id}`, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ comment: textarea.value }),
          });
          currentComment = updated.comment || "";
          row.comment = currentComment;
          showDisplay();
          showToast(currentComment ? "Comment saved" : "Comment cleared");
        } catch (err) {
          textarea.disabled = false;
          saveBtn.disabled = false;
          cancelBtn.disabled = false;
          textarea.focus();
          showToast(`Comment error: ${err.message}`);
        }
      }

      saveBtn.addEventListener("click", save);
      cancelBtn.addEventListener("click", showDisplay);
      textarea.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" && !ev.shiftKey) {
          ev.preventDefault();
          save();
        } else if (ev.key === "Escape") {
          ev.preventDefault();
          showDisplay();
        }
      });

      actions.appendChild(saveBtn);
      actions.appendChild(cancelBtn);
      editor.appendChild(textarea);
      editor.appendChild(actions);
      td.appendChild(editor);

      textarea.focus();
      textarea.setSelectionRange(textarea.value.length, textarea.value.length);
    }

    showDisplay();
  }

  function syncHistoryTabButtons(modeCounts) {
    const hasCounts = modeCounts && typeof modeCounts === "object";
    const total = hasCounts
      ? Object.values(modeCounts).reduce((acc, v) => acc + Number(v || 0), 0)
      : 0;
    document.querySelectorAll(".history-tab-btn").forEach((btn) => {
      const tabMode = btn.dataset.historyMode || "all";
      const isActive = tabMode === state.historyMode;
      btn.classList.toggle("active", isActive);
      btn.setAttribute("aria-selected", String(isActive));
      if (hasCounts) {
        const badge = btn.querySelector(".history-tab-count");
        if (badge) {
          badge.textContent = String(tabMode === "all" ? total : Number(modeCounts[tabMode] || 0));
        }
      }
    });
    if (els.historyTitle) {
      els.historyTitle.textContent =
        state.historyMode === "all"
          ? "Saved Sessions — All"
          : `Saved Sessions — ${MODE_LABELS[state.historyMode] || state.historyMode}`;
    }
  }

  function formatHistoryMetric(val, unit, isSingle) {
    if (val === null || val === undefined) return "—";
    if (val === "DNF") return "DNF";
    const num = Number(val);
    if (!Number.isFinite(num)) return "—";
    if (unit === "seconds") {
      return isSingle ? `${Math.round(num)}s` : `${num.toFixed(2)}s`;
    }
    return isSingle ? String(Math.round(num)) : num.toFixed(2);
  }

  function renderHistoryAverages(averages) {
    if (!els.historyAveragesPanel) return;
    if (state.historyMode === "all" || !averages) {
      els.historyAveragesPanel.classList.add("hidden");
      return;
    }
    els.historyAveragesPanel.classList.remove("hidden");
    if (els.historyAveragesTitle) {
      els.historyAveragesTitle.textContent = `Averages & Best — ${MODE_LABELS[state.historyMode] || state.historyMode}`;
    }
    if (els.historyAveragesUnit) {
      els.historyAveragesUnit.textContent = averages.unit === "seconds" ? "Time (s)" : "HTM";
    }
    const keys = ["single", "mo3", "ao5", "ao12", "ao25", "ao50", "ao100"];
    keys.forEach((key) => {
      const refs = els.avgCards?.[key];
      if (!refs) return;
      const isSingle = key === "single";
      const entry = averages[key];
      if (refs.best) {
        refs.best.textContent = formatHistoryMetric(entry?.best, averages.unit, isSingle);
        refs.best.classList.toggle("avg-dnf", entry?.best === "DNF");
      }
      if (refs.current) {
        const label = isSingle ? "Latest" : "Current";
        refs.current.textContent = `${label}: ${formatHistoryMetric(entry?.current, averages.unit, isSingle)}`;
        refs.current.classList.toggle("avg-dnf", entry?.current === "DNF");
      }
    });
  }

  async function loadHistory() {
    try {
      const url =
        state.historyMode === "all"
          ? "/api/sessions?limit=50"
          : `/api/sessions?limit=50&mode=${encodeURIComponent(state.historyMode)}`;
      const data = await apiJson(url);
      syncHistoryTabButtons(data.mode_counts || {});
      const stats = data.stats;
      els.statTotal.textContent = String(stats.total_attempts);
      els.statSolved.textContent = String(stats.solved_count);
      renderHistoryAverages(stats.averages);

      els.historyBody.innerHTML = "";
      if (!data.sessions.length) {
        const empty = document.createElement("tr");
        const emptyMsg =
          state.historyMode === "all"
            ? "No saved attempts yet. Save an attempt from the Workbench or any drill!"
            : `No saved ${MODE_LABELS[state.historyMode] || state.historyMode} attempts yet.`;
        empty.innerHTML = `<td colspan="9" class="muted-sm">${escapeHtml(emptyMsg)}</td>`;
        els.historyBody.appendChild(empty);
        return;
      }

      data.sessions.forEach((row) => {
        const tr = document.createElement("tr");
        const dateStr = new Date(row.created_at).toLocaleString();
        const statusHtml = row.is_solved
          ? `<span class="badge badge-ok">Solved</span>`
          : `<span class="badge">${escapeHtml(row.skeleton_label)}</span>`;
        const timeLeftStr =
          typeof row.remaining_seconds === "number" ? formatTimer(row.remaining_seconds) : "—";
        tr.innerHTML = `
          <td>${escapeHtml(dateStr)}</td>
          <td>${escapeHtml(MODE_LABELS[row.mode] || row.mode)}</td>
          <td class="mono">${escapeHtml(row.canceled_htm)}</td>
          <td>${statusHtml}</td>
          <td class="mono">${escapeHtml(timeLeftStr)}</td>
          <td class="mono history-scramble-cell">${escapeHtml(row.scramble)}</td>
          <td class="mono">${escapeHtml(row.niss.replace(/\s+/g, " ").slice(0, 28))}</td>
          <td class="history-comment-cell"></td>
          <td class="inline-actions">
            <button type="button" class="btn btn-sm edit-attempt-btn">Edit</button>
            <button type="button" class="btn btn-sm btn-danger del-btn">Delete</button>
          </td>
        `;
        renderHistoryCommentCell(tr.querySelector(".history-comment-cell"), row);
        tr.querySelector(".edit-attempt-btn").addEventListener("click", () => {
          switchMode("workbench", false);
          setEditingSessionId(row.id);
          clearSubmissionResult();
          if (typeof row.remaining_seconds === "number") {
            const savedRemaining = Math.max(0, Math.floor(row.remaining_seconds));
            const savedElapsed =
              typeof row.elapsed_seconds === "number"
                ? Math.max(0, Math.floor(row.elapsed_seconds))
                : 0;
            const totalDuration = savedRemaining + savedElapsed;
            stopTimer();
            if (totalDuration > 0) {
              state.timerDurationSeconds = totalDuration;
              syncTimerDurationInputs(totalDuration);
            }
            state.timerSeconds = savedRemaining;
            updateTimerDisplay();
          }
          els.scrambleInput.value = row.scramble;
          resizeScrambleInput();
          els.nissInput.value = row.niss;
          runAnalyze(true);
        });
        tr.querySelector(".del-btn").addEventListener("click", async () => {
          await apiJson(`/api/sessions/${row.id}`, { method: "DELETE" });
          loadHistory();
        });
        els.historyBody.appendChild(tr);
      });
    } catch (err) {
      showToast(`History error: ${err.message}`);
    }
  }

  function stopReviewPlayback() {
    if (state.reviewPlayHandle) {
      window.clearInterval(state.reviewPlayHandle);
      state.reviewPlayHandle = null;
    }
    state.reviewPlaying = false;
    if (els.reviewStepPlay) {
      els.reviewStepPlay.textContent = "Play";
    }
  }

  function getReviewTrace() {
    if (state.reviewReplaySource === "bot") {
      return state.reviewData?.review?.fmcbot?.trace || [];
    }
    return state.reviewData?.review?.analysis?.trace || [];
  }

  function setReviewReplaySource(source, stepIndex) {
    stopReviewPlayback();
    state.reviewReplaySource = source === "bot" ? "bot" : "user";
    document.querySelectorAll(".review-source-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.source === state.reviewReplaySource);
    });
    const trace = getReviewTrace();
    const maxIdx = Math.max(0, trace.length - 1);
    if (typeof stepIndex === "number") {
      state.reviewStepIndex = Math.max(0, Math.min(maxIdx, stepIndex));
    } else {
      state.reviewStepIndex = Math.max(0, Math.min(maxIdx, state.reviewStepIndex));
    }
    renderReviewReplay();
  }

  function toggleReviewPlayback() {
    const trace = getReviewTrace();
    if (trace.length <= 1) return;
    if (state.reviewPlaying) {
      stopReviewPlayback();
      return;
    }
    if (state.reviewStepIndex >= trace.length - 1) {
      state.reviewStepIndex = 0;
    }
    state.reviewPlaying = true;
    els.reviewStepPlay.textContent = "Pause";
    state.reviewPlayHandle = window.setInterval(() => {
      const steps = getReviewTrace();
      if (state.reviewStepIndex >= steps.length - 1) {
        stopReviewPlayback();
        return;
      }
      state.reviewStepIndex += 1;
      renderReviewReplay();
    }, 480);
  }

  function renderReviewSolveList() {
    if (!els.reviewSolveList) return;
    const filtered = state.reviewSessions.filter((row) =>
      state.reviewFilter === "solved" ? row.is_solved : true
    );
    els.reviewSolveList.innerHTML = "";
    if (!filtered.length) {
      const empty = document.createElement("p");
      empty.className = "muted-sm";
      empty.textContent =
        state.reviewFilter === "solved"
          ? "No solved Workbench attempts yet."
          : "No saved Workbench solves yet. Submit or save one from the Workbench!";
      els.reviewSolveList.appendChild(empty);
      return;
    }
    filtered.forEach((row) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `review-solve-item ${row.id === state.reviewSelectedId ? "active" : ""}`;

      const top = document.createElement("div");
      top.className = "review-solve-item-top";

      const htmBadge = document.createElement("span");
      htmBadge.className = "mono";
      htmBadge.textContent = `${row.canceled_htm} HTM`;
      top.appendChild(htmBadge);

      const status = document.createElement("span");
      status.className = `badge ${row.is_solved ? "badge-ok" : ""}`;
      status.textContent = row.is_solved ? "Solved" : row.skeleton_label;
      top.appendChild(status);

      const dateLine = document.createElement("span");
      dateLine.className = "muted-sm";
      const timeLeft =
        typeof row.remaining_seconds === "number"
          ? ` · ${formatTimer(row.remaining_seconds)} left`
          : "";
      dateLine.textContent = `${new Date(row.created_at).toLocaleString()}${timeLeft}`;

      const scr = document.createElement("span");
      scr.className = "review-solve-scramble mono";
      scr.textContent = row.scramble;

      btn.appendChild(top);
      btn.appendChild(dateLine);
      btn.appendChild(scr);
      btn.addEventListener("click", () => {
        loadReviewDetail(row.id);
      });
      els.reviewSolveList.appendChild(btn);
    });
  }

  function renderReviewReplay() {
    if (!reviewCubeView || !state.reviewData) return;
    const trace = getReviewTrace();
    const maxIdx = Math.max(0, trace.length - 1);
    if (state.reviewStepIndex > maxIdx) {
      state.reviewStepIndex = maxIdx;
    }
    const step = trace[state.reviewStepIndex] || trace[0];
    if (!step) return;

    const effectiveSide = state.reviewViewSide === "auto" ? step.side : state.reviewViewSide;
    const facelets = effectiveSide === "inverse" ? step.inverse_facelets : step.normal_facelets;
    reviewCubeView.setFacelets(facelets, []);

    els.reviewSidePill.textContent = effectiveSide === "inverse" ? "Inverse" : "Normal";
    els.reviewSidePill.className = `badge ${effectiveSide === "inverse" ? "badge-inverse" : "badge-normal"}`;
    els.reviewStepCounter.textContent = `Step ${state.reviewStepIndex} / ${maxIdx}`;
    els.reviewStepSlider.max = String(maxIdx);
    els.reviewStepSlider.value = String(state.reviewStepIndex);

    els.reviewTraceChips.innerHTML = "";
    trace.forEach((item, idx) => {
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = `move-chip ${item.side} ${idx === state.reviewStepIndex ? "active" : ""}`;
      chip.textContent = idx === 0 ? "Scramble" : item.side === "inverse" ? `(${item.move})` : item.move;
      chip.addEventListener("click", () => {
        stopReviewPlayback();
        state.reviewStepIndex = idx;
        renderReviewReplay();
      });
      els.reviewTraceChips.appendChild(chip);
    });
  }

  function setReviewLoading(isLoading, title, subtitle) {
    if (state.reviewLoadingTimer) {
      window.clearInterval(state.reviewLoadingTimer);
      state.reviewLoadingTimer = null;
    }
    const active = Boolean(isLoading);
    state.reviewLoading = active;
    if (els.reviewDetail) {
      els.reviewDetail.setAttribute("aria-busy", String(active));
    }
    if (!els.reviewLoading) return;

    if (active) {
      if (title && els.reviewLoadingTitle) {
        els.reviewLoadingTitle.textContent = title;
      }
      if (subtitle && els.reviewLoadingSubtitle) {
        els.reviewLoadingSubtitle.textContent = subtitle;
      }
      state.reviewLoadingStartMs = Date.now();
      if (els.reviewLoadingElapsed) {
        els.reviewLoadingElapsed.textContent = "Elapsed: 0s";
      }
      state.reviewLoadingTimer = window.setInterval(() => {
        if (!els.reviewLoadingElapsed) return;
        const secs = Math.floor((Date.now() - state.reviewLoadingStartMs) / 1000);
        els.reviewLoadingElapsed.textContent = `Elapsed: ${secs}s`;
      }, 1000);
      els.reviewEmpty?.classList.add("hidden");
      els.reviewContent?.classList.add("hidden");
      els.reviewLoading.classList.remove("hidden");
    } else {
      els.reviewLoading.classList.add("hidden");
    }
  }

  function renderReviewDetail() {
    if (!els.reviewContent || !els.reviewEmpty) return;
    if (state.reviewLoading) {
      els.reviewContent.classList.add("hidden");
      els.reviewEmpty.classList.add("hidden");
      els.reviewLoading?.classList.remove("hidden");
      return;
    }
    els.reviewLoading?.classList.add("hidden");
    if (!state.reviewData) {
      els.reviewContent.classList.add("hidden");
      els.reviewEmpty.classList.remove("hidden");
      return;
    }
    els.reviewEmpty.classList.add("hidden");
    els.reviewContent.classList.remove("hidden");

    const { session, review } = state.reviewData;
    const m = review.milestones;

    els.reviewMeta.innerHTML = "";
    const statusBadge = document.createElement("span");
    statusBadge.className = `badge ${session.is_solved ? "badge-ok" : "badge-danger"}`;
    statusBadge.textContent = session.is_solved ? "Solved" : session.skeleton_label;
    els.reviewMeta.appendChild(statusBadge);

    const htmBadge = document.createElement("span");
    htmBadge.className = "badge mono";
    htmBadge.textContent = `${session.canceled_htm} HTM`;
    els.reviewMeta.appendChild(htmBadge);

    if (typeof session.remaining_seconds === "number") {
      const timeBadge = document.createElement("span");
      timeBadge.className = "badge mono";
      timeBadge.textContent = `Time Left: ${formatTimer(session.remaining_seconds)}`;
      els.reviewMeta.appendChild(timeBadge);
    }

    const dateSpan = document.createElement("span");
    dateSpan.className = "muted-sm";
    dateSpan.textContent = new Date(session.created_at).toLocaleString();
    els.reviewMeta.appendChild(dateSpan);

    els.reviewScramble.textContent = review.scramble;
    els.reviewNiss.textContent = session.niss || "(empty)";
    els.reviewLinear.textContent = review.analysis?.solution?.linear_moves || "(empty)";
    els.reviewCommentInput.value = session.comment || "";

    if (els.reviewScoreCard) {
      const score = review.score;
      if (score && typeof score.total === "number") {
        els.reviewScoreCard.classList.remove("hidden");
        els.reviewScoreValue.textContent = String(score.total);
        els.reviewScoreGrade.className = `badge badge-${score.tone || "normal"}`;
        els.reviewScoreGrade.textContent = `${score.grade} · ${score.label}`;
        els.reviewScoreBarFill.className = `review-score-bar-fill tone-${score.tone || "ok"}`;
        els.reviewScoreBarFill.style.width = `${Math.max(0, Math.min(100, score.total))}%`;

        els.reviewScoreBreakdown.innerHTML = "";
        (score.breakdown || []).forEach((item) => {
          const chip = document.createElement("div");
          chip.className = "review-score-chip";
          chip.title = `${item.name}: ${item.points}/${item.max_points} — ${item.detail}`;

          const head = document.createElement("div");
          head.className = "review-score-chip-head";
          const nameEl = document.createElement("span");
          nameEl.className = "metric-label";
          nameEl.textContent = item.name;
          const ptsEl = document.createElement("span");
          ptsEl.className = "review-score-chip-pts mono";
          ptsEl.textContent = `${item.points}/${item.max_points}`;
          head.appendChild(nameEl);
          head.appendChild(ptsEl);

          const detailEl = document.createElement("span");
          detailEl.className = "review-score-chip-detail";
          detailEl.textContent = item.detail;

          chip.appendChild(head);
          chip.appendChild(detailEl);
          els.reviewScoreBreakdown.appendChild(chip);
        });
      } else {
        els.reviewScoreCard.classList.add("hidden");
      }
    }

    // Phase cards
    const phaseSpecs = [
      {
        title: "EO",
        data: m.eo,
        value: m.eo ? `${m.eo.phase_moves} HTM` : "—",
        badge: m.eo
          ? `${m.eo.primary_axis} · opt ${m.eo.optimal_axis_htm}`
          : "Not reached",
        sub: m.eo ? m.eo.sequence || "(initial)" : "No EO axis solved.",
        isOpt: Boolean(m.eo && m.eo.phase_moves <= m.eo.optimal_axis_htm),
        step: m.eo?.step_index,
      },
      {
        title: "DR",
        data: m.dr,
        value: m.dr ? `${m.dr.phase_moves} HTM` : "—",
        badge: m.dr
          ? typeof m.dr.optimal_eo_to_dr_htm === "number"
            ? `${m.dr.primary_axis} · opt ${m.dr.optimal_eo_to_dr_htm}`
            : `${m.dr.primary_axis} · ${m.dr.htr_case}`
          : m.eo?.optimal_dr_any_htm !== undefined
          ? `opt ${m.eo.optimal_dr_any_htm} HTM`
          : "Not reached",
        sub: m.dr
          ? `Case ${m.dr.htr_case} · ${m.dr.sequence || "(already DR)"}`
          : m.eo?.optimal_dr_by_axis
          ? Object.entries(m.eo.optimal_dr_by_axis)
              .map(([ax, info]) => `${ax}: ${info.optimal_htm}`)
              .join(" · ") + " HTM"
          : "No DR axis reached.",
        isOpt: Boolean(
          m.dr &&
            typeof m.dr.optimal_eo_to_dr_htm === "number" &&
            m.dr.phase_moves <= m.dr.optimal_eo_to_dr_htm
        ),
        step: m.dr?.step_index,
      },
      {
        title: "HTR",
        data: m.htr,
        value: m.htr ? `${m.htr.phase_moves} HTM` : "—",
        badge:
          m.htr && m.dr
            ? `opt ${m.dr.optimal_dr_to_htr_htm}`
            : m.htr
            ? "Reached"
            : "Not reached",
        sub: m.htr
          ? m.htr.sequence || "(already HTR)"
          : m.dr?.optimal_htrs?.[0]
          ? `Best: ${m.dr.optimal_htrs[0].niss_notation}`
          : "HTR not reached.",
        isOpt: Boolean(m.htr && m.dr && m.htr.phase_moves <= m.dr.optimal_dr_to_htr_htm),
        step: m.htr?.step_index,
      },
      {
        title: "Finish",
        data: m.finish,
        value: m.finish.is_solved ? `${m.finish.linear_htm} HTM` : m.finish.skeleton_label,
        badge: m.finish.is_solved
          ? m.finish.cancellations > 0
            ? `-${m.finish.cancellations} canceled`
            : "Solved"
          : "DNF",
        sub: m.htr?.optimal_finish
          ? `Opt HTR finish: ${m.htr.optimal_finish} (${m.htr.optimal_finish_htm})`
          : `${m.finish.raw_htm} raw → ${m.finish.linear_htm} HTM`,
        isOpt: Boolean(
          m.finish.is_solved &&
            m.htr &&
            m.htr.optimal_finish_htm !== null &&
            m.finish.phase_moves !== null &&
            m.finish.phase_moves <= m.htr.optimal_finish_htm
        ),
        step: m.finish.step_index,
      },
    ];

    els.reviewPhases.innerHTML = "";
    phaseSpecs.forEach((spec) => {
      const card = document.createElement("button");
      card.type = "button";
      const cls = ["review-phase-card"];
      if (spec.isOpt) cls.push("optimal");
      else if (spec.data) cls.push("reached");
      card.className = cls.join(" ");
      card.disabled = typeof spec.step !== "number";

      const head = document.createElement("div");
      head.className = "review-phase-head";
      const label = document.createElement("span");
      label.className = "metric-label";
      label.textContent = spec.title;
      const badge = document.createElement("span");
      badge.className = `badge ${spec.isOpt ? "badge-ok" : ""}`;
      badge.textContent = spec.badge;
      head.appendChild(label);
      head.appendChild(badge);

      const val = document.createElement("span");
      val.className = "review-phase-val mono";
      val.textContent = spec.value;

      const sub = document.createElement("span");
      sub.className = "review-phase-sub mono";
      sub.textContent = spec.sub;

      card.appendChild(head);
      card.appendChild(val);
      card.appendChild(sub);
      if (typeof spec.step === "number") {
        card.addEventListener("click", () => {
          setReviewReplaySource("user", spec.step);
        });
      }
      els.reviewPhases.appendChild(card);
    });

    // Insights
    els.reviewInsights.innerHTML = "";
    (review.insights || []).forEach((line) => {
      const li = document.createElement("li");
      li.textContent = line;
      els.reviewInsights.appendChild(li);
    });

    // FMCbot comparison card
    if (els.reviewFmcbotCard) {
      const bot = review.fmcbot;
      if (bot) {
        els.reviewFmcbotCard.classList.remove("hidden");
        if (m.finish.is_solved) {
          const delta = m.finish.linear_htm - bot.htm;
          if (delta < 0) {
            els.reviewFmcbotDiff.className = "badge badge-ok";
            els.reviewFmcbotDiff.textContent = `FMCbot: ${bot.htm} HTM (You beat bot by ${-delta}!)`;
          } else if (delta === 0) {
            els.reviewFmcbotDiff.className = "badge badge-ok";
            els.reviewFmcbotDiff.textContent = `FMCbot: ${bot.htm} HTM (Tied!)`;
          } else {
            els.reviewFmcbotDiff.className = "badge badge-warn";
            els.reviewFmcbotDiff.textContent = `FMCbot: ${bot.htm} HTM (You: +${delta})`;
          }
        } else {
          els.reviewFmcbotDiff.className = "badge badge-normal";
          els.reviewFmcbotDiff.textContent = `FMCbot: ${bot.htm} HTM`;
        }

        els.reviewFmcbotPhases.innerHTML = "";
        const phaseChips = [];
        if (bot.eo_axis) {
          phaseChips.push(`EO ${bot.eo_axis}: ${bot.eo_htm}`);
        }
        if (bot.dr_axis) {
          phaseChips.push(`DR ${bot.dr_axis}: +${bot.dr_htm} (${bot.htr_case})`);
          phaseChips.push(`HTR: +${bot.htr_htm}`);
          phaseChips.push(`Finish: +${bot.finish_htm}`);
        }
        if (bot.cancellations > 0) {
          phaseChips.push(`-${bot.cancellations} canceled`);
        }
        phaseChips.forEach((text) => {
          const chip = document.createElement("span");
          chip.className = "badge mono";
          chip.textContent = text;
          els.reviewFmcbotPhases.appendChild(chip);
        });

        els.reviewFmcbotNiss.textContent = bot.niss || "(already solved)";
        els.reviewFmcbotLinear.textContent = bot.linear_moves || "(already solved)";
      } else {
        els.reviewFmcbotCard.classList.add("hidden");
      }
    }

    // EO Suggestions
    els.reviewEoBody.innerHTML = "";
    (review.analysis?.eo_suggestions || []).forEach((item) => {
      const tr = document.createElement("tr");
      const sideBadge =
        item.side === "inverse"
          ? `<span class="badge badge-inverse">inverse</span>`
          : `<span class="badge badge-normal">normal</span>`;
      tr.innerHTML = `
        <td class="mono">${escapeHtml(item.axis)}</td>
        <td>${sideBadge}</td>
        <td class="mono">${escapeHtml(item.htm)}</td>
        <td class="mono">${escapeHtml(item.niss_notation || "(already EO)")}</td>
      `;
      els.reviewEoBody.appendChild(tr);
    });

    // DR Suggestions (full EO + DR from Scramble)
    if (els.reviewDrPanel && els.reviewDrBody && els.reviewDrSummary) {
      const optDr = review.optimal_dr_suggestions;
      els.reviewDrBody.innerHTML = "";
      if (optDr && optDr.by_axis && Object.keys(optDr.by_axis).length > 0) {
        const axisSummary = Object.entries(optDr.by_axis)
          .sort((a, b) => a[1].optimal_htm - b[1].optimal_htm)
          .map(([ax, info]) => `${ax}: ${info.optimal_htm} HTM`)
          .join(", ");
        els.reviewDrSummary.textContent = `Optimal DR Suggestions (from Scramble — ${axisSummary})`;
        (optDr.best_solutions || []).forEach((item) => {
          const tr = document.createElement("tr");
          const htmText =
            item.cancellations > 0
              ? `${item.total_htm} (${item.eo_htm}+${item.dr_htm}-${item.cancellations})`
              : `${item.total_htm} (${item.eo_htm}+${item.dr_htm})`;
          tr.innerHTML = `
            <td class="mono">${escapeHtml(item.eo_axis)} → ${escapeHtml(item.dr_axis)}</td>
            <td class="mono">${escapeHtml(htmText)}</td>
            <td><span class="badge mono">${escapeHtml(item.htr_case)}</span></td>
            <td class="mono">${escapeHtml(item.eo_niss || "(already EO)")}</td>
            <td class="mono">${escapeHtml(item.dr_niss || "(already DR)")}</td>
          `;
          els.reviewDrBody.appendChild(tr);
        });
        els.reviewDrPanel.classList.remove("hidden");
      } else {
        els.reviewDrPanel.classList.add("hidden");
      }
    }

    renderReviewReplay();
  }

  async function loadReviewDetail(sessionId) {
    stopReviewPlayback();
    const reqToken = ++state.reviewRequestToken;
    state.reviewSelectedId = sessionId;
    renderReviewSolveList();
    setReviewLoading(
      true,
      "Analyzing solve & running FMCbot…",
      "Searching EOs, DRs, HTRs, and finishes to score your solve and compare against FMCbot."
    );
    try {
      const data = await apiJson(`/api/sessions/${sessionId}/review`);
      if (reqToken !== state.reviewRequestToken) return;
      state.reviewData = data;
      state.reviewReplaySource = "user";
      document.querySelectorAll(".review-source-btn").forEach((b) => {
        b.classList.toggle("active", b.dataset.source === "user");
      });
      const trace = data.review?.analysis?.trace || [];
      state.reviewStepIndex = Math.max(0, trace.length - 1);
      setReviewLoading(false);
      renderReviewDetail();
    } catch (err) {
      if (reqToken !== state.reviewRequestToken) return;
      state.reviewData = null;
      setReviewLoading(false);
      renderReviewDetail();
      showToast(`Review error: ${err.message}`);
    }
  }

  async function loadReviewList() {
    const listToken = ++state.reviewRequestToken;
    setReviewLoading(
      true,
      "Loading saved solves…",
      "Fetching your saved Workbench attempts."
    );
    try {
      const data = await apiJson("/api/sessions?mode=workbench&limit=100");
      if (listToken !== state.reviewRequestToken) return;
      state.reviewSessions = data.sessions || [];
      const filtered = state.reviewSessions.filter((row) =>
        state.reviewFilter === "solved" ? row.is_solved : true
      );
      renderReviewSolveList();
      if (!filtered.length) {
        state.reviewSelectedId = null;
        state.reviewData = null;
        setReviewLoading(false);
        renderReviewDetail();
        return;
      }
      const keep = filtered.some((r) => r.id === state.reviewSelectedId);
      const nextId = keep ? state.reviewSelectedId : filtered[0].id;
      await loadReviewDetail(nextId);
    } catch (err) {
      if (listToken === state.reviewRequestToken) {
        setReviewLoading(false);
        renderReviewDetail();
      }
      showToast(`Review list error: ${err.message}`);
    }
  }

  function setDrillsMenuOpen(open) {
    if (!els.drillsMenu || !els.drillsMenuBtn) return;
    els.drillsMenu.classList.toggle("hidden", !open);
    els.drillsMenuBtn.setAttribute("aria-expanded", String(Boolean(open)));
  }

  function renderDrTriggersSheet() {
    if (!els.drTriggersBody) return;
    const filter = state.drTriggerFilter || "all";
    const query = (els.drTrigSearch?.value || "").trim().toLowerCase();
    const filtered = DR_TRIGGERS_SHEET.filter((item) => {
      if (filter !== "all" && String(item.moves) !== filter) return false;
      if (!query) return true;
      const haystack = [
        item.dr_case,
        `${item.moves}m`,
        item.trigger,
        item.alts.join(" "),
        item.name,
      ]
        .join(" ")
        .toLowerCase();
      return haystack.includes(query);
    });

    if (els.drTrigCount) {
      els.drTrigCount.textContent = `Showing ${filtered.length} of ${DR_TRIGGERS_SHEET.length}`;
    }

    els.drTriggersBody.innerHTML = "";
    if (!filtered.length) {
      const tr = document.createElement("tr");
      tr.innerHTML = `<td colspan="6" class="muted-sm">No triggers match the current filter.</td>`;
      els.drTriggersBody.appendChild(tr);
      return;
    }

    filtered.forEach((item) => {
      const tr = document.createElement("tr");

      const tdMoves = document.createElement("td");
      tdMoves.className = "mono";
      tdMoves.textContent = String(item.moves);

      const tdCase = document.createElement("td");
      const caseWrap = document.createElement("span");
      caseWrap.className = "dr-trig-case-wrap";
      const caseBadge = document.createElement("span");
      caseBadge.className = "badge mono";
      caseBadge.textContent = item.dr_case;
      const eSpan = document.createElement("span");
      eSpan.className = "muted-sm mono";
      eSpan.textContent = `(${item.e_edges}E)`;
      caseWrap.appendChild(caseBadge);
      caseWrap.appendChild(eSpan);
      tdCase.appendChild(caseWrap);

      const tdTrig = document.createElement("td");
      const trigCode = document.createElement("code");
      trigCode.className = "mono dr-trig-primary";
      trigCode.textContent = item.trigger;
      tdTrig.appendChild(trigCode);

      const tdAlts = document.createElement("td");
      tdAlts.className = "mono dr-trig-alts";
      tdAlts.textContent = item.alts.length ? item.alts.join(" · ") : "—";

      const tdName = document.createElement("td");
      tdName.textContent = item.name;

      const tdActions = document.createElement("td");
      tdActions.className = "inline-actions";

      const copyBtn = document.createElement("button");
      copyBtn.type = "button";
      copyBtn.className = "btn btn-sm btn-ghost";
      copyBtn.textContent = "Copy";
      copyBtn.addEventListener("click", async () => {
        try {
          await navigator.clipboard.writeText(item.trigger);
          showToast(`Copied ${item.trigger}`);
        } catch {
          showToast("Could not copy to clipboard");
        }
      });

      const tryBtn = document.createElement("button");
      tryBtn.type = "button";
      tryBtn.className = "btn btn-sm btn-secondary";
      tryBtn.textContent = "Try";
      tryBtn.title = `Load ${item.dr_case} setup (${item.setup}) into Workbench`;
      tryBtn.addEventListener("click", () => {
        switchMode("workbench", false);
        els.scrambleInput.value = item.setup;
        resizeScrambleInput();
        els.nissInput.value = "";
        runAnalyze(true);
        showToast(`Loaded ${item.dr_case} trigger setup (${item.trigger})`);
      });

      tdActions.appendChild(copyBtn);
      tdActions.appendChild(tryBtn);

      tr.appendChild(tdMoves);
      tr.appendChild(tdCase);
      tr.appendChild(tdTrig);
      tr.appendChild(tdAlts);
      tr.appendChild(tdName);
      tr.appendChild(tdActions);
      els.drTriggersBody.appendChild(tr);
    });
  }

  function renderHtrTriggersSheet() {
    if (!els.htrTriggersBody) return;
    const filter = state.htrTriggerFilter || "all";
    const query = (els.htrTrigSearch?.value || "").trim().toLowerCase();
    const filtered = DR_BREAKING_HTR_TRIGGERS.filter((item) => {
      if (filter === "7" || filter === "8") {
        if (String(item.moves) !== filter) return false;
      } else if (filter !== "all" && item.htr_case !== filter) {
        return false;
      }
      if (!query) return true;
      const haystack = [
        item.htr_case,
        item.trigger,
        item.name,
        item.opt_linear,
        ...(item.alts || []),
      ]
        .join(" ")
        .toLowerCase();
      return haystack.includes(query);
    });

    if (els.htrTrigCount) {
      els.htrTrigCount.textContent = `Showing ${filtered.length} of ${DR_BREAKING_HTR_TRIGGERS.length}`;
    }

    els.htrTriggersBody.innerHTML = "";
    if (!filtered.length) {
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 6;
      td.className = "muted-sm";
      td.style.textAlign = "center";
      td.style.padding = "1rem";
      td.textContent = "No DR-breaking HTR triggers match the current filter.";
      tr.appendChild(td);
      els.htrTriggersBody.appendChild(tr);
      return;
    }

    filtered.forEach((item) => {
      const tr = document.createElement("tr");

      const tdMoves = document.createElement("td");
      const mvBadge = document.createElement("span");
      mvBadge.className = "badge mono";
      mvBadge.textContent = `${item.moves}m`;
      tdMoves.appendChild(mvBadge);

      const tdCase = document.createElement("td");
      const caseBadge = document.createElement("span");
      caseBadge.className = "badge badge-normal mono";
      caseBadge.textContent = item.htr_case;
      tdCase.appendChild(caseBadge);

      const tdTrig = document.createElement("td");
      const trigCode = document.createElement("code");
      trigCode.className = "mono dr-trig-primary";
      trigCode.textContent = item.trigger;
      tdTrig.appendChild(trigCode);

      const tdVs = document.createElement("td");
      tdVs.className = "inline-actions";
      const saveBadge = document.createElement("span");
      saveBadge.className = "badge badge-ok mono";
      saveBadge.textContent = `${item.moves - item.opt_niss} NISS`;
      const vsText = document.createElement("span");
      vsText.className = "muted-sm mono";
      vsText.textContent = `vs ${item.opt_niss} (${item.opt_linear} lin)`;
      tdVs.appendChild(saveBadge);
      tdVs.appendChild(vsText);

      const tdNotes = document.createElement("td");
      const nameDiv = document.createElement("div");
      nameDiv.textContent = item.name;
      tdNotes.appendChild(nameDiv);
      if ((item.alts || []).length) {
        const altSpan = document.createElement("span");
        altSpan.className = "muted-sm mono";
        altSpan.textContent = `Alt: ${item.alts.join(" · ")}`;
        tdNotes.appendChild(altSpan);
      }

      const tdActions = document.createElement("td");
      tdActions.className = "inline-actions";

      const copyBtn = document.createElement("button");
      copyBtn.type = "button";
      copyBtn.className = "btn btn-sm btn-ghost";
      copyBtn.textContent = "Copy";
      copyBtn.addEventListener("click", async () => {
        try {
          await navigator.clipboard.writeText(item.trigger);
          showToast(`Copied ${item.trigger}`);
        } catch {
          showToast("Could not copy to clipboard");
        }
      });

      const tryBtn = document.createElement("button");
      tryBtn.type = "button";
      tryBtn.className = "btn btn-sm btn-secondary";
      tryBtn.textContent = "Try";
      tryBtn.title = `Load ${item.htr_case} setup (${item.setup}) into Workbench`;
      tryBtn.addEventListener("click", () => {
        switchMode("workbench", false);
        els.scrambleInput.value = item.setup;
        resizeScrambleInput();
        els.nissInput.value = "";
        runAnalyze(true);
        showToast(`Loaded ${item.htr_case} setup (${item.trigger})`);
      });

      tdActions.appendChild(copyBtn);
      tdActions.appendChild(tryBtn);

      tr.appendChild(tdMoves);
      tr.appendChild(tdCase);
      tr.appendChild(tdTrig);
      tr.appendChild(tdVs);
      tr.appendChild(tdNotes);
      tr.appendChild(tdActions);
      els.htrTriggersBody.appendChild(tr);
    });
  }

  function renderResources() {
    if (!els.resourcesGrid || els.resourcesGrid.childElementCount > 0) return;
    RESOURCE_SECTIONS.forEach((section) => {
      const panel = document.createElement("div");
      panel.className = "panel resource-bubble-panel resources-category-panel";

      const details = document.createElement("details");
      details.className = "resource-bubble-details";

      const summary = document.createElement("summary");
      summary.className = "resource-bubble";

      const main = document.createElement("div");
      main.className = "resource-bubble-main";
      const heading = document.createElement("h2");
      heading.textContent = section.category;
      main.appendChild(heading);
      if (section.description) {
        const catDesc = document.createElement("p");
        catDesc.className = "muted-sm resource-bubble-desc";
        catDesc.textContent = section.description;
        main.appendChild(catDesc);
      }

      const metaWrap = document.createElement("div");
      metaWrap.className = "resource-bubble-meta";
      const embeddedCount = (section.embeddedPanels || []).length;
      const liveCount =
        embeddedCount + section.items.filter((item) => item.url || item.targetId).length;
      const plannedCount = section.items.filter((item) => !item.url && !item.targetId).length;
      const countBadge = document.createElement("span");
      countBadge.className = `badge ${liveCount > 0 ? "badge-ok" : ""}`;
      if (liveCount > 0 && plannedCount > 0) {
        countBadge.textContent = `${liveCount} available · ${plannedCount} planned`;
      } else if (liveCount > 0) {
        countBadge.textContent = `${liveCount} available`;
      } else {
        countBadge.textContent = `${plannedCount} planned`;
      }
      const toggleText = document.createElement("span");
      toggleText.className = "resource-bubble-toggle-text muted-sm";
      const chevron = document.createElement("span");
      chevron.className = "resource-bubble-chevron";
      chevron.setAttribute("aria-hidden", "true");
      chevron.textContent = "▾";
      metaWrap.appendChild(countBadge);
      metaWrap.appendChild(toggleText);
      metaWrap.appendChild(chevron);

      summary.appendChild(main);
      summary.appendChild(metaWrap);

      const content = document.createElement("div");
      content.className = "resource-bubble-content";

      (section.embeddedPanels || []).forEach((panelId) => {
        const embedded = document.getElementById(panelId);
        if (embedded) {
          content.appendChild(embedded);
        }
      });

      if (section.items.length > 0) {
        const grid = document.createElement("div");
        grid.className = "resources-cards-grid";
        section.items.forEach((item) => {
          const hasLink = Boolean(item.url);
          const hasTarget = Boolean(item.targetId);
          const isLive = hasLink || hasTarget;
          const card = document.createElement(hasLink ? "a" : hasTarget ? "button" : "div");
          card.className = `resource-card${isLive ? "" : " placeholder"}`;
          if (hasLink) {
            card.href = item.url;
            card.target = "_blank";
            card.rel = "noopener noreferrer";
          } else if (hasTarget) {
            card.type = "button";
            card.addEventListener("click", () => {
              const target = document.getElementById(item.targetId);
              if (target) {
                const targetDetails =
                  target.tagName === "DETAILS" ? target : target.querySelector("details");
                if (targetDetails) {
                  targetDetails.open = true;
                }
                target.scrollIntoView({ behavior: "smooth", block: "start" });
              }
            });
          }

          const cardHead = document.createElement("div");
          cardHead.className = "resource-card-head";
          const title = document.createElement("strong");
          title.className = "resource-card-title";
          title.textContent = item.title;
          const badge = document.createElement("span");
          badge.className = `badge ${isLive ? "badge-ok" : ""}`;
          badge.textContent = isLive ? "Open" : "Coming Soon";
          cardHead.appendChild(title);
          cardHead.appendChild(badge);

          const desc = document.createElement("p");
          desc.className = "resource-card-desc muted-sm";
          desc.textContent = item.description;

          const meta = document.createElement("span");
          meta.className = "badge mono resource-card-tag";
          meta.textContent = item.tag;

          card.appendChild(cardHead);
          card.appendChild(desc);
          card.appendChild(meta);
          grid.appendChild(card);
        });

        content.appendChild(grid);
      }
      details.appendChild(summary);
      details.appendChild(content);
      panel.appendChild(details);
      els.resourcesGrid.appendChild(panel);
    });
  }

  function switchMode(newMode, fetchScramble) {
    state.mode = newMode;
    setDrillsMenuOpen(false);
    setEditingSessionId(null);
    clearSubmissionResult();
    document.querySelectorAll(".tab-btn[data-mode]").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.mode === newMode);
    });
    document.querySelectorAll(".drills-menu-item[data-mode]").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.mode === newMode);
    });
    const isDrill = DRILL_MODES.has(newMode);
    if (els.drillsMenuBtn) {
      els.drillsMenuBtn.classList.toggle("active", isDrill);
    }
    if (els.drillsMenuLabel) {
      els.drillsMenuLabel.textContent = isDrill
        ? `Drills: ${MODE_LABELS[newMode] || newMode}`
        : "Drills";
    }
    const isHistory = newMode === "history";
    const isReview = newMode === "review";
    const isResources = newMode === "resources";
    const isNonWorkspace = isHistory || isReview || isResources;
    if (!isReview) {
      stopReviewPlayback();
    }
    els.workspaceView.classList.toggle("hidden", isNonWorkspace);
    els.reviewView.classList.toggle("hidden", !isReview);
    els.historyView.classList.toggle("hidden", !isHistory);
    if (els.resourcesView) {
      els.resourcesView.classList.toggle("hidden", !isResources);
    }
    els.timerBox.classList.toggle("hidden", isNonWorkspace);
    els.topbarActions.classList.toggle("hidden", isNonWorkspace);
    if (isHistory) {
      stopTimer();
      updateTimerDisplay();
      loadHistory();
    } else if (isReview) {
      stopTimer();
      updateTimerDisplay();
      loadReviewList();
    } else if (isResources) {
      stopTimer();
      updateTimerDisplay();
      renderDrTriggersSheet();
      renderHtrTriggersSheet();
      renderResources();
    } else {
      resizeScrambleInput();
      applyDurationForMode(newMode);
      if (els.eoSuggestionsPanel) {
        els.eoSuggestionsPanel.open = newMode !== "eo";
      }
      syncHtrRecognitionLayout();
      if (fetchScramble) {
        loadScrambleForMode(newMode);
      } else if (showsEoSuggestions(newMode) && state.analysis && !state.analysis.eo_suggestions) {
        renderDrillBanner();
        runAnalyze(false);
      } else {
        renderDrillBanner();
        renderSummaryAndDiagnostics();
        renderEoHunt();
      }
    }
  }

  function initElements() {
    els.workspaceView = $("workspace-view");
    els.reviewView = $("review-view");
    els.historyView = $("history-view");
    els.resourcesView = $("resources-view");
    els.resourcesGrid = $("resources-grid");
    els.ifScrambleInput = $("if-scramble-input");
    els.ifSkeletonInput = $("if-skeleton-input");
    els.ifUseWbScrambleBtn = $("if-use-wb-scramble-btn");
    els.ifUseWbSkeletonBtn = $("if-use-wb-skeleton-btn");
    els.ifRunBtn = $("if-run-btn");
    els.ifClearBtn = $("if-clear-btn");
    els.ifError = $("if-error");
    els.ifStatus = $("if-status");
    els.ifResults = $("if-results");
    els.ifSummary = $("if-summary");
    els.ifSolutionsList = $("if-solutions-list");
    els.fmcbotPanel = $("fmcbot-panel");
    els.botScrambleInput = $("bot-scramble-input");
    els.botUseWbScrambleBtn = $("bot-use-wb-scramble-btn");
    els.botRandomScrambleBtn = $("bot-random-scramble-btn");
    els.botRunBtn = $("bot-run-btn");
    els.botClearBtn = $("bot-clear-btn");
    els.botError = $("bot-error");
    els.botLoading = $("bot-loading");
    els.botLoadingElapsed = $("bot-loading-elapsed");
    els.botResults = $("bot-results");
    els.botSummary = $("bot-summary");
    els.botPhases = $("bot-phases");
    els.botNiss = $("bot-niss");
    els.botLinear = $("bot-linear");
    els.botOpenWbBtn = $("bot-open-wb-btn");
    els.botCopyNissBtn = $("bot-copy-niss-btn");
    els.botCopyLinearBtn = $("bot-copy-linear-btn");
    els.drTriggersBody = $("dr-triggers-body");
    els.drTrigSearch = $("dr-trig-search");
    els.drTrigCount = $("dr-trig-count");
    els.htrTriggersBody = $("htr-triggers-body");
    els.htrTrigSearch = $("htr-trig-search");
    els.htrTrigCount = $("htr-trig-count");
    els.refreshReviewBtn = $("refresh-review-btn");
    els.reviewSolveList = $("review-solve-list");
    els.reviewDetail = $("review-detail");
    els.reviewEmpty = $("review-empty");
    els.reviewLoading = $("review-loading");
    els.reviewLoadingTitle = $("review-loading-title");
    els.reviewLoadingSubtitle = $("review-loading-subtitle");
    els.reviewLoadingElapsed = $("review-loading-elapsed");
    els.reviewContent = $("review-content");
    els.reviewMeta = $("review-meta");
    els.reviewScoreCard = $("review-score-card");
    els.reviewScoreValue = $("review-score-value");
    els.reviewScoreGrade = $("review-score-grade");
    els.reviewScoreBarFill = $("review-score-bar-fill");
    els.reviewScoreBreakdown = $("review-score-breakdown");
    els.reviewEditBtn = $("review-edit-btn");
    els.reviewScramble = $("review-scramble");
    els.reviewNiss = $("review-niss");
    els.reviewLinear = $("review-linear");
    els.reviewPhases = $("review-phases");
    els.reviewInsights = $("review-insights");
    els.reviewFmcbotCard = $("review-fmcbot-card");
    els.reviewFmcbotDiff = $("review-fmcbot-diff");
    els.reviewFmcbotPhases = $("review-fmcbot-phases");
    els.reviewFmcbotNiss = $("review-fmcbot-niss");
    els.reviewFmcbotLinear = $("review-fmcbot-linear");
    els.reviewFmcbotReplayBtn = $("review-fmcbot-replay-btn");
    els.reviewFmcbotCopyBtn = $("review-fmcbot-copy-btn");
    els.reviewSidePill = $("review-side-pill");
    els.reviewStepCounter = $("review-step-counter");
    els.reviewStepFirst = $("review-step-first");
    els.reviewStepPrev = $("review-step-prev");
    els.reviewStepPlay = $("review-step-play");
    els.reviewStepNext = $("review-step-next");
    els.reviewStepLast = $("review-step-last");
    els.reviewStepSlider = $("review-step-slider");
    els.reviewTraceChips = $("review-trace-chips");
    els.reviewEoBody = $("review-eo-body");
    els.reviewDrPanel = $("review-dr-panel");
    els.reviewDrSummary = $("review-dr-summary");
    els.reviewDrBody = $("review-dr-body");
    els.reviewCommentInput = $("review-comment-input");
    els.reviewSaveCommentBtn = $("review-save-comment-btn");
    els.drillsDropdown = $("drills-dropdown");
    els.drillsMenuBtn = $("drills-menu-btn");
    els.drillsMenuLabel = $("drills-menu-label");
    els.drillsMenu = $("drills-menu");
    els.topbarActions = $("topbar-actions");
    els.timerBox = $("timer-box");
    els.timerDisplay = $("timer-display");
    els.timerMinutes = $("timer-minutes");
    els.timerSeconds = $("timer-seconds");
    els.timerToggle = $("timer-toggle");
    els.timerReset = $("timer-reset");
    els.newScrambleBtn = $("new-scramble-btn");
    els.saveSessionBtn = $("save-session-btn");
    els.drillBanner = $("drill-banner");
    els.drillTitle = $("drill-title");
    els.drillGoal = $("drill-goal");
    els.drillStatusBadge = $("drill-status-badge");
    els.resetSkeletonBtn = $("reset-skeleton-btn");
    els.activeSidePill = $("active-side-pill");
    els.highlightBar = $("highlight-bar");
    els.timelineCard = $("timeline-card");
    els.hlNote = $("hl-note");
    els.stepCounter = $("step-counter");
    els.stepFirst = $("step-first");
    els.stepPrev = $("step-prev");
    els.stepPlay = $("step-play");
    els.stepNext = $("step-next");
    els.stepLast = $("step-last");
    els.stepSlider = $("step-slider");
    els.traceChips = $("trace-chips");
    els.scrambleInput = $("scramble-input");
    els.htrRecogPanel = $("htr-recog-panel");
    els.htrRecogForm = $("htr-recog-form");
    els.htrRecogPreview = $("htr-recog-preview");
    els.htrRecogCorner = $("htr-recog-corner");
    els.htrRecogQt = $("htr-recog-qt");
    els.htrRecogEdges = $("htr-recog-edges");
    els.htrRecogSubmitBtn = $("htr-recog-submit-btn");
    els.htrRecogScore = $("htr-recog-score");
    els.nissFieldGroup = $("niss-field-group");
    els.nissInput = $("niss-input");
    els.copyScrambleBtn = $("copy-scramble-btn");
    els.clearNissBtn = $("clear-niss-btn");
    els.copyLinearBtn = $("copy-linear-btn");
    els.errorBanner = $("error-banner");
    els.submitSolutionBtn = $("submit-solution-btn");
    els.submissionResult = $("submission-result");
    els.submissionBadge = $("submission-badge");
    els.submissionTitle = $("submission-title");
    els.submissionDetail = $("submission-detail");
    els.submissionNextBtn = $("submission-next-btn");
    els.submissionDismissBtn = $("submission-dismiss-btn");
    els.summaryCard = $("summary-card");
    els.diagnosticsGrid = $("diagnostics-grid");
    els.metricHtm = $("metric-htm");
    els.metricRaw = $("metric-raw");
    els.skeletonMetric = $("skeleton-metric");
    els.skeletonMetricLabel = $("skeleton-metric-label");
    els.skeletonLabel = $("skeleton-label");
    els.eoHuntPanel = $("eo-hunt-panel");
    els.eoHuntCounts = $("eo-hunt-counts");
    els.eoHuntList = $("eo-hunt-list");
    els.logEoBtn = $("log-eo-btn");
    els.clearFoundEosBtn = $("clear-found-eos-btn");
    els.badgeWca = $("badge-wca");
    els.badgeSolved = $("badge-solved");
    els.linearMoves = $("linear-moves");
    els.eoChips = $("eo-chips");
    els.eoDetail = $("eo-detail");
    els.drChips = $("dr-chips");
    els.drDetail = $("dr-detail");
    els.drFinishSpoiler = $("dr-finish-spoiler");
    els.revealDrFinishBtn = $("reveal-dr-finish-btn");
    els.drFinishText = $("dr-finish-text");
    els.sliceInsertionSpoiler = $("slice-insertion-spoiler");
    els.revealSliceInsertionBtn = $("reveal-slice-insertion-btn");
    els.sliceInsertionText = $("slice-insertion-text");
    els.htrBadge = $("htr-badge");
    els.htrChecks = $("htr-checks");
    els.htrReductionSpoiler = $("htr-reduction-spoiler");
    els.revealHtrReductionBtn = $("reveal-htr-reduction-btn");
    els.htrReductionText = $("htr-reduction-text");
    els.htrSpoiler = $("htr-spoiler");
    els.revealHtrBtn = $("reveal-htr-btn");
    els.htrFinishText = $("htr-finish-text");
    els.eoSuggestionsPanel = $("eo-suggestions-panel");
    els.eoSuggestionsBody = $("eo-suggestions-body");
    els.toast = $("toast");
    els.statTotal = $("stat-total");
    els.statSolved = $("stat-solved");
    els.historyAveragesPanel = $("history-averages-panel");
    els.historyAveragesTitle = $("history-averages-title");
    els.historyAveragesUnit = $("history-averages-unit");
    els.avgCards = {};
    ["single", "mo3", "ao5", "ao12", "ao25", "ao50", "ao100"].forEach((key) => {
      els.avgCards[key] = {
        best: $(`avg-${key}`),
        current: $(`avg-${key}-current`),
      };
    });
    els.historyTitle = $("history-title");
    els.historyBody = $("history-body");
    els.refreshHistoryBtn = $("refresh-history-btn");
    els.staticEngineBanner = $("static-engine-banner");
    els.staticEngineBannerText = $("static-engine-banner-text");
    els.staticWorkerCancelBtn = $("static-worker-cancel-btn");
    els.staticStoragePanel = $("static-storage-panel");
    els.staticExportBtn = $("static-export-btn");
    els.staticImportBtn = $("static-import-btn");
    els.staticImportFile = $("static-import-file");
    els.staticResetBtn = $("static-reset-btn");
  }

  function renderInsertionFinderResults(data) {
    if (!els.ifResults || !els.ifSummary || !els.ifSolutionsList || !els.ifStatus) return;
    els.ifError.classList.add("hidden");
    els.ifStatus.classList.remove("hidden");
    els.ifStatus.textContent = data.message || "";

    if (data.is_already_solved) {
      els.ifResults.classList.add("hidden");
      return;
    }

    els.ifResults.classList.remove("hidden");
    els.ifSummary.innerHTML = "";
    const summarySpecs = [
      { label: "Skeleton HTM", value: String(data.skeleton_htm) },
      { label: "Remaining Case", value: data.remaining_label || "—" },
      {
        label: "Optimal HTM",
        value: typeof data.optimal_htm === "number" ? String(data.optimal_htm) : "—",
      },
      {
        label: "Net Added",
        value:
          typeof data.optimal_delta === "number"
            ? formatSignedDelta(data.optimal_delta)
            : "—",
      },
    ];
    summarySpecs.forEach((spec) => {
      const card = document.createElement("div");
      card.className = "metric-card";
      const lbl = document.createElement("span");
      lbl.className = "metric-label";
      lbl.textContent = spec.label;
      const val = document.createElement("span");
      val.className = "metric-value mono";
      val.textContent = spec.value;
      card.appendChild(lbl);
      card.appendChild(val);
      els.ifSummary.appendChild(card);
    });

    els.ifSolutionsList.innerHTML = "";
    (data.solutions || []).forEach((sol, idx) => {
      const card = document.createElement("div");
      card.className = "if-solution-card";

      const head = document.createElement("div");
      head.className = "if-solution-head";

      const meta = document.createElement("div");
      meta.className = "if-solution-meta";
      const rank = document.createElement("strong");
      rank.textContent = `#${idx + 1}`;
      const htmBadge = document.createElement("span");
      htmBadge.className = "badge badge-ok mono";
      htmBadge.textContent = `${sol.htm} HTM (${formatSignedDelta(sol.delta)})`;
      meta.appendChild(rank);
      meta.appendChild(htmBadge);
      if (sol.cancellations > 0) {
        const cancBadge = document.createElement("span");
        cancBadge.className = "badge badge-normal mono";
        cancBadge.textContent = `-${sol.cancellations} canceled`;
        meta.appendChild(cancBadge);
      }

      const copyBtn = document.createElement("button");
      copyBtn.type = "button";
      copyBtn.className = "btn btn-sm btn-ghost";
      copyBtn.textContent = "Copy Solution";
      copyBtn.addEventListener("click", async () => {
        try {
          await navigator.clipboard.writeText(sol.moves);
          showToast("Copied insertion solution");
        } catch {
          showToast("Could not copy to clipboard");
        }
      });

      head.appendChild(meta);
      head.appendChild(copyBtn);
      card.appendChild(head);

      const stepList = document.createElement("div");
      stepList.className = "if-step-list";
      (sol.insertions || []).forEach((ins, sIdx) => {
        const row = document.createElement("div");
        row.className = "if-step-row";
        const top = document.createElement("span");
        top.className = "mono";
        top.textContent = `Step ${sIdx + 1} · ${ins.type}: ${ins.alg} (${ins.alg_htm} HTM, -${ins.cancellations} canc.)`;
        const ann = document.createElement("span");
        ann.className = "muted-sm mono";
        ann.textContent = ins.step_annotated;
        row.appendChild(top);
        row.appendChild(ann);
        stepList.appendChild(row);
      });
      card.appendChild(stepList);

      const finalBox = document.createElement("div");
      finalBox.className = "if-code-box";
      const finalLbl = document.createElement("span");
      finalLbl.className = "metric-label";
      finalLbl.textContent = "Final Canceled Solution";
      const finalCode = document.createElement("code");
      finalCode.className = "mono";
      finalCode.textContent = sol.moves;
      finalBox.appendChild(finalLbl);
      finalBox.appendChild(finalCode);
      card.appendChild(finalBox);

      els.ifSolutionsList.appendChild(card);
    });
  }

  async function runInsertionFinder() {
    if (!els.ifScrambleInput || !els.ifSkeletonInput || !els.ifRunBtn) return;
    const scramble = els.ifScrambleInput.value.trim();
    const skeleton = els.ifSkeletonInput.value.trim();
    els.ifError.classList.add("hidden");
    els.ifStatus.classList.add("hidden");
    if (!scramble) {
      els.ifError.textContent = "Enter a scramble first.";
      els.ifError.classList.remove("hidden");
      return;
    }
    els.ifRunBtn.disabled = true;
    const origText = els.ifRunBtn.textContent;
    els.ifRunBtn.textContent = "Searching...";
    try {
      const data = await apiJson("/api/insertions", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ scramble, skeleton, max_solutions: 5 }),
      });
      renderInsertionFinderResults(data);
    } catch (err) {
      els.ifResults.classList.add("hidden");
      els.ifError.textContent = err.message || "Failed to find insertions.";
      els.ifError.classList.remove("hidden");
    } finally {
      els.ifRunBtn.disabled = false;
      els.ifRunBtn.textContent = origText;
    }
  }

  function setBotLoading(isLoading) {
    if (state.botLoadingTimer) {
      window.clearInterval(state.botLoadingTimer);
      state.botLoadingTimer = null;
    }
    const active = Boolean(isLoading);
    if (els.fmcbotPanel) {
      els.fmcbotPanel.setAttribute("aria-busy", String(active));
    }
    if (els.botRunBtn) {
      els.botRunBtn.disabled = active;
      els.botRunBtn.textContent = active ? "Solving..." : "Solve with FMCbot";
    }
    if (!els.botLoading) return;
    if (active) {
      els.botResults?.classList.add("hidden");
      state.botLoadingStartMs = Date.now();
      if (els.botLoadingElapsed) {
        els.botLoadingElapsed.textContent = "Elapsed: 0s";
      }
      state.botLoadingTimer = window.setInterval(() => {
        if (!els.botLoadingElapsed) return;
        const secs = Math.floor((Date.now() - state.botLoadingStartMs) / 1000);
        els.botLoadingElapsed.textContent = `Elapsed: ${secs}s`;
      }, 1000);
      els.botLoading.classList.remove("hidden");
    } else {
      els.botLoading.classList.add("hidden");
    }
  }

  function renderBotResults(data) {
    if (!els.botResults || !els.botSummary || !els.botPhases) return;
    state.botLastResult = data;

    els.botSummary.innerHTML = "";
    const htmText =
      data.cancellations > 0
        ? `${data.htm} HTM (-${data.cancellations})`
        : `${data.htm} HTM`;
    const eoDrText =
      data.eo_axis || data.dr_axis
        ? `${data.eo_axis || "—"} → ${data.dr_axis || "—"}${data.htr_case ? ` (${data.htr_case})` : ""}`
        : "Already Solved";
    const summarySpecs = [
      { label: "Final HTM", value: htmText },
      { label: "EO → DR", value: eoDrText },
      {
        label: "Search Space",
        value: `${(data.eos_checked ?? 0).toLocaleString()} EO · ${(data.drs_checked ?? 0).toLocaleString()} DR`,
      },
      {
        label: "Solve Time",
        value: typeof data.solve_seconds === "number" ? `${data.solve_seconds.toFixed(2)}s` : "—",
      },
    ];
    summarySpecs.forEach((spec) => {
      const card = document.createElement("div");
      card.className = "metric-card";
      const lbl = document.createElement("span");
      lbl.className = "metric-label";
      lbl.textContent = spec.label;
      const val = document.createElement("span");
      val.className = "metric-value mono";
      val.textContent = spec.value;
      card.appendChild(lbl);
      card.appendChild(val);
      els.botSummary.appendChild(card);
    });

    els.botPhases.innerHTML = "";
    const phaseChips = [];
    if (data.eo_axis) {
      phaseChips.push(`EO ${data.eo_axis}: ${data.eo_htm}`);
    }
    if (data.dr_axis) {
      phaseChips.push(`DR ${data.dr_axis}: +${data.dr_htm}${data.htr_case ? ` (${data.htr_case})` : ""}`);
      phaseChips.push(`HTR: +${data.htr_htm}`);
      phaseChips.push(`Finish: +${data.finish_htm}`);
    }
    if ((data.slice_optimization || []).length > 0) {
      phaseChips.push(`Slice opt: ${data.slice_optimization.length}`);
    }
    if (typeof data.htrs_checked === "number") {
      phaseChips.push(`${data.htrs_checked.toLocaleString()} HTRs`);
    }
    phaseChips.forEach((text) => {
      const chip = document.createElement("span");
      chip.className = "badge mono";
      chip.textContent = text;
      els.botPhases.appendChild(chip);
    });

    if (els.botNiss) {
      els.botNiss.textContent = data.niss || "(already solved)";
    }
    if (els.botLinear) {
      els.botLinear.textContent = data.linear_moves || "(already solved)";
    }
    els.botResults.classList.remove("hidden");
  }

  async function runFmcbotResource() {
    if (!els.botScrambleInput || !els.botRunBtn) return;
    const scramble = els.botScrambleInput.value.trim();
    els.botError?.classList.add("hidden");
    if (!scramble) {
      if (els.botError) {
        els.botError.textContent = "Enter a scramble first.";
        els.botError.classList.remove("hidden");
      }
      return;
    }
    const reqToken = ++state.botRequestToken;
    setBotLoading(true);
    try {
      const data = await apiJson("/api/fmcbot", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ scramble }),
      });
      if (reqToken !== state.botRequestToken) return;
      renderBotResults(data);
    } catch (err) {
      if (reqToken !== state.botRequestToken) return;
      els.botResults?.classList.add("hidden");
      if (els.botError) {
        els.botError.textContent = err.message || "FMCbot failed to solve scramble.";
        els.botError.classList.remove("hidden");
      }
    } finally {
      if (reqToken === state.botRequestToken) {
        setBotLoading(false);
      }
    }
  }

  function bindEvents() {
    document.querySelectorAll(".tab-btn[data-mode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const nextMode = btn.dataset.mode;
        switchMode(
          nextMode,
          nextMode !== "history" &&
            nextMode !== "review" &&
            nextMode !== "resources" &&
            nextMode !== "workbench"
        );
      });
    });

    els.refreshReviewBtn.addEventListener("click", loadReviewList);
    if (els.ifRunBtn) {
      els.ifRunBtn.addEventListener("click", runInsertionFinder);
    }
    if (els.ifClearBtn) {
      els.ifClearBtn.addEventListener("click", () => {
        els.ifScrambleInput.value = "";
        els.ifSkeletonInput.value = "";
        els.ifError.classList.add("hidden");
        els.ifStatus.classList.add("hidden");
        els.ifResults.classList.add("hidden");
      });
    }
    if (els.ifUseWbScrambleBtn) {
      els.ifUseWbScrambleBtn.addEventListener("click", () => {
        els.ifScrambleInput.value = els.scrambleInput.value.trim();
      });
    }
    if (els.ifUseWbSkeletonBtn) {
      els.ifUseWbSkeletonBtn.addEventListener("click", () => {
        els.ifSkeletonInput.value = els.nissInput.value.trim();
      });
    }
    if (els.botRunBtn) {
      els.botRunBtn.addEventListener("click", runFmcbotResource);
    }
    if (els.botClearBtn) {
      els.botClearBtn.addEventListener("click", () => {
        state.botRequestToken += 1;
        setBotLoading(false);
        state.botLastResult = null;
        if (els.botScrambleInput) els.botScrambleInput.value = "";
        els.botError?.classList.add("hidden");
        els.botResults?.classList.add("hidden");
      });
    }
    if (els.botUseWbScrambleBtn) {
      els.botUseWbScrambleBtn.addEventListener("click", () => {
        if (els.botScrambleInput) {
          els.botScrambleInput.value = els.scrambleInput.value.trim();
        }
      });
    }
    if (els.botRandomScrambleBtn) {
      els.botRandomScrambleBtn.addEventListener("click", async () => {
        els.botRandomScrambleBtn.disabled = true;
        try {
          const data = await apiJson("/api/scramble", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ mode: "wca" }),
          });
          if (els.botScrambleInput) {
            els.botScrambleInput.value = data.scramble || "";
          }
          els.botError?.classList.add("hidden");
        } catch (err) {
          showToast(`Scramble error: ${err.message}`);
        } finally {
          els.botRandomScrambleBtn.disabled = false;
        }
      });
    }
    if (els.botCopyNissBtn) {
      els.botCopyNissBtn.addEventListener("click", async () => {
        if (!state.botLastResult) return;
        try {
          await navigator.clipboard.writeText(state.botLastResult.niss || "");
          showToast("Copied FMCbot NISS solution");
        } catch {
          showToast("Could not copy to clipboard");
        }
      });
    }
    if (els.botCopyLinearBtn) {
      els.botCopyLinearBtn.addEventListener("click", async () => {
        if (!state.botLastResult) return;
        try {
          await navigator.clipboard.writeText(state.botLastResult.linear_moves || "");
          showToast("Copied FMCbot linear solution");
        } catch {
          showToast("Could not copy to clipboard");
        }
      });
    }
    if (els.botOpenWbBtn) {
      els.botOpenWbBtn.addEventListener("click", () => {
        if (!state.botLastResult) return;
        switchMode("workbench", false);
        els.scrambleInput.value = state.botLastResult.scramble || "";
        els.nissInput.value = state.botLastResult.niss || "";
        setEditingSessionId(null);
        runAnalyze(true);
      });
    }
    document.querySelectorAll(".dr-trig-filter-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.drTriggerFilter = btn.dataset.moves || "all";
        document.querySelectorAll(".dr-trig-filter-btn").forEach((b) => {
          b.classList.toggle("active", b === btn);
        });
        renderDrTriggersSheet();
      });
    });
    if (els.drTrigSearch) {
      els.drTrigSearch.addEventListener("input", renderDrTriggersSheet);
    }
    document.querySelectorAll(".htr-trig-filter-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.htrTriggerFilter = btn.dataset.filter || "all";
        document.querySelectorAll(".htr-trig-filter-btn").forEach((b) => {
          b.classList.toggle("active", b === btn);
        });
        renderHtrTriggersSheet();
      });
    });
    if (els.htrTrigSearch) {
      els.htrTrigSearch.addEventListener("input", renderHtrTriggersSheet);
    }
    document.querySelectorAll(".review-filter-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.reviewFilter = btn.dataset.reviewFilter || "all";
        document.querySelectorAll(".review-filter-btn").forEach((b) => {
          b.classList.toggle("active", b === btn);
        });
        const filtered = state.reviewSessions.filter((r) =>
          state.reviewFilter === "solved" ? r.is_solved : true
        );
        renderReviewSolveList();
        if (!filtered.length) {
          state.reviewRequestToken += 1;
          setReviewLoading(false);
          state.reviewSelectedId = null;
          state.reviewData = null;
          renderReviewDetail();
        } else if (!filtered.some((r) => r.id === state.reviewSelectedId)) {
          loadReviewDetail(filtered[0].id);
        }
      });
    });
    document.querySelectorAll(".review-side-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll(".review-side-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.reviewViewSide = btn.dataset.side;
        renderReviewReplay();
      });
    });
    els.reviewStepFirst.addEventListener("click", () => {
      stopReviewPlayback();
      state.reviewStepIndex = 0;
      renderReviewReplay();
    });
    els.reviewStepPrev.addEventListener("click", () => {
      stopReviewPlayback();
      state.reviewStepIndex = Math.max(0, state.reviewStepIndex - 1);
      renderReviewReplay();
    });
    document.querySelectorAll(".review-source-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const src = btn.dataset.source === "bot" ? "bot" : "user";
        const targetTrace =
          src === "bot"
            ? state.reviewData?.review?.fmcbot?.trace || []
            : state.reviewData?.review?.analysis?.trace || [];
        const step = src === "bot" ? 0 : Math.max(0, targetTrace.length - 1);
        setReviewReplaySource(src, step);
      });
    });
    if (els.reviewFmcbotReplayBtn) {
      els.reviewFmcbotReplayBtn.addEventListener("click", () => {
        if (!state.reviewData?.review?.fmcbot) return;
        setReviewReplaySource("bot", 0);
        const replayGrid = document.querySelector(".review-replay-grid");
        if (replayGrid) {
          replayGrid.scrollIntoView({ behavior: "smooth", block: "nearest" });
        }
      });
    }
    if (els.reviewFmcbotCopyBtn) {
      els.reviewFmcbotCopyBtn.addEventListener("click", async () => {
        const bot = state.reviewData?.review?.fmcbot;
        if (!bot) return;
        const text = bot.linear_moves || bot.niss;
        if (!text) {
          showToast("Cube is already solved");
          return;
        }
        try {
          await navigator.clipboard.writeText(text);
          showToast("Copied FMCbot solution");
        } catch {
          showToast("Could not copy to clipboard");
        }
      });
    }
    els.reviewStepPlay.addEventListener("click", toggleReviewPlayback);
    els.reviewStepNext.addEventListener("click", () => {
      stopReviewPlayback();
      const maxIdx = Math.max(0, getReviewTrace().length - 1);
      state.reviewStepIndex = Math.min(maxIdx, state.reviewStepIndex + 1);
      renderReviewReplay();
    });
    els.reviewStepLast.addEventListener("click", () => {
      stopReviewPlayback();
      state.reviewStepIndex = Math.max(0, getReviewTrace().length - 1);
      renderReviewReplay();
    });
    els.reviewStepSlider.addEventListener("input", () => {
      stopReviewPlayback();
      state.reviewStepIndex = Number(els.reviewStepSlider.value);
      renderReviewReplay();
    });
    els.reviewEditBtn.addEventListener("click", () => {
      const session = state.reviewData?.session;
      if (!session) return;
      switchMode("workbench", false);
      setEditingSessionId(session.id);
      clearSubmissionResult();
      if (typeof session.remaining_seconds === "number") {
        const savedRemaining = Math.max(0, Math.floor(session.remaining_seconds));
        const savedElapsed =
          typeof session.elapsed_seconds === "number"
            ? Math.max(0, Math.floor(session.elapsed_seconds))
            : 0;
        const totalDuration = savedRemaining + savedElapsed;
        stopTimer();
        if (totalDuration > 0) {
          state.timerDurationSeconds = totalDuration;
          syncTimerDurationInputs(totalDuration);
        }
        state.timerSeconds = savedRemaining;
        updateTimerDisplay();
      }
      els.scrambleInput.value = session.scramble;
      resizeScrambleInput();
      els.nissInput.value = session.niss;
      runAnalyze(true);
    });
    els.reviewSaveCommentBtn.addEventListener("click", async () => {
      const session = state.reviewData?.session;
      if (!session) return;
      els.reviewSaveCommentBtn.disabled = true;
      try {
        const updated = await apiJson(`/api/sessions/${session.id}`, {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ comment: els.reviewCommentInput.value }),
        });
        session.comment = updated.comment || "";
        const idx = state.reviewSessions.findIndex((r) => r.id === session.id);
        if (idx !== -1) state.reviewSessions[idx].comment = session.comment;
        els.reviewCommentInput.value = session.comment;
        showToast(session.comment ? "Review note saved" : "Review note cleared");
      } catch (err) {
        showToast(`Note error: ${err.message}`);
      } finally {
        els.reviewSaveCommentBtn.disabled = false;
      }
    });

    if (els.drillsMenuBtn && els.drillsMenu) {
      els.drillsMenuBtn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        setDrillsMenuOpen(els.drillsMenu.classList.contains("hidden"));
      });
    }

    document.querySelectorAll(".drills-menu-item[data-mode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        setDrillsMenuOpen(false);
        switchMode(btn.dataset.mode, true);
      });
    });

    document.addEventListener("click", (ev) => {
      if (els.drillsDropdown && !els.drillsDropdown.contains(ev.target)) {
        setDrillsMenuOpen(false);
      }
    });

    document.querySelectorAll(".history-tab-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.historyMode = btn.dataset.historyMode || "all";
        syncHistoryTabButtons();
        loadHistory();
      });
    });

    document.querySelectorAll(".preset-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll(".preset-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        cubeView.setPreset(btn.dataset.preset);
      });
    });

    document.querySelectorAll(".side-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll(".side-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.viewSide = btn.dataset.side;
        renderCubeAndTimeline();
      });
    });

    document.querySelectorAll(".hl-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.eoHighlightAxis = btn.dataset.axis || "";
        syncHighlightButtons();
        renderCubeAndTimeline();
        renderSummaryAndDiagnostics();
      });
    });

    els.timerToggle.addEventListener("click", toggleTimer);
    els.timerReset.addEventListener("click", resetTimer);
    [els.timerMinutes, els.timerSeconds].forEach((input) => {
      if (!input) return;
      input.addEventListener("change", commitTimerDurationInputs);
      input.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter") {
          commitTimerDurationInputs();
          input.blur();
        }
      });
    });
    els.newScrambleBtn.addEventListener("click", () => {
      const target = state.mode === "history" ? "workbench" : state.mode;
      switchMode(target, false);
      loadScrambleForMode(target);
    });
    els.saveSessionBtn.addEventListener("click", saveCurrentSession);
    els.submitSolutionBtn.addEventListener("click", submitSolution);
    if (els.htrRecogForm) {
      els.htrRecogForm.addEventListener("submit", (ev) => {
        ev.preventDefault();
        submitHtrRecognition();
      });
    }
    [els.htrRecogCorner, els.htrRecogQt, els.htrRecogEdges].forEach((sel) => {
      if (!sel) return;
      sel.addEventListener("change", () => {
        updateHtrRecogPreview();
        setError("");
      });
    });
    els.submissionNextBtn.addEventListener("click", () => {
      loadScrambleForMode(state.mode === "history" ? "workbench" : state.mode);
    });
    els.submissionDismissBtn.addEventListener("click", clearSubmissionResult);
    els.refreshHistoryBtn.addEventListener("click", loadHistory);

    if (IS_STATIC) {
      if (els.staticStoragePanel) {
        els.staticStoragePanel.classList.remove("hidden");
        els.staticExportBtn.addEventListener("click", () => {
          const json = window.FMCStaticAPI.exportData();
          const blob = new Blob([json], { type: "application/json" });
          const url = URL.createObjectURL(blob);
          const a = document.createElement("a");
          a.href = url;
          a.download = `fmc-coach-sessions-${new Date().toISOString().slice(0, 10)}.json`;
          a.click();
          URL.revokeObjectURL(url);
          showToast("Sessions exported");
        });
        els.staticImportBtn.addEventListener("click", () => els.staticImportFile.click());
        els.staticImportFile.addEventListener("change", async () => {
          const file = els.staticImportFile.files?.[0];
          els.staticImportFile.value = "";
          if (!file) return;
          try {
            const text = await file.text();
            const res = window.FMCStaticAPI.importData(text);
            await loadHistory();
            showToast(`Imported ${res.imported_sessions} sessions`);
          } catch (err) {
            showToast(`Import failed: ${err.message}`);
          }
        });
        els.staticResetBtn.addEventListener("click", async () => {
          if (!window.confirm("Reset all FMC Coach sessions stored in this browser?")) return;
          window.FMCStaticAPI.resetData();
          await loadHistory();
          showToast("Browser sessions reset");
        });
      }

      if (els.staticEngineBanner && els.staticEngineBannerText) {
        window.FMCStaticAPI.onStatus(({ state: s, message }) => {
          if (s === "ready") {
            els.staticEngineBanner.classList.add("hidden");
            els.staticEngineBanner.classList.remove("error");
            els.staticWorkerCancelBtn?.classList.add("hidden");
          } else if (s === "error") {
            els.staticEngineBannerText.textContent = message || "Failed to load Python engine.";
            els.staticEngineBanner.classList.add("error");
            els.staticEngineBanner.classList.remove("hidden");
            els.staticWorkerCancelBtn?.classList.remove("hidden");
          } else if (s === "loading") {
            els.staticEngineBannerText.textContent = message || "Loading Python solver engine (Pyodide)…";
            els.staticEngineBanner.classList.remove("error");
            els.staticEngineBanner.classList.remove("hidden");
            els.staticWorkerCancelBtn?.classList.add("hidden");
          }
        });
        if (els.staticWorkerCancelBtn) {
          els.staticWorkerCancelBtn.textContent = "Retry Engine";
          els.staticWorkerCancelBtn.addEventListener("click", () => {
            window.FMCStaticAPI.restartWorker();
          });
        }
        window.FMCStaticAPI.init();
      }
    }

    els.scrambleInput.addEventListener("input", () => {
      state.foundEos = [];
      state.htrReductionRevealed = false;
      state.htrRecogRevealed = false;
      state.htrRecogLastResult = null;
      state.drFinishRevealed = false;
      state.sliceInsertionRevealed = false;
      clearSubmissionResult();
      resizeScrambleInput();
      renderEoHunt();
      syncHtrRecognitionLayout();
      scheduleAnalyze();
    });
    els.scrambleInput.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter") {
        ev.preventDefault();
        runAnalyze(true);
      }
    });
    window.addEventListener("resize", resizeScrambleInput);
    els.nissInput.addEventListener("input", scheduleAnalyze);
    els.nissInput.addEventListener("keydown", (ev) => {
      if (state.mode === "eo" && ev.key === "Enter" && (ev.metaKey || ev.ctrlKey)) {
        ev.preventDefault();
        logCurrentEo();
      }
    });
    els.logEoBtn.addEventListener("click", logCurrentEo);
    els.clearFoundEosBtn.addEventListener("click", () => {
      state.foundEos = [];
      renderDrillBanner();
      renderEoHunt();
    });
    els.clearNissBtn.addEventListener("click", () => {
      els.nissInput.value = "";
      runAnalyze(true);
    });

    els.copyScrambleBtn.addEventListener("click", async () => {
      if (!els.scrambleInput.value) return;
      await navigator.clipboard?.writeText(els.scrambleInput.value);
      showToast("Scramble copied");
    });

    els.copyLinearBtn.addEventListener("click", async () => {
      const text = state.analysis?.solution?.linear_moves || "";
      if (!text) return;
      await navigator.clipboard?.writeText(text);
      showToast("Linear solution copied");
    });

    els.resetSkeletonBtn.addEventListener("click", () => {
      if (!state.drill?.skeleton) return;
      els.nissInput.value = state.drill.skeleton;
      runAnalyze(true);
    });

    els.revealSliceInsertionBtn.addEventListener("click", () => {
      state.sliceInsertionRevealed = !state.sliceInsertionRevealed;
      renderSummaryAndDiagnostics();
    });

    els.revealDrFinishBtn.addEventListener("click", () => {
      state.drFinishRevealed = !state.drFinishRevealed;
      renderSummaryAndDiagnostics();
    });

    els.revealHtrReductionBtn.addEventListener("click", () => {
      state.htrReductionRevealed = !state.htrReductionRevealed;
      renderSummaryAndDiagnostics();
    });

    els.revealHtrBtn.addEventListener("click", () => {
      state.htrRevealed = !state.htrRevealed;
      renderSummaryAndDiagnostics();
    });

    els.stepFirst.addEventListener("click", () => {
      stopPlayback();
      state.stepIndex = 0;
      renderCubeAndTimeline();
    });
    els.stepPrev.addEventListener("click", () => {
      stopPlayback();
      state.stepIndex = Math.max(0, state.stepIndex - 1);
      renderCubeAndTimeline();
    });
    els.stepPlay.addEventListener("click", togglePlayback);
    els.stepNext.addEventListener("click", () => {
      stopPlayback();
      const maxIdx = Math.max(0, (state.analysis?.trace?.length || 1) - 1);
      state.stepIndex = Math.min(maxIdx, state.stepIndex + 1);
      renderCubeAndTimeline();
    });
    els.stepLast.addEventListener("click", () => {
      stopPlayback();
      state.stepIndex = Math.max(0, (state.analysis?.trace?.length || 1) - 1);
      renderCubeAndTimeline();
    });
    els.stepSlider.addEventListener("input", () => {
      stopPlayback();
      state.stepIndex = Number(els.stepSlider.value);
      renderCubeAndTimeline();
    });

    document.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape" && els.drillsMenu && !els.drillsMenu.classList.contains("hidden")) {
        setDrillsMenuOpen(false);
        els.drillsMenuBtn?.focus();
        return;
      }
      const tag = document.activeElement?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || state.mode === "history" || state.mode === "review") return;
      if (ev.key === "ArrowLeft") {
        ev.preventDefault();
        stopPlayback();
        state.stepIndex = Math.max(0, state.stepIndex - 1);
        renderCubeAndTimeline();
      } else if (ev.key === "ArrowRight") {
        ev.preventDefault();
        stopPlayback();
        const maxIdx = Math.max(0, (state.analysis?.trace?.length || 1) - 1);
        state.stepIndex = Math.min(maxIdx, state.stepIndex + 1);
        renderCubeAndTimeline();
      } else if (ev.key === " ") {
        ev.preventDefault();
        togglePlayback();
      }
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    initElements();
    cubeView = new window.Cube3DView($("cube-stage"), $("cube-net"));
    reviewCubeView = new window.Cube3DView($("review-cube-stage"), null);
    bindEvents();
    applyDurationForMode("workbench");
    loadScrambleForMode("workbench");
  });
})();
