"""Transparent weather summaries for CattleFlow Market Intelligence.

All calculations are based on daily weather observations from one named source
(default: NASA POWER). Missing dates are never silently treated as zero.
Rainfall totals and temperature averages are only promoted to complete-period
values when the configured daily coverage threshold is met.
"""
from __future__ import annotations

import calendar
from datetime import date
from statistics import mean
from typing import Any

DEFAULT_SOURCE_KEY = "nasa_power"
DEFAULT_RAINFALL_COVERAGE = 1.00
DEFAULT_TEMPERATURE_COVERAGE = 0.95
DEFAULT_SEASONAL_COVERAGE = 1.00
DEFAULT_ANNUAL_COVERAGE = 0.95

SEASONS = {
    "monsoon": (6, 1, 9, 30, "Monsoon (June–September)"),
    "rabi_sowing": (10, 1, 12, 31, "Post-monsoon / rabi sowing (October–December)"),
    "winter": (1, 1, 2, None, "Winter (January–February)"),
    "annual": (1, 1, 12, 31, "Calendar year"),
}


def _source_id(conn, source_key: str) -> int:
    row = conn.execute("SELECT id FROM sources WHERE source_key=? AND is_active=1", (source_key,)).fetchone()
    if row is None:
        raise ValueError(f"Weather source '{source_key}' is not registered or active")
    return int(row[0])


def _period_stats(conn, location_id: int, metric: str, start: date, end: date, source_id: int) -> dict[str, Any]:
    row = conn.execute(
        """SELECT COUNT(DISTINCT observed_on) AS observed_days,
                  SUM(value) AS total_value,
                  AVG(value) AS average_value,
                  MIN(value) AS minimum_value,
                  MAX(value) AS maximum_value
           FROM observations
           WHERE dataset_type='weather' AND location_id=? AND metric=?
             AND observed_on>=? AND observed_on<=? AND source_id=?
             AND quality_status IN ('valid','unreviewed')""",
        (location_id, metric, start.isoformat(), end.isoformat(), source_id),
    ).fetchone()
    expected_days = (end - start).days + 1
    observed_days = int(row["observed_days"] or 0)
    coverage_pct = (observed_days / expected_days * 100.0) if expected_days else 0.0
    return {
        "observed_days": observed_days,
        "expected_days": expected_days,
        "coverage_pct": round(coverage_pct, 2),
        "total_value": float(row["total_value"]) if row["total_value"] is not None else None,
        "average_value": float(row["average_value"]) if row["average_value"] is not None else None,
        "minimum_value": float(row["minimum_value"]) if row["minimum_value"] is not None else None,
        "maximum_value": float(row["maximum_value"]) if row["maximum_value"] is not None else None,
    }


def _qualified(value: float | None, coverage_pct: float, minimum_coverage: float) -> float | None:
    if value is None or coverage_pct + 1e-9 < minimum_coverage * 100.0:
        return None
    return value


def list_weather_locations(conn, source_key: str = DEFAULT_SOURCE_KEY) -> list[dict[str, Any]]:
    """List enabled weather locations with observation coverage metadata."""
    source_id = _source_id(conn, source_key)
    rows = conn.execute(
        """SELECT l.id,l.state,l.district,l.latitude,l.longitude,
                  MIN(o.observed_on) AS first_observation,
                  MAX(o.observed_on) AS last_observation,
                  COUNT(DISTINCT o.observed_on) AS observation_days
           FROM weather_points w
           JOIN locations l ON l.id=w.location_id
           LEFT JOIN observations o ON o.location_id=l.id
                AND o.dataset_type='weather' AND o.metric='precipitation' AND o.source_id=?
                AND o.quality_status IN ('valid','unreviewed')
           WHERE w.enabled=1 AND l.is_active=1
           GROUP BY l.id,l.state,l.district,l.latitude,l.longitude
           ORDER BY l.state,l.district""",
        (source_id,),
    ).fetchall()
    return [dict(row) for row in rows]


def monthly_weather_summary(
    conn,
    location_id: int,
    year: int,
    *,
    source_key: str = DEFAULT_SOURCE_KEY,
    minimum_rainfall_coverage: float = DEFAULT_RAINFALL_COVERAGE,
    minimum_temperature_coverage: float = DEFAULT_TEMPERATURE_COVERAGE,
) -> list[dict[str, Any]]:
    """Return twelve monthly summaries; partial periods are clearly marked.

    Rainfall is reported as a complete monthly total only when every day in the
    month has a valid observation (100% daily coverage). The observed partial sum is returned
    separately for audit/display and must not be mistaken for a full-month total.
    Temperature and humidity values are daily averages and use their own
    metric-specific coverage values.
    """
    if not 0 < minimum_rainfall_coverage <= 1 or not 0 < minimum_temperature_coverage <= 1:
        raise ValueError("coverage thresholds must be greater than 0 and at most 1")
    source_id = _source_id(conn, source_key)
    summaries: list[dict[str, Any]] = []
    metrics = {
        "temperature_mean": "temperature_mean_c",
        "temperature_max": "temperature_max_daily_mean_c",
        "temperature_min": "temperature_min_daily_mean_c",
        "relative_humidity_mean": "relative_humidity_mean_pct",
    }
    for month in range(1, 13):
        last_day = calendar.monthrange(year, month)[1]
        start = date(year, month, 1)
        end = date(year, month, last_day)
        rain = _period_stats(conn, location_id, "precipitation", start, end, source_id)
        row: dict[str, Any] = {
            "year": year,
            "month": month,
            "month_name": calendar.month_name[month],
            "expected_days": rain["expected_days"],
            "rainfall_observed_days": rain["observed_days"],
            "rainfall_coverage_pct": rain["coverage_pct"],
            "rainfall_partial_sum_mm": rain["total_value"],
            "rainfall_total_mm": _qualified(rain["total_value"], rain["coverage_pct"], minimum_rainfall_coverage),
            "rainfall_complete": _qualified(rain["total_value"], rain["coverage_pct"], minimum_rainfall_coverage) is not None,
        }
        for metric, output_name in metrics.items():
            stats = _period_stats(conn, location_id, metric, start, end, source_id)
            row[output_name] = _qualified(stats["average_value"], stats["coverage_pct"], minimum_temperature_coverage)
            row[f"{output_name}_coverage_pct"] = stats["coverage_pct"]
            row[f"{output_name}_observed_days"] = stats["observed_days"]
        summaries.append(row)
    return summaries


def _season_dates(year: int, season: str) -> tuple[date, date, str]:
    if season not in SEASONS:
        raise ValueError(f"Unsupported season '{season}'. Choose one of: {', '.join(SEASONS)}")
    start_month, start_day, end_month, end_day, label = SEASONS[season]
    if end_day is None:
        end_day = calendar.monthrange(year, end_month)[1]
    return date(year, start_month, start_day), date(year, end_month, end_day), label


def seasonal_rainfall(
    conn,
    location_id: int,
    year: int,
    *,
    season: str = "monsoon",
    source_key: str = DEFAULT_SOURCE_KEY,
    minimum_coverage: float = DEFAULT_SEASONAL_COVERAGE,
) -> dict[str, Any]:
    """Summarise a named seasonal rainfall period for one location and year."""
    if not 0 < minimum_coverage <= 1:
        raise ValueError("minimum_coverage must be greater than 0 and at most 1")
    start, end, label = _season_dates(year, season)
    source_id = _source_id(conn, source_key)
    stats = _period_stats(conn, location_id, "precipitation", start, end, source_id)
    complete_total = _qualified(stats["total_value"], stats["coverage_pct"], minimum_coverage)
    return {
        "year": year,
        "season": season,
        "season_label": label,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "expected_days": stats["expected_days"],
        "observed_days": stats["observed_days"],
        "coverage_pct": stats["coverage_pct"],
        "observed_partial_sum_mm": stats["total_value"],
        "rainfall_total_mm": complete_total,
        "status": "complete" if complete_total is not None else ("no_data" if stats["observed_days"] == 0 else "incomplete"),
    }


def seasonal_rainfall_series(
    conn,
    location_id: int,
    start_year: int,
    end_year: int,
    *,
    season: str = "monsoon",
    source_key: str = DEFAULT_SOURCE_KEY,
    minimum_coverage: float = DEFAULT_SEASONAL_COVERAGE,
) -> list[dict[str, Any]]:
    if start_year > end_year:
        raise ValueError("start_year must be less than or equal to end_year")
    return [
        seasonal_rainfall(
            conn, location_id, year, season=season,
            source_key=source_key, minimum_coverage=minimum_coverage,
        )
        for year in range(start_year, end_year + 1)
    ]


def rainfall_anomaly(
    conn,
    location_id: int,
    target_year: int,
    *,
    season: str = "monsoon",
    baseline_start_year: int = 1991,
    baseline_end_year: int = 2020,
    source_key: str = DEFAULT_SOURCE_KEY,
    minimum_coverage: float = DEFAULT_SEASONAL_COVERAGE,
    minimum_baseline_years: int = 10,
) -> dict[str, Any]:
    """Compare a complete target season with complete historical baseline seasons.

    This is a dataset-derived reference average, not an official IMD normal.
    The target year is excluded from the baseline if the date ranges overlap.
    """
    if baseline_start_year > baseline_end_year:
        raise ValueError("baseline_start_year must be <= baseline_end_year")
    if minimum_baseline_years < 1:
        raise ValueError("minimum_baseline_years must be at least 1")
    target = seasonal_rainfall(
        conn, location_id, target_year, season=season,
        source_key=source_key, minimum_coverage=minimum_coverage,
    )
    baseline_years = [
        year for year in range(baseline_start_year, baseline_end_year + 1)
        if year != target_year
    ]
    baseline_rows = seasonal_rainfall_series(
        conn, location_id, min(baseline_years) if baseline_years else baseline_start_year,
        max(baseline_years) if baseline_years else baseline_end_year,
        season=season, source_key=source_key, minimum_coverage=minimum_coverage,
    ) if baseline_years else []
    eligible = [row for row in baseline_rows if row["status"] == "complete" and row["year"] in baseline_years]
    values = [float(row["rainfall_total_mm"]) for row in eligible]
    result: dict[str, Any] = {
        "target": target,
        "baseline_start_year": baseline_start_year,
        "baseline_end_year": baseline_end_year,
        "baseline_years_used": [row["year"] for row in eligible],
        "baseline_year_count": len(values),
        "baseline_mean_mm": round(mean(values), 2) if values else None,
        "baseline_median_mm": None,
        "anomaly_mm": None,
        "anomaly_pct": None,
        "status": "insufficient_target_data",
        "note": "Reference average is calculated from complete NASA POWER seasons in the selected years; it is not an official IMD normal.",
    }
    if values:
        ordered = sorted(values)
        middle = len(ordered) // 2
        median = ordered[middle] if len(ordered) % 2 else (ordered[middle - 1] + ordered[middle]) / 2
        result["baseline_median_mm"] = round(median, 2)
    if target["status"] != "complete":
        return result
    if len(values) < minimum_baseline_years:
        result["status"] = "insufficient_baseline_data"
        return result
    baseline_mean = mean(values)
    anomaly = float(target["rainfall_total_mm"]) - baseline_mean
    result["anomaly_mm"] = round(anomaly, 2)
    result["anomaly_pct"] = round((anomaly / baseline_mean) * 100.0, 2) if baseline_mean else None
    result["status"] = "ready"
    return result


def annual_temperature_series(
    conn,
    location_id: int,
    start_year: int,
    end_year: int,
    *,
    source_key: str = DEFAULT_SOURCE_KEY,
    minimum_coverage: float = DEFAULT_ANNUAL_COVERAGE,
) -> list[dict[str, Any]]:
    """Return annual mean daily temperatures, with coverage per metric."""
    if start_year > end_year:
        raise ValueError("start_year must be less than or equal to end_year")
    if not 0 < minimum_coverage <= 1:
        raise ValueError("minimum_coverage must be greater than 0 and at most 1")
    source_id = _source_id(conn, source_key)
    result = []
    for year in range(start_year, end_year + 1):
        start, end = date(year, 1, 1), date(year, 12, 31)
        fields = {}
        for metric, name in (
            ("temperature_mean", "mean_temp_c"),
            ("temperature_max", "mean_daily_max_c"),
            ("temperature_min", "mean_daily_min_c"),
        ):
            stats = _period_stats(conn, location_id, metric, start, end, source_id)
            fields[name] = _qualified(stats["average_value"], stats["coverage_pct"], minimum_coverage)
            fields[f"{name}_coverage_pct"] = stats["coverage_pct"]
            fields[f"{name}_observed_days"] = stats["observed_days"]
        expected = (end - start).days + 1
        coverage = fields["mean_temp_c_coverage_pct"]
        result.append({
            "year": year,
            "expected_days": expected,
            "mean_temp_c": fields["mean_temp_c"],
            "mean_daily_max_c": fields["mean_daily_max_c"],
            "mean_daily_min_c": fields["mean_daily_min_c"],
            "mean_temp_coverage_pct": coverage,
            "status": "complete" if fields["mean_temp_c"] is not None else ("no_data" if fields["mean_temp_c_observed_days"] == 0 else "incomplete"),
        })
    return result
