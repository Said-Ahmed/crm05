"""Validate the extension, claimed MIME and actual bounded file content."""

from io import BytesIO
from pathlib import PurePosixPath
import unicodedata
from zipfile import ZipFile, BadZipFile
from defusedxml import ElementTree as XML
from defusedxml.common import DefusedXmlException
from pypdf import PdfReader
from pypdf.errors import PdfReadError
from app.core.exceptions import DomainError

MIMES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}
NS = "{http://schemas.openxmlformats.org/package/2006/content-types}"
PARTS = {
    ".docx": (
        "word/document.xml",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml",
        "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}document",
    ),
    ".xlsx": (
        "xl/workbook.xml",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml",
        "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}workbook",
    ),
}


def invalid():
    return DomainError(
        "INVALID_FILE", "Файл повреждён или его формат не поддерживается", 422
    )


def validate_file(filename, content_type, content):
    if (
        not filename
        or len(filename) > 255
        or filename in (".", "..")
        or any(c in filename for c in ("/", "\\", ":"))
        or any(unicodedata.category(c).startswith("C") for c in filename)
    ):
        raise invalid()
    extension = PurePosixPath(filename).suffix.lower()
    mime = MIMES.get(extension)
    if mime is None or content_type != mime or not content:
        raise invalid()
    if extension == ".pdf":
        if not content.startswith(b"%PDF-") or b"%%EOF" not in content[-1024:]:
            raise invalid()
        try:
            reader = PdfReader(BytesIO(content), strict=True)
            if reader.is_encrypted or len(reader.pages) == 0:
                raise invalid()
        except (PdfReadError, ValueError, KeyError, TypeError, OSError) as exc:
            raise invalid() from exc
    else:
        validate_office(extension, content)
    return mime


def validate_office(extension, content):
    try:
        with ZipFile(BytesIO(content)) as archive:
            entries = archive.infolist()
            names = [i.filename for i in entries]
            if (
                not content.startswith(b"PK\x03\x04")
                or len(entries) > 2000
                or len(set(names)) != len(names)
                or sum(i.file_size for i in entries) > 50 * 1024 * 1024
            ):
                raise invalid()
            for entry in entries:
                name = entry.filename
                if (
                    name.startswith("/")
                    or "\\" in name
                    or ":" in name
                    or ".." in PurePosixPath(name).parts
                    or entry.flag_bits & 1
                    or name.lower().endswith(("vbaproject.bin", ".exe", ".dll"))
                ):
                    raise invalid()
            part, mime, tag = PARTS[extension]
            types = XML.fromstring(archive.read("[Content_Types].xml"))
            if types.tag != NS + "Types" or not any(
                node.tag == NS + "Override"
                and node.get("PartName") == "/" + part
                and node.get("ContentType") == mime
                for node in types
            ):
                raise invalid()
            if XML.fromstring(archive.read(part)).tag != tag:
                raise invalid()
            # Read all entries for CRC checks and parse XML with entity expansion disabled.
            for entry in entries:
                data = archive.read(entry)
                if entry.filename.endswith((".xml", ".rels")):
                    XML.fromstring(data)
    except (
        BadZipFile,
        KeyError,
        ValueError,
        RuntimeError,
        NotImplementedError,
        XML.ParseError,
        DefusedXmlException,
        OSError,
    ) as exc:
        raise invalid() from exc
