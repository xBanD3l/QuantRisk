import json
import time

import jwt
import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import get_settings
from backend.app.main import app

SECRET = "test-secret-that-is-at-least-32-bytes-long"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SUPABASE_JWT_SECRET", SECRET)
    monkeypatch.setattr(get_settings(), "data_dir", tmp_path)
    records = [
        {"analysis_id": "a1", "user_id": "alice"},
        {"analysis_id": "b1", "user_id": "bob"},
        {"analysis_id": "anon"},
        {"analysis_id": "a2", "user_id": "alice"},
    ]
    (tmp_path / "forecasts.json").write_text(json.dumps(records), encoding="utf-8")
    return TestClient(app)


def auth(user_id):
    claims = {"sub": user_id, "aud": "authenticated", "exp": int(time.time()) + 60}
    return {"Authorization": f"Bearer {jwt.encode(claims, SECRET, algorithm='HS256')}"}


def ids(response):
    return [record["analysis_id"] for record in response.json()]


def test_signed_out_is_rejected(client):
    assert client.get("/api/forecasts").status_code == 401


def test_bad_token_is_rejected(client):
    response = client.get("/api/forecasts", headers={"Authorization": "Bearer nope"})
    assert response.status_code == 401


def test_user_sees_only_their_own_newest_first(client):
    assert ids(client.get("/api/forecasts", headers=auth("alice"))) == ["a2", "a1"]


def test_user_with_nothing_saved_gets_empty_list(client):
    assert ids(client.get("/api/forecasts", headers=auth("carol"))) == []


def test_missing_server_secret_fails_closed(client, monkeypatch):
    monkeypatch.delenv("SUPABASE_JWT_SECRET")
    monkeypatch.delenv("JWT_SECRET", raising=False)
    assert client.get("/api/forecasts", headers=auth("alice")).status_code == 401
