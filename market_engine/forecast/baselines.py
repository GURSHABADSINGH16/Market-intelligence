"""Transparent baselines only. These are not trained ML forecasts."""
from __future__ import annotations
from datetime import date, timedelta
import math


def price_baseline(conn, commodity_key: str, metric: str = "modal_price", horizon_days: int = 7,
                   market_name: str | None = None) -> dict:
    commodity = conn.execute("SELECT id,name FROM commodities WHERE commodity_key=?", (commodity_key,)).fetchone()
    if not commodity:
        raise ValueError(f"Unknown commodity: {commodity_key}")
    if horizon_days not in (7, 30, 90, 180, 270, 365):
        raise ValueError("Supported horizons: 7, 30, 90, 180, 270, 365 days")

    # Do not pool separate mandis or shop quotations into one price series.
    # A local supplier quote is a different commercial basis from a mandi modal price.
    if market_name is None:
        markets = [r[0] for r in conn.execute(
            """SELECT DISTINCT COALESCE(market_name, '') FROM observations
            WHERE dataset_type='mandi_price' AND commodity_id=? AND metric=?
              AND quality_status IN ('valid','unreviewed') ORDER BY 1""",
            (commodity["id"], metric),
        ).fetchall()]
        if len(markets) > 1:
            return {
                "status": "ambiguous_series", "commodity": commodity["name"],
                "horizon_days": horizon_days, "markets": [m or "(unspecified market)" for m in markets],
                "message": "Price observations exist for multiple mandis. Select one market; CattleFlow will not average different market prices into one forecast."
            }

    rows = conn.execute(
        """SELECT observed_on,value,unit,market_name FROM observations
        WHERE dataset_type='mandi_price' AND commodity_id=? AND metric=?
          AND quality_status IN ('valid','unreviewed') AND (? IS NULL OR market_name=?)
        ORDER BY observed_on DESC LIMIT 180""",
        (commodity["id"], metric, market_name, market_name),
    ).fetchall()
    units = sorted({str(r["unit"]) for r in rows if r["unit"]})
    if len(units) > 1:
        return {
            "status": "ambiguous_series", "commodity": commodity["name"],
            "horizon_days": horizon_days, "units": units,
            "message": "The selected market contains different price units. Normalize the data or select a single unit before forecasting."
        }
    values = [float(r["value"]) for r in rows if r["value"] is not None]
    if horizon_days > 30:
        return {"status": "insufficient_data", "commodity": commodity["name"], "horizon_days": horizon_days,
                "observations": len(values), "required": "multi-season crop fundamentals and at least 24 months of aligned market history",
                "message": "The 3–12 month forecasting model is not enabled yet. CattleFlow will not extrapolate a short-term price baseline into a long-term forecast."}
    if len(values) < 30:
        return {"status": "insufficient_data", "commodity": commodity["name"], "horizon_days": horizon_days,
                "observations": len(values), "required": 30,
                "message": "Need at least 30 usable historical mandi-price observations for this baseline. No forecast was generated."}
    recent = list(reversed(values[:30]))
    sorted_recent = sorted(recent)
    median = sorted_recent[len(sorted_recent)//2]
    deviations = sorted(abs(x - median) for x in recent)
    mad = deviations[len(deviations)//2]
    scale = math.sqrt(max(horizon_days, 1) / 7)
    band = max(1.4826 * mad * scale, median * 0.01)
    target = date.today() + timedelta(days=horizon_days)
    result = {
        "status": "experimental_baseline",
        "commodity": commodity["name"],
        "market": market_name or (rows[0]["market_name"] if rows else None),
        "horizon_days": horizon_days,
        "target_date": target.isoformat(),
        "predicted_value": round(median, 2),
        "lower_bound": round(max(0.0, median - band), 2),
        "upper_bound": round(median + band, 2),
        "unit": units[0] if units else "same unit as imported prices",
        "model": "30-observation median baseline",
        "observations": len(values),
        "message": "This is a naive mandi-price baseline for comparison, not a machine-learning forecast. Its band is descriptive, not a calibrated confidence interval."
    }
    return result
