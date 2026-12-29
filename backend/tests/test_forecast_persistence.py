import json
from dataclasses import replace
from functools import partial

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.app.auth import get_user_id, require_user_id
from backend.app.core.config import get_settings
from backend.app.main import app
from backend.app.services import calibration, forecast_storage, pipeline, storage
from backend.app.services.data import _synthetic_history

PERFORMANCE = "/api/forecasts/performance"
ANALYSIS = {"ticker": "TEST", "horizon_days": 1, "models": ["Historical"]}


class Supabase:
    """PostgREST stand-in with a one-row page cap."""
    def __init__(self):
        self.rows = {}
        self.calls = []
        self.failure = None

    def handle(self, request):
        self.calls.append(request.method)
        assert request.url.host == "project.invalid"
        assert request.url.path == "/rest/v1/forecast_accuracy"
        assert request.headers["apikey"] == "test-only"
        assert request.headers["authorization"] == "Bearer test-only"
        if self.failure == "down":
            raise httpx.ConnectError("unreachable", request=request)
        if self.failure == "missing":
            return httpx.Response(404, json={"code": "PGRST205"})
        if request.method == "POST":
            for row in json.loads(request.content):
                key = row["analysis_id"]
                if row["calibration"] is None:
                    assert "resolution=ignore-duplicates" in request.headers["prefer"]
                    self.rows.setdefault(key, row)
                else:
                    assert "resolution=merge-duplicates" in request.headers["prefer"]
                    self.rows[key] = row
            return httpx.Response(201)
        assert request.method == "GET"
        assert request.url.params["order"] == "analysis_id.asc"
        cursor = request.url.params.get("analysis_id", "").removeprefix("gt.")
        return httpx.Response(200, json=[self.rows[k] for k in sorted(self.rows) if k > cursor][:1])


@pytest.fixture
def db(monkeypatch, tmp_path):
    db = Supabase()
    monkeypatch.setenv("SUPABASE_URL", "https://project.invalid/")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "test-only")
    monkeypatch.setattr(get_settings(), "data_dir", tmp_path)
    monkeypatch.setattr(httpx, "Client", partial(httpx.Client, transport=httpx.MockTransport(db.handle)))
    bars = [replace(bar, synthetic=False) for bar in _synthetic_history("TEST", 180)]
    monkeypatch.setattr(pipeline, "download_market_data", lambda ticker: bars)
    monkeypatch.setattr(calibration, "download_market_data", lambda ticker: bars)
    return db


def test_restart_keeps_both_analysis_paths_and_only_exposes_aggregates(db, monkeypatch):
    client = TestClient(app)
    monkeypatch.setitem(app.dependency_overrides, get_user_id, lambda: "alice")
    response = client.post("/api/analyze", json=ANALYSIS, headers={"X-Supabase-Apikey": "user-input"})
    assert response.status_code == 200
    row = db.rows[response.json()["analysis_id"]]
    assert set(row) == {"analysis_id", "ticker", "analysis_time", "horizon_days", "model_results", "calibration"}
    assert set(row["model_results"][0]) == {"model", "expected_return", "var95", "confidence_interval"}

    monkeypatch.delitem(app.dependency_overrides, get_user_id)
    assert "event: complete" in client.post("/api/analyze/stream", json=ANALYSIS).text
    assert len(db.rows) == 2
    before = client.get(PERFORMANCE).json()
    assert before == [{
        "model": "Historical", "forecasts": 2, "realized": 0, "pending": 2,
        "var_exceedance_rate": None, "interval_hit_rate": None, "average_error": None,
    }]
    storage._store_path().unlink()
    assert client.get(PERFORMANCE).json() == before
    assert client.get("/api/forecasts").status_code == 401
    assert storage.list_analyses("alice") == []


@pytest.mark.parametrize("explicit", [True, False])
def test_remote_forecast_matures_and_calibration_survives_restart(db, monkeypatch, explicit):
    client = TestClient(app)
    analysis = client.post("/api/analyze", json=ANALYSIS).json()
    row = db.rows[analysis["analysis_id"]]
    storage._store_path().unlink()
    bars = calibration.download_market_data("TEST")
    row["analysis_time"] = f"{bars[100].date}T00:00:00Z"
    if explicit:
        monkeypatch.setitem(app.dependency_overrides, require_user_id, lambda: "bob")
        assert client.post("/api/forecasts/calibrate").json() == {
            "records": 1, "updated": 1, "evaluated": 1, "pending": 0,
        }
        assert storage.list_analyses("bob") == []
    else:
        assert client.get(PERFORMANCE).json()[0]["realized"] == 1

    # A delayed background task can arrive after calibration.
    forecast_storage.save_forecasts([analysis])
    stats = db.rows[analysis["analysis_id"]]["calibration"]["models"]["Historical"]
    monkeypatch.setattr(calibration, "download_market_data", lambda ticker: pytest.fail("already evaluated"))
    assert client.get(PERFORMANCE).json() == [{
        "model": "Historical", "forecasts": 1, "realized": 1, "pending": 0,
        "var_exceedance_rate": stats["var_exceeded"], "interval_hit_rate": stats["interval_hit"],
        "average_error": stats["error"],
    }]


@pytest.mark.parametrize("failure", ["down", "missing", "no-key", "no-url"])
def test_fallback_and_recovery(db, monkeypatch, failure):
    client = TestClient(app)
    db.failure = failure
    with monkeypatch.context() as patch:
        if failure == "no-key":
            patch.delenv("SUPABASE_SERVICE_ROLE_KEY")
        if failure == "no-url":
            patch.delenv("SUPABASE_URL")
        assert client.post("/api/analyze", json=ANALYSIS).status_code == 200
        assert "event: complete" in client.post("/api/analyze/stream", json=ANALYSIS).text
        assert client.get(PERFORMANCE).json()[0]["forecasts"] == 2
        assert db.calls == ([] if failure.startswith("no-") else ["POST", "POST", "GET"])
        assert not db.rows
        local = storage._read_all()
        local[0]["analysis_time"] = f"{calibration.download_market_data('TEST')[100].date}T00:00:00Z"
        storage._write_all(local)
        assert calibration.calibrate_stored_forecasts().updated == 1
        assert storage._read_all()[0]["calibration"]["models"]

    db.failure = None
    expected = client.get(PERFORMANCE).json()
    assert len(db.rows) == 2
    storage._store_path().unlink()
    assert client.get(PERFORMANCE).json() == expected
    assert expected[0]["realized"] == 1


def test_synthetic_inputs_and_synthetic_outcomes_are_excluded(db, monkeypatch):
    client = TestClient(app)
    fake = _synthetic_history("TEST", 180)
    monkeypatch.setattr(pipeline, "download_market_data", lambda ticker: fake)
    assert client.post("/api/analyze", json=ANALYSIS).json()["synthetic_data"]
    assert client.get(PERFORMANCE).json() == []
    assert calibration.calibrate_stored_forecasts().records == 0
    assert not db.rows
    record = storage._read_all()[0]
    record.update(synthetic_data=[], analysis_time=f"{fake[100].date}T00:00:00Z")
    storage._write_all([record])
    monkeypatch.setattr(calibration, "download_market_data", lambda ticker: fake)
    assert client.get(PERFORMANCE).json()[0]["pending"] == 1
    assert db.rows[record["analysis_id"]]["calibration"] is None


def test_remote_calibration_wins_over_local_pending_and_bad_response_falls_back(db, monkeypatch):
    client = TestClient(app)
    analysis = client.post("/api/analyze", json=ANALYSIS).json()
    row = db.rows[analysis["analysis_id"]]
    start = calibration.download_market_data("TEST")[100].date
    row["analysis_time"] = analysis["analysis_time"] = f"{start}T00:00:00Z"
    storage._write_all([analysis])
    assert client.get(PERFORMANCE).json()[0]["realized"] == 1
    assert "calibration" not in storage._read_all()[0]
    monkeypatch.setattr(calibration, "download_market_data", lambda ticker: _synthetic_history(ticker, 180))
    assert client.get(PERFORMANCE).json()[0]["realized"] == 1
    assert db.calls.count("POST") == 2
    db.rows[analysis["analysis_id"]] = {"invalid": True}
    assert client.get(PERFORMANCE).json()[0]["pending"] == 1
    assert db.calls.count("POST") == 2
