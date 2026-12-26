from __future__ import annotations
import csv
import math
from datetime import date
from pathlib import Path
from typing import Callable

from ..db import get_commodity_id, get_source_id


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    text = value.strip()
    return text if text else None


def import_observations_csv(conn, csv_path: str | Path, dataset_type: str, source_key: str,
                            default_unit: str | None = None) -> tuple[int, int]:
    """Import normalized rows. CSV columns: date,commodity_key,state,district,market,
    metric,value,unit,grade,variety,notes. Date must be YYYY-MM-DD.
    """
    allowed = {"crop_area", "crop_production", "crop_yield", "mandi_price", "mandi_arrival",
               "stock", "trade", "crushing", "consumption", "shop_quote", "market_event", "manual_note"}
    if dataset_type not in allowed:
        raise ValueError(f"Unsupported dataset_type: {dataset_type}")
    source_id = get_source_id(conn, source_key)
    if source_id is None:
        raise ValueError(f"Unknown source_key: {source_key}. Add it to sources first.")
    seen = inserted = 0
    with open(csv_path, "r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        required = {"date", "metric", "value"}
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError("CSV is missing required columns: " + ", ".join(sorted(missing)))
        for row in reader:
            seen += 1
            observed_on = _clean(row.get("date"))
            metric = _clean(row.get("metric"))
            unit = _clean(row.get("unit")) or default_unit
            if not observed_on or not metric or not unit:
                raise ValueError(f"Missing date/metric/unit on CSV row {seen + 1}")
            try:
                date.fromisoformat(observed_on)
            except ValueError as exc:
                raise ValueError(f"Invalid ISO date on CSV row {seen + 1}: {observed_on!r}") from exc
            try:
                value = float(str(row.get("value", "")).replace(",", ""))
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Invalid numeric value on CSV row {seen + 1}") from exc
            if not math.isfinite(value):
                raise ValueError(f"Non-finite numeric value on CSV row {seen + 1}")
            commodity_key = _clean(row.get("commodity_key"))
            commodity_id = get_commodity_id(conn, commodity_key) if commodity_key else None
            if commodity_key and commodity_id is None:
                raise ValueError(f"Unknown commodity_key '{commodity_key}' on CSV row {seen + 1}")
            state = _clean(row.get("state"))
            district = _clean(row.get("district"))
            market = _clean(row.get("market"))
            location_id = None
            if state:
                existing = conn.execute(
                    "SELECT id FROM locations WHERE state=? AND COALESCE(district,'')=COALESCE(?,'') AND COALESCE(market_name,'')=COALESCE(?,'')",
                    (state, district, market),
                ).fetchone()
                if existing:
                    location_id = existing[0]
                else:
                    location_type = "mandi" if market else ("district" if district else "state")
                    location_id = conn.execute(
                        "INSERT INTO locations(state,district,market_name,location_type) VALUES (?,?,?,?)",
                        (state, district, market, location_type),
                    ).lastrowid
            cur = conn.execute(
                """INSERT OR IGNORE INTO observations
                (dataset_type,commodity_id,location_id,observed_on,metric,value,unit,grade,variety,market_name,source_id,source_record_key,quality_status,notes)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (dataset_type, commodity_id, location_id, observed_on, metric, value, unit,
                 _clean(row.get("grade")), _clean(row.get("variety")), market, source_id,
                 _clean(row.get("source_record_key")) or f"csv:{Path(csv_path).name}:{seen}",
                 "unreviewed", _clean(row.get("notes"))),
            )
            inserted += cur.rowcount
    conn.commit()
    return seen, inserted
