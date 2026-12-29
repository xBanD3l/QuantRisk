"""Private, server-generated inputs for Forecast Accuracy, separate from user saves."""
from __future__ import annotations

import os
from datetime import date, datetime
from uuid import UUID

import httpx
from pydantic import BaseModel, Field, FiniteFloat

from ..schemas import ModelName


class Prediction(BaseModel):
    model: ModelName
    expected_return: FiniteFloat
    var95: FiniteFloat
    confidence_interval: tuple[FiniteFloat, FiniteFloat]


class Calibration(BaseModel):
    evaluated_at: date
    models: dict[ModelName, dict[str, FiniteFloat]]


class Forecast(BaseModel):
    """Allowlist for both directions. Never upload the full local analysis."""
    analysis_id: UUID
    ticker: str
    analysis_time: datetime
    horizon_days: int = Field(ge=1, le=365)
    model_results: list[Prediction]
    calibration: Calibration | None = None


def _client() -> httpx.Client | None:
    # Require an explicit project URL before sending a privileged key.
    url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if not url.startswith("https://") or not key:
        return None
    return httpx.Client(
        base_url=f"{url}/rest/v1/",
        headers={"apikey": key, "Authorization": f"Bearer {key}"},
        timeout=3,
    )


def fetch_forecasts() -> dict[str, dict] | None:
    """Return None on failure, distinct from an empty table ready for backfill."""
    try:
        client = _client()
        if client is None:
            return None
        records = {}
        params = {"select": ",".join(Forecast.model_fields), "order": "analysis_id.asc"}
        with client:
            # PostgREST caps each page. Continue from the last ID even for small caps.
            while True:
                response = client.get("forecast_accuracy", params=params)
                response.raise_for_status()
                rows = response.json()
                if not isinstance(rows, list):
                    return None
                if not rows:
                    return records
                for row in rows:
                    record = Forecast.model_validate(row).model_dump(mode="json")
                    analysis_id = record["analysis_id"]
                    if analysis_id in records:
                        return None
                    records[analysis_id] = record
                params["analysis_id"] = f"gt.{analysis_id}"
    except (httpx.HTTPError, httpx.InvalidURL, OSError, ValueError, TypeError):
        return None


def save_forecasts(records: list[dict]) -> None:
    """Best effort. A late initial insert must never clear an existing calibration."""
    try:
        client = _client()
        if client is None:
            return
        with client:
            pending, evaluated = [], []
            for record in records:
                if record.get("synthetic_data"):
                    continue
                row = Forecast.model_validate(record).model_dump(mode="json")
                if row["calibration"]:
                    evaluated.append(row)
                else:
                    pending.append(row)
            for batch, resolution in [(pending, "ignore-duplicates"), (evaluated, "merge-duplicates")]:
                if batch:
                    response = client.post(
                        "forecast_accuracy",
                        json=batch,
                        headers={"Prefer": f"resolution={resolution},return=minimal"},
                    )
                    response.raise_for_status()
    except (httpx.HTTPError, httpx.InvalidURL, OSError, ValueError, TypeError):
        # Local storage remains authoritative for unsynced forecasts.
        return
