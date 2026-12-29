import sys
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.schemas import PortfolioHolding, PortfolioRequest, ResearchRequest
from backend.app.services.portfolio import analyze_portfolio
from backend.app.services.research import run_research_scan


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setenv("QUANT_COMMITTEE_OFFLINE", "1")


def portfolio():
    holdings = [PortfolioHolding(ticker="AAPL", weight=50), PortfolioHolding(ticker="MSFT", weight=50)]
    return analyze_portfolio(PortfolioRequest(holdings=holdings, horizon_days=30))


def test_risk_contributions_add_up_to_portfolio_var():
    result = portfolio()
    assert sum(c.risk_contribution for c in result.components) == pytest.approx(1.0, abs=1e-4)
    assert sum(c.component_var for c in result.components) == pytest.approx(result.var95, abs=1e-4)
    assert all(c.risk_contribution > 0 for c in result.components)


def test_diversification_benefit_is_positive_when_risk_falls():
    assert portfolio().diversification_benefit > 0


def test_made_up_data_is_flagged():
    assert portfolio().synthetic_data == ["AAPL", "MSFT"]


def test_calibrate_needs_sign_in():
    assert TestClient(app).post("/api/forecasts/calibrate").status_code == 401


@pytest.fixture
def no_market_data(monkeypatch):
    """Online mode with a provider that returns nothing."""
    monkeypatch.delenv("QUANT_COMMITTEE_OFFLINE")

    class EmptyTicker:
        def __init__(self, symbol):
            pass

        def history(self, **kwargs):
            return None

    monkeypatch.setitem(sys.modules, "yfinance", SimpleNamespace(Ticker=EmptyTicker))


def test_missing_data_is_an_error_not_made_up_prices(no_market_data):
    client = TestClient(app)
    response = client.post("/api/analyze", json={"ticker": "ZZZZQQ", "horizon_days": 30})
    assert response.status_code == 400
    assert response.json()["detail"].startswith("No real price history for ZZZZQQ")
    holdings = [{"ticker": "ZZZZQQ", "weight": 100}]
    response = client.post("/api/portfolio/analyze", json={"holdings": holdings, "horizon_days": 30})
    assert response.status_code == 400
    assert "ZZZZQQ" in response.json()["detail"]


def test_research_scan_lists_tickers_it_left_out(no_market_data):
    result = run_research_scan(ResearchRequest(watchlist="custom", custom_tickers=["ZZZZQQ"], horizon_days=30))
    assert result.rows == []
    assert result.failed_tickers == ["ZZZZQQ"]
