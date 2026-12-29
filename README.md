# QuantRisk

See what six risk models say about a stock or portfolio, and where they disagree.

- Six models side by side: Historical, Monte Carlo (GBM), GARCH-style, EWMA, Bootstrap and Bayesian
- VaR, expected shortfall and probability of a positive return for each, plus a consensus and agreement score
- Market regime detection and historical analogs
- Portfolio mode with correlated simulation, component VaR and diversification benefit
- Research mode to scan the Dow 30, Nasdaq 100 or major ETFs
- PDF report export
- A "committee" that explains the results. It uses built-in templates by default; you can add your own OpenAI, Anthropic or Gemini key (sent to the backend with the request).

> Market data comes from Yahoo Finance via `yfinance`. If a ticker can't be fetched, the app falls back to synthetic (made-up) price history and labels the results. This is a learning and research project, not investment advice.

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

- Live market data uses `yfinance` when available. If a ticker cannot be fetched, the backend creates deterministic synthetic market history so the workstation remains demoable offline.
- AI providers are pluggable. Without a user API key, the committee uses a local deterministic moderator grounded in the quant outputs.
- Forecasts are persisted under `backend/data/forecasts.json` for later calibration and performance tracking.

QuantRisk is licensed under [AGPL-3.0](LICENSE).
