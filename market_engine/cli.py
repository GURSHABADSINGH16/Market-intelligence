from __future__ import annotations
import argparse
from datetime import date, timedelta
import json
from pathlib import Path

from .db import connect, initialize, get_source_id
from .collectors.nasa_power import backfill_location, sync_location
from .ingest.csv_import import import_observations_csv
from .forecast.baselines import price_baseline
from .paths import database_path


def main() -> None:
    parser = argparse.ArgumentParser(prog="market-intelligence", description="Standalone Market Intelligence Engine")
    parser.add_argument("--db", default=str(database_path()), help="Standalone Market Intelligence database path")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init", help="Create the market database and seed commodity/source registry")
    p_list = sub.add_parser("commodities", help="List registered commodities")
    p_list.add_argument("--active-only", action="store_true")

    p_loc = sub.add_parser("add-weather-point", help="Register a weather location using verified coordinates")
    p_loc.add_argument("--state", required=True)
    p_loc.add_argument("--district", required=True)
    p_loc.add_argument("--latitude", type=float, required=True)
    p_loc.add_argument("--longitude", type=float, required=True)
    p_loc.add_argument("--crop-focus", default="")

    p_weather = sub.add_parser("sync-weather", help="Refresh recent daily NASA POWER weather for registered weather points")
    p_weather.add_argument("--start", default=(date.today() - timedelta(days=10)).isoformat(), help="YYYY-MM-DD; defaults to 10 days ago for routine refresh")
    p_weather.add_argument("--end", default=(date.today() - timedelta(days=3)).isoformat(), help="YYYY-MM-DD; defaults to three days ago because of NASA latency")

    p_backfill = sub.add_parser("backfill-weather", help="Backfill historical NASA POWER daily weather in yearly chunks")
    p_backfill.add_argument("--start-year", type=int, default=1981, help="First calendar year to download (NASA daily meteorology starts in 1981)")
    p_backfill.add_argument("--end", default=(date.today() - timedelta(days=3)).isoformat(), help="YYYY-MM-DD; defaults to three days ago")
    p_backfill.add_argument("--pause", type=float, default=0.5, help="Seconds to pause between yearly requests")

    p_import = sub.add_parser("import-csv", help="Import normalized government/market CSV data")
    p_import.add_argument("--file", required=True)
    p_import.add_argument("--dataset", required=True,
                          choices=["crop_area","crop_production","crop_yield","mandi_price","mandi_arrival","stock","trade","crushing","consumption","shop_quote","market_event","manual_note"])
    p_import.add_argument("--source", required=True, help="Source key, e.g. agmarknet or des_apy")
    p_import.add_argument("--unit", default=None)

    p_forecast = sub.add_parser("baseline-price", help="Generate an experimental price baseline")
    p_forecast.add_argument("--commodity", required=True)
    p_forecast.add_argument("--metric", default="modal_price")
    p_forecast.add_argument("--horizon", type=int, default=7)
    p_forecast.add_argument("--market", default=None)

    args = parser.parse_args()
    if args.command == "init":
        initialize(args.db)
        print(f"Initialized market database: {Path(args.db).resolve()}")
        return
    if not Path(args.db).exists():
        raise SystemExit("Market database not found. Run: python -m market_engine.cli init")

    with connect(args.db) as conn:
        if args.command == "commodities":
            query = "SELECT commodity_key,name,category,commodity_type,standard_unit FROM commodities"
            if args.active_only:
                query += " WHERE is_active=1"
            query += " ORDER BY category,name"
            for row in conn.execute(query):
                print("\t".join(str(row[k]) for k in row.keys()))
        elif args.command == "add-weather-point":
            cur = conn.execute(
                "INSERT INTO locations(state,district,latitude,longitude,location_type,crop_focus) VALUES (?,?,?,?,?,?)",
                (args.state, args.district, args.latitude, args.longitude, "weather_point", args.crop_focus),
            )
            location_id = cur.lastrowid
            conn.execute("INSERT INTO weather_points(location_id,provider) VALUES (?, 'NASA_POWER')", (location_id,))
            conn.commit()
            print(f"Added weather point id={location_id}. Verify the coordinates before syncing.")
        elif args.command == "sync-weather":
            start, end = date.fromisoformat(args.start), date.fromisoformat(args.end)
            source_id = get_source_id(conn, "nasa_power")
            points = conn.execute(
                """SELECT l.id,l.state,l.district,l.latitude,l.longitude FROM weather_points w
                JOIN locations l ON l.id=w.location_id WHERE w.enabled=1 AND l.latitude IS NOT NULL AND l.longitude IS NOT NULL"""
            ).fetchall()
            if not points:
                raise SystemExit("No weather points configured. Use add-weather-point first.")
            total_seen = total_inserted = 0
            for point in points:
                seen, inserted = sync_location(conn, point["id"], point["latitude"], point["longitude"], start, end, source_id)
                total_seen += seen
                total_inserted += inserted
                print(f"{point['state']} / {point['district']}: valid_values={seen}, inserted={inserted}, duplicates={seen-inserted}")
            print(f"TOTAL: valid_values={total_seen}, inserted={total_inserted}, duplicates={total_seen-total_inserted}")
        elif args.command == "backfill-weather":
            if args.start_year < 1981 or args.start_year > date.today().year:
                raise SystemExit("start-year must be between 1981 and the current year")
            start, end = date(args.start_year, 1, 1), date.fromisoformat(args.end)
            source_id = get_source_id(conn, "nasa_power")
            points = conn.execute(
                """SELECT l.id,l.state,l.district,l.latitude,l.longitude FROM weather_points w
                JOIN locations l ON l.id=w.location_id WHERE w.enabled=1 AND l.latitude IS NOT NULL AND l.longitude IS NOT NULL"""
            ).fetchall()
            if not points:
                raise SystemExit("No weather points configured. Use add-weather-point first.")
            totals = {"records_seen": 0, "records_inserted": 0, "duplicates_skipped": 0, "missing_values": 0}
            had_failures = False
            for point in points:
                result = backfill_location(
                    conn, point["id"], point["latitude"], point["longitude"],
                    start, end, source_id, pause_seconds=args.pause,
                )
                for key in totals:
                    totals[key] += result[key]
                if result["failures"]:
                    had_failures = True
                    print(f"{point['state']} / {point['district']}: FAILED at {result['failures'][0]['start']} - {result['failures'][0]['end']}: {result['failures'][0]['error']}")
                else:
                    print(f"{point['state']} / {point['district']}: years={result['chunks_succeeded']}, valid_values={result['records_seen']}, inserted={result['records_inserted']}, duplicates={result['duplicates_skipped']}, missing={result['missing_values']}")
            print("TOTAL: " + ", ".join(f"{key}={value}" for key, value in totals.items()))
            if had_failures:
                raise SystemExit("Backfill incomplete. Successful years are saved; rerun the same command to resume safely.")
        elif args.command == "import-csv":
            seen, inserted = import_observations_csv(conn, args.file, args.dataset, args.source, args.unit)
            print(f"CSV imported: seen={seen}, inserted={inserted}, duplicates_skipped={seen-inserted}")
        elif args.command == "baseline-price":
            print(json.dumps(price_baseline(conn, args.commodity, args.metric, args.horizon, args.market), indent=2))

if __name__ == "__main__":
    main()
