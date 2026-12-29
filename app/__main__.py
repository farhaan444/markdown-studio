"""Starts the converter and opens the page: python -m app"""
import importlib
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import uuid
import webbrowser
from pathlib import Path

import uvicorn

FIRST_PORT = 8765
RUNTIME_HELP = (
    "A Windows component is missing. Install the Microsoft Visual C++ Redistributable from\n"
    "https://aka.ms/vs/17/release/vc_redist.x64.exe and then start Markdown Studio again."
)


def _try_lock(handle) -> bool:
    """A lock the system drops by itself when the program ends, however it ends."""
    try:
        if sys.platform == "win32":
            import msvcrt

            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


def new_workdir(root: Path):
    """This run's own folder, after clearing those left by windows that were closed."""
    root.mkdir(parents=True, exist_ok=True)
    for lock in root.glob("*.lock"):
        with lock.open("r+b") as handle:
            if not _try_lock(handle):
                continue  # another copy is still running
        shutil.rmtree(lock.with_suffix(""), ignore_errors=True)
        lock.unlink(missing_ok=True)
    workdir = root / uuid.uuid4().hex
    handle = workdir.with_suffix(".lock").open("w+b")
    _try_lock(handle)
    return workdir, handle


def check_runtime(load=importlib.import_module) -> None:
    try:
        load("onnxruntime")  # the converter's file-type model; needs Microsoft's runtime on Windows
    except ImportError as error:
        raise SystemExit(f"{RUNTIME_HELP}\n\nDetails: {error}")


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


def open_page(url: str) -> str | None:
    """Opens the page and names the browser used, or None if nothing opened."""
    chrome = find_chrome(os.environ)
    if chrome:
        try:
            subprocess.Popen([chrome, url])
            return "Chrome"
        except OSError:
            pass  # try the default browser instead
    return "Your web browser" if webbrowser.open(url) else None


def announce(url: str, open_browser: bool) -> None:
    """Tells the person, step by step, what is happening in the black window."""
    if open_browser:
        name = "Chrome" if find_chrome(os.environ) else "your web browser"
        print(f"\nReady. Opening {name}...", flush=True)
        opened = open_page(url)
        if opened:
            print(f"{opened} has been opened. You can start converting files.")
            print(f"If you do not see the page, type this address into Chrome: {url}")
        else:
            print(f"Windows could not open a browser. Type this address into Chrome: {url}")
    else:
        print(f"\nReady at {url}")
    print("\nKeep this window open while you use Markdown Studio.\nClose this window to stop it.\n", flush=True)


class Server(uvicorn.Server):
    def __init__(self, config: uvicorn.Config, url: str):
        super().__init__(config)
        self.url = url

    async def startup(self, sockets=None):
        await super().startup(sockets=sockets)
        if self.started:
            announce(self.url, open_browser=not os.environ.get("MARKDOWN_STUDIO_NO_BROWSER"))


def main() -> None:
    print("Loading the converter...", flush=True)
    check_runtime()
    from app.server import create_app  # after the check, because it loads the converter

    sock = free_socket(FIRST_PORT)
    port = sock.getsockname()[1]
    workdir, lock = new_workdir(Path(tempfile.gettempdir()) / "markdown-studio")
    config = uvicorn.Config(create_app(workdir), log_level="warning")
    try:
        Server(config, f"http://127.0.0.1:{port}/").run(sockets=[sock])
    except KeyboardInterrupt:
        pass  # Ctrl+C is a normal way to stop
    finally:
        lock.close()
    print("Markdown Studio has stopped.")


if __name__ == "__main__":
    main()
