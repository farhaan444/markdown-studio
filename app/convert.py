"""Turns one identified file into Markdown with MarkItDown, entirely on this computer."""
import lzma
import shutil
import tempfile
import zipfile
import zlib
from dataclasses import dataclass
from pathlib import Path

from markitdown import MarkItDown, StreamInfo

from app.detect import PROTECTED, Refused, identify
from app.sheets import too_large

UNREADABLE = "This file could not be read. It may be damaged."
NO_TEXT = "No text found in this file."
SCAN = "No text found. It looks like a scan."
ZIP_EMPTY = "Nothing in this ZIP could be converted."
ZIP_TOO_BIG = "This ZIP is too large to unpack safely."
SHEET_TOO_BIG = "This spreadsheet covers too many cells. Delete stray values far from the data and save it again."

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


class _TooBig(ConversionFailed):
    """Stops the whole upload, not only the member that went over."""


def _looks_protected(error: BaseException) -> bool:
    # MarkItDown wraps the library's error, so the clue is in the text or the class name
    text = f"{type(error).__name__} {error!r} {error}".lower()
    return "password" in text or "encrypt" in text


def _convert_document(path: Path, name: str, ext: str) -> str:
    try:
        if too_large(path, ext):
            raise ConversionFailed(SHEET_TOO_BIG)
        with path.open("rb") as stream:
            markdown = _engine.convert_stream(stream, stream_info=StreamInfo(extension=ext, filename=name)).markdown
    except ConversionFailed:
        raise
    except Exception as error:
        raise ConversionFailed(PROTECTED if _looks_protected(error) else UNREADABLE)
    if ext == ".pdf" and markdown.lstrip().startswith("%PDF-"):
        raise ConversionFailed(UNREADABLE)  # the PDF reader gave up and the raw file came through as text
    if not markdown.strip():
        raise ConversionFailed(SCAN if ext == ".pdf" else NO_TEXT)
    return markdown


@dataclass
class _Budget:
    """What one upload may unpack to, shared by every ZIP nested inside it."""
    files: int = 0
    unpacked: int = 0
    packed: int = 0
    text: int = 0

    def spend(self, members: list[zipfile.ZipInfo]) -> None:
        self.files += len(members)
        self.unpacked += sum(member.file_size for member in members)
        self.packed += sum(member.compress_size for member in members)
        if (self.files > _ZIP_MAX_FILES or self.unpacked > _ZIP_MAX_BYTES
                or (self.unpacked > _ZIP_RATIO_GRACE and self.unpacked > self.packed * _ZIP_MAX_RATIO)):
            raise _TooBig(ZIP_TOO_BIG)

    def keep(self, markdown: str) -> None:
        self.text += len(markdown)
        if self.text > _ZIP_MAX_BYTES:
            raise _TooBig(ZIP_TOO_BIG)


def _convert_zip(path: Path, name: str, depth: int, budget: _Budget) -> str:
    """Every file inside gets a heading; the ones that cannot be converted are still listed."""
    sections, converted = [], 0
    try:
        # unpacked beside the upload, so whatever clears the work folder clears this too
        with zipfile.ZipFile(path) as archive, tempfile.TemporaryDirectory(dir=path.parent) as folder:
            members = [member for member in archive.infolist() if not member.is_dir()]
            budget.spend(members)
            if any(member.flag_bits & 0x1 for member in members):
                raise ConversionFailed(PROTECTED)
            for number, member in enumerate(members):
                # a numbered name of our own, so a hostile member name never becomes a path
                copy = Path(folder) / str(number)
                try:
                    with archive.open(member) as source, copy.open("wb") as target:
                        shutil.copyfileobj(source, target)
                    markdown = _convert(copy, Path(member.filename).name, depth + 1, budget)
                    if Path(member.filename).suffix.lower() != ".zip":
                        budget.keep(markdown)
                    converted += 1
                except _TooBig:
                    raise
                except (Refused, ConversionFailed, zipfile.BadZipFile, NotImplementedError,
                        zlib.error, lzma.LZMAError, EOFError, OSError):
                    markdown = "(not converted)"
                sections.append(f"## File: {member.filename}\n\n{markdown}")
                copy.unlink(missing_ok=True)
    except (zipfile.BadZipFile, OSError):
        raise ConversionFailed(UNREADABLE)
    if not converted:
        raise ConversionFailed(ZIP_EMPTY)
    return "\n\n".join([f"Content from the zip file `{name}`:", *sections])


def _convert(path: Path, name: str, depth: int, budget: _Budget) -> str:
    ext = identify(path, name).ext
    if ext != ".zip":
        return _convert_document(path, name, ext)
    if depth >= _ZIP_MAX_DEPTH:
        raise _TooBig(ZIP_TOO_BIG)
    return _convert_zip(path, name, depth, budget)


def convert(path: Path, name: str) -> str:
    """`path` holds the bytes; `name` is the name the person gave the file."""
    try:
        return _convert(path, name, 0, _Budget())
    except Refused as refused:
        raise ConversionFailed(refused.reason)
    except ConversionFailed:
        raise
    except Exception:
        raise ConversionFailed(UNREADABLE)
