import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from market_engine.db import connect, initialize
from market_engine.ingest.csv_import import import_observations_csv
from market_engine.forecast.baselines import price_baseline


class IntegrationSafetyTests(unittest.TestCase):
    def test_market_db_is_separate_and_initializes_registry(self):
        with tempfile.TemporaryDirectory() as tmp:
            shop_db = Path(tmp) / "shop.db"
            market_db = Path(tmp) / "market_intelligence.db"
            shop_db.write_bytes(b"shop database sentinel")
            initialize(market_db)
            self.assertEqual(shop_db.read_bytes(), b"shop database sentinel")
            with connect(market_db) as conn:
                self.assertGreater(conn.execute("SELECT COUNT(*) FROM commodities").fetchone()[0], 10)
                self.assertIsNotNone(conn.execute("SELECT 1 FROM sqlite_master WHERE name='observations'").fetchone())

    def test_invalid_date_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "market.db"
            initialize(db)
            csv_path = Path(tmp) / "invalid.csv"
            csv_path.write_text(
                "date,commodity_key,metric,value,unit\n"
                "2026-99-40,mustard_seed,modal_price,6000,INR/quintal\n",
                encoding="utf-8",
            )
            with connect(db) as conn:
                with self.assertRaises(ValueError):
                    import_observations_csv(conn, csv_path, "mandi_price", "agmarknet")

    def test_baseline_does_not_pool_multiple_mandis(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "market.db"
            initialize(db)
            csv_path = Path(tmp) / "prices.csv"
            lines = ["date,commodity_key,state,district,market,metric,value,unit"]
            for i in range(60):
                day = (date(2026, 1, 1) + timedelta(days=i)).isoformat()
                market = "Sirsa" if i % 2 == 0 else "Hisar"
                lines.append(f"{day},mustard_seed,Haryana,{market},{market},modal_price,{6000+i},INR/quintal")
            csv_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            with connect(db) as conn:
                import_observations_csv(conn, csv_path, "mandi_price", "agmarknet")
                result = price_baseline(conn, "mustard_seed", horizon_days=7)
                self.assertEqual(result["status"], "ambiguous_series")
                self.assertIn("Sirsa", result["markets"])
                selected = price_baseline(conn, "mustard_seed", horizon_days=7, market_name="Sirsa")
                self.assertEqual(selected["status"], "experimental_baseline")


if __name__ == "__main__":
    unittest.main()
