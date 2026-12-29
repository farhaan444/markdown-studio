"""Starts the converter and opens the page: python -m app"""
import os
import socket
import subprocess
import sys
import tempfile
import webbrowser
from pathlib import Path

import uvicorn

from app.server import create_app

FIRST_PORT = 8765


def free_socket(first: int, tries: int = 50) -> socket.socket:
    """A socket already bound to the first free port, so nothing can take it before the server does."""
    for port in range(first, first + tries):
        candidate = socket.socket()
        if sys.platform == "win32":
            # otherwise Windows can let two programs share one port
            candidate.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            candidate.bind(("127.0.0.1", port))
        except OSError:
            candidate.close()
            continue
        return candidate
    raise SystemExit(f"No free port between {first} and {first + tries - 1}.")


def find_chrome(env) -> str | None:
    for variable in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        if env.get(variable):
            path = Path(env[variable]) / "Google" / "Chrome" / "Application" / "chrome.exe"
            if path.exists():
                return str(path)
    return None


def open_page(url: str) -> None:
    chrome = find_chrome(os.environ)
    if chrome:
        subprocess.Popen([chrome, url])
    else:
        webbrowser.open(url)


class Server(uvicorn.Server):
    def __init__(self, config: uvicorn.Config, url: str):
        super().__init__(config)
        self.url = url

    async def startup(self, sockets=None):
        await super().startup(sockets=sockets)
        if self.started:
            print(f"\nMarkdown Studio is running at {self.url}\nKeep this window open. Close it to stop.\n", flush=True)
            if not os.environ.get("MARKDOWN_STUDIO_NO_BROWSER"):
                open_page(self.url)


def main() -> None:
    sock = free_socket(FIRST_PORT)
    port = sock.getsockname()[1]
    # one folder per port, so a second copy never clears the first one's files
    workdir = Path(tempfile.gettempdir()) / f"markdown-studio-{port}"
    config = uvicorn.Config(create_app(workdir), log_level="warning")
    Server(config, f"http://127.0.0.1:{port}/").run(sockets=[sock])


if __name__ == "__main__":
    main()
