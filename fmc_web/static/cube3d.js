/* Offline CSS 3D Rubik's Cube + 2D unfolded net driven by 54-char URFDLB facelets. */
(function () {
  "use strict";

  const FACE_COLORS = {
    U: "#f8fafc",
    R: "#ef4444",
    F: "#22c55e",
    D: "#facc15",
    L: "#f97316",
    B: "#3b82f6",
  };

  // Kociemba URFDLB order: U:0..8, R:9..17, F:18..26, D:27..35, L:36..44, B:45..53.
  const FACE_DEFS = [
    { key: "F", offset: 18, transform: "translateZ(108px)" },
    { key: "R", offset: 9, transform: "rotateY(90deg) translateZ(108px)" },
    { key: "L", offset: 36, transform: "rotateY(-90deg) translateZ(108px)" },
    { key: "B", offset: 45, transform: "rotateY(180deg) translateZ(108px)" },
    { key: "U", offset: 0, transform: "rotateX(90deg) translateZ(108px)" },
    { key: "D", offset: 27, transform: "rotateX(-90deg) translateZ(108px)" },
  ];

  const NET_LAYOUT = [
    { key: "U", offset: 0, col: 2, row: 1 },
    { key: "L", offset: 36, col: 1, row: 2 },
    { key: "F", offset: 18, col: 2, row: 2 },
    { key: "R", offset: 9, col: 3, row: 2 },
    { key: "B", offset: 45, col: 4, row: 2 },
    { key: "D", offset: 27, col: 2, row: 3 },
  ];

  const PRESETS = {
    ufr: { rotX: -26, rotY: -34 },
    ufl: { rotX: -26, rotY: 34 },
    ubl: { rotX: -26, rotY: 146 },
    dfr: { rotX: 26, rotY: -34 },
    top: { rotX: -88, rotY: 0 },
  };

  class Cube3DView {
    constructor(stageEl, netEl) {
      this.stageEl = stageEl;
      this.netEl = netEl;
      this.rotX = PRESETS.ufr.rotX;
      this.rotY = PRESETS.ufr.rotY;
      this.dragging = false;
      this.lastX = 0;
      this.lastY = 0;
      this.stickers3d = new Array(54);
      this.stickersNet = new Array(54);
      this._build3D();
      this._buildNet();
      this._bindOrbit();
      this._applyTransform();
    }

    _build3D() {
      this.stageEl.innerHTML = "";
      const scene = document.createElement("div");
      scene.className = "cube-scene";

      const cube = document.createElement("div");
      cube.className = "cube-3d";
      this.cubeEl = cube;

      for (const face of FACE_DEFS) {
        const faceEl = document.createElement("div");
        faceEl.className = `cube-face cube-face-${face.key}`;
        faceEl.style.transform = face.transform;
        for (let i = 0; i < 9; i++) {
          const idx = face.offset + i;
          const sticker = document.createElement("div");
          sticker.className = "cube-sticker";
          sticker.dataset.index = String(idx);
          if (i === 4) {
            const label = document.createElement("span");
            label.className = "face-center-label";
            label.textContent = face.key;
            sticker.appendChild(label);
          }
          faceEl.appendChild(sticker);
          this.stickers3d[idx] = sticker;
        }
        cube.appendChild(faceEl);
      }

      scene.appendChild(cube);
      this.stageEl.appendChild(scene);
    }

    _buildNet() {
      if (!this.netEl) return;
      this.netEl.innerHTML = "";
      for (const face of NET_LAYOUT) {
        const faceEl = document.createElement("div");
        faceEl.className = "net-face";
        faceEl.style.gridColumn = String(face.col);
        faceEl.style.gridRow = String(face.row);
        for (let i = 0; i < 9; i++) {
          const idx = face.offset + i;
          const sticker = document.createElement("div");
          sticker.className = "net-sticker";
          sticker.dataset.index = String(idx);
          faceEl.appendChild(sticker);
          this.stickersNet[idx] = sticker;
        }
        this.netEl.appendChild(faceEl);
      }
    }

    _bindOrbit() {
      this.stageEl.addEventListener("pointerdown", (ev) => {
        if (ev.button !== 0) return;
        this.dragging = true;
        this.lastX = ev.clientX;
        this.lastY = ev.clientY;
        this.stageEl.classList.add("dragging");
        if (this.stageEl.setPointerCapture) {
          this.stageEl.setPointerCapture(ev.pointerId);
        }
      });

      this.stageEl.addEventListener("pointermove", (ev) => {
        if (!this.dragging) return;
        const dx = ev.clientX - this.lastX;
        const dy = ev.clientY - this.lastY;
        this.lastX = ev.clientX;
        this.lastY = ev.clientY;
        this.rotY += dx * 0.55;
        this.rotX -= dy * 0.55;
        this.rotX = Math.max(-90, Math.min(90, this.rotX));
        this._applyTransform();
      });

      const stopDrag = (ev) => {
        if (!this.dragging) return;
        this.dragging = false;
        this.stageEl.classList.remove("dragging");
        if (this.stageEl.releasePointerCapture && ev.pointerId !== undefined) {
          try {
            this.stageEl.releasePointerCapture(ev.pointerId);
          } catch (_) {
            // Pointer already released.
          }
        }
      };

      this.stageEl.addEventListener("pointerup", stopDrag);
      this.stageEl.addEventListener("pointercancel", stopDrag);
    }

    _applyTransform() {
      this.cubeEl.style.transform = `rotateX(${this.rotX.toFixed(1)}deg) rotateY(${this.rotY.toFixed(1)}deg)`;
    }

    setPreset(name) {
      const preset = PRESETS[name];
      if (!preset) return;
      this.rotX = preset.rotX;
      this.rotY = preset.rotY;
      this.cubeEl.classList.add("snap-animate");
      this._applyTransform();
      window.setTimeout(() => this.cubeEl.classList.remove("snap-animate"), 260);
    }

    setFacelets(facelets54, highlightedIndices) {
      if (!facelets54 || facelets54.length !== 54) return;
      const highlightSet = new Set(highlightedIndices || []);
      for (let i = 0; i < 54; i++) {
        const color = FACE_COLORS[facelets54[i]] || "#64748b";
        const isHighlighted = highlightSet.has(i);
        const s3d = this.stickers3d[i];
        if (s3d) {
          s3d.style.backgroundColor = color;
          s3d.classList.toggle("sticker-highlight", isHighlighted);
        }
        const sNet = this.stickersNet[i];
        if (sNet) {
          sNet.style.backgroundColor = color;
          sNet.classList.toggle("sticker-highlight", isHighlighted);
        }
      }
    }
  }

  window.Cube3DView = Cube3DView;
})();
