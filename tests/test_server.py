import io
import zipfile

import pytest
from fastapi.testclient import TestClient

from app import server
from tests import samples


@pytest.fixture
def client(tmp_path):
    with TestClient(server.create_app(tmp_path / "work"), base_url="http://127.0.0.1:8765") as test_client:
        test_client.work = tmp_path / "work"
        yield test_client


def add(client, name="people.csv", data=b"a,b\n1,4821\n"):
    return client.post("/api/files", files={"file": (name, data)})


def convert(client, name="people.csv", data=b"a,b\n1,4821\n"):
    file_id = add(client, name, data).json()["id"]
    client.post(f"/api/files/{file_id}/convert")
    return file_id


def test_add_reports_kind_and_size(client):
    body = add(client).json()
    assert (body["name"], body["kind"], body["size"]) == ("people.csv", "CSV", 11)


def test_add_refuses_with_reason(client):
    response = add(client, "notes.txt", b"hello")
    assert response.status_code == 422
    assert response.json() == {"reason": "This type of file is not supported."}
    assert list(client.work.iterdir()) == []


def test_add_refuses_oversize(client, monkeypatch):
    monkeypatch.setattr(server, "MAX_BYTES", 10)
    response = add(client)
    assert response.status_code == 413
    assert response.json() == {"reason": "This file is over 100 MB."}
    assert list(client.work.iterdir()) == []


def test_convert_and_download(client):
    file_id = add(client).json()["id"]
    body = client.post(f"/api/files/{file_id}/convert").json()
    assert (body["id"], body["output_name"]) == (file_id, "people.md")
    assert any("4821" in line for line in body["preview"])
    response = client.get(f"/api/files/{file_id}/download")
    assert "4821" in response.text
    assert 'filename="people.md"' in response.headers["content-disposition"]


def test_convert_failure_gives_reason(client):
    file_id = add(client, "blank.html", b"<!doctype html><html><body></body></html>").json()["id"]
    response = client.post(f"/api/files/{file_id}/convert")
    assert (response.status_code, response.json()) == (422, {"reason": "No text found in this file."})
    assert client.get(f"/api/files/{file_id}/download").status_code == 404


def test_source_deleted_after_convert(client):
    convert(client)
    assert [p.suffix for p in client.work.iterdir()] == [".md"]


def test_zip_download_with_duplicate_names(client):
    first = convert(client, "a.csv")
    second = convert(client, "a.html", b"<html><body>hi</body></html>")
    response = client.get(f"/api/download?ids={first},{second}")
    assert 'filename="markdown-files.zip"' in response.headers["content-disposition"]
    assert sorted(zipfile.ZipFile(io.BytesIO(response.content)).namelist()) == ["a (2).md", "a.md"]


@pytest.mark.parametrize("name,expected", [
    ("Résumé 📄 #1 100%.csv", "Résumé 📄 #1 100%.md"),
    ("..\\..\\evil.csv", "evil.md"),
    ("../../up.csv", "up.md"),
    ("CON.csv", "CON_.md"),
    ('a<b>:c?.csv', "a_b__c_.md"),
])
def test_unicode_and_reserved_names(client, name, expected):
    assert server.output_name(name) == expected


def test_delete(client):
    file_id = convert(client)
    assert client.delete(f"/api/files/{file_id}").status_code == 204
    assert list(client.work.iterdir()) == []
    assert client.get(f"/api/files/{file_id}/download").status_code == 404


def test_unknown_id_404(client):
    assert client.post("/api/files/nope/convert").status_code == 404
    assert client.get("/api/download?ids=nope").status_code == 404


def test_workdir_cleared_on_start_and_stop(tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    (work / "left.md").write_text("old")
    with TestClient(server.create_app(work), base_url="http://127.0.0.1") as test_client:
        assert list(work.iterdir()) == []
        add(test_client)
    assert not work.exists()


def test_rejects_foreign_host_and_origin(client):
    assert client.get("/", headers={"host": "evil.example"}).status_code == 400
    response = client.post("/api/files", files={"file": ("a.csv", b"a\n")}, headers={"origin": "https://evil.example"})
    assert response.status_code == 403
    assert client.post("/api/files", files={"file": ("a.csv", b"a\n")},
                       headers={"origin": "http://127.0.0.1:8765"}).status_code == 200


def test_security_headers(client):
    headers = client.get("/").headers
    assert headers["content-security-policy"].startswith("default-src 'self'")
    assert headers["x-content-type-options"] == "nosniff"
