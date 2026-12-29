"""Refuses spreadsheets and CSV files that would use gigabytes of memory to convert.

A single stray value in the last row makes the converter build a table of millions of empty cells.
"""
import csv
import io
import re
import zipfile
from pathlib import Path

import xlrd
from defusedxml import ElementTree

MAX_CELLS = 2_000_000
_MAX_SHEET_BYTES = 200 * 1024 * 1024


def _column(reference: str) -> int:
    number = 0
    for letter in re.match(r"[A-Z]*", reference).group():
        number = number * 26 + ord(letter) - 64
    return number


def _xlsx_extent(sheet) -> int:
    """Rows times columns of the area that holds values, without loading the sheet."""
    rows = columns = row = column = 0
    for event, element in ElementTree.iterparse(sheet, events=("start", "end")):
        tag = element.tag.rsplit("}", 1)[-1]
        if event == "start":
            if tag == "row":
                row, column = int(element.get("r") or row + 1), 0
            elif tag == "c":
                column = _column(element.get("r") or "") or column + 1
        elif tag == "c":
            if len(element):  # formatting alone does not widen the table
                rows, columns = max(rows, row), max(columns, column)
            element.clear()
        elif tag == "row":
            element.clear()
    return rows * columns


def _xlsx(path: Path) -> bool:
    with zipfile.ZipFile(path) as book:
        sheets = [m for m in book.infolist() if m.filename.startswith("xl/worksheets/") and m.filename.endswith(".xml")]
        if sum(m.file_size for m in sheets) > _MAX_SHEET_BYTES:
            return True
        total = 0
        for member in sheets:
            with book.open(member) as sheet:
                total += _xlsx_extent(sheet)
    return total > MAX_CELLS


def _xls(path: Path) -> bool:
    with xlrd.open_workbook(str(path), on_demand=True) as book:
        return sum(book.sheet_by_index(n).nrows * book.sheet_by_index(n).ncols for n in range(book.nsheets)) > MAX_CELLS


def _csv(path: Path) -> bool:
    data = path.read_bytes()
    encoding = "utf-16" if data.startswith((b"\xff\xfe", b"\xfe\xff")) else "latin-1"
    rows = columns = 0
    for line in csv.reader(io.StringIO(data.decode(encoding, errors="replace"), newline="")):
        rows, columns = rows + 1, max(columns, len(line))
        if rows * columns > MAX_CELLS:
            return True
    return False


def too_large(path: Path, ext: str) -> bool:
    check = {".xlsx": _xlsx, ".xls": _xls, ".csv": _csv}.get(ext)
    return bool(check and check(path))
