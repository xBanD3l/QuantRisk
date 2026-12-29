"""Regenerate the committed demo responses with python -m backend.generate_samples."""

import asyncio
import math
import random
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from backend.app.schemas import AnalysisRequest, PortfolioHolding, PortfolioRequest
from backend.app.services import data, pipeline, portfolio

OUTPUT = Path(__file__).resolve().parents[1] / "frontend/src/app/workstation/sample"
AS_OF = datetime(2025, 6, 30, 20, tzinfo=timezone.utc)


def synthetic_histories() -> dict[str, list[data.MarketBar]]:
    # Starting price, annual log drift, annual volatility, correlation to the index.
    scenarios = {
        "DEMO-INDEX": (100, 0.08, 0.14, 1.00),
        "DEMO-A": (85, 0.14, 0.20, 0.65),
        "DEMO-B": (60, 0.10, 0.24, 0.40),
        "DEMO-C": (120, 0.06, 0.16, 0.10),
    }
    with patch.object(data, "date") as calendar:
        calendar.today.return_value = AS_OF.date()
        days = data._business_days_back(3 * 252)

    rng = random.Random(200)
    market = [rng.gauss(0, 1) for _ in days]
    histories = {}
    for ticker, (price, drift, volatility, rho) in scenarios.items():
        bars = []
        # Shared market moves plus independent shocks preserve each asset's volatility.
        for day, move in zip(days, market):
            shock = rho * move + math.sqrt(1 - rho**2) * rng.gauss(0, 1)
            price *= math.exp(drift / 252 + volatility / math.sqrt(252) * shock)
            bars.append(data.MarketBar(date=day, close=round(price, 2), synthetic=True))
        histories[ticker] = bars
    return histories


def main():
    stock = AnalysisRequest(ticker="DEMO-A", benchmark="DEMO-INDEX", ai_provider="local")
    basket = PortfolioRequest(
        holdings=[
            PortfolioHolding(ticker=stock.ticker, weight=0.5),
            PortfolioHolding(ticker="DEMO-B", weight=0.3),
            PortfolioHolding(ticker="DEMO-C", weight=0.2),
        ],
        horizon_days=stock.horizon_days,
        confidence_level=stock.confidence_level,
    )

    # Both pipelines see the same prices. Never persist the demo as a forecast.
    histories = synthetic_histories()
    with (
        patch.object(pipeline, "download_market_data", histories.__getitem__),
        patch.object(portfolio, "download_market_data", histories.__getitem__),
        patch.object(pipeline, "save_analysis"),
    ):
        analysis = asyncio.run(pipeline.build_analysis_response(stock))
        allocation = portfolio.analyze_portfolio(basket)

    analysis.analysis_id = "sample-stock"
    analysis.analysis_time = AS_OF
    for name, result in (("stock", analysis), ("portfolio", allocation)):
        (OUTPUT / f"{name}.json").write_text(result.model_dump_json() + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
