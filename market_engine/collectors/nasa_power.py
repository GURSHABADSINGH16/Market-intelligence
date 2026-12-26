"""NASA POWER daily weather collector and historical backfill.

NASA POWER meteorological daily data are available from 1981-01-01 to near
real time. Requests are split into calendar-year chunks for backfills so that
large histories are restartable and easier on the service.
"""
from __future__ import annotations

import json
import time
from datetime import date
from typing import Any, Callable
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE_URL = "https://power.larc.nasa.gov/api/temporal/daily/point"
PARAMETERS = ["PRECTOTCORR", "T2M", "T2M_MAX", "T2M_MIN", "RH2M"]
EARLIEST_DATE = date(1981, 1, 1)
USER_AGENT = "CattleFlow-Market-Engine/0.3 (agricultural research)"

UNITS = {
    "PRECTOTCORR": "mm/day",
    "T2M": "degC",
    "T2M_MAX": "degC",
    "T2M_MIN": "degC",
    "RH2M": "%",
}
METRIC_MAP = {
    "PRECTOTCORR": "precipitation",
    "T2M": "temperature_mean",
    "T2M_MAX": "temperature_max",
    "T2M_MIN": "temperature_min",
    "RH2M": "relative_humidity_mean",
}


def _fetch_json(url: str, timeout: int = 60) -> dict[str, Any]:
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def fetch_daily(
    latitude: float,
    longitude: float,
    start: date,
    end: date,
    *,
    time_standard: str = "LST",
) -> list[dict[str, Any]]:
    """Fetch daily weather from NASA POWER for one coordinate and date range."""
    if start > end:
        raise ValueError("start date must be on or before end date")
    if start < EARLIEST_DATE:
        raise ValueError("NASA POWER daily meteorological data starts on 1981-01-01")
    if time_standard not in {"LST", "UTC"}:
        raise ValueError("time_standard must be 'LST' or 'UTC'")

    params = {
        "parameters": ",".join(PARAMETERS),
        "community": "AG",
        "longitude": f"{longitude:.5f}",
        "latitude": f"{latitude:.5f}",
        "start": start.strftime("%Y%m%d"),
        "end": end.strftime("%Y%m%d"),
        "format": "JSON",
        "time-standard": time_standard,
    }
    url = BASE_URL + "?" + urlencode(params)
    payload = _fetch_json(url)
    properties = payload.get("properties", {}).get("parameter", {})
    if not properties:
        raise RuntimeError("NASA POWER response did not contain daily parameters")

    all_dates = sorted(set().union(*(set(values.keys()) for values in properties.values())))
    records: list[dict[str, Any]] = []
    for yyyymmdd in all_dates:
        row: dict[str, Any] = {
            "observed_on": f"{yyyymmdd[:4]}-{yyyymmdd[4:6]}-{yyyymmdd[6:8]}"
        }
        for parameter in PARAMETERS:
            raw = properties.get(parameter, {}).get(yyyymmdd)
            if raw is None or raw == -999:
                row[parameter] = None
            else:
                row[parameter] = float(raw)
        records.append(row)
    return records


def _sync_location_detailed(
    conn,
    location_id: int,
    latitude: float,
    longitude: float,
    start: date,
    end: date,
    source_id: int | None,
    fetcher: Callable[[float, float, date, date], list[dict[str, Any]]],
) -> dict[str, int]:
    if start > end:
        raise ValueError("start date must be on or before end date")
    if start < EARLIEST_DATE:
        raise ValueError("NASA POWER daily meteorological data starts on 1981-01-01")

    request_summary = (
        f"location_id={location_id}; latitude={latitude:.5f}; longitude={longitude:.5f}; "
        f"start={start.isoformat()}; end={end.isoformat()}; time_standard=LST"
    )
    run_id = conn.execute(
        "INSERT INTO collection_runs(source_id,collector_name,status,request_summary) VALUES (?,?,?,?)",
        (source_id, "nasa_power_daily", "running", request_summary),
    ).lastrowid
    conn.commit()

    records_seen = records_inserted = missing_values = days_returned = 0
    try:
        rows = fetcher(latitude, longitude, start, end)
        days_returned = len(rows)
        for row in rows:
            for key in PARAMETERS:
                value = row.get(key)
                if value is None:
                    missing_values += 1
                    continue
                records_seen += 1
                cursor = conn.execute(
                    """INSERT OR IGNORE INTO observations
                    (dataset_type,location_id,observed_on,metric,value,unit,source_id,
                     source_record_key,quality_status)
                    VALUES ('weather',?,?,?,?,?,?,?,'valid')""",
                    (
                        location_id,
                        row["observed_on"],
                        METRIC_MAP[key],
                        value,
                        UNITS[key],
                        source_id,
                        f"NASA_POWER:{latitude:.5f}:{longitude:.5f}:{row['observed_on']}:{key}",
                    ),
                )
                records_inserted += cursor.rowcount

        duplicates_skipped = records_seen - records_inserted
        expected_values = days_returned * len(PARAMETERS)
        request_summary += (
            f"; days_returned={days_returned}; expected_values={expected_values}; "
            f"valid_values={records_seen}; missing_values={missing_values}; "
            f"duplicates={duplicates_skipped}"
        )
        conn.execute(
            """UPDATE collection_runs
            SET finished_at=datetime('now'),status='success',records_seen=?,
                records_inserted=?,records_skipped=?,request_summary=? WHERE id=?""",
            (records_seen, records_inserted, duplicates_skipped, request_summary, run_id),
        )
        if rows:
            latest_observed = max(row["observed_on"] for row in rows)
            conn.execute(
                "UPDATE weather_points SET last_synced_on=? WHERE location_id=?",
                (latest_observed, location_id),
            )
        conn.commit()
        return {
            "days_returned": days_returned,
            "records_seen": records_seen,
            "records_inserted": records_inserted,
            "duplicates_skipped": duplicates_skipped,
            "missing_values": missing_values,
        }
    except Exception as exc:
        conn.execute(
            """UPDATE collection_runs
            SET finished_at=datetime('now'),status='failed',records_seen=?,
                records_inserted=?,records_skipped=?,error_message=?,request_summary=?
            WHERE id=?""",
            (
                records_seen,
                records_inserted,
                max(0, records_seen - records_inserted),
                str(exc)[:2000],
                request_summary,
                run_id,
            ),
        )
        conn.commit()
        raise


def sync_location(
    conn,
    location_id: int,
    latitude: float,
    longitude: float,
    start: date,
    end: date,
    source_id: int | None,
) -> tuple[int, int]:
    """Sync one date range; returns (valid values seen, new values inserted)."""
    result = _sync_location_detailed(
        conn, location_id, latitude, longitude, start, end, source_id, fetch_daily
    )
    return result["records_seen"], result["records_inserted"]


def backfill_location(
    conn,
    location_id: int,
    latitude: float,
    longitude: float,
    start: date,
    end: date,
    source_id: int | None,
    *,
    pause_seconds: float = 0.5,
    fetcher: Callable[[float, float, date, date], list[dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Backfill one location in one-calendar-year requests.

    Each year is committed independently. If a request fails, earlier years remain
    saved and the result reports the failed date range so a later run can resume;
    existing observation keys protect against duplicate insertion.
    """
    if start > end:
        raise ValueError("start date must be on or before end date")
    if start < EARLIEST_DATE:
        raise ValueError("NASA POWER daily meteorological data starts on 1981-01-01")
    if pause_seconds < 0:
        raise ValueError("pause_seconds cannot be negative")

    request_fetcher = fetcher or fetch_daily
    result: dict[str, Any] = {
        "chunks_requested": 0,
        "chunks_succeeded": 0,
        "records_seen": 0,
        "records_inserted": 0,
        "duplicates_skipped": 0,
        "missing_values": 0,
        "failures": [],
    }

    chunk_start = start
    while chunk_start <= end:
        chunk_end = min(end, date(chunk_start.year, 12, 31))
        result["chunks_requested"] += 1
        try:
            chunk = _sync_location_detailed(
                conn,
                location_id,
                latitude,
                longitude,
                chunk_start,
                chunk_end,
                source_id,
                request_fetcher,
            )
        except Exception as exc:
            result["failures"].append(
                {"start": chunk_start.isoformat(), "end": chunk_end.isoformat(), "error": str(exc)}
            )
            break

        result["chunks_succeeded"] += 1
        for key in ("records_seen", "records_inserted", "duplicates_skipped", "missing_values"):
            result[key] += chunk[key]

        if chunk_end < end and pause_seconds:
            time.sleep(pause_seconds)
        chunk_start = date(chunk_end.year + 1, 1, 1)

    return result
