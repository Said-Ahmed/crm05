import csv
import io
from zipfile import ZipFile, ZIP_DEFLATED

import pytest
from openpyxl import Workbook, load_workbook
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.modules.audit.models import AuditLog
from app.modules.clients.models import Client
from app.modules.clients.transfer_files import XLSX_MIME
from test_client_api import client_actor, create, csrf


def upload(client, data, filename="clients.csv", mime="text/csv", **params):
    return client.post(
        "/api/v1/clients/import",
        headers=csrf(client),
        params=params,
        files={"file": (filename, data, mime)},
    )


def xlsx(rows):
    workbook = Workbook()
    for row in rows:
        workbook.active.append(row)
    output = io.BytesIO()
    workbook.save(output)
    workbook.close()
    return output.getvalue()


@pytest.fixture
def transfer_context(db_client, client_actor):
    def prepare(role="admin"):
        actor, token = client_actor(role)
        db_client.cookies.set("crm_session", token)
        return actor

    return prepare


@pytest.mark.parametrize("format", ["csv", "xlsx"])
@pytest.mark.parametrize("role", ["admin", "manager"])
def test_preview_and_apply(db_client, db_session, transfer_context, format, role):
    actor = transfer_context(role)
    rows = [
        ["client_type", "display_name", "tax_id"],
        ["company", "Компания", "00123"],
        ["individual", "Иван", "00456"],
    ]
    data = (
        "client_type,display_name,tax_id\ncompany,Компания,00123\nindividual,Иван,00456\n".encode()
        if format == "csv"
        else xlsx(rows)
    )
    mime = "text/csv" if format == "csv" else XLSX_MIME
    report = upload(db_client, data, f"clients.{format}", mime).json()
    assert report["dry_run"] and report["can_import"]
    assert report["valid_rows"] == 2 and report["imported_count"] == 0
    assert db_session.scalar(select(func.count()).select_from(Client)) == 0
    applied = upload(db_client, data, f"clients.{format}", mime, dry_run="false")
    assert applied.status_code == 200, applied.text
    assert applied.json()["imported_count"] == 2
    clients = db_session.scalars(select(Client).order_by(Client.tax_id)).all()
    assert [row.tax_id for row in clients] == ["00123", "00456"]
    assert all(row.created_by == actor.id for row in clients)
    assert db_session.scalar(select(func.count()).select_from(AuditLog)) == 2


def test_errors_prevent_partial_import(db_client, db_session, transfer_context):
    transfer_context()
    data = b"client_type,display_name,email\ncompany,Valid,ok@example.com\nlead,Bad,invalid\n"
    result = upload(db_client, data, dry_run="false").json()
    assert result["imported_count"] == 0 and not result["can_import"]
    assert result["errors"][0]["row"] == 3
    assert db_session.scalar(select(func.count()).select_from(Client)) == 0


def test_duplicate_confirmation(db_client, db_session, transfer_context):
    transfer_context()
    first = create(db_client, display_name="Existing").json()
    data = b"client_type,display_name\ncompany,Existing\ncompany,Existing\n"
    report = upload(db_client, data, dry_run="false").json()
    assert report["requires_duplicate_confirmation"]
    assert report["warnings"][0]["existing"]["items"][0]["id"] == first["id"]
    assert report["warnings"][1]["file_rows"] == [2]
    assert report["imported_count"] == 0
    confirmed = upload(db_client, data, dry_run="false", allow_duplicates="true").json()
    assert confirmed["imported_count"] == 2
    assert db_session.scalar(select(func.count()).select_from(Client)) == 3


@pytest.mark.parametrize("role", ["admin", "manager", "sales"])
@pytest.mark.parametrize("format", ["csv", "xlsx"])
def test_export_filter_and_safe_cells(db_client, transfer_context, role, format):
    transfer_context(role)
    create(
        db_client,
        display_name="=HYPERLINK(test)",
        phone="+79991234567",
        tax_id="00123",
        status="active",
    )
    create(db_client, display_name="Other", status="potential")
    result = db_client.get(
        "/api/v1/clients/export", params={"format": format, "status": "active"}
    )
    assert result.status_code == 200
    assert result.headers["cache-control"] == "no-store"
    if format == "csv":
        rows = list(csv.DictReader(io.StringIO(result.content.decode("utf-8-sig"))))
        assert len(rows) == 1
        assert rows[0]["display_name"].startswith("'=")
        assert rows[0]["phone"].startswith("'+")
        assert rows[0]["tax_id"] == "00123"
    else:
        workbook = load_workbook(io.BytesIO(result.content), data_only=False)
        rows = list(workbook.active)
        headers = [cell.value for cell in rows[0]]
        assert len(rows) == 2
        name = rows[1][headers.index("display_name")]
        assert name.data_type == "s" and name.value == "=HYPERLINK(test)"
        assert rows[1][headers.index("tax_id")].value == "00123"
        workbook.close()


def test_archived_import_and_xlsx_roundtrip(db_client, transfer_context):
    transfer_context()
    content = b"client_type,display_name,status\ncompany,Archived,archived\n"
    assert upload(db_client, content, dry_run="false").json()["imported_count"] == 1
    response = db_client.get("/api/v1/clients", params={"status": "archived"}).json()
    assert response["items"][0]["archived_at"]
    exported = db_client.get("/api/v1/clients/export?format=xlsx").content
    check = upload(db_client, exported, "clients.xlsx", XLSX_MIME).json()
    assert not check["errors"] and check["requires_duplicate_confirmation"]


def test_permissions_and_csrf(db_client, client, transfer_context):
    data = b"client_type,display_name\ncompany,Test\n"
    assert upload(client, data).status_code == 401
    assert client.get("/api/v1/clients/export").status_code == 401
    transfer_context("sales")
    assert upload(db_client, data).status_code == 403
    transfer_context()
    assert (
        db_client.post(
            "/api/v1/clients/import", files={"file": ("a.csv", data, "text/csv")}
        ).status_code
        == 403
    )


@pytest.mark.parametrize(
    "data,name,mime",
    [
        (b"garbage", "a.csv", "text/csv"),
        (
            b"client_type,display_name,owner_user_id\ncompany,Test,123\n",
            "a.csv",
            "text/csv",
        ),
        (b"client_type,client_type\ncompany,Test\n", "a.csv", "text/csv"),
        (b"client_type,display_name\ncompany,Test\n", "a.csv", "application/pdf"),
        (b"not a zip", "a.xlsx", XLSX_MIME),
        (b"%PDF", "a.pdf", "application/pdf"),
        (b"\xff\xfe", "a.csv", "text/csv"),
    ],
)
def test_bad_files(db_client, transfer_context, data, name, mime):
    transfer_context()
    result = upload(db_client, data, name, mime)
    assert result.status_code == 400, result.text


def test_xlsx_formula_and_zip_limits(db_client, transfer_context):
    transfer_context()
    assert (
        upload(
            db_client,
            xlsx([["client_type", "display_name"], ["company", "=1+1"]]),
            "a.xlsx",
            XLSX_MIME,
        ).status_code
        == 400
    )
    data = io.BytesIO()
    with ZipFile(data, "w", ZIP_DEFLATED) as archive:
        archive.writestr("large.xml", b"x" * (21 * 1024 * 1024))
    assert upload(db_client, data.getvalue(), "a.xlsx", XLSX_MIME).status_code == 400


def test_xlsx_entities_rejected(db_client, transfer_context):
    transfer_context()
    original = xlsx([["client_type", "display_name"], ["company", "Test"]])
    output = io.BytesIO()
    with (
        ZipFile(io.BytesIO(original)) as source,
        ZipFile(output, "w", ZIP_DEFLATED) as target,
    ):
        for name in source.namelist():
            content = source.read(name)
            if name == "xl/worksheets/sheet1.xml":
                content = content.replace(
                    b"<worksheet",
                    b'<!DOCTYPE worksheet [<!ENTITY unsafe "entity">]><worksheet',
                    1,
                )
                content = content.replace(b"<t>Test</t>", b"<t>&unsafe;</t>")
            target.writestr(name, content)
    result = upload(db_client, output.getvalue(), "a.xlsx", XLSX_MIME)
    assert result.status_code == 400


def test_csv_bom_semicolon_and_multiline(db_client, transfer_context):
    transfer_context()
    content = '\ufeffclient_type;display_name;notes\r\ncompany;Тест;"Line one\nLine two"\r\n'.encode()
    result = upload(db_client, content, dry_run="false")
    assert result.status_code == 200 and result.json()["imported_count"] == 1
    assert (
        db_client.get("/api/v1/clients").json()["items"][0]["notes"]
        == "Line one\nLine two"
    )


def test_transfer_limits(db_client, app, transfer_context):
    transfer_context()
    settings = get_settings()
    app.dependency_overrides[get_settings] = lambda: settings.model_copy(
        update={"max_upload_size_bytes": 10}
    )
    assert (
        upload(db_client, b"client_type,display_name\ncompany,Test\n").status_code
        == 413
    )
    app.dependency_overrides[get_settings] = lambda: settings.model_copy(
        update={"client_transfer_max_rows": 1}
    )
    assert (
        upload(
            db_client, b"client_type,display_name\ncompany,A\ncompany,B\n"
        ).status_code
        == 400
    )
    create(db_client, display_name="One")
    create(db_client, display_name="Two")
    assert db_client.get("/api/v1/clients/export").status_code == 400


def test_batch_rollback(db_client, app, db_session, transfer_context, monkeypatch):
    from app.modules.clients import repository

    transfer_context()
    connection = db_session.connection()

    def request_db():
        with Session(
            bind=connection, join_transaction_mode="create_savepoint"
        ) as session:
            yield session

    app.dependency_overrides[get_db] = request_db
    original = repository.add_audit
    calls = 0

    def fail(*args, **kwargs):
        nonlocal calls
        original(*args, **kwargs)
        args[0].flush()
        calls += 1
        if calls == 2:
            raise RuntimeError("simulated batch failure")

    monkeypatch.setattr(repository, "add_audit", fail)
    result = upload(
        db_client,
        b"client_type,display_name\ncompany,One\ncompany,Two\n",
        dry_run="false",
    )
    assert result.status_code == 500
    assert db_session.scalar(select(func.count()).select_from(Client)) == 0
    assert db_session.scalar(select(func.count()).select_from(AuditLog)) == 0
