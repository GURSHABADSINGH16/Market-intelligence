from __future__ import annotations
import sqlite3
from pathlib import Path
from typing import Optional

from .registry import ALIASES, COMMODITIES, RELATIONSHIPS, SOURCE_SEEDS

SCHEMA_PATH = Path(__file__).with_name("schema.sql")


class ClosingConnection(sqlite3.Connection):
    """SQLite connection that closes after a ``with`` block.

    sqlite3.Connection's built-in context manager commits or rolls back, but
    does not close the connection. Closing here avoids leaving SQLite files
    locked on Windows after temporary/test or short-lived application work.
    """

    def __exit__(self, exc_type, exc_value, traceback):
        try:
            return super().__exit__(exc_type, exc_value, traceback)
        finally:
            self.close()


def connect(db_path: str | Path) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, factory=ClosingConnection)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


def initialize(db_path: str | Path) -> None:
    with connect(db_path) as conn:
        conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        conn.execute("INSERT OR IGNORE INTO schema_migrations(version) VALUES (1)")
        for row in SOURCE_SEEDS:
            key, name, org, source_type, url, tier, status, notes = row
            conn.execute(
                """INSERT OR IGNORE INTO sources
                (source_key,name,organisation,source_type,base_url,reliability_tier,access_status,notes)
                VALUES (?,?,?,?,?,?,?,?)""",
                row,
            )
        for row in COMMODITIES:
            key, name, category, ctype, unit, is_crop, description = row
            conn.execute(
                """INSERT OR IGNORE INTO commodities
                (commodity_key,name,category,commodity_type,standard_unit,is_crop,description)
                VALUES (?,?,?,?,?,?,?)""",
                (key, name, category, ctype, unit, is_crop, description),
            )
        for key, aliases in ALIASES.items():
            commodity_id = conn.execute("SELECT id FROM commodities WHERE commodity_key=?", (key,)).fetchone()[0]
            for alias in aliases:
                conn.execute(
                    "INSERT OR IGNORE INTO commodity_aliases(commodity_id,alias) VALUES (?,?)",
                    (commodity_id, alias),
                )
        for input_key, output_key, relation, factor, unit, notes in RELATIONSHIPS:
            input_id = conn.execute("SELECT id FROM commodities WHERE commodity_key=?", (input_key,)).fetchone()[0]
            output_id = conn.execute("SELECT id FROM commodities WHERE commodity_key=?", (output_key,)).fetchone()[0]
            conn.execute(
                """INSERT OR IGNORE INTO commodity_relationships
                (input_commodity_id,output_commodity_id,relationship_type,conversion_factor,conversion_unit,notes)
                VALUES (?,?,?,?,?,?)""",
                (input_id, output_id, relation, factor, unit, notes),
            )
        conn.commit()


def get_source_id(conn: sqlite3.Connection, source_key: str) -> Optional[int]:
    row = conn.execute("SELECT id FROM sources WHERE source_key=?", (source_key,)).fetchone()
    return int(row[0]) if row else None


def get_commodity_id(conn: sqlite3.Connection, commodity_key: str) -> Optional[int]:
    row = conn.execute("SELECT id FROM commodities WHERE commodity_key=?", (commodity_key,)).fetchone()
    return int(row[0]) if row else None
