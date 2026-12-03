"""Tests for error responses, request IDs, upload limits and logging setup."""

import json
import logging

import pytest
from fastapi.testclient import TestClient

from app.ai import factory
from app.config import get_settings
from app.errors import ConfigurationError
from app.logging_config import JsonFormatter, request_id_var
from app.main import create_app


def test_domain_error_has_uniform_body_and_request_id(client):
    r = client.get("/api/sessions/does-not-exist")
    assert r.status_code == 404
    body = r.json()
    assert body["code"] == "not_found"
    assert body["detail"].startswith("Not found")
    assert body["request_id"] == r.headers["x-request-id"]


def test_incoming_request_id_is_echoed_and_unsafe_one_replaced(client):
    r = client.get("/api/health", headers={"X-Request-ID": "lb-123.abc"})
    assert r.headers["x-request-id"] == "lb-123.abc"
    r = client.get("/api/health", headers={"X-Request-ID": "bad id\n<script>"})
    assert r.headers["x-request-id"] != "bad id\n<script>"
    assert len(r.headers["x-request-id"]) == 16


def test_locked_submit_keeps_lock_payload(client):
    snap = client.post(
        "/api/sessions",
        json={
            "product_id": "demo_term_plan_v2_1",
            "scenario_id": "kanpur_hinglish_term",
            "consent": True,
        },
    ).json()
    r = client.post(f"/api/sessions/{snap['session']['id']}/submit")
    assert r.status_code == 423
    assert r.json()["code"] == "submission_locked"
    assert r.json()["lock"]["locked"] is True


def test_unhandled_exception_returns_generic_500():
    app = create_app()

    @app.get("/api/_boom")
    def boom() -> None:
        raise RuntimeError("secret internal detail")

    with TestClient(app) as c:
        r = c.get("/api/_boom")
    assert r.status_code == 500
    assert r.json()["code"] == "internal_error"
    assert "secret" not in r.text
    assert r.json()["request_id"] == r.headers["x-request-id"]


def test_voice_note_limits(client):
    snap = client.post(
        "/api/sessions",
        json={
            "product_id": "demo_term_plan_v2_1",
            "scenario_id": "kanpur_hinglish_term",
            "consent": True,
        },
    ).json()
    sid = snap["session"]["id"]
    too_short = client.post(
        f"/api/verify/{sid}/confirm-voice", content=b"\0" * 100
    )
    assert too_short.status_code == 422
    assert too_short.json()["code"] == "invalid_input"
    too_long = client.post(
        f"/api/verify/{sid}/confirm-voice", content=b"\0" * (16_000 * 2 * 61)
    )
    assert too_long.status_code == 413
    assert too_long.json()["code"] == "payload_too_large"


def test_ready_probe(client):
    r = client.get("/api/ready")
    assert r.status_code == 200
    assert r.json() == {"status": "ready", "provider": "mock"}


def test_json_formatter_includes_request_id_and_extra():
    token = request_id_var.set("req-42")
    try:
        record = logging.LogRecord(
            "bimasetu.test",
            logging.INFO,
            __file__,
            1,
            "hello %s",
            ("world",),
            None,
        )
        record.request_id = request_id_var.get()
        record.http_status = 201
        line = json.loads(JsonFormatter().format(record))
    finally:
        request_id_var.reset(token)
    assert line["message"] == "hello world"
    assert line["severity"] == "INFO"
    assert line["request_id"] == "req-42"
    assert line["http_status"] == 201


def test_production_without_gemini_key_fails_fast(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    get_settings.cache_clear()
    factory.get_provider.cache_clear()
    try:
        with pytest.raises(ConfigurationError):
            factory.get_provider()
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()
        factory.get_provider.cache_clear()
