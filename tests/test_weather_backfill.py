import tempfile
import unittest
from datetime import date
from pathlib import Path

from unittest.mock import patch

from market_engine.collectors.nasa_power import backfill_location, sync_location
from market_engine.db import connect, get_source_id, initialize


class WeatherBackfillTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "market.db"
        initialize(self.db)
        with connect(self.db) as conn:
            location_id = conn.execute(
                "INSERT INTO locations(state,district,latitude,longitude,location_type) VALUES (?,?,?,?,?)",
                ("Haryana", "Sirsa", 29.5349, 75.0290, "weather_point"),
            ).lastrowid
            conn.execute(
                "INSERT INTO weather_points(location_id,provider,enabled) VALUES (?, 'NASA_POWER', 1)",
                (location_id,),
            )
            self.location_id = location_id
            self.source_id = get_source_id(conn, "nasa_power")

    def tearDown(self):
        self.tmp.cleanup()

    @staticmethod
    def fake_fetcher(latitude, longitude, start, end):
        return [{
            "observed_on": start.isoformat(),
            "PRECTOTCORR": 0.0,
            "T2M": 18.0,
            "T2M_MAX": 27.0,
            "T2M_MIN": 10.0,
            "RH2M": 45.0,
        }]

    def test_backfill_splits_at_calendar_year_and_is_idempotent(self):
        with connect(self.db) as conn:
            first = backfill_location(
                conn,
                self.location_id,
                29.5349,
                75.0290,
                date(2024, 12, 30),
                date(2025, 1, 2),
                self.source_id,
                pause_seconds=0,
                fetcher=self.fake_fetcher,
            )
            self.assertEqual(first["chunks_requested"], 2)
            self.assertEqual(first["chunks_succeeded"], 2)
            self.assertEqual(first["records_seen"], 10)
            self.assertEqual(first["records_inserted"], 10)
            self.assertEqual(first["duplicates_skipped"], 0)
            self.assertEqual(first["failures"], [])

            second = backfill_location(
                conn,
                self.location_id,
                29.5349,
                75.0290,
                date(2024, 12, 30),
                date(2025, 1, 2),
                self.source_id,
                pause_seconds=0,
                fetcher=self.fake_fetcher,
            )
            self.assertEqual(second["records_seen"], 10)
            self.assertEqual(second["records_inserted"], 0)
            self.assertEqual(second["duplicates_skipped"], 10)
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM observations WHERE dataset_type='weather'").fetchone()[0],
                10,
            )

    def test_missing_values_are_not_counted_as_duplicates(self):
        def fetch_with_missing(latitude, longitude, start, end):
            row = self.fake_fetcher(latitude, longitude, start, end)[0]
            row["RH2M"] = None
            return [row]

        with connect(self.db) as conn:
            result = backfill_location(
                conn,
                self.location_id,
                29.5349,
                75.0290,
                date(2025, 1, 1),
                date(2025, 1, 1),
                self.source_id,
                pause_seconds=0,
                fetcher=fetch_with_missing,
            )
            self.assertEqual(result["records_seen"], 4)
            self.assertEqual(result["records_inserted"], 4)
            self.assertEqual(result["missing_values"], 1)
            self.assertEqual(result["duplicates_skipped"], 0)

    def test_backfill_rejects_dates_before_nasa_daily_archive(self):
        with connect(self.db) as conn:
            with self.assertRaises(ValueError):
                backfill_location(
                    conn,
                    self.location_id,
                    29.5349,
                    75.0290,
                    date(1980, 12, 31),
                    date(1981, 1, 2),
                    self.source_id,
                    pause_seconds=0,
                    fetcher=self.fake_fetcher,
                )

    def test_recent_sync_counts_valid_values_not_empty_slots(self):
        with connect(self.db) as conn:
            with patch("market_engine.collectors.nasa_power.fetch_daily", self.fake_fetcher):
                seen, inserted = sync_location(
                    conn,
                    self.location_id,
                    29.5349,
                    75.0290,
                    date(2025, 1, 1),
                    date(2025, 1, 1),
                    self.source_id,
                )
            run = conn.execute(
                "SELECT records_seen,records_inserted,records_skipped FROM collection_runs ORDER BY id DESC LIMIT 1"
            ).fetchone()
            self.assertEqual(tuple(run), (5, 5, 0))
            self.assertEqual((seen, inserted), (5, 5))


if __name__ == "__main__":
    unittest.main()
