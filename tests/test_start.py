import socket

from app import __main__ as start


def test_takes_the_first_free_port():
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        taken.listen()
        busy = taken.getsockname()[1]
        with start.free_socket(busy) as found:
            assert found.getsockname()[1] > busy
            assert found.getsockname()[0] == "127.0.0.1"


def test_finds_chrome_in_the_usual_windows_places(tmp_path):
    exe = tmp_path / "Google" / "Chrome" / "Application" / "chrome.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"")
    assert start.find_chrome({"LOCALAPPDATA": str(tmp_path)}) == str(exe)
    assert start.find_chrome({"PROGRAMFILES": str(tmp_path / "nowhere")}) is None


def test_opens_chrome_else_the_default_browser(monkeypatch):
    launched, opened = [], []
    monkeypatch.setattr(start.subprocess, "Popen", lambda args: launched.append(args))
    monkeypatch.setattr(start.webbrowser, "open", lambda url: opened.append(url))
    monkeypatch.setattr(start, "find_chrome", lambda env: "chrome.exe")
    start.open_page("http://127.0.0.1:1/")
    monkeypatch.setattr(start, "find_chrome", lambda env: None)
    start.open_page("http://127.0.0.1:2/")
    assert launched == [["chrome.exe", "http://127.0.0.1:1/"]]
    assert opened == ["http://127.0.0.1:2/"]
