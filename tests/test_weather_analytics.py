import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from market_engine.db import connect, get_source_id, initialize
from market_engine.weather_analytics import (
    annual_temperature_series,
    monthly_weather_summary,
    rainfall_anomaly,
    seasonal_rainfall,
)


class WeatherAnalyticsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "market.db"
        initialize(self.db)
        with connect(self.db) as conn:
            self.location_id = conn.execute(
                "INSERT INTO locations(state,district,latitude,longitude,location_type) VALUES (?,?,?,?,?)",
                ("Haryana", "Sirsa", 29.5349, 75.0290, "weather_point"),
            ).lastrowid
            conn.execute(
                "INSERT INTO weather_points(location_id,provider,enabled) VALUES (?, 'NASA_POWER', 1)",
                (self.location_id,),
            )
            self.source_id = get_source_id(conn, "nasa_power")

    def tearDown(self):
        self.tmp.cleanup()

    def insert_day(self, conn, day, *, rain=1.0, tmean=20.0, tmax=28.0, tmin=12.0, rh=50.0, source_id=None):
        source_id = self.source_id if source_id is None else source_id
        values = {
            "precipitation": (rain, "mm/day"),
            "temperature_mean": (tmean, "degC"),
            "temperature_max": (tmax, "degC"),
            "temperature_min": (tmin, "degC"),
            "relative_humidity_mean": (rh, "%"),
        }
        for metric, (value, unit) in values.items():
            if value is None:
                continue
            conn.execute(
                """INSERT INTO observations
                (dataset_type,location_id,observed_on,metric,value,unit,source_id,source_record_key,quality_status)
                VALUES ('weather',?,?,?,?,?,?,?,'valid')""",
                (self.location_id, day.isoformat(), metric, value, unit, source_id,
                 f"test:{source_id}:{day.isoformat()}:{metric}"),
            )

    def insert_range(self, conn, start, end, **kwargs):
        current = start
        while current <= end:
            self.insert_day(conn, current, **kwargs)
            current += timedelta(days=1)

    def test_complete_month_rainfall_and_temperature_are_calculated(self):
        with connect(self.db) as conn:
            self.insert_range(conn, date(2025, 1, 1), date(2025, 1, 31), rain=2.0, tmean=18.0, tmax=25.0, tmin=10.0, rh=55.0)
            january = monthly_weather_summary(conn, self.location_id, 2025)[0]
            self.assertTrue(january["rainfall_complete"])
            self.assertEqual(january["rainfall_total_mm"], 62.0)
            self.assertEqual(january["rainfall_coverage_pct"], 100.0)
            self.assertEqual(january["temperature_mean_c"], 18.0)
            self.assertEqual(january["temperature_max_daily_mean_c"], 25.0)
            self.assertEqual(january["relative_humidity_mean_pct"], 55.0)

    def test_incomplete_month_is_not_reported_as_full_month_total(self):
        with connect(self.db) as conn:
            self.insert_range(conn, date(2025, 1, 1), date(2025, 1, 27), rain=1.0)
            january = monthly_weather_summary(conn, self.location_id, 2025)[0]
            self.assertFalse(january["rainfall_complete"])
            self.assertIsNone(january["rainfall_total_mm"])
            self.assertEqual(january["rainfall_partial_sum_mm"], 27.0)
            self.assertAlmostEqual(january["rainfall_coverage_pct"], 27 / 31 * 100, places=2)

    def test_rainfall_total_is_not_claimed_complete_when_one_day_is_missing(self):
        with connect(self.db) as conn:
            self.insert_range(conn, date(2025, 1, 1), date(2025, 1, 30), rain=1.0)
            january = monthly_weather_summary(conn, self.location_id, 2025)[0]
            self.assertGreater(january["rainfall_coverage_pct"], 95.0)
            self.assertFalse(january["rainfall_complete"])
            self.assertIsNone(january["rainfall_total_mm"])
            self.assertEqual(january["rainfall_partial_sum_mm"], 30.0)

    def test_no_data_is_not_interpreted_as_zero_rainfall(self):
        with connect(self.db) as conn:
            january = monthly_weather_summary(conn, self.location_id, 2025)[0]
            self.assertIsNone(january["rainfall_total_mm"])
            self.assertIsNone(january["rainfall_partial_sum_mm"])
            self.assertEqual(january["rainfall_observed_days"], 0)

    def test_seasonal_rainfall_anomaly_uses_only_complete_baseline_seasons(self):
        with connect(self.db) as conn:
            self.insert_range(conn, date(2024, 6, 1), date(2024, 9, 30), rain=1.0)
            self.insert_range(conn, date(2025, 6, 1), date(2025, 9, 30), rain=3.0)
            self.insert_range(conn, date(2026, 6, 1), date(2026, 9, 30), rain=4.0)
            result = rainfall_anomaly(
                conn, self.location_id, 2026, season="monsoon",
                baseline_start_year=2024, baseline_end_year=2025,
                minimum_baseline_years=2,
            )
            self.assertEqual(result["status"], "ready")
            self.assertEqual(result["baseline_year_count"], 2)
            self.assertEqual(result["baseline_mean_mm"], 244.0)
            self.assertEqual(result["target"]["rainfall_total_mm"], 488.0)
            self.assertEqual(result["anomaly_mm"], 244.0)
            self.assertEqual(result["anomaly_pct"], 100.0)

    def test_season_with_less_than_95_percent_coverage_is_incomplete(self):
        with connect(self.db) as conn:
            self.insert_range(conn, date(2025, 6, 1), date(2025, 9, 23), rain=1.0)
            result = seasonal_rainfall(conn, self.location_id, 2025, season="monsoon")
            self.assertEqual(result["status"], "incomplete")
            self.assertIsNone(result["rainfall_total_mm"])
            self.assertLess(result["coverage_pct"], 95.0)

    def test_annual_temperature_series_calculates_daily_averages(self):
        with connect(self.db) as conn:
            self.insert_range(conn, date(2024, 1, 1), date(2024, 12, 31), tmean=21.5, tmax=29.0, tmin=14.0, rain=None)
            result = annual_temperature_series(conn, self.location_id, 2024, 2024)[0]
            self.assertEqual(result["status"], "complete")
            self.assertEqual(result["mean_temp_c"], 21.5)
            self.assertEqual(result["mean_daily_max_c"], 29.0)
            self.assertEqual(result["mean_daily_min_c"], 14.0)
            self.assertEqual(result["mean_temp_coverage_pct"], 100.0)

    def test_analytics_filter_to_configured_source(self):
        with connect(self.db) as conn:
            other_source_id = conn.execute(
                """INSERT INTO sources(source_key,name,organisation,source_type,reliability_tier,access_status)
                   VALUES ('test_weather','Test weather','Test','manual','unrated','available')"""
            ).lastrowid
            self.insert_range(conn, date(2025, 1, 1), date(2025, 1, 31), rain=2.0)
            self.insert_range(conn, date(2025, 1, 1), date(2025, 1, 31), rain=100.0, source_id=other_source_id)
            january = monthly_weather_summary(conn, self.location_id, 2025)[0]
            self.assertEqual(january["rainfall_total_mm"], 62.0)


if __name__ == "__main__":
    unittest.main()
