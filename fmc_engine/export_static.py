"""Export a static GitHub Pages bundle of FMC Coach powered by Pyodide."""

from __future__ import annotations

import shutil
import zipfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

_STATIC_ASSETS = ("styles.css", "cube3d.js", "static_api.js", "fmc_worker.js", "app.js")


def export_static_site(
    output_dir: Path | str | None = None,
    project_root: Path = PROJECT_ROOT,
) -> dict:
    """Build a static Pyodide-backed bundle suitable for GitHub Pages (``dist/``)."""
    root = Path(project_root).resolve()
    out = Path(output_dir).resolve() if output_dir is not None else (root / "dist")
    engine_src = root / "fmc_engine"
    static_src = root / "fmc_web" / "static"

    if out.exists():
        shutil.rmtree(out)
    (out / "static").mkdir(parents=True, exist_ok=True)

    # Package fmc_engine/*.py deterministically for Pyodide unpackArchive.
    zip_path = out / "static" / "fmc_engine.zip"
    py_files = sorted(p for p in engine_src.glob("*.py") if p.is_file())
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for py_file in py_files:
            arcname = f"fmc_engine/{py_file.name}"
            info = zipfile.ZipInfo(arcname, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            zf.writestr(info, py_file.read_bytes())

    # Copy frontend assets.
    for filename in _STATIC_ASSETS:
        shutil.copy2(static_src / filename, out / "static" / filename)

    # Rewrite index.html to use subpath-safe relative URLs and enable static mode.
    html = (static_src / "index.html").read_text(encoding="utf-8")
    html = html.replace('href="/static/styles.css"', 'href="static/styles.css"')
    html = html.replace('id="home-link" class="home-link hidden"', 'id="home-link" class="home-link"')
    html = html.replace(
        '<script src="/static/cube3d.js"></script>',
        '<script>window.FMC_STATIC_MODE = true;</script>\n'
        '  <script src="static/cube3d.js"></script>\n'
        '  <script src="static/static_api.js"></script>',
    )
    html = html.replace('<script src="/static/app.js"></script>', '<script src="static/app.js"></script>')
    (out / "index.html").write_text(html, encoding="utf-8")

    # Skip Jekyll processing on GitHub Pages.
    (out / ".nojekyll").write_text("", encoding="utf-8")

    total_bytes = sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
    return {
        "output_dir": str(out),
        "engine_files": len(py_files),
        "zip_bytes": zip_path.stat().st_size,
        "total_bytes": total_bytes,
    }
