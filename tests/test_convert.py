import socket
import zipfile

import pytest

from app.convert import ConversionFailed, convert
from tests import samples


def failure(path, name=None) -> str:
    with pytest.raises(ConversionFailed) as caught:
        convert(path, name or path.name)
    return caught.value.reason


@pytest.mark.parametrize("name", list(samples.ALL))
def test_converts_each_type(tmp_path, name):
    make, _ = samples.ALL[name]
    assert "4821" in convert(make(tmp_path / name), name)


def test_scanned_pdf_fails(tmp_path):
    path = samples.pdf(tmp_path / "scan.pdf", text=None)
    assert failure(path) == "No text found. It looks like a scan."


def test_empty_result_fails(tmp_path):
    assert failure(samples.html(tmp_path / "blank.html", body="")) == "No text found in this file."


def test_protected_pdf_fails(tmp_path):
    assert failure(samples.protected_pdf(tmp_path / "locked.pdf")) == "This file is password protected."


def test_damaged_file_gives_a_plain_reason(tmp_path):
    path = tmp_path / "broken.pdf"
    path.write_bytes(b"%PDF-1.4\n garbage")
    reason = failure(path)
    assert reason in ("This file could not be read. It may be damaged.", "No text found. It looks like a scan.")


def test_zip_lists_media_by_name(tmp_path):
    pic = samples.png(tmp_path / "p.png").read_bytes()
    song = samples.mp3(tmp_path / "s.mp3").read_bytes()
    path = samples.archive(tmp_path / "mix.zip", {"notes.csv": "a,b\n1,4821\n", "photo.png": pic, "song.mp3": song})
    markdown = convert(path, "mix.zip")
    assert "4821" in markdown
    assert "## File: photo.png\n\n(not converted)" in markdown
    assert "## File: song.mp3\n\n(not converted)" in markdown


def test_zip_of_only_media_fails(tmp_path):
    pic = samples.png(tmp_path / "p.png").read_bytes()
    path = samples.archive(tmp_path / "pics.zip", {"photo.png": pic})
    assert failure(path) == "Nothing in this ZIP could be converted."


def test_zip_hides_temp_paths(tmp_path):
    make, _ = samples.ALL["bundle.zip"]
    stored = make(tmp_path / "upload")
    markdown = convert(stored, "my bundle.zip")
    assert "my bundle.zip" in markdown
    assert str(tmp_path) not in markdown


def test_zip_bomb_fails(tmp_path):
    path = tmp_path / "bomb.zip"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("big.csv", b"0" * (40 * 1024 * 1024))
    assert failure(path) == "This ZIP is too large to unpack safely."


def test_no_network(tmp_path, monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("tried to use the network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    for name, (make, _) in samples.ALL.items():
        convert(make(tmp_path / name), name)
    page = samples.html(tmp_path / "remote.html", body='<p>x</p><img src="https://example.com/a.png">')
    assert "example.com/a.png" in convert(page, "remote.html")
