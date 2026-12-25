"""Run OwnIt: python -m ownit"""

from __future__ import annotations

import argparse
import threading
import webbrowser

import uvicorn

from ownit.api.app import create_app
from ownit.config import load_settings


def main() -> None:
    parser = argparse.ArgumentParser(prog="ownit")
    parser.add_argument("--no-browser", action="store_true", help="do not open a browser tab")
    args = parser.parse_args()
    settings = load_settings()
    url = f"http://{settings.host}:{settings.port}"
    if not args.no_browser:
        threading.Timer(1.5, webbrowser.open, args=(url,)).start()
    print(f"OwnIt is running at {url}  (press Ctrl+C to stop)")
    uvicorn.run(create_app(settings), host=settings.host, port=settings.port, log_level="warning")


if __name__ == "__main__":
    main()
