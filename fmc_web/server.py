"""Zero-dependency local HTTP & JSON API server for FMC Coach."""

from __future__ import annotations

import json
import re
import time
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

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

from .storage import SessionStore

STATIC_DIR = (Path(__file__).resolve().parent / "static").resolve()
MAX_BODY_BYTES = 65536
APP_VERSION = "0.3.0"

_MIME_TYPES: dict[str, str] = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
}

_SESSION_ID_RE = re.compile(r"^/api/sessions/(\d+)$")
_SESSION_REVIEW_RE = re.compile(r"^/api/sessions/(\d+)/review$")


class _PayloadTooLargeError(Exception):
    pass


class FMCWebServer(ThreadingHTTPServer):
    """Threaded HTTP server carrying the SQLite SessionStore."""

    allow_reuse_address = True

    def __init__(
        self,
        server_address: tuple[str, int],
        handler_class: type[BaseHTTPRequestHandler],
        store: SessionStore,
        quiet: bool = False,
    ) -> None:
        self.store = store
        self.quiet = quiet
        super().__init__(server_address, handler_class)


class FMCRequestHandler(BaseHTTPRequestHandler):
    """HTTP handler serving static assets and the FMC Coach JSON API."""

    server: FMCWebServer

    def log_message(self, format: str, *args) -> None:
        if not self.server.quiet:
            super().log_message(format, *args)

    def _send_security_headers(self, no_store: bool = False) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        if no_store:
            self.send_header("Cache-Control", "no-store")

    def _send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._send_security_headers(no_store=True)
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, path: Path) -> None:
        resolved = path.resolve()
        if not resolved.is_relative_to(STATIC_DIR):
            self._send_json(HTTPStatus.FORBIDDEN, {"error": "Forbidden"})
            return
        if not resolved.is_file():
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
            return
        content_type = _MIME_TYPES.get(resolved.suffix.lower(), "application/octet-stream")
        data = resolved.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self._send_security_headers(no_store=False)
        self.end_headers()
        self.wfile.write(data)

    def _read_json_body(self) -> dict:
        raw_len = self.headers.get("Content-Length", "0")
        try:
            length = int(raw_len)
        except ValueError as exc:
            raise ValueError("Invalid Content-Length header.") from exc
        if length < 0:
            raise ValueError("Negative Content-Length header.")
        if length > MAX_BODY_BYTES:
            raise _PayloadTooLargeError(f"Request body exceeds {MAX_BODY_BYTES} bytes.")
        raw = self.rfile.read(length) if length > 0 else b"{}"
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("JSON request body must be an object.")
        return data

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path)

        if path == "/" or path == "/index.html":
            self._send_file(STATIC_DIR / "index.html")
            return

        if path.startswith("/static/"):
            rel = path[len("/static/") :]
            if not rel:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
                return
            self._send_file(STATIC_DIR / rel)
            return

        if path == "/api/health":
            self._send_json(HTTPStatus.OK, {"status": "ok", "version": APP_VERSION})
            return

        if path == "/api/sessions":
            qs = parse_qs(parsed.query)
            limit = 50
            if "limit" in qs:
                try:
                    limit = int(qs["limit"][0])
                except ValueError:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid limit parameter."})
                    return
            mode = qs["mode"][0] if "mode" in qs else None
            try:
                payload = self.server.store.list_sessions(limit=limit, mode=mode)
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return
            self._send_json(HTTPStatus.OK, payload)
            return

        review_match = _SESSION_REVIEW_RE.match(path)
        if review_match:
            session_id = int(review_match.group(1))
            session = self.server.store.get_session(session_id)
            if session is None:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Session not found"})
                return
            try:
                review = review_solve(session["scramble"], session["niss"])
            except (MoveParseError, NissParseError, ValueError) as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return
            except Exception:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "Internal server error"})
                return
            self._send_json(HTTPStatus.OK, {"session": session, "review": review})
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

    def do_POST(self) -> None:
        path = unquote(urlparse(self.path).path)
        try:
            body = self._read_json_body()
        except _PayloadTooLargeError as exc:
            self._send_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": str(exc)})
            return
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            return

        try:
            if path == "/api/analyze":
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
                self._send_json(HTTPStatus.OK, result)
                return

            if path == "/api/insertions":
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
                self._send_json(HTTPStatus.OK, result)
                return

            if path == "/api/fmcbot":
                scramble = body.get("scramble", "")
                if not isinstance(scramble, str):
                    raise ValueError("'scramble' must be a string.")
                if not scramble.strip():
                    raise ValueError("'scramble' cannot be empty.")
                t0 = time.perf_counter()
                result = solve_fmcbot(scramble)
                result["scramble"] = scramble.strip()
                result["solve_seconds"] = round(time.perf_counter() - t0, 2)
                self._send_json(HTTPStatus.OK, result)
                return

            if path == "/api/scramble":
                mode = str(body.get("mode", "wca")).strip().lower()
                seed = body.get("seed", None)
                if seed is not None:
                    seed = int(seed)
                drill: dict | None = None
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
                        f"Invalid scramble mode {mode!r}. Expected 'wca', 'eo', 'dr', 'dr_finish', 'leave_slice', 'double_slice', 'htr_reduction', 'htr_recognition', or 'htr'."
                    )
                analysis = analyze_position(
                    scramble,
                    niss_text=initial_niss,
                    include_eo_suggestions=mode in ("wca", "eo"),
                    include_htr_finish=True,
                    include_trace=True,
                )
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "mode": mode,
                        "drill": drill,
                        "scramble": scramble,
                        "analysis": analysis,
                    },
                )
                return

            if path == "/api/sessions":
                scramble = body.get("scramble", "")
                niss = body.get("niss", "")
                mode = str(body.get("mode", "workbench"))
                elapsed_seconds = int(body.get("elapsed_seconds", 0))
                raw_remaining = body.get("remaining_seconds", None)
                if raw_remaining is None:
                    remaining_seconds = None
                elif isinstance(raw_remaining, bool):
                    raise ValueError("'remaining_seconds' must be an integer.")
                else:
                    remaining_seconds = int(raw_remaining)
                comment = body.get("comment", "")
                if not isinstance(scramble, str) or not isinstance(niss, str):
                    raise ValueError("'scramble' and 'niss' must be strings.")
                if not isinstance(comment, str):
                    raise ValueError("'comment' must be a string.")
                analysis = analyze_position(
                    scramble,
                    niss_text=niss,
                    include_eo_suggestions=False,
                    include_htr_finish=False,
                    include_trace=False,
                )
                record = self.server.store.add_session(
                    mode=mode,
                    scramble=scramble,
                    niss=niss,
                    analysis=analysis,
                    elapsed_seconds=elapsed_seconds,
                    remaining_seconds=remaining_seconds,
                    comment=comment,
                )
                self._send_json(HTTPStatus.CREATED, record)
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
        except (MoveParseError, NissParseError, ValueError, TypeError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        except Exception:
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "Internal server error"})

    def do_PATCH(self) -> None:
        path = unquote(urlparse(self.path).path)
        match = _SESSION_ID_RE.match(path)
        if not match:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
            return
        try:
            body = self._read_json_body()
        except _PayloadTooLargeError as exc:
            self._send_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": str(exc)})
            return
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            return

        session_id = int(match.group(1))
        if "scramble" in body or "niss" in body:
            scramble = body.get("scramble")
            niss = body.get("niss")
            if not isinstance(scramble, str) or not isinstance(niss, str):
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"error": "'scramble' and 'niss' must be strings."},
                )
                return
            comment = body.get("comment", None)
            if comment is not None and not isinstance(comment, str):
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "'comment' must be a string."})
                return
            try:
                elapsed_seconds = int(body.get("elapsed_seconds", 0))
                raw_remaining = body.get("remaining_seconds", None)
                if raw_remaining is None:
                    remaining_seconds = None
                elif isinstance(raw_remaining, bool):
                    raise ValueError("'remaining_seconds' must be an integer.")
                else:
                    remaining_seconds = int(raw_remaining)
                analysis = analyze_position(
                    scramble,
                    niss_text=niss,
                    include_eo_suggestions=False,
                    include_htr_finish=False,
                    include_trace=False,
                )
                updated = self.server.store.update_session(
                    session_id,
                    scramble=scramble,
                    niss=niss,
                    analysis=analysis,
                    elapsed_seconds=elapsed_seconds,
                    remaining_seconds=remaining_seconds,
                    comment=comment,
                )
            except (MoveParseError, NissParseError, ValueError, TypeError) as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return
            except Exception:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "Internal server error"})
                return
            if updated is None:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Session not found"})
                return
            self._send_json(HTTPStatus.OK, updated)
            return

        if "comment" not in body or not isinstance(body["comment"], str):
            self._send_json(
                HTTPStatus.BAD_REQUEST,
                {"error": "Provide 'comment' or ('scramble' and 'niss') to update."},
            )
            return
        try:
            updated = self.server.store.update_session_comment(session_id, body["comment"])
        except ValueError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            return
        except Exception:
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "Internal server error"})
            return
        if updated is None:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Session not found"})
            return
        self._send_json(HTTPStatus.OK, updated)

    def do_DELETE(self) -> None:
        path = unquote(urlparse(self.path).path)
        match = _SESSION_ID_RE.match(path)
        if not match:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
            return
        session_id = int(match.group(1))
        deleted = self.server.store.delete_session(session_id)
        if not deleted:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Session not found"})
            return
        self._send_json(HTTPStatus.OK, {"deleted": True, "id": session_id})


def create_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    db_path: Path | str | None = None,
    quiet: bool = False,
) -> FMCWebServer:
    """Create a configured FMCWebServer bound to ``(host, port)``."""
    store = SessionStore(db_path=db_path)
    return FMCWebServer((host, port), FMCRequestHandler, store=store, quiet=quiet)


def run_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    open_browser: bool = False,
    db_path: Path | str | None = None,
) -> None:
    """Start the local FMC Coach web server and block until interrupted."""
    server = create_server(host=host, port=port, db_path=db_path, quiet=False)
    actual_host, actual_port = server.server_address[:2]
    url = f"http://{actual_host}:{actual_port}/"
    print(f"FMC Coach web app running at {url}")
    print("Press Ctrl+C to stop.")
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping FMC Coach web server.")
    finally:
        server.server_close()
