from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication, QMainWindow

from market_engine.db import initialize
from market_engine.paths import database_path
from market_intelligence_screen import MarketIntelligencePage


def main() -> int:
    db_path = database_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    initialize(db_path)

    app = QApplication(sys.argv)
    app.setApplicationName("Market Intelligence")
    app.setOrganizationName("Market Intelligence")

    window = QMainWindow()
    window.setWindowTitle("Market Intelligence")
    window.resize(1440, 900)
    window.setMinimumSize(1100, 700)
    window.setCentralWidget(MarketIntelligencePage(db_path=db_path))
    window.showMaximized()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
