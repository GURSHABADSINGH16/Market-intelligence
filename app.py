from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from market_engine.db import initialize
from market_engine.paths import database_path
from market_intelligence_screen import MarketIntelligencePage
from market_ui_theme import build_stylesheet


class MarketIntelligenceWindow(QMainWindow):
    """Standalone shell styled to match the former CattleFlow workspace.

    Only Market Intelligence features are shown here. No CattleFlow shop
    modules or shop database are imported or opened.
    """

    def __init__(self, db_path: Path):
        super().__init__()
        self.db_path = Path(db_path)
        self.settings = QSettings("Market Intelligence", "Market Intelligence")
        self.theme = str(self.settings.value("theme", "light"))
        if self.theme not in ("light", "dark"):
            self.theme = "light"

        self.setWindowTitle("Market Intelligence")
        self.resize(1440, 900)
        self.setMinimumSize(1180, 720)

        self.page = MarketIntelligencePage(db_path=self.db_path)
        self._build_shell()
        self._apply_theme()
        self._install_shortcuts()

    def _build_shell(self) -> None:
        shell = QWidget(self)
        shell_layout = QHBoxLayout(shell)
        shell_layout.setContentsMargins(0, 0, 0, 0)
        shell_layout.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(248)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(13, 22, 13, 18)
        side.setSpacing(5)

        brand = QLabel("Market Intelligence")
        brand.setObjectName("brand")
        brand.setWordWrap(True)
        side.addWidget(brand)

        tagline = QLabel("AGRICULTURAL RESEARCH")
        tagline.setObjectName("sidebarTagline")
        side.addWidget(tagline)
        side.addSpacing(26)

        self.overview_button = QPushButton("Market Intelligence")
        self.overview_button.setObjectName("nav")
        self.overview_button.setCheckable(True)
        self.overview_button.setChecked(True)
        self.overview_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.overview_button.setToolTip("Open the research dashboard · Ctrl+1")
        self.overview_button.clicked.connect(self.show_overview)
        side.addWidget(self.overview_button)

        self.weather_button = QPushButton("Weather Analytics")
        self.weather_button.setObjectName("nav")
        self.weather_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.weather_button.setToolTip("Open historical weather analytics · Ctrl+2")
        self.weather_button.clicked.connect(self.open_weather_analytics)
        side.addWidget(self.weather_button)

        side.addStretch(1)

        workspace_note = QLabel("Independent research workspace\nShop records are not accessed")
        workspace_note.setObjectName("sidebarNote")
        workspace_note.setWordWrap(True)
        side.addWidget(workspace_note)

        shortcut_note = QLabel("Ctrl+1  Dashboard\nCtrl+2  Weather analytics\nCtrl+T  Change appearance")
        shortcut_note.setObjectName("sidebarHint")
        shortcut_note.setWordWrap(True)
        side.addWidget(shortcut_note)

        self.theme_button = QPushButton()
        self.theme_button.setObjectName("navfoot")
        self.theme_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.theme_button.clicked.connect(self.toggle_theme)
        side.addWidget(self.theme_button)
        self._update_theme_button()

        shell_layout.addWidget(sidebar)
        shell_layout.addWidget(self.page, 1)
        self.setCentralWidget(shell)

    def _install_shortcuts(self) -> None:
        self._shortcuts: list[QShortcut] = []
        for key, callback in (
            ("Ctrl+1", self.show_overview),
            ("Ctrl+2", self.open_weather_analytics),
            ("Ctrl+T", self.toggle_theme),
        ):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.activated.connect(callback)
            self._shortcuts.append(shortcut)

    def _apply_theme(self) -> None:
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(build_stylesheet(self.theme))

    def _update_theme_button(self) -> None:
        if self.theme == "light":
            self.theme_button.setText("Switch to dark mode")
        else:
            self.theme_button.setText("Switch to light mode")

    def toggle_theme(self) -> None:
        self.theme = "dark" if self.theme == "light" else "light"
        self.settings.setValue("theme", self.theme)
        self._apply_theme()
        self._update_theme_button()

    def show_overview(self) -> None:
        self.overview_button.setChecked(True)
        self.page.refresh()

    def open_weather_analytics(self) -> None:
        self.page.open_weather_analytics()
        self.overview_button.setChecked(True)


def main() -> int:
    db_path = database_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    initialize(db_path)

    app = QApplication(sys.argv)
    app.setApplicationName("Market Intelligence")
    app.setOrganizationName("Market Intelligence")

    window = MarketIntelligenceWindow(db_path)
    window.showMaximized()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
