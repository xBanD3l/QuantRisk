"""Regenerate the committed demo responses with python -m backend.generate_samples."""

import asyncio
import os
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from backend.app.schemas import AnalysisRequest, PortfolioHolding, PortfolioRequest
from backend.app.services import data, pipeline, portfolio

OUTPUT = Path(__file__).resolve().parents[1] / "frontend/src/app/workstation/sample"
AS_OF = datetime(2025, 6, 30, 20, tzinfo=timezone.utc)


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

    # Keep the real calculations, but freeze the synthetic calendar and discard
    # the pipeline's normal write to analysis history and forecast tracking.
    with (
        patch.dict(os.environ, QUANT_COMMITTEE_OFFLINE="1"),
        patch.object(data, "date") as calendar,
        patch.object(pipeline, "save_analysis"),
    ):
        calendar.today.return_value = AS_OF.date()
        analysis = asyncio.run(pipeline.build_analysis_response(stock))
        allocation = portfolio.analyze_portfolio(basket)

    analysis.analysis_id = "sample-stock"
    analysis.analysis_time = AS_OF
    for name, result in (("stock", analysis), ("portfolio", allocation)):
        (OUTPUT / f"{name}.json").write_text(result.model_dump_json() + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
