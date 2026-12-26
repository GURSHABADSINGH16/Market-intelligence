# Market Intelligence (standalone)

An independent multi-commodity agricultural market research application. It is separated from the CattleFlow shop application and does not import or open the shop's `db.py`, `main_window.py`, or `shop.db`.

## Requirements

- Windows 10/11
- Python 3.11+ (use the same Python installation that already runs the CattleFlow PySide6 application)
- PySide6

Install dependencies if needed:

```cmd
py -3 -m pip install -r requirements.txt
```

## Data location

The default database path is:

```text
C:\MarketIntelligenceData\market_intelligence.db
```

You can override it by setting `MARKET_INTELLIGENCE_DATA` to another directory. The database is intentionally excluded from Git.

## Run the desktop application

```cmd
py -3 app.py
```

or double-click `run_market_intelligence.bat`.

## CLI

```cmd
py -3 -m market_engine.cli init
py -3 -m market_engine.cli commodities --active-only
```

The CLI uses the same standalone database path by default. Use `--db` to override it.

## Tests

```cmd
py -3 -m unittest discover -s tests -v
```

## Migrating the existing research database

Close the integrated CattleFlow application before copying the database. Use SQLite's backup API rather than copying a live `.db` file in Explorer:

```cmd
py -3 -c "import sqlite3; s=sqlite3.connect(r'C:\ShopData-Market-Test\market_intelligence.db'); d=sqlite3.connect(r'C:\MarketIntelligenceData\market_intelligence.db'); s.backup(d); d.close(); s.close(); print('Database backup complete')"
```

Then verify the migrated record count:

```cmd
py -3 -c "import sqlite3; c=sqlite3.connect(r'C:\MarketIntelligenceData\market_intelligence.db'); print(c.execute(\"SELECT COUNT(*) FROM observations WHERE dataset_type='weather'\").fetchone()); c.close()"
```

The existing integrated copy should be retained until the standalone app opens and the observation count is verified.
