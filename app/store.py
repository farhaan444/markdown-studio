"""The files being worked on: kept on disk only until they are converted and downloaded."""
import re
import shutil
import threading
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from app.convert import convert
from app.detect import identify

_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{n}" for n in range(1, 10)), *(f"LPT{n}" for n in range(1, 10))}


class TooBig(Exception):
    pass


def output_name(name: str) -> str:
    """A safe .md name, readable on Windows, for a file the person called `name`."""
    base = re.split(r"[\\/]", name)[-1]
    stem = base.rsplit(".", 1)[0] if "." in base else base
    stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", stem).strip(". ")[:150] or "file"
    first, dot, rest = stem.partition(".")
    if first.upper() in _RESERVED:  # Windows treats CON.anything as the console
        stem = f"{first}_{dot}{rest}"
    return f"{stem}.md"


@dataclass
class Entry:
    id: str
    name: str
    kind: str
    size: int
    source: Path
    markdown: Path | None = None
    output_name: str | None = None
    preview: list[str] | None = None


class Store:
    def __init__(self, folder: Path):
        self.folder = folder
        self.entries: dict[str, Entry] = {}
        self._converting = threading.Lock()

    def reset(self) -> None:
        self.remove_folder()
        self.folder.mkdir(parents=True, exist_ok=True)

    def remove_folder(self) -> None:
        self.entries.clear()
        shutil.rmtree(self.folder, ignore_errors=True)

    def add(self, stream: BinaryIO, name: str, limit: int) -> Entry:
        file_id = uuid.uuid4().hex
        source = self.folder / f"{file_id}.source"
        size = 0
        try:
            with source.open("wb") as target:
                while chunk := stream.read(1024 * 1024):
                    size += len(chunk)
                    if size > limit:
                        raise TooBig
                    target.write(chunk)
            kind = identify(source, name).kind
        except BaseException:
            source.unlink(missing_ok=True)
            raise
        entry = self.entries[file_id] = Entry(file_id, name, kind, size, source)
        return entry

    def convert(self, entry: Entry) -> None:
        with self._converting:  # one file at a time
            if entry.markdown:
                return
            markdown = convert(entry.source, entry.name)
            target = self.folder / f"{entry.id}.md"
            target.write_text(markdown, encoding="utf-8")
            entry.output_name = self._unused(output_name(entry.name))
            if entry.id not in self.entries:  # removed while it was converting
                self._unlink(target, entry.source)
                return
            entry.markdown = target
            # a few real lines for the page's scan animation to reveal
            entry.preview = [line[:40] for line in markdown.splitlines()[:40] if line.strip()][:10]
            self._unlink(entry.source)

    def _unused(self, name: str) -> str:
        taken = {other.output_name.lower() for other in self.entries.values() if other.output_name}
        stem, number, candidate = name[:-3], 1, name
        while candidate.lower() in taken:
            number += 1
            candidate = f"{stem} ({number}).md"
        return candidate

    def delete(self, file_id: str) -> None:
        entry = self.entries.pop(file_id, None)
        if entry:
            self._unlink(entry.source, entry.markdown)

    @staticmethod
    def _unlink(*paths: Path | None) -> None:
        for path in paths:
            if path:
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    pass  # Windows keeps a file that is in use; it goes when the work folder is cleared
