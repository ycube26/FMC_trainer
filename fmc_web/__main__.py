"""CLI entrypoint for `python3 -m fmc_web`."""

from __future__ import annotations

import argparse

from .server import run_server


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the local FMC Coach web application.")
    parser.add_argument("--host", default="127.0.0.1", help="Bind address (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765, help="Port to listen on (default: 8765)")
    parser.add_argument("--open", action="store_true", help="Open the app in your default browser")
    parser.add_argument("--db", default=None, help="Optional custom SQLite database path")
    args = parser.parse_args()
    run_server(host=args.host, port=args.port, open_browser=args.open, db_path=args.db)


if __name__ == "__main__":
    main()
