"""Works out what a file really is by looking inside it, and refuses what the app cannot convert."""
import csv
import json
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path

import olefile
from defusedxml import ElementTree

UNSUPPORTED = "This type of file is not supported."
MEDIA = "Pictures, audio and video need online services, so they are not supported."
EMPTY = "This file is empty."
PROTECTED = "This file is password protected."

KINDS = {
    ".pdf": "PDF", ".docx": "Word", ".pptx": "PowerPoint", ".xlsx": "Excel", ".xls": "Excel",
    ".html": "Web page", ".htm": "Web page", ".csv": "CSV", ".json": "JSON", ".xml": "XML",
    ".zip": "ZIP", ".epub": "E-book",
}
_NAMES = {".docx": "Word", ".pptx": "PowerPoint", ".xlsx": "Excel", ".xls": "Excel",
          ".pdf": "PDF", ".epub": "e-book", ".zip": "ZIP"}
_OFFICE_PARTS = tuple((re.compile(rf"{folder}/{part}\d*\.xml"), ext) for folder, part, ext in
                      (("word", "document", ".docx"), ("ppt", "presentation", ".pptx"), ("xl", "workbook", ".xlsx")))
_OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_MEDIA_STARTS = (b"\x89PNG", b"\xff\xd8\xff", b"GIF8", b"BM", b"ID3", b"\xff\xfb", b"\xff\xf3",
                 b"OggS", b"fLaC", b"\x1aE\xdf\xa3")
_MEDIA_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tif", ".tiff", ".heic", ".svg",
                     ".mp3", ".wav", ".m4a", ".ogg", ".flac", ".mp4", ".mov", ".avi", ".mkv", ".webm"}


@dataclass(frozen=True)
class Detection:
    kind: str
    ext: str


class Refused(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def _damaged(ext: str) -> Refused:
    return Refused(f"This is not really a {_NAMES.get(ext, KINDS.get(ext))} file. It may be damaged.")


def _is_media(head: bytes, ext: str) -> bool:
    if ext in _MEDIA_EXTENSIONS:
        return True
    if head[4:8] == b"ftyp" or (head[:4] == b"RIFF" and head[8:12] in (b"WAVE", b"WEBP", b"AVI ")):
        return True
    # "BM" is also how ordinary text can start, so it only counts for unknown names
    return any(head.startswith(start) for start in _MEDIA_STARTS if start != b"BM" or ext not in KINDS)


def _zip_extension(path: Path, ext: str) -> str:
    try:
        with zipfile.ZipFile(path) as archive:
            names = set(archive.namelist())
            for part, found in _OFFICE_PARTS:
                if any(part.fullmatch(name) for name in names):  # Office sometimes numbers it: document2.xml
                    return found
            if "mimetype" in names and archive.getinfo("mimetype").file_size < 100:
                if archive.read("mimetype").strip() == b"application/epub+zip":
                    return ".epub"
    except (zipfile.BadZipFile, OSError, RuntimeError, NotImplementedError):
        raise _damaged(ext if ext in KINDS else ".zip")
    if ext in (".docx", ".pptx", ".xlsx", ".epub"):
        raise _damaged(ext)
    return ".zip"


def _ole_extension(path: Path, ext: str) -> str:
    try:
        with olefile.OleFileIO(path) as ole:
            streams = {entry[0] for entry in ole.listdir()}
    except (OSError, ValueError, IndexError, TypeError):
        streams = set()
    if "EncryptedPackage" in streams:
        raise Refused(PROTECTED)
    if streams & {"Workbook", "Book"}:
        return ".xls"
    for old, new, stream in ((".doc", ".docx", "WordDocument"), (".ppt", ".pptx", "PowerPoint Document")):
        if ext == old or stream in streams:
            raise Refused(f"This is an older Office file. Save it as {new} and add it again.")
    if ext in KINDS:
        raise _damaged(ext)
    raise Refused(UNSUPPORTED)


def _check_text(path: Path, ext: str) -> None:
    data = path.read_bytes()
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = data.decode("utf-16", errors="replace")
    else:
        text = data.decode("utf-8-sig", errors="replace")
    if "\x00" in text:
        raise _damaged(ext)
    try:
        if ext == ".json":
            json.loads(text)
        elif ext == ".xml":
            ElementTree.fromstring(data)
        elif ext == ".csv":
            next(csv.reader(text.splitlines()), None)
    except Exception:
        raise _damaged(ext)


def identify(path: Path, name: str) -> Detection:
    """`path` holds the bytes; `name` is the name the person gave the file."""
    ext = Path(name).suffix.lower()
    with path.open("rb") as handle:
        head = handle.read(1024)
    if not head:
        raise Refused(EMPTY)
    if b"%PDF-" in head[:1024] and ext not in (".html", ".htm", ".csv", ".json", ".xml"):
        real = ".pdf"
    elif head.startswith((b"PK\x03\x04", b"PK\x05\x06")):
        real = _zip_extension(path, ext)
    elif head.startswith(_OLE):
        real = _ole_extension(path, ext)
    elif _is_media(head, ext):
        raise Refused(MEDIA)
    elif ext in (".html", ".htm", ".csv", ".json", ".xml"):
        _check_text(path, ext)
        real = ext
    elif ext in KINDS:
        raise _damaged(ext)
    else:
        raise Refused(UNSUPPORTED)
    return Detection(KINDS[real], real)
