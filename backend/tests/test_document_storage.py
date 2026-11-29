from io import BytesIO
from zipfile import ZipFile
import os
import pytest
from pypdf import PdfWriter
from app.core.exceptions import DomainError
from app.modules.documents.storage import LocalStorage
from app.modules.documents.file_validation import validate_file, MIMES
from app.modules.documents.schemas import DocumentUpload
from pydantic import ValidationError


def pdf_bytes():
    output = BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    writer.write(output)
    return output.getvalue()


def office_bytes(kind):
    from app.modules.documents.file_validation import PARTS, NS

    part, mime, tag = PARTS[kind]
    namespace, name = tag[1:].split("}")
    output = BytesIO()
    with ZipFile(output, "w") as archive:
        archive.writestr(
            "[Content_Types].xml",
            f'<Types xmlns="{NS[1:-1]}"><Override PartName="/{part}" ContentType="{mime}"/></Types>',
        )
        archive.writestr(part, f'<{name} xmlns="{namespace}"/>')
    return output.getvalue()


def test_private_storage_roundtrip(tmp_path):
    storage = LocalStorage(tmp_path / "objects")
    key = storage.put(b"private")
    assert len(key) == 32
    assert (storage.root / key).stat().st_mode & 0o777 == 0o600
    with storage.open(key) as stream:
        assert stream.read() == b"private"
    with pytest.raises(FileExistsError):
        # Adapter must never overwrite an existing key.
        import unittest.mock

        with unittest.mock.patch("app.modules.documents.storage.uuid4") as uuid:
            uuid.return_value.hex = key
            storage.put(b"overwrite")
    storage.delete(key)
    assert not list(storage.root.iterdir())


@pytest.mark.parametrize(
    "key", ["../secret", "/etc/passwd", "a/b", "", "A" * 32, "0" * 32 + "\x00"]
)
def test_storage_rejects_paths(tmp_path, key):
    storage = LocalStorage(tmp_path / "objects")
    for method in (storage.open, storage.delete):
        with pytest.raises(ValueError):
            method(key)


def test_storage_rejects_symlinks_and_public_root(tmp_path):
    storage = LocalStorage(tmp_path / "objects")
    secret = tmp_path / "secret"
    secret.write_bytes(b"private")
    (storage.root / ("0" * 32)).symlink_to(secret)
    with pytest.raises(OSError):
        storage.open("0" * 32)
    link = tmp_path / "link"
    link.symlink_to(storage.root)
    with pytest.raises(ValueError):
        LocalStorage(link)
    os.chmod(storage.root, 0o755)
    with pytest.raises(ValueError):
        LocalStorage(storage.root)


@pytest.mark.parametrize("kind", [".pdf", ".docx", ".xlsx"])
def test_valid_content(kind):
    data = pdf_bytes() if kind == ".pdf" else office_bytes(kind)
    assert validate_file("Документ" + kind, MIMES[kind], data) == MIMES[kind]


@pytest.mark.parametrize(
    "filename,mime,data",
    [
        ("../a.pdf", "application/pdf", b"%PDF-1.7\n%%EOF"),
        ("a\\b.pdf", "application/pdf", b"x"),
        ("a\r\n.pdf", "application/pdf", b"x"),
        ("a.pdf", "text/plain", b"x"),
        ("a.exe", "application/pdf", b"x"),
        ("a.pdf", "application/pdf", b"%PDF-1.7\n%%EOF"),
        ("a.docx", MIMES[".docx"], b"PK\x03\x04invalid"),
        ("a.docx", MIMES[".docx"], office_bytes(".xlsx")),
    ],
)
def test_invalid_content(filename, mime, data):
    with pytest.raises(DomainError):
        validate_file(filename, mime, data)


def test_office_traversal_entities_and_bomb():
    for name, value in [
        (".." + "/outside", "text"),
        ("evil.xml", '<!DOCTYPE x [<!ENTITY a "x">]><x>&a;</x>'),
        ("huge", b"0" * (51 * 1024 * 1024)),
    ]:
        output = BytesIO(office_bytes(".docx"))
        with ZipFile(output, "a") as archive:
            archive.writestr(name, value)
        with pytest.raises(DomainError):
            validate_file("a.docx", MIMES[".docx"], output.getvalue())


@pytest.mark.parametrize(
    "payload",
    [
        dict(
            document_type="invoice",
            title="A",
            client_id="00000000-0000-0000-0000-000000000001",
        ),
        dict(document_type="contract", title="A"),
        dict(
            document_type="contract",
            title=" ",
            deal_id="00000000-0000-0000-0000-000000000001",
        ),
    ],
)
def test_upload_schema(payload):
    with pytest.raises(ValidationError):
        DocumentUpload(**payload)


def test_storage_write_failure_removes_partial_object(tmp_path, monkeypatch):
    storage = LocalStorage(tmp_path / "objects")

    def fail(fd):
        raise OSError("disk failure")

    monkeypatch.setattr(os, "fsync", fail)
    with pytest.raises(OSError):
        storage.put(b"private")
    assert not list(storage.root.iterdir())
