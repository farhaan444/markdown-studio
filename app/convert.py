"""Turns one identified file into Markdown with MarkItDown, entirely on this computer."""
import shutil
import tempfile
import zipfile
from pathlib import Path

from markitdown import MarkItDown, StreamInfo

from app.detect import PROTECTED, Refused, identify

UNREADABLE = "This file could not be read. It may be damaged."
NO_TEXT = "No text found in this file."
SCAN = "No text found. It looks like a scan."
ZIP_EMPTY = "Nothing in this ZIP could be converted."
ZIP_TOO_BIG = "This ZIP is too large to unpack safely."

_ZIP_MAX_FILES = 1000
_ZIP_MAX_BYTES = 256 * 1024 * 1024
_ZIP_MAX_RATIO = 100
_ZIP_RATIO_GRACE = 10 * 1024 * 1024
_ZIP_MAX_DEPTH = 3

_engine = MarkItDown(enable_plugins=False)


class ConversionFailed(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def _looks_protected(error: BaseException) -> bool:
    # MarkItDown wraps the library's error, so the clue is in the text or the class name
    text = f"{type(error).__name__} {error!r} {error}".lower()
    return "password" in text or "encrypt" in text


def _convert_document(path: Path, name: str, ext: str) -> str:
    try:
        with path.open("rb") as stream:
            markdown = _engine.convert_stream(stream, stream_info=StreamInfo(extension=ext, filename=name)).markdown
    except Exception as error:
        raise ConversionFailed(PROTECTED if _looks_protected(error) else UNREADABLE)
    if not markdown.strip():
        raise ConversionFailed(SCAN if ext == ".pdf" else NO_TEXT)
    return markdown


def _check_archive(members: list[zipfile.ZipInfo]) -> None:
    total = sum(member.file_size for member in members)
    packed = sum(member.compress_size for member in members)
    if (len(members) > _ZIP_MAX_FILES or total > _ZIP_MAX_BYTES
            or (total > _ZIP_RATIO_GRACE and total > packed * _ZIP_MAX_RATIO)):
        raise ConversionFailed(ZIP_TOO_BIG)


def _convert_zip(path: Path, name: str, depth: int) -> str:
    """Every file inside gets a heading; the ones that cannot be converted are still listed."""
    sections, converted = [], 0
    try:
        with zipfile.ZipFile(path) as archive, tempfile.TemporaryDirectory() as folder:
            members = [member for member in archive.infolist() if not member.is_dir()]
            _check_archive(members)
            if any(member.flag_bits & 0x1 for member in members):
                raise ConversionFailed(PROTECTED)
            for number, member in enumerate(members):
                # a numbered name of our own, so a hostile member name never becomes a path
                copy = Path(folder) / str(number)
                try:
                    with archive.open(member) as source, copy.open("wb") as target:
                        shutil.copyfileobj(source, target)
                    markdown = _convert(copy, Path(member.filename).name, depth + 1)
                    converted += 1
                except (Refused, ConversionFailed, zipfile.BadZipFile, NotImplementedError):
                    markdown = "(not converted)"
                sections.append(f"## File: {member.filename}\n\n{markdown}")
                copy.unlink(missing_ok=True)
    except (zipfile.BadZipFile, OSError):
        raise ConversionFailed(UNREADABLE)
    if not converted:
        raise ConversionFailed(ZIP_EMPTY)
    return "\n\n".join([f"Content from the zip file `{name}`:", *sections])


def _convert(path: Path, name: str, depth: int) -> str:
    ext = identify(path, name).ext
    if ext != ".zip":
        return _convert_document(path, name, ext)
    if depth >= _ZIP_MAX_DEPTH:
        raise ConversionFailed(ZIP_TOO_BIG)
    return _convert_zip(path, name, depth)


def convert(path: Path, name: str) -> str:
    """`path` holds the bytes; `name` is the name the person gave the file."""
    try:
        return _convert(path, name, 0)
    except Refused as refused:
        raise ConversionFailed(refused.reason)
