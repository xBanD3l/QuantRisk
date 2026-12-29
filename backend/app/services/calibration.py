from __future__ import annotations

from datetime import date, datetime

from .data import MarketDataError, download_market_data
from .forecast_storage import Prediction, fetch_forecasts, save_forecasts
from .portfolio import realized_horizon_return, trading_days_between
from ..schemas import CalibrationSummary, ForecastPerformance
from .storage import _read_all, _write_all


def _analysis_start_date(record: dict) -> date:
    return datetime.fromisoformat(record["analysis_time"].replace("Z", "+00:00")).date()


def _is_mature(record: dict, today: date | None = None) -> bool:
    today = today or date.today()
    start = _analysis_start_date(record)
    horizon = int(record["horizon_days"])
    return trading_days_between(start, today) >= horizon


def evaluate_record(record: dict, today: date | None = None) -> dict[str, dict[str, float | int | bool]] | None:
    if record.get("synthetic_data") or not _is_mature(record, today):
        return None

    ticker = str(record["ticker"]).upper()
    start = _analysis_start_date(record)
    horizon = int(record["horizon_days"])
    try:
        bars = download_market_data(ticker)
    except MarketDataError:
        return None  # Leave the forecast pending until real prices load.
    if any(bar.synthetic for bar in bars):
        return None
    realized = realized_horizon_return(bars, start, horizon)
    if realized is None:
        return None

    output: dict[str, dict[str, float | int | bool]] = {}
    for raw_result in record.get("model_results", []):
        result = Prediction.model_validate(raw_result)
        interval = result.confidence_interval
        output[result.model] = {
            "realized_return": round(realized, 6),
            "expected_return": result.expected_return,
            "error": round(abs(realized - result.expected_return), 6),
            "var_exceeded": int(realized <= result.var95),
            "interval_hit": int(interval[0] <= realized <= interval[1]),
        }
    return output


def _load_forecasts() -> tuple[list[dict], dict[str, dict] | None]:
    """Combine private remote projections and full local records once per analysis."""
    remote = fetch_forecasts()
    local = [record for record in _read_all() if not record.get("synthetic_data")]
    if remote is None:
        return local, None

    records = {key: row.copy() for key, row in remote.items()}
    for record in local:
        analysis_id = record["analysis_id"]
        saved = remote.get(analysis_id, {})
        local_date = (record.get("calibration") or {}).get("evaluated_at", "")
        saved_date = (saved.get("calibration") or {}).get("evaluated_at", "")
        if saved_date and saved_date >= local_date:
            record["calibration"] = saved["calibration"]
        records[analysis_id] = record
    return list(records.values()), remote


def _sync_forecasts(records: list[dict], remote: dict[str, dict] | None) -> None:
    # A successful read also lets us retry writes missed during an outage.
    if remote is None:
        return
    changes = [
        record for record in records
        if record["analysis_id"] not in remote
        or record.get("calibration") != remote[record["analysis_id"]].get("calibration")
    ]
    if changes:
        save_forecasts(changes)


def calibrate_stored_forecasts(today: date | None = None) -> CalibrationSummary:
    today = today or date.today()
    records, remote = _load_forecasts()
    updates = {}
    for record in records:
        evaluation = evaluate_record(record, today)
        if evaluation is not None:
            record["calibration"] = {"evaluated_at": today.isoformat(), "models": evaluation}
            updates[record["analysis_id"]] = record["calibration"]

    # Never put remote-only projections in local user history or report lookups.
    if updates:
        local = _read_all()
        changed = False
        for record in local:
            if record["analysis_id"] in updates:
                record["calibration"] = updates[record["analysis_id"]]
                changed = True
        if changed:
            _write_all(local)
    _sync_forecasts(records, remote)
    return CalibrationSummary(
        records=len(records),
        evaluated=len(updates),
        updated=len(updates),
        pending=len(records) - len(updates),
    )


def performance_summary() -> list[ForecastPerformance]:
    records, remote = _load_forecasts()
    buckets: dict[str, dict[str, list[float] | int]] = {}
    today = date.today()

    for record in records:
        mature = _is_mature(record, today)
        calibration = record.get("calibration")
        evaluation = None
        if isinstance(calibration, dict) and calibration.get("models"):
            evaluation = calibration["models"]
        elif mature:
            evaluation = evaluate_record(record, today)
            if evaluation is not None:
                record["calibration"] = {"evaluated_at": today.isoformat(), "models": evaluation}

        for raw_result in record.get("model_results", []):
            result = Prediction.model_validate(raw_result)
            bucket = buckets.setdefault(
                result.model,
                {"forecasts": 0, "realized": 0, "errors": [], "var_hits": [], "interval_hits": []},
            )
            bucket["forecasts"] = int(bucket["forecasts"]) + 1
            if not mature:
                continue
            if not evaluation or result.model not in evaluation:
                continue

            stats = evaluation[result.model]
            bucket["realized"] = int(bucket["realized"]) + 1
            if isinstance(stats, dict):
                if "error" in stats:
                    bucket["errors"].append(float(stats["error"]))
                if "var_exceeded" in stats:
                    bucket["var_hits"].append(float(stats["var_exceeded"]))
                if "interval_hit" in stats:
                    bucket["interval_hits"].append(float(stats["interval_hit"]))

    _sync_forecasts(records, remote)
    output: list[ForecastPerformance] = []
    for model, bucket in buckets.items():
        forecasts = int(bucket["forecasts"])
        realized = int(bucket["realized"])
        pending = forecasts - realized
        errors = bucket["errors"] if isinstance(bucket["errors"], list) else []
        var_hits = bucket["var_hits"] if isinstance(bucket["var_hits"], list) else []
        interval_hits = bucket["interval_hits"] if isinstance(bucket["interval_hits"], list) else []
        output.append(
            ForecastPerformance(
                model=model,
                forecasts=forecasts,
                realized=realized,
                pending=pending,
                var_exceedance_rate=(sum(var_hits) / len(var_hits)) if var_hits else None,
                interval_hit_rate=(sum(interval_hits) / len(interval_hits)) if interval_hits else None,
                average_error=(sum(errors) / len(errors)) if errors else None,
            )
        )
    return sorted(output, key=lambda item: item.model)
