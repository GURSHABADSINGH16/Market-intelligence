import tempfile
import unittest
from pathlib import Path

from market_engine.db import initialize, connect
from market_engine.ingest.csv_import import import_observations_csv
from market_engine.forecast.baselines import price_baseline


class MarketEngineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "market.db"
        initialize(self.db)

    def tearDown(self):
        self.tmp.cleanup()

    def test_seeded_registry_and_relationships(self):
        with connect(self.db) as conn:
            names = {r[0] for r in conn.execute("SELECT commodity_key FROM commodities")}
            self.assertIn("mustard_seed", names)
            self.assertIn("cottonseed_cake", names)
            self.assertIn("wheat_bran", names)
            self.assertGreater(conn.execute("SELECT COUNT(*) FROM commodity_relationships").fetchone()[0], 5)

    def test_csv_import_and_duplicate_protection(self):
        csv_file = Path(self.tmp.name) / "prices.csv"
        csv_file.write_text(
            "date,commodity_key,state,district,market,metric,value,unit\n"
            "2026-01-01,mustard_seed,Haryana,Sirsa,Sirsa,modal_price,6000,INR/quintal\n",
            encoding="utf-8",
        )
        with connect(self.db) as conn:
            seen, inserted = import_observations_csv(conn, csv_file, "mandi_price", "agmarknet")
            self.assertEqual((seen, inserted), (1, 1))
            seen, inserted = import_observations_csv(conn, csv_file, "mandi_price", "agmarknet")
            self.assertEqual((seen, inserted), (1, 0))

    def test_baseline_refuses_insufficient_data(self):
        with connect(self.db) as conn:
            result = price_baseline(conn, "mustard_seed", horizon_days=7)
            self.assertEqual(result["status"], "insufficient_data")


if __name__ == "__main__":
    unittest.main()
