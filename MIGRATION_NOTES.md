# Migration notes

1. The new repository is independent of CattleFlow Shop.
2. Copy the entire `market_engine` directory and the standalone application files into the new repository.
3. The GUI uses `MarketIntelligencePage` but supplies an explicit database path from `market_engine.paths`.
4. The database is migrated separately using SQLite's backup API. Do not commit `.db`, WAL, or SHM files.
5. Keep the integrated version in `C:\Shop` untouched until the standalone app is verified.
6. Only after verification should the Market Intelligence navigation entry and screen be removed from the CattleFlow branch.
