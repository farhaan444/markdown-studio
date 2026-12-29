"""Cases found in review: hostile or unusual files, and leftovers on disk."""
import io
import zipfile

import pytest
from fastapi.testclient import TestClient

from app import __main__ as start
from app import convert as converting
from app import server
from app.convert import ConversionFailed, convert
from app.detect import identify
from app.store import Store, output_name
from tests import samples

TOO_BIG_SHEET = "This spreadsheet covers too many cells. Delete stray values far from the data and save it again."


def failure(path, name=None):
    with pytest.raises(ConversionFailed) as caught:
        convert(path, name or path.name)
    return caught.value.reason


def test_nested_zips_share_one_budget(tmp_path, monkeypatch):
    monkeypatch.setattr(converting, "_ZIP_MAX_BYTES", 1000)
    inner = samples.archive(tmp_path / "inner.zip", {"a.csv": "a,b\n" + "1,2\n" * 150}).read_bytes()
    outer = samples.archive(tmp_path / "outer.zip", {f"{n}.zip": inner for n in range(3)})
    assert failure(outer) == "This ZIP is too large to unpack safely."


def test_stray_cell_in_a_spreadsheet_is_refused(tmp_path):
    from openpyxl import Workbook

    book = Workbook()
    book.active["A1"] = "x"
    book.active["Z1048576"] = "stray"
    book.save(tmp_path / "stray.xlsx")
    assert failure(tmp_path / "stray.xlsx") == TOO_BIG_SHEET


def test_very_wide_csv_is_refused(tmp_path):
    path = tmp_path / "wide.csv"
    path.write_text("," * 4000 + "\n" + "1\n" * 4000)
    assert failure(path) == TOO_BIG_SHEET


def test_damaged_zip_member_keeps_the_good_ones(tmp_path):
    path = samples.archive(tmp_path / "d.zip", {"bad.csv": "a,b\n" * 200, "good.csv": "a,b\n1,4821\n"})
    data = bytearray(path.read_bytes())
    at = 30 + len("bad.csv")
    data[at:at + 4] = b"\xff\xff\xff\xff"
    path.write_bytes(data)
    markdown = convert(path, "d.zip")
    assert "4821" in markdown and "## File: bad.csv\n\n(not converted)" in markdown


def test_any_unexpected_error_is_a_plain_reason(tmp_path, monkeypatch):
    def explode(*args):
        raise MemoryError

    monkeypatch.setattr(converting, "_convert", explode)
    assert failure(samples.csv(tmp_path / "a.csv")) == "This file could not be read. It may be damaged."


def test_pdf_read_as_plain_text_counts_as_damaged(tmp_path):
    path = tmp_path / "junk.pdf"
    path.write_bytes(b"%PDF-1.4\ngarbage\n")
    assert failure(path) == "This file could not be read. It may be damaged."


def test_zip_unpacks_beside_the_upload_not_in_shared_temp(tmp_path, monkeypatch):
    used = []
    real = converting.tempfile.TemporaryDirectory
    monkeypatch.setattr(converting.tempfile, "TemporaryDirectory", lambda **kw: used.append(kw.get("dir")) or real(**kw))
    make, _ = samples.ALL["bundle.zip"]
    convert(make(tmp_path / "bundle.zip"), "bundle.zip")
    assert used == [tmp_path]


def test_csv_starting_with_pk_is_still_csv(tmp_path):
    path = tmp_path / "a.csv"
    path.write_text("PK_ID,name\n1,Ada\n")
    assert identify(path, "a.csv").kind == "CSV"


def test_word_file_with_a_numbered_main_part(tmp_path):
    source = zipfile.ZipFile(samples.docx(tmp_path / "plain.docx"))
    path = tmp_path / "online.docx"
    with zipfile.ZipFile(path, "w") as target:
        for name in source.namelist():
            target.writestr(name.replace("word/document.xml", "word/document2.xml"),
                            source.read(name).replace(b"word/document.xml", b"word/document2.xml"))
    assert identify(path, "online.docx").kind == "Word"
    assert "4821" in convert(path, "online.docx")


@pytest.mark.parametrize("name,expected", [("con.report.csv", "con_.report.md"), ("NUL.tar.zip", "NUL_.tar.md")])
def test_reserved_first_part(name, expected):
    assert output_name(name) == expected


def test_delete_while_converting_leaves_nothing(tmp_path, monkeypatch):
    store = Store(tmp_path / "w")
    store.reset()
    entry = store.add(io.BytesIO(b"a,b\n1,2\n"), "a.csv", 1000)

    def delete_midway(path, name):
        store.delete(entry.id)
        return "| a |"

    monkeypatch.setattr("app.store.convert", delete_midway)
    store.convert(entry)
    assert list(store.folder.iterdir()) == []


def test_delete_of_a_file_in_use_does_not_fail(tmp_path, monkeypatch):
    store = Store(tmp_path / "w")
    store.reset()
    entry = store.add(io.BytesIO(b"a\n"), "a.csv", 1000)

    def locked(self, missing_ok=False):
        raise PermissionError

    monkeypatch.setattr("pathlib.Path.unlink", locked)
    store.delete(entry.id)
    assert entry.id not in store.entries


def test_oversize_is_refused_before_the_upload_is_read(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "MAX_BYTES", 10)
    with TestClient(server.create_app(tmp_path / "w"), base_url="http://127.0.0.1") as client:
        response = client.post("/api/files", files={"file": ("a.csv", b"a" * 70000)})
    assert (response.status_code, response.json()) == (413, {"reason": "This file is over 100 MB."})


def test_start_clears_folders_left_by_closed_windows_only(tmp_path):
    running, running_lock = start.new_workdir(tmp_path)
    running.mkdir()
    closed, closed_lock = start.new_workdir(tmp_path)
    closed.mkdir()
    (closed / "private.md").write_text("x")
    closed_lock.close()  # what the system does when the window is closed
    mine, mine_lock = start.new_workdir(tmp_path)
    assert running.exists() and not closed.exists()
    running_lock.close()
    mine_lock.close()


def test_missing_windows_runtime_is_named():
    def broken(name):
        raise ImportError("DLL load failed")

    with pytest.raises(SystemExit) as stopped:
        start.check_runtime(broken)
    assert "Visual C++ Redistributable" in str(stopped.value)
    start.check_runtime(lambda name: None)
