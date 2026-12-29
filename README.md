# QuantRisk

See what six risk models say about a stock or portfolio, and where they disagree.

- Six models side by side: Historical, Monte Carlo (GBM), GARCH-style, EWMA, Bootstrap and Bayesian
- VaR, expected shortfall and probability of a positive return for each, plus a consensus and agreement score
- Market regime detection and historical analogs
- Portfolio mode with correlated simulation, component VaR and diversification benefit
- Research mode to scan the Dow 30, Nasdaq 100 or major ETFs
- PDF report export
- A "committee" that explains the results. It uses built-in templates by default; you can add your own OpenAI, Anthropic or Gemini key (sent to the backend with the request).

> Market data comes from Yahoo Finance via `yfinance`. If real price history can't be loaded for a ticker (or there are 120 trading days or fewer), the app says so instead of showing results. It never substitutes made-up prices for a ticker you ask for, unless you turn on offline mode yourself. This is a learning and research project, not investment advice.

## Quick start

You need Python 3.10+ and Node.js 20.9+. Run from the project root.

Backend (macOS/Linux):

```bash
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt
.venv/bin/python -m uvicorn backend.app.main:app --port 8000
```

Frontend (second terminal):

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:3000.

On Windows, double-click `Run QuantRisk.bat`.

## Structure

- `frontend/` - Next.js, React, TypeScript, Tailwind, shadcn-style UI, Plotly charts.
- `backend/` - FastAPI quant pipeline, model adapters, AI committee, forecast persistence, PDF report export.

## Notes

- For offline development, start the backend with `QUANT_COMMITTEE_OFFLINE=1`. All prices are then generated (made-up) and the results are labeled. The built-in sample analyses also use made-up data.
- AI providers are pluggable. Without a user API key, the committee uses a local deterministic moderator grounded in the quant outputs.
- Forecasts are persisted under `backend/data/forecasts.json` for later calibration and performance tracking.

QuantRisk is licensed under [AGPL-3.0](LICENSE).
