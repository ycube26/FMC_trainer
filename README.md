# FMC Coach — Fewest Moves Challenge Training

[![Website](https://img.shields.io/badge/Website-FMC%20Coach-brightgreen.svg)](https://ycube26.github.io/FMC_trainer/)
[![Homepage](https://img.shields.io/badge/Homepage-YC's%20Cubing%20Tools-teal.svg)](https://ycube26.github.io/)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
[![Dependencies: Zero](https://img.shields.io/badge/Dependencies-Zero%20(stdlib%20only)-blueviolet.svg)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Deploy Pages](https://github.com/ycube26/FMC_trainer/actions/workflows/deploy-pages.yml/badge.svg)](https://github.com/ycube26/FMC_trainer/actions/workflows/deploy-pages.yml)

FMC (Fewest Moves Challenge) is an official WCA event where participants have 60 minutes to solve a Rubik's Cube in as few moves as possible in Half Turn Metric (HTM).

FMC Coach provides a zero-dependency Python engine (`fmc_engine`), an offline-first local web workbench with an interactive 3D cube visualizer (`fmc_web`), and a CLI (`fmc_coach.py`).

## Quick Start

Requires Python 3.10+ with no external runtime packages.

### Launch the 3D Web Workbench

```bash
python3 fmc_coach.py --web
```

Or run the web module directly:

```bash
python3 -m fmc_web --open
```

The server binds to `http://127.0.0.1:8765/` by default and stores saved attempts locally in `~/.fmc_coach/sessions.db`. Useful flags: `--host`, `--port`, `--no-open` (on `fmc_coach.py`), and `--db` (on `python3 -m fmc_web`).

### CLI Practice & Analysis

```bash
python3 fmc_coach.py --eo-practice
python3 fmc_coach.py --dr-practice
python3 fmc_coach.py --dr-finish-drill
python3 fmc_coach.py --htr-drill
python3 fmc_coach.py --htr-practice
python3 fmc_coach.py --leave-slice-drill
python3 fmc_coach.py --double-slice-drill
python3 fmc_coach.py --practice --time 30
python3 fmc_coach.py --techniques all
python3 fmc_coach.py --technique-info "NISS (Normal-Inverse Scramble Switch)"
python3 fmc_coach.py --analyze "R' U' F R2 U2 R2 F2 D2 L2 D B2 D' R' D F' U' L' B2 D F D2 L' U2 R' U' F" "(B' U2 R' F)"
```

### Static Web Export & GitHub Pages

FMC Coach can also export a static browser build (`dist/`) that runs the unmodified `fmc_engine` inside a **Pyodide Web Worker** with sessions stored locally in browser `localStorage` (plus JSON Export/Import/Reset on the History tab):

```bash
python3 fmc_coach.py --export-static dist
python3 -m http.server -d dist 8000   # Local preview
```

A GitHub Actions workflow at `.github/workflows/deploy-pages.yml` automatically runs the test suite, builds `dist/`, and deploys to GitHub Pages (`https://ycube26.github.io/FMC_trainer/`) on every push to `main`.

### Run Tests

```bash
python3 -m unittest discover -s tests -v
```

## Project Layout

```text
FMC_coach/
├── fmc_coach.py      # CLI entrypoint (drills, analysis, --web launcher, resource opener)
├── fmc_engine/       # Core cubie cube, move algebra, NISS parser, EO/DR/HTR predicates & solvers
├── fmc_web/          # Stdlib HTTP/JSON API server, SQLite session store, offline 3D UI
├── tests/            # Automated unittest suite for engine and web API
├── .github/workflows/# GitHub Pages CI build & deploy workflow
├── LICENSE           # MIT License
└── pyproject.toml    # Package metadata and optional dev dependencies
```

## Learning Resources

Local personal study PDFs can be placed in a gitignored `doc/` directory (not redistributed in this repository).

Online references:

- [Hitchhiker's Guide to FMC](https://docs.google.com/document/d/16nu10y1JkUmVDC11c1h_ULzAl4Vze7zR/edit?tab=t.0#heading=h.jr3jiry9pomo)
- [Hitchhiker's Guide to HTR](https://docs.google.com/document/d/1_NMlyPh2Ifd1E0ivos-15Sp-by-KPxoOsj9JD4pJuHI/edit?tab=t.0#heading=h.3km7zdqm21jw)
- [Speedsolving.com FMC Thread](https://www.speedsolving.com/threads/the-fmc-thread.13599/)
- [FMC Weekly](https://www.fewest-moves.info/)
- [WCA FMC Regulations](https://www.worldcubeassociation.org/regulations/#article-E-fewest-moves)

## License

Released under the [MIT License](LICENSE).
