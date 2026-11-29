import io
import json
import logging

import pytest
from fastapi import HTTPException
from pydantic import BaseModel
from sqlalchemy.exc import OperationalError
from app.core.database import get_db
from app.core.exceptions import DomainError
from app.core.logging import JsonFormatter


@pytest.mark.parametrize(
    "status,code", [(401, "UNAUTHORIZED"), (403, "FORBIDDEN"), (409, "CONFLICT")]
)
def test_http_errors(app, client, status, code):
    @app.get("/test-http")
    def endpoint():
        raise HTTPException(status, "private detail", headers={"X-Test": "yes"})

    response = client.get("/test-http")
    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert response.headers["X-Test"] == "yes"
    assert "private detail" not in response.text


def test_domain_error(app, client):
    @app.get("/test-domain")
    def endpoint():
        raise DomainError("INVALID_STATE", "Недопустимое состояние", 409)

    assert client.get("/test-domain").json()["error"] == {
        "code": "INVALID_STATE",
        "message": "Недопустимое состояние",
        "details": [],
    }


def test_validation(app, client):
    class Payload(BaseModel):
        count: int

    @app.post("/test-validation")
    def endpoint(payload: Payload):
        return payload

    response = client.post("/test-validation", json={"count": "secret-value"})
    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == "body.count"
    assert "secret-value" not in response.text


def test_unhandled_error(app, client):
    @app.get("/test-crash")
    def endpoint():
        raise RuntimeError("password=secret")

    response = client.get("/test-crash")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL_ERROR"
    assert "secret" not in response.text


def test_not_found_and_method(client):
    assert client.get("/missing").json()["error"]["code"] == "NOT_FOUND"
    assert client.post("/api/v1/health").status_code == 405


def test_health_success(app, client):
    class Database:
        def execute(self, statement):
            return 1

    app.dependency_overrides[get_db] = lambda: Database()
    assert client.get("/api/v1/health").json() == {"status": "ok"}


def test_health_failure(app, client):
    class Database:
        def execute(self, statement):
            raise OperationalError("SELECT 1", {}, Exception("secret"))

    app.dependency_overrides[get_db] = lambda: Database()
    response = client.get("/api/v1/health")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "DATABASE_UNAVAILABLE"


def test_openapi(client):
    schema = client.get("/openapi.json").json()
    health = schema["paths"]["/api/v1/health"]["get"]
    assert health["tags"] == ["health"]
    assert "503" in health["responses"]
    assert client.get("/docs").status_code == 200


def test_json_logging(client):
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    logger = logging.getLogger("crm")
    logger.addHandler(handler)
    try:
        client.get("/missing?password=secret", headers={"Authorization": "secret"})
    finally:
        logger.removeHandler(handler)
    event = json.loads(stream.getvalue())
    assert event["event"] == "http_request"
    assert event["status"] == 404
    assert "secret" not in stream.getvalue()
