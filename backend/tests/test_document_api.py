from datetime import datetime, timedelta, timezone
from uuid import uuid4
import pytest
from sqlalchemy import select, func
from app.core.config import get_settings
from app.core.security import token_hash
from app.modules.auth.models import UserSession
from app.modules.audit.models import AuditLog
from app.modules.documents.models import Document
from app.modules.documents.storage import LocalStorage
from app.modules.users.models import User
from test_document_storage import pdf_bytes, office_bytes


@pytest.fixture
def api(db_client, db_session, deal_data, tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "local_storage_path", str(tmp_path / "objects"))
    data = deal_data
    actors = dict(admin=data["admin"], sales=data["owner"])
    for role in ("manager", "other"):
        user = User(
            email=f"{uuid4()}@example.com",
            full_name=role,
            role="sales" if role == "other" else role,
            password_hash="test-only",
        )
        db_session.add(user)
        db_session.flush()
        actors[role] = user
    own = data["make"]()
    foreign = data["make"](owner_user_id=actors["other"].id)

    def login(role="sales"):
        token = str(uuid4())
        db_session.add(
            UserSession(
                user_id=actors[role].id,
                session_token_hash=token_hash(token),
                expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
            )
        )
        db_session.flush()
        db_client.cookies.set("crm_session", token)
        return {
            "X-CSRF-Token": db_client.post("/api/v1/auth/csrf").json()["csrf_token"]
        }

    def upload(
        role="sales",
        content=None,
        filename="Договор.pdf",
        mime="application/pdf",
        **changes,
    ):
        payload = dict(document_type="contract", title=" Договор ", deal_id=str(own.id))
        payload.update(changes)
        return db_client.post(
            "/api/v1/documents/upload",
            data=payload,
            files={
                "file": (filename, pdf_bytes() if content is None else content, mime)
            },
            headers=login(role),
        )

    return dict(
        client=db_client,
        db=db_session,
        data=data,
        actors=actors,
        own=own,
        foreign=foreign,
        login=login,
        upload=upload,
        root=tmp_path / "objects",
    )


def count(api, action):
    return api["db"].scalar(
        select(func.count()).select_from(AuditLog).where(AuditLog.action == action)
    )


@pytest.mark.parametrize("role", ["admin", "manager", "sales"])
def test_roundtrip_archive_and_deal_client_rule(api, role):
    response = api["upload"](role)
    assert response.status_code == 201, response.text
    row = response.json()
    url = "/api/v1/documents/" + row["id"]
    assert row["title"] == "Договор" and row["uploaded_by"] == str(
        api["actors"][role].id
    )
    assert "storage_key" not in row and row["client_id"] is None
    assert api["client"].get(url).json() == row
    r = api["client"].get(url + "/download")
    assert r.status_code == 200 and r.content == pdf_bytes()
    assert (
        r.headers["cache-control"] == "private, no-store"
        and r.headers["x-content-type-options"] == "nosniff"
    )
    assert "filename*=UTF-8" in r.headers["content-disposition"]
    assert api["client"].get("/api/v1/documents").json()["total"] == 1
    for path in (f"/clients/{api['data']['client'].id}", f"/deals/{api['own'].id}"):
        assert (
            api["client"].get("/api/v1" + path + "/documents").json()["items"][0]["id"]
            == row["id"]
        )
    h = api["login"](role)
    archived = api["client"].post(url + "/archive", headers=h)
    assert archived.status_code == 200 and archived.json()["archived_at"]
    assert api["client"].post(url + "/archive", headers=h).json() == archived.json()
    assert count(api, "document.uploaded") == count(api, "document.archived") == 1
    assert api["client"].get(url + "/download").content == r.content
    assert len(list(api["root"].iterdir())) == 1
    h = api["login"]("admin")
    r = api["client"].patch(
        f"/api/v1/deals/{api['own'].id}",
        json={"client_id": str(api["data"]["other"].id)},
        headers=h,
    )
    assert (
        r.status_code == 409 and r.json()["error"]["code"] == "DOCUMENT_CLIENT_MISMATCH"
    )


def test_scope_before_count_and_pagination(api):
    own = api["upload"]().json()
    foreign = api["upload"]("other", deal_id=str(api["foreign"].id)).json()
    unlinked = api["upload"](
        "manager", deal_id="", client_id=str(api["data"]["client"].id)
    ).json()
    assert "id" in unlinked, unlinked
    api["login"]()
    for path in ("/documents", f"/clients/{api['data']['client'].id}/documents"):
        r = api["client"].get("/api/v1" + path + "?page_size=1").json()
        assert r["total"] == 1 and r["items"][0]["id"] == own["id"]
        assert (
            api["client"].get("/api/v1" + path + "?page_size=1&page=2").json()["items"]
            == []
        )
    for id in (foreign["id"], unlinked["id"], str(uuid4())):
        url = "/api/v1/documents/" + id
        for suffix in ("", "/download"):
            assert api["client"].get(url + suffix).status_code == 404
        assert (
            api["client"].post(url + "/archive", headers=api["login"]()).status_code
            == 404
        )
    assert (
        api["client"].get(f"/api/v1/deals/{api['foreign'].id}/documents").status_code
        == 404
    )
    api["login"]("manager")
    assert api["client"].get("/api/v1/documents").json()["total"] == 3
    assert (
        api["upload"](
            "sales", deal_id="", client_id=str(api["data"]["client"].id)
        ).status_code
        == 403
    )


@pytest.mark.parametrize(
    "changes,status",
    [
        ({"document_type": "invoice"}, 422),
        ({"document_type": "other"}, 422),
        ({"title": "  "}, 422),
        ({"deal_id": "", "client_id": ""}, 422),
        ({"deal_id": "bad"}, 422),
        ({"client_id": str(uuid4())}, 409),
        ({"storage_key": "../x"}, 422),
        ({"filename": "../a.pdf"}, 422),
        ({"mime": "text/plain"}, 422),
        ({"content": b"%PDF- fake"}, 422),
    ],
)
def test_invalid_upload_has_no_side_effects(api, changes, status):
    r = api["upload"](**changes)
    assert r.status_code == status, r.text
    assert count(api, "document.uploaded") == 0
    assert api["db"].scalar(select(func.count()).select_from(Document)) == 0
    assert not list(api["root"].iterdir())


@pytest.mark.parametrize("kind", [".docx", ".xlsx"])
def test_office_upload(api, kind):
    from app.modules.documents.file_validation import MIMES

    r = api["upload"](
        content=office_bytes(kind),
        filename="file" + kind,
        mime=MIMES[kind],
        document_type="commercial_offer",
    )
    assert r.status_code == 201, r.text


def test_missing_foreign_mismatch_archived_context(api):
    assert api["upload"](deal_id=str(uuid4())).status_code == 404
    assert api["upload"](deal_id=str(api["foreign"].id)).status_code == 404
    assert api["upload"](client_id=str(api["data"]["other"].id)).status_code == 409
    assert api["upload"]("admin", deal_id="", client_id=str(uuid4())).status_code == 404
    api["own"].archived_at = datetime.now(timezone.utc)
    api["db"].flush()
    assert api["upload"]().json()["error"]["code"] == "DEAL_ARCHIVED"
    api["data"]["client"].status = "archived"
    api["data"]["client"].archived_at = datetime.now(timezone.utc)
    api["db"].flush()
    assert (
        api["upload"](
            "admin", deal_id="", client_id=str(api["data"]["client"].id)
        ).json()["error"]["code"]
        == "CLIENT_ARCHIVED"
    )


def test_file_size_boundary(api, monkeypatch):
    monkeypatch.setattr(get_settings(), "max_upload_size_bytes", len(pdf_bytes()))
    assert api["upload"]().status_code == 201
    assert api["upload"](content=pdf_bytes() + b" ").status_code == 413
    assert count(api, "document.uploaded") == 1


def test_csrf_auth_missing_file_and_paging(api):
    for path in (
        "/documents",
        "/documents/" + str(uuid4()),
        "/documents/" + str(uuid4()) + "/download",
        f"/clients/{api['data']['client'].id}/documents",
        f"/deals/{api['own'].id}/documents",
    ):
        assert api["client"].get("/api/v1" + path).status_code == 401
    api["login"]()
    assert (
        api["client"]
        .post(
            "/api/v1/documents/upload",
            data={},
            files={"file": ("a.pdf", pdf_bytes(), "application/pdf")},
        )
        .status_code
        == 403
    )
    assert (
        api["client"].post("/api/v1/documents/" + str(uuid4()) + "/archive").status_code
        == 403
    )
    for query in ("page=0", "page_size=101"):
        assert api["client"].get("/api/v1/documents?" + query).status_code == 422
    assert api["client"].get(f"/api/v1/clients/{uuid4()}/documents").status_code == 404


def test_reassignment_changes_scope_including_archived(api):
    row = api["upload"]().json()
    url = "/api/v1/documents/" + row["id"]
    api["client"].post(url + "/archive", headers=api["login"]())
    h = api["login"]("admin")
    assert (
        api["client"]
        .patch(
            f"/api/v1/deals/{api['own'].id}",
            json={"owner_user_id": str(api["actors"]["other"].id)},
            headers=h,
        )
        .status_code
        == 200
    )
    api["login"]()
    assert api["client"].get(url).status_code == 404
    api["login"]("other")
    assert api["client"].get(url + "/download").status_code == 200


def test_failed_audit_compensates_file_and_database(api, monkeypatch):
    from app.modules.documents import repository

    api["db"].commit()

    def fail(*args, **kwargs):
        raise RuntimeError("audit failure")

    monkeypatch.setattr(repository, "audit", fail)
    assert api["upload"]().status_code == 500
    assert not list(api["root"].iterdir())
    assert api["db"].scalar(select(func.count()).select_from(Document)) == 0


def test_missing_storage_file_returns_safe_error(api):
    row = api["upload"]().json()
    for path in api["root"].iterdir():
        path.unlink()
    r = api["client"].get("/api/v1/documents/" + row["id"] + "/download")
    assert r.status_code == 503 and str(api["root"]) not in r.text


def test_archive_audit_failure_rolls_back(api, monkeypatch):
    from app.modules.documents import repository

    row = api["upload"]().json()
    h = api["login"]()
    api["db"].commit()

    def fail(*args, **kwargs):
        raise RuntimeError("audit failure")

    monkeypatch.setattr(repository, "audit", fail)
    assert (
        api["client"]
        .post("/api/v1/documents/" + row["id"] + "/archive", headers=h)
        .status_code
        == 500
    )
    api["db"].rollback()
    assert (
        api["client"].get("/api/v1/documents/" + row["id"]).json()["archived_at"]
        is None
    )
    assert count(api, "document.archived") == 0


def test_bounded_multipart_with_and_without_content_length(api, monkeypatch):
    monkeypatch.setattr(get_settings(), "max_upload_size_bytes", 100)
    for chunked in (False, True):
        h = api["login"]()
        body = b"x" * (100 + 65536 + 1)
        content = iter([body[:100], body[100:]]) if chunked else body
        r = api["client"].post(
            "/api/v1/documents/upload",
            content=content,
            headers={**h, "Content-Type": "multipart/form-data; boundary=limit"},
        )
        assert r.status_code == 413, r.text
    assert count(api, "document.uploaded") == 0


def test_foreign_download_never_opens_storage(api, monkeypatch):
    row = api["upload"]("other", deal_id=str(api["foreign"].id)).json()
    api["login"]()

    def forbidden(*args, **kwargs):
        raise AssertionError("storage accessed before permission check")

    monkeypatch.setattr(LocalStorage, "open", forbidden)
    assert (
        api["client"].get("/api/v1/documents/" + row["id"] + "/download").status_code
        == 404
    )


def test_commit_failure_compensates_upload(api, monkeypatch):
    api["db"].commit()

    def fail():
        raise RuntimeError("commit failure")

    monkeypatch.setattr(api["db"], "commit", fail)
    assert api["upload"]().status_code == 500
    assert not list(api["root"].iterdir())
    assert api["db"].scalar(select(func.count()).select_from(Document)) == 0


def test_unconfigured_storage_fails_closed(api, monkeypatch):
    monkeypatch.setattr(get_settings(), "file_storage_backend", "s3")
    assert api["upload"]().status_code == 503
    assert api["db"].scalar(select(func.count()).select_from(Document)) == 0
