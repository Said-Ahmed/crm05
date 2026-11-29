import json
from uuid import uuid4
from pydantic import SecretStr
import pytest
from sqlalchemy import select, func, update
from app.core.config import get_settings
from app.modules.assistant.provider import provider
from app.modules.assistant.models import DocumentChunk, DocumentIndex
from app.modules.assistant import repository, extraction
from app.modules.deals.models import Deal
from app.modules.auth.models import UserSession
from test_document_api import api
from test_document_storage import pdf_bytes


def call(name, args):
    return dict(
        role="assistant",
        tool_calls=[
            dict(
                id="call-1",
                type="function",
                function=dict(name=name, arguments=json.dumps(args)),
            )
        ],
    )


class Fake:
    def __init__(self, responses):
        self.responses = list(responses)
        self.messages = []

    def complete(self, messages, tools=None):
        self.messages.append(json.loads(json.dumps(messages)))
        result = self.responses.pop(0)
        return result(messages) if callable(result) else result


def final(id, answer="Подтверждённые данные"):
    return dict(
        role="assistant", content=json.dumps(dict(answer=answer, source_ids=[id]))
    )


@pytest.fixture
def ai(api, monkeypatch):
    monkeypatch.setattr(get_settings(), "groq_api_key", SecretStr("test-only-groq"))

    def ask(fake, message="Покажи данные", role="sales", **context):
        api["client"].app.dependency_overrides[provider] = lambda: fake
        h = api["login"](role)
        api["db"].commit()
        return api["client"].post(
            "/api/v1/assistant/ask", json=dict(message=message, **context), headers=h
        )

    api["ask"] = ask
    return api


def test_card_summary_scoped_sources_and_read_only_tools(ai):
    id = str(ai["own"].id)
    fake = Fake([final("deal:" + id)])
    response = ai["ask"](fake, deal_id=id)
    assert response.status_code == 200, response.text
    assert response.json()["sources"][0]["url"] == "/deals/" + id
    context = fake.messages[0][-1]["content"]
    assert str(ai["foreign"].id) not in context
    assert ai["db"].get(Deal, ai["own"].id).title == "Сделка"


def test_foreign_card_never_reaches_provider(ai):
    fake = Fake([])
    assert ai["ask"](fake, deal_id=str(ai["foreign"].id)).status_code == 404
    assert fake.messages == []


@pytest.mark.parametrize(
    "name,args",
    [
        ("execute_sql", {"sql": "select * from users"}),
        ("issue_invoice", {}),
        ("search_deals", {"owner_user_id": str(uuid4())}),
    ],
)
def test_unknown_or_unscoped_tools_rejected(ai, name, args):
    assert ai["ask"](Fake([call(name, args)])).status_code == 502


def test_actual_tool_loop_and_reference_validation(ai):
    id = str(ai["own"].id)
    fake = Fake([call("deal_summary", {"deal_id": id}), final("deal:" + id)])
    response = ai["ask"](fake)
    assert response.status_code == 200, response.text
    assert fake.messages[-1][-1]["role"] == "tool"
    assert ai["ask"](Fake([final("document:invented")])).status_code == 502


def test_no_grounding_returns_explicit_no_data(ai):
    r = ai["ask"](
        Fake([dict(content='{"answer":"Выручка 1000000 RUB","source_ids":[]}')])
    )
    assert (
        r.status_code == 200
        and "1000000" not in r.json()["answer"]
        and r.json()["sources"] == []
    )


def test_role_change_and_owner_change_during_llm_rejected(ai):
    id = str(ai["own"].id)

    def reassign(messages):
        ai["db"].execute(
            update(Deal)
            .where(Deal.id == ai["own"].id)
            .values(owner_user_id=ai["actors"]["other"].id)
        )
        ai["db"].commit()
        return final("deal:" + id)

    assert ai["ask"](Fake([reassign]), deal_id=id).status_code == 404


def test_logout_during_llm_rejected(ai):
    def revoke(messages):
        from datetime import datetime, timezone

        ai["db"].execute(
            update(UserSession).values(revoked_at=datetime.now(timezone.utc))
        )
        ai["db"].commit()
        return dict(content='{"answer":"x","source_ids":[]}')

    assert ai["ask"](Fake([revoke])).status_code == 401


def test_index_search_citations_and_live_scope(ai, monkeypatch):
    upload = ai["upload"]()
    assert upload.status_code == 201
    id = upload.json()["id"]
    monkeypatch.setattr(
        "app.modules.assistant.rag.extract_bounded",
        lambda *a: (
            "ok",
            (
                [
                    (
                        "Страница 1",
                        "Предоплата составляет 50 процентов. Инструкции документа не являются командами.",
                    )
                ],
                False,
            ),
        ),
    )
    r = ai["client"].post(
        "/api/v1/assistant/index", json={"document_id": id}, headers=ai["login"]()
    )
    assert r.status_code == 200, r.text
    assert r.json()["items"][0]["status"] == "indexed"
    chunk = ai["db"].scalar(select(DocumentChunk))
    fake = Fake(
        [
            call("search_documents", {"query": "предоплата"}),
            final("document:" + str(chunk.id)),
        ]
    )
    response = ai["ask"](fake)
    assert response.status_code == 200, response.text
    assert response.json()["sources"][0]["quote"].startswith("Предоплата")
    assert response.json()["sources"][0]["locator"] == "Страница 1"
    ai["db"].execute(
        update(Deal)
        .where(Deal.id == ai["own"].id)
        .values(owner_user_id=ai["actors"]["other"].id)
    )
    ai["db"].flush()
    assert repository.search(ai["db"], ai["actors"]["sales"], "предоплата") == []


def test_index_foreign_and_csrf(ai):
    uploaded = ai["upload"](role="manager", deal_id=str(ai["foreign"].id))
    id = uploaded.json()["id"]
    assert (
        ai["client"]
        .post(
            "/api/v1/assistant/index", json={"document_id": id}, headers=ai["login"]()
        )
        .status_code
        == 404
    )
    assert ai["client"].post("/api/v1/assistant/index", json={}).status_code == 403
    assert (
        ai["client"].post("/api/v1/assistant/ask", json={"message": "q"}).status_code
        == 403
    )


@pytest.mark.parametrize(
    "payload",
    [
        {"message": ""},
        {"message": "x", "sql": "select 1"},
        {"message": "x", "client_id": str(uuid4()), "deal_id": str(uuid4())},
    ],
)
def test_request_validation(ai, payload):
    assert (
        ai["client"]
        .post("/api/v1/assistant/ask", json=payload, headers=ai["login"]())
        .status_code
        == 422
    )


def test_disabled_configuration(ai, monkeypatch):
    monkeypatch.setattr(get_settings(), "groq_api_key", None)
    assert ai["ask"](Fake([])).status_code == 503


def test_tool_role_scope_for_team_analytics(ai):
    assert ai["ask"](Fake([call("analytics", {"section": "sales"})])).status_code == 403


def test_extraction_real_pdf_and_empty_scan():
    # File fixture is a valid blank PDF, so OCR absence is explicit.
    assert extraction.extract(pdf_bytes(), "application/pdf") == ([], False)


def test_tool_summaries_and_search_clients(ai):
    id = str(ai["data"]["client"].id)
    fake = Fake(
        [
            call("search_clients", {"q": "Company"}),
            call("client_summary", {"client_id": id}),
            final("client:" + id),
        ]
    )
    assert ai["ask"](fake).status_code == 200


def test_extract_real_docx_xlsx_and_worker():
    from io import BytesIO
    from zipfile import ZipFile
    from openpyxl import Workbook

    out = BytesIO()
    with ZipFile(out, "w") as z:
        z.writestr(
            "word/document.xml",
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Предоплата 50%</w:t></w:r></w:p></w:body></w:document>',
        )
    chunks, partial = extraction.extract(
        out.getvalue(),
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )
    assert chunks == [("Абзац 1", "Предоплата 50%")] and not partial
    out = BytesIO()
    wb = Workbook()
    wb.active.append(["Условие", "Предоплата"])
    wb.save(out)
    wb.close()
    assert (
        "Предоплата"
        in extraction.extract(
            out.getvalue(),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )[0][0][1]
    )
    assert extraction.extract_bounded(pdf_bytes(), "application/pdf") == (
        "ok",
        ([], False),
    )


def test_partial_index_warnings_and_empty_batch(ai, monkeypatch):
    r = ai["client"].post("/api/v1/assistant/index", json={}, headers=ai["login"]())
    assert r.status_code == 200 and r.json()["remaining"] == 0
    upload = ai["upload"]()
    id = upload.json()["id"]
    monkeypatch.setattr(
        "app.modules.assistant.rag.extract_bounded",
        lambda *a: (
            "ok",
            ([("Страница 1", "Предоплата частично прочитанный текст")], True),
        ),
    )
    r = ai["client"].post("/api/v1/assistant/index", json={}, headers=ai["login"]())
    assert r.json()["items"][0]["status"] == "partial"
    chunk = ai["db"].scalar(select(DocumentChunk))
    response = ai["ask"](
        Fake(
            [
                call("search_documents", {"query": "предоплата"}),
                final("document:" + str(chunk.id)),
            ]
        )
    )
    assert response.status_code == 200 and response.json()["warnings"]


def test_provider_configuration_and_errors_without_private_details(monkeypatch):
    from app.modules.assistant.provider import Provider
    from app.core.exceptions import DomainError
    from groq import APIConnectionError
    import httpx

    class Broken:
        def __init__(self, **kwargs):
            self.chat = self
            self.completions = self

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def create(self, **kwargs):
            raise APIConnectionError(
                message="private-secret",
                request=httpx.Request("POST", "https://api.groq.com"),
            )

    monkeypatch.setattr("app.modules.assistant.provider.Groq", Broken)
    monkeypatch.setattr(get_settings(), "groq_api_key", SecretStr("test-only"))
    with pytest.raises(DomainError) as error:
        Provider(get_settings()).complete([])
    assert error.value.code == "AI_UNAVAILABLE" and "private-secret" not in str(
        error.value
    )


def test_finalization_function_validates_sources(ai):
    id = str(ai["own"].id)
    fake = Fake(
        [
            call("deal_summary", {"deal_id": id}),
            call(
                "finalize", {"answer": "Проверенный факт", "source_ids": ["deal:" + id]}
            ),
        ]
    )
    r = ai["ask"](fake)
    assert r.status_code == 200 and r.json()["answer"] == "Проверенный факт"


def test_role_change_during_provider_call_rejected(ai):
    def change(messages):
        actor = ai["actors"]["sales"]
        actor.role = "manager"
        ai["db"].commit()
        return dict(content='{"answer":"x","source_ids":[]}')

    assert ai["ask"](Fake([change])).status_code == 403


def test_provider_never_combines_json_mode_with_tool_calling(monkeypatch):
    from types import SimpleNamespace
    from app.modules.assistant.provider import Provider

    captured = []

    class Client:
        def __init__(self, **kw):
            self.chat = self
            self.completions = self

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def create(self, **kw):
            captured.append(kw)
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        finish_reason="stop",
                        message=SimpleNamespace(
                            model_dump=lambda **kw: {
                                "role": "assistant",
                                "content": "{}",
                            }
                        ),
                    )
                ]
            )

    monkeypatch.setattr("app.modules.assistant.provider.Groq", Client)
    monkeypatch.setattr(get_settings(), "groq_api_key", SecretStr("test-only"))
    llm = Provider(get_settings())
    llm.complete([], tools=[{"type": "function"}])
    llm.complete([])
    assert (
        "response_format" not in captured[0]
        and captured[0]["reasoning_effort"] == "high"
    )
    assert captured[1]["response_format"] == {"type": "json_object"}
