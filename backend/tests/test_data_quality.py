import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.schemas import PortfolioHolding, PortfolioRequest
from backend.app.services.portfolio import analyze_portfolio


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
