import time

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

from backend.app import auth
from backend.app.core.config import get_settings
from backend.app.main import app
from backend.app.services import remote_storage

KEY = ec.generate_private_key(ec.SECP256R1())
ISSUER = f"{auth.DEFAULT_SUPABASE_URL}/auth/v1"


class FakeJwks:
    def __init__(self, error=None):
        self.error = error

    def get_signing_key_from_jwt(self, token):
        if self.error:
            raise self.error
        return type("Key", (), {"key": KEY.public_key()})()


@pytest.fixture
def client(tmp_path, monkeypatch):
    for name in ("SUPABASE_URL", "SUPABASE_JWT_SECRET", "JWT_SECRET"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(get_settings(), "data_dir", tmp_path)
    monkeypatch.setattr(auth, "_jwks_client", lambda url: FakeJwks())
    return TestClient(app)


def token(key=KEY, **overrides):
    claims = {"sub": "alice", "aud": "authenticated", "iss": ISSUER, "exp": int(time.time()) + 60}
    claims.update(overrides)
    return jwt.encode(claims, key, algorithm="ES256")


def bearer(value):
    return {"Authorization": f"Bearer {value}"}


def test_es256_token_is_accepted(client):
    assert client.get("/api/forecasts", headers=bearer(token())).status_code == 200
    assert client.get("/api/users/me", headers=bearer(token())).status_code == 200


@pytest.mark.parametrize(
    "bad",
    [
        {"exp": 1},
        {"aud": "anon"},
        {"iss": "https://someone-else.supabase.co/auth/v1"},
        {"key": ec.generate_private_key(ec.SECP256R1())},
    ],
)
def test_bad_es256_tokens_are_rejected(client, bad):
    assert client.get("/api/forecasts", headers=bearer(token(**bad))).status_code == 401


def test_unsigned_token_is_rejected(client):
    forged = jwt.encode({"sub": "alice", "aud": "authenticated"}, None, algorithm="none")
    assert client.get("/api/forecasts", headers=bearer(forged)).status_code == 401


def test_unreachable_signing_keys(client, monkeypatch):
    error = jwt.PyJWKClientConnectionError("down")
    monkeypatch.setattr(auth, "_jwks_client", lambda url: FakeJwks(error))
    assert client.get("/api/forecasts", headers=bearer(token())).status_code == 503
    signed_out_ok = client.post("/api/analytics/event", json={"event": "x", "metadata": {}}, headers=bearer(token()))
    assert signed_out_ok.status_code == 200


DEBATE = {'agreements': [], 'disagreements': [], 'assumption_conflicts': [], 'outliers': [], 'uncertainty_sources': []}


def saved_payload():
    return {
        "analysis_id": "tampered/../../x",
        "ticker": "AAPL",
        "horizon_days": 30,
        "analysis_time": "2026-12-28T12:00:00Z",
        "current_price": 100.0,
        "metrics": {
            "current_price": 100.0, "returns": [], "rolling_volatility": [], "realized_volatility": 0.2,
            "correlations": {}, "drawdowns": [], "price_history": [],
        },
        "model_results": [],
        "committee": [],
        "consensus": {
            "outlook": "Neutral", "consensus_direction": "Neutral", "agreement_level": "Low",
            "committee_debate": DEBATE, "estimated_prob_positive": 0.5, "var95": -0.1, "expected_shortfall": -0.12,
            "model_agreement_score": 0.5, "overall_confidence": 0.5,
            "executive_summary": "<img src='http://example.invalid/x.png'/> <b>unclosed",
            "key_risks": [], "key_assumptions": [],
        },
    }


def fake_supabase(monkeypatch, seen):
    def get(url, params, headers, timeout):
        seen.append((url, params, headers))
        return httpx.Response(200, json=[{"payload": saved_payload()}], request=httpx.Request("GET", url))

    monkeypatch.setattr(remote_storage.httpx, "get", get)


def test_report_for_a_saved_analysis_uses_the_callers_own_token(client, monkeypatch):
    seen = []
    fake_supabase(monkeypatch, seen)
    value = token()
    response = client.get("/api/reports/saved-1.pdf", headers={**bearer(value), "X-Supabase-Apikey": "public-key"})
    assert response.status_code == 200
    assert response.content.startswith(b"%PDF")
    url, params, headers = seen[0]
    assert url == f"{auth.DEFAULT_SUPABASE_URL}/rest/v1/analyses"
    assert params["analysis_id"] == "eq.saved-1"
    assert headers == {"apikey": "public-key", "Authorization": f"Bearer {value}"}


def test_signed_out_callers_never_reach_the_database(client, monkeypatch):
    seen = []
    fake_supabase(monkeypatch, seen)
    assert client.get("/api/reports/saved-1.pdf", headers={"X-Supabase-Apikey": "public-key"}).status_code == 404
    assert seen == []
