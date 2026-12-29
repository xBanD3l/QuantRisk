import pytest

from backend.app.schemas import AnalysisRequest, AnalysisResponse, PortfolioResponse
from backend.app.services.committee import build_consensus
from backend.generate_samples import AS_OF, OUTPUT, synthetic_histories


def test_sample_stock_is_a_complete_synthetic_analysis():
    stock = AnalysisResponse.model_validate_json((OUTPUT / "stock.json").read_bytes())
    assert stock.ticker == "DEMO-A"
    assert stock.synthetic_data == [stock.ticker, "DEMO-INDEX"]
    assert stock.analysis_time == AS_OF
    last = stock.metrics.price_history[-1]
    assert last.date == AS_OF.date().isoformat()
    assert last.close == stock.current_price == stock.metrics.current_price
    models = AnalysisRequest(ticker=stock.ticker).models
    assert [result.model for result in stock.model_results] == models
    assert [statement.model for statement in stock.committee] == models
    assert all(result.distribution for result in stock.model_results)
    assert next(result for result in stock.model_results if result.model == "Monte Carlo").paths
    assert stock.consensus == build_consensus(stock.model_results, stock.market_regime)
    assert stock.consensus.outlook == "Moderately Bullish"
    assert all(result.expected_return > 0 for result in stock.model_results)
    assert stock.consensus.estimated_prob_positive > 0.60
    assert 0.10 < stock.metrics.realized_volatility < 0.30

    history = synthetic_histories()[stock.ticker]
    assert [point.close for point in stock.metrics.price_history] == [bar.close for bar in history[-500:]]


def test_sample_portfolio_has_consistent_weights_and_risk():
    portfolio = PortfolioResponse.model_validate_json((OUTPUT / "portfolio.json").read_bytes())
    assert portfolio.tickers == portfolio.synthetic_data == ["DEMO-A", "DEMO-B", "DEMO-C"]
    assert [h.ticker for h in portfolio.holdings] == portfolio.tickers
    assert [row.ticker for row in portfolio.components] == portfolio.tickers
    assert sum(h.weight for h in portfolio.holdings) == pytest.approx(1)
    assert sum(row.risk_contribution for row in portfolio.components) == pytest.approx(1, abs=1e-5)
    assert sum(row.component_var for row in portfolio.components) == pytest.approx(portfolio.var95, abs=1e-5)
    assert portfolio.expected_return > 0
    assert portfolio.diversification_benefit > 0.02
    assert len(portfolio.correlation_matrix) == len(portfolio.tickers)
    for i, row in enumerate(portfolio.correlation_matrix):
        assert len(row) == len(portfolio.tickers)
        assert row[i] == 1
