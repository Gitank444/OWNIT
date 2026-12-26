"""Run OwnIt: python -m ownit"""

from __future__ import annotations

import argparse
import socket
import sys
import threading
import webbrowser

import uvicorn

from ownit.api.app import create_app
from ownit.config import load_settings


def port_is_free(host: str, port: int) -> bool:
    with socket.socket() as probe:
        return probe.connect_ex((host, port)) != 0


def main() -> None:
    parser = argparse.ArgumentParser(prog="ownit")
    parser.add_argument("--no-browser", action="store_true", help="do not open a browser tab")
    args = parser.parse_args()
    settings = load_settings()
    if settings.public:
        if not settings.public_hosts:
            sys.exit("The public website needs its address: set OWNIT_HOSTS, for example ownit.example.com.")
        print(f"OwnIt is running as a public website for {', '.join(settings.public_hosts)}", flush=True)
        uvicorn.run(create_app(settings), host=settings.host, port=settings.port, log_level="warning",
                    server_header=False, limit_concurrency=200)
        return
    url = f"http://{settings.host}:{settings.port}"
    if not port_is_free(settings.host, settings.port):
        sys.exit(f"Port {settings.port} is already in use. If OwnIt is already running, open {url}.\n"
                 "Otherwise choose another port: set OWNIT_PORT=8400 and start again.")
    if not args.no_browser:
        threading.Timer(1.5, webbrowser.open, args=(url,)).start()
    print(f"OwnIt is running at {url}  (press Ctrl+C to stop)")
    uvicorn.run(create_app(settings), host=settings.host, port=settings.port, log_level="warning")


if __name__ == "__main__":
    main()
