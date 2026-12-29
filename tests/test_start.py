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


def test_says_which_browser_it_is_opening_and_that_it_opened(monkeypatch, capsys):
    monkeypatch.setattr(start.subprocess, "Popen", lambda args: None)
    monkeypatch.setattr(start, "find_chrome", lambda env: "chrome.exe")
    start.announce("http://127.0.0.1:1/", open_browser=True)
    out = capsys.readouterr().out
    assert out.index("Ready. Opening Chrome...") < out.index("Chrome has been opened.")
    assert "http://127.0.0.1:1/" in out
    assert "Keep this window open" in out and "close this window to stop" in out.lower()


def test_says_what_to_do_when_no_browser_opens(monkeypatch, capsys):
    monkeypatch.setattr(start, "find_chrome", lambda env: None)
    monkeypatch.setattr(start.webbrowser, "open", lambda url: False)
    start.announce("http://127.0.0.1:2/", open_browser=True)
    assert "could not open a browser. Type this address into Chrome: http://127.0.0.1:2/" in capsys.readouterr().out


def test_stopping_with_ctrl_c_is_not_an_error(monkeypatch, capsys, tmp_path):
    def interrupted(self, sockets=None):
        raise KeyboardInterrupt

    monkeypatch.setattr(start.Server, "run", interrupted)
    monkeypatch.setattr(start.tempfile, "gettempdir", lambda: str(tmp_path))
    start.main()
    assert "Markdown Studio has stopped." in capsys.readouterr().out
