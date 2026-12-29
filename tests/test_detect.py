import shutil

import pytest

from app.detect import Detection, Refused, identify
from tests import samples


def refusal(path, name=None) -> str:
    with pytest.raises(Refused) as caught:
        identify(path, name or path.name)
    return caught.value.reason


@pytest.mark.parametrize("name", list(samples.ALL))
def test_identifies_each_type(tmp_path, name):
    make, kind = samples.ALL[name]
    path = make(tmp_path / name)
    assert identify(path, name) == Detection(kind, path.suffix)


def test_extension_case_is_ignored(tmp_path):
    assert identify(samples.pdf(tmp_path / "A.PDF"), "A.PDF") == Detection("PDF", ".pdf")


def test_content_beats_name(tmp_path):
    path = samples.docx(tmp_path / "report.pdf")
    assert identify(path, "report.pdf") == Detection("Word", ".docx")


def test_reads_from_a_path_without_an_extension(tmp_path):
    path = samples.csv(tmp_path / "upload")
    assert identify(path, "people.csv") == Detection("CSV", ".csv")


@pytest.mark.parametrize("name,word", [("x.docx", "Word"), ("x.pptx", "PowerPoint"), ("x.xlsx", "Excel"),
                                       ("x.pdf", "PDF"), ("x.epub", "e-book"), ("x.zip", "ZIP")])
def test_refuses_junk_with_a_document_name(tmp_path, name, word):
    path = tmp_path / name
    path.write_text("just some words")
    assert refusal(path) == f"This is not really a {word} file. It may be damaged."


@pytest.mark.parametrize("name,new", [("old.doc", ".docx"), ("old.ppt", ".pptx")])
def test_refuses_old_office(tmp_path, name, new):
    path = tmp_path / name
    path.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 600)
    assert refusal(path) == f"This is an older Office file. Save it as {new} and add it again."


@pytest.mark.parametrize("make,name", [(samples.png, "photo.png"), (samples.mp3, "song.mp3"), (samples.png, "photo.csv")])
def test_refuses_media(tmp_path, make, name):
    assert refusal(make(tmp_path / name)) == "Pictures, audio and video need online services, so they are not supported."


@pytest.mark.parametrize("name", ["notes.txt", "mail.msg", "tool.exe"])
def test_refuses_other_types(tmp_path, name):
    path = tmp_path / name
    path.write_text("hello")
    assert refusal(path) == "This type of file is not supported."


def test_refuses_empty_file(tmp_path):
    path = tmp_path / "a.csv"
    path.write_bytes(b"")
    assert refusal(path) == "This file is empty."


def test_refuses_password_protected_office(tmp_path):
    assert refusal(samples.protected_docx(tmp_path / "locked.docx")) == "This file is password protected."


@pytest.mark.parametrize("name,text", [("a.json", "{not json"), ("a.xml", "<open>"), ("a.html", "\x00\x01\x02")])
def test_refuses_broken_text_files(tmp_path, name, text):
    path = tmp_path / name
    path.write_text(text)
    assert "damaged" in refusal(path)


def test_refuses_xml_entity_bomb(tmp_path):
    path = tmp_path / "a.xml"
    path.write_text('<?xml version="1.0"?><!DOCTYPE a [<!ENTITY b "bbbbbbbbbb">]><a>&b;</a>')
    assert "damaged" in refusal(path)


def test_accepts_non_utf8_csv(tmp_path):
    path = tmp_path / "a.csv"
    path.write_bytes("name,city\nJosé,Málaga\n".encode("cp1252"))
    assert identify(path, "a.csv").kind == "CSV"


def test_accepts_utf16_csv(tmp_path):
    path = tmp_path / "a.csv"
    path.write_bytes("name,city\nAda,London\n".encode("utf-16"))
    assert identify(path, "a.csv").kind == "CSV"
