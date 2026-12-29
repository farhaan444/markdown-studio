"""Builds tiny real files of every accepted type, so no sample files are downloaded or committed."""
import io
import struct
import zipfile
import zlib
from pathlib import Path

MARK = "Marker sentence 4821"


def _zip(path: Path, members: dict[str, bytes | str], stored_first: str | None = None) -> Path:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        if stored_first:
            z.writestr(zipfile.ZipInfo(stored_first), members.pop(stored_first), zipfile.ZIP_STORED)
        for name, data in members.items():
            z.writestr(name, data)
    return path


def pdf(path: Path, text: str | None = MARK) -> Path:
    stream = f"BT /F1 18 Tf 40 700 Td ({text}) Tj ET".encode() if text else b"0.5 g 40 40 200 200 re f"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, 1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj\n%s\nendobj\n" % (number, body))
    xref = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1))
    for offset in offsets:
        out.write(b"%010d 00000 n \n" % offset)
    out.write(b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (len(objects) + 1, xref))
    path.write_bytes(out.getvalue())
    return path


def protected_pdf(path: Path) -> Path:
    from pypdf import PdfReader, PdfWriter

    writer = PdfWriter()
    writer.append(PdfReader(pdf(path)))
    writer.encrypt("secret", algorithm="RC4-128")
    with path.open("wb") as handle:
        writer.write(handle)
    return path


def docx(path: Path, text: str = MARK) -> Path:
    w = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    return _zip(path, {
        "[Content_Types].xml": '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
        "_rels/.rels": '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>',
        "word/document.xml": f'<?xml version="1.0"?><w:document xmlns:w="{w}"><w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:body></w:document>',
    })


def protected_docx(path: Path) -> Path:
    from msoffcrypto.format.ooxml import OOXMLFile

    plain = docx(path.with_suffix(".plain")).read_bytes()
    with path.open("wb") as handle:
        OOXMLFile(io.BytesIO(plain)).encrypt("secret", handle)
    return path


def pptx(path: Path) -> Path:
    from pptx import Presentation

    deck = Presentation()
    deck.slides.add_slide(deck.slide_layouts[0]).shapes.title.text = MARK
    deck.save(path)
    return path


def xlsx(path: Path) -> Path:
    from openpyxl import Workbook

    book = Workbook()
    book.active.append(["Item", "Note"])
    book.active.append(["Venue", MARK])
    book.save(path)
    return path


def xls(path: Path) -> Path:
    import xlwt

    book = xlwt.Workbook()
    sheet = book.add_sheet("Budget")
    sheet.write(0, 0, "Item")
    sheet.write(1, 0, MARK)
    book.save(str(path))
    return path


def html(path: Path, body: str = f"<h1>{MARK}</h1>") -> Path:
    path.write_text(f"<!doctype html><html><body>{body}</body></html>", encoding="utf-8")
    return path


def csv(path: Path) -> Path:
    path.write_text(f"name,note\nAda,{MARK}\n", encoding="utf-8")
    return path


def json(path: Path) -> Path:
    path.write_text('{"note": "%s"}' % MARK, encoding="utf-8")
    return path


def xml(path: Path) -> Path:
    path.write_text(f'<?xml version="1.0"?><notes><note>{MARK}</note></notes>', encoding="utf-8")
    return path


def epub(path: Path) -> Path:
    return _zip(path, {
        "mimetype": "application/epub+zip",
        "META-INF/container.xml": '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
            '<rootfiles><rootfile full-path="content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>',
        "content.opf": '<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0">'
            '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>Sample book</dc:title></metadata>'
            '<manifest><item id="c" href="c.xhtml" media-type="application/xhtml+xml"/></manifest><spine><itemref idref="c"/></spine></package>',
        "c.xhtml": f'<?xml version="1.0"?><html xmlns="http://www.w3.org/1999/xhtml"><body><p>{MARK}</p></body></html>',
    }, stored_first="mimetype")


def png(path: Path) -> Path:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(b"\x00\x00")) + chunk(b"IEND", b""))
    return path


def mp3(path: Path) -> Path:
    path.write_bytes(b"ID3\x03\x00\x00\x00\x00\x00\x00" + b"\xff\xfb\x90\x00" + b"\x00" * 413)
    return path


def archive(path: Path, members: dict[str, bytes | str]) -> Path:
    return _zip(path, dict(members))


ALL = {
    "report.pdf": (pdf, "PDF"),
    "letter.docx": (docx, "Word"),
    "deck.pptx": (pptx, "PowerPoint"),
    "budget.xlsx": (xlsx, "Excel"),
    "old budget.xls": (xls, "Excel"),
    "page.html": (html, "Web page"),
    "page.htm": (html, "Web page"),
    "people.csv": (csv, "CSV"),
    "data.json": (json, "JSON"),
    "feed.xml": (xml, "XML"),
    "book.epub": (epub, "E-book"),
    "bundle.zip": (lambda p: archive(p, {"inside.csv": f"a,b\n1,{MARK}\n"}), "ZIP"),
}
