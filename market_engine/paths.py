"""Central paths for the standalone Market Intelligence application."""
from __future__ import annotations

import os
from pathlib import Path


def data_directory() -> Path:
    """Return the standalone data directory, independent of CattleFlow Shop."""
    configured = os.environ.get("MARKET_INTELLIGENCE_DATA")
    if configured:
        return Path(configured).expanduser().resolve()
    if os.name == "nt":
        return Path(r"C:\MarketIntelligenceData")
    return (Path.home() / "MarketIntelligenceData").resolve()


def database_path() -> Path:
    return data_directory() / "market_intelligence.db"
