"""Market Intelligence screen for CattleFlow.

Uses its own SQLite database. It never opens or modifies shop.db.
"""
from __future__ import annotations

import os
import sqlite3
from datetime import date, timedelta
from pathlib import Path

from PySide6.QtCore import QThread, Signal, Qt
from PySide6.QtGui import QDoubleValidator
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
    QHeaderView,
)

from market_engine.db import connect, get_source_id, initialize
from market_engine.paths import database_path
from market_engine.collectors.nasa_power import backfill_location, sync_location
from market_engine.ingest.csv_import import import_observations_csv
from market_engine.forecast.baselines import price_baseline
from market_engine.weather_analytics_dialog import WeatherAnalyticsDialog


DATASET_OPTIONS = {
    "Mandi prices": "mandi_price",
    "Mandi arrivals": "mandi_arrival",
    "Crop area sown": "crop_area",
    "Crop production": "crop_production",
    "Crop yield": "crop_yield",
    "Stocks": "stock",
    "Imports / exports": "trade",
    "Crushing activity": "crushing",
    "Consumption": "consumption",
    "Supplier quotations": "shop_quote",
    "Market events": "market_event",
    "Manual observations": "manual_note",
}


class MetricCard(QFrame):
    def __init__(self, title: str, value: str = "—", note: str = ""):
        super().__init__()
        self.setObjectName("marketMetricCard")
        self.setFrameShape(QFrame.Shape.StyledPanel)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(3)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("marketMetricTitle")
        self.value_label = QLabel(value)
        self.value_label.setObjectName("marketMetricValue")
        self.note_label = QLabel(note)
        self.note_label.setObjectName("marketMetricNote")
        self.note_label.setWordWrap(True)
        layout.addWidget(self.title_label)
        layout.addWidget(self.value_label)
        layout.addWidget(self.note_label)

    def set_value(self, value: str, note: str | None = None) -> None:
        self.value_label.setText(value)
        if note is not None:
            self.note_label.setText(note)


class WeatherPointDialog(QDialog):
    """Register a location only after the user supplies verified coordinates."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Add weather location")
        self.setMinimumWidth(390)
        form = QFormLayout(self)
        self.state = QLineEdit()
        self.district = QLineEdit()
        self.latitude = QLineEdit()
        self.longitude = QLineEdit()
        self.crop_focus = QLineEdit()
        self.crop_focus.setPlaceholderText("e.g. mustard,cotton,wheat")
        lat_validator = QDoubleValidator(-90.0, 90.0, 6, self)
        lon_validator = QDoubleValidator(-180.0, 180.0, 6, self)
        self.latitude.setValidator(lat_validator)
        self.longitude.setValidator(lon_validator)
        form.addRow("State", self.state)
        form.addRow("District", self.district)
        form.addRow("Latitude", self.latitude)
        form.addRow("Longitude", self.longitude)
        form.addRow("Crop focus (optional)", self.crop_focus)
        hint = QLabel("Enter verified coordinates. The engine will not guess district locations.")
        hint.setWordWrap(True)
        hint.setObjectName("hint")
        form.addRow(hint)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def values(self):
        return {
            "state": self.state.text().strip(),
            "district": self.district.text().strip(),
            "latitude": float(self.latitude.text()),
            "longitude": float(self.longitude.text()),
            "crop_focus": self.crop_focus.text().strip(),
        }

    def accept(self):
        if not self.state.text().strip() or not self.district.text().strip():
            QMessageBox.warning(self, "Missing location", "Enter both state and district.")
            return
        try:
            values = self.values()
        except ValueError:
            QMessageBox.warning(self, "Invalid coordinates", "Enter valid latitude and longitude.")
            return
        if not (-90 <= values["latitude"] <= 90 and -180 <= values["longitude"] <= 180):
            QMessageBox.warning(self, "Invalid coordinates", "Latitude must be -90 to 90 and longitude -180 to 180.")
            return
        super().accept()


class WeatherSyncWorker(QThread):
    completed = Signal(str, bool)

    def __init__(self, db_path: Path, parent=None):
        super().__init__(parent)
        self.db_path = db_path

    def run(self):
        try:
            initialize(self.db_path)
            with connect(self.db_path) as conn:
                source_id = get_source_id(conn, "nasa_power")
                points = conn.execute(
                    """SELECT l.id,l.state,l.district,l.latitude,l.longitude
                    FROM weather_points w JOIN locations l ON l.id=w.location_id
                    WHERE w.enabled=1 AND l.latitude IS NOT NULL AND l.longitude IS NOT NULL
                    ORDER BY l.state,l.district"""
                ).fetchall()
                if not points:
                    self.completed.emit("No weather locations are configured. Add a verified district location first.", False)
                    return
                start = date.today() - timedelta(days=10)
                # POWER meteorological values are generally available with a short delay.
                end = date.today() - timedelta(days=3)
                seen_total = inserted_total = 0
                failures = []
                for point in points:
                    try:
                        seen, inserted = sync_location(
                            conn, point["id"], point["latitude"], point["longitude"], start, end, source_id
                        )
                        seen_total += seen
                        inserted_total += inserted
                    except Exception as exc:  # one district should not stop the remaining locations
                        failures.append(f"{point['district']}, {point['state']}: {exc}")
                if failures:
                    message = (
                        f"Weather sync partially completed. Inserted {inserted_total} of {seen_total} data points.\n\n"
                        + "\n".join(failures[:8])
                    )
                    self.completed.emit(message, False)
                else:
                    self.completed.emit(
                        f"Weather sync complete. {seen_total} valid values checked; {inserted_total} new values inserted; "
                        f"{seen_total - inserted_total} duplicates skipped.",
                        True,
                    )
        except Exception as exc:
            self.completed.emit(f"Weather sync failed: {exc}", False)


class WeatherBackfillWorker(QThread):
    completed = Signal(str, bool)

    def __init__(self, db_path: Path, start_year: int, parent=None):
        super().__init__(parent)
        self.db_path = db_path
        self.start_year = start_year

    def run(self):
        try:
            initialize(self.db_path)
            end_date = date.today() - timedelta(days=3)
            start_date = date(self.start_year, 1, 1)
            if start_date > end_date:
                self.completed.emit("The selected start year is later than the available data range.", False)
                return

            with connect(self.db_path) as conn:
                source_id = get_source_id(conn, "nasa_power")
                points = conn.execute(
                    """SELECT l.id,l.state,l.district,l.latitude,l.longitude
                    FROM weather_points w JOIN locations l ON l.id=w.location_id
                    WHERE w.enabled=1 AND l.latitude IS NOT NULL AND l.longitude IS NOT NULL
                    ORDER BY l.state,l.district"""
                ).fetchall()
                if not points:
                    self.completed.emit("No weather locations are configured. Add a verified location first.", False)
                    return

                totals = {"records_seen": 0, "records_inserted": 0, "duplicates_skipped": 0, "missing_values": 0}
                failures = []
                for point in points:
                    result = backfill_location(
                        conn,
                        point["id"],
                        point["latitude"],
                        point["longitude"],
                        start_date,
                        end_date,
                        source_id,
                    )
                    for key in totals:
                        totals[key] += result[key]
                    if result["failures"]:
                        failure = result["failures"][0]
                        failures.append(
                            f"{point['district']}, {point['state']} ({failure['start']}): {failure['error']}"
                        )

                message = (
                    f"Historical weather backfill finished through {end_date.isoformat()}. "
                    f"Valid values: {totals['records_seen']}; new records: {totals['records_inserted']}; "
                    f"duplicates: {totals['duplicates_skipped']}; missing values: {totals['missing_values']}."
                )
                if failures:
                    message += "\n\nSome locations need a retry:\n" + "\n".join(failures[:8])
                    self.completed.emit(message, False)
                else:
                    self.completed.emit(message, True)
        except Exception as exc:
            self.completed.emit(f"Historical weather backfill failed: {exc}", False)


class MarketIntelligencePage(QWidget):
    def __init__(self, db_path: str | Path | None = None, parent=None):
        super().__init__(parent)
        self.db_path = Path(db_path) if db_path else database_path()
        self._weather_worker = None
        initialize(self.db_path)
        self._build_ui()
        self.refresh()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(12)

        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title = QLabel("Market Intelligence")
        title.setObjectName("pageTitle")
        subtitle = QLabel("All-India, multi-commodity research and forecasting")
        subtitle.setObjectName("hint")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box, 1)
        self.refresh_button = QPushButton("Refresh")
        self.refresh_button.clicked.connect(self.refresh)
        header.addWidget(self.refresh_button)
        root.addLayout(header)

        self.database_label = QLabel()
        self.database_label.setObjectName("hint")
        self.database_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        root.addWidget(self.database_label)

        cards = QGridLayout()
        cards.setHorizontalSpacing(10)
        cards.setVerticalSpacing(10)
        self.commodity_card = MetricCard("Registered commodities")
        self.observation_card = MetricCard("Stored observations")
        self.location_card = MetricCard("Tracked locations")
        self.source_card = MetricCard("Research sources")
        cards.addWidget(self.commodity_card, 0, 0)
        cards.addWidget(self.observation_card, 0, 1)
        cards.addWidget(self.location_card, 0, 2)
        cards.addWidget(self.source_card, 0, 3)
        root.addLayout(cards)

        actions = QHBoxLayout()
        self.import_button = QPushButton("Import CSV data")
        self.import_button.clicked.connect(self.import_csv)
        self.add_weather_button = QPushButton("Add weather location")
        self.add_weather_button.clicked.connect(self.add_weather_location)
        self.sync_weather_button = QPushButton("Sync recent weather")
        self.sync_weather_button.clicked.connect(self.sync_weather)
        self.backfill_weather_button = QPushButton("Backfill historical weather")
        self.backfill_weather_button.clicked.connect(self.backfill_weather)
        self.weather_analytics_button = QPushButton("Weather analytics")
        self.weather_analytics_button.clicked.connect(self.open_weather_analytics)
        actions.addWidget(self.import_button)
        actions.addWidget(self.add_weather_button)
        actions.addWidget(self.sync_weather_button)
        actions.addWidget(self.backfill_weather_button)
        actions.addWidget(self.weather_analytics_button)
        actions.addStretch(1)
        root.addLayout(actions)

        tables = QGridLayout()
        tables.setHorizontalSpacing(14)
        tables.setVerticalSpacing(8)
        commodity_heading = QLabel("Commodity registry")
        commodity_heading.setObjectName("sectionTitle")
        source_heading = QLabel("Data source readiness")
        source_heading.setObjectName("sectionTitle")
        self.commodity_table = QTableWidget(0, 4)
        self.commodity_table.setHorizontalHeaderLabels(["Commodity", "Category", "Type", "Unit"])
        self.source_table = QTableWidget(0, 3)
        self.source_table.setHorizontalHeaderLabels(["Source", "Method", "Access status"])
        for table in (self.commodity_table, self.source_table):
            table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
            table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
            table.setAlternatingRowColors(True)
            table.verticalHeader().setVisible(False)
            table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
            table.setMinimumHeight(270)
        tables.addWidget(commodity_heading, 0, 0)
        tables.addWidget(source_heading, 0, 1)
        tables.addWidget(self.commodity_table, 1, 0)
        tables.addWidget(self.source_table, 1, 1)
        root.addLayout(tables, 1)

        forecast_row = QHBoxLayout()
        forecast_heading = QLabel("Experimental price baseline")
        forecast_heading.setObjectName("sectionTitle")
        self.commodity_combo = QComboBox()
        self.commodity_combo.currentIndexChanged.connect(self._refresh_market_choices)
        self.market_combo = QComboBox()
        self.horizon_combo = QComboBox()
        for days in (7, 30, 90, 180, 270, 365):
            self.horizon_combo.addItem(f"{days} days", days)
        self.forecast_button = QPushButton("Check data sufficiency")
        self.forecast_button.clicked.connect(self.run_baseline)
        forecast_row.addWidget(forecast_heading)
        forecast_row.addStretch(1)
        forecast_row.addWidget(self.commodity_combo, 2)
        forecast_row.addWidget(self.market_combo, 1)
        forecast_row.addWidget(self.horizon_combo)
        forecast_row.addWidget(self.forecast_button)
        root.addLayout(forecast_row)

        self.status_label = QLabel("Market database initialized.")
        self.status_label.setObjectName("hint")
        self.status_label.setWordWrap(True)
        root.addWidget(self.status_label)

        note = QLabel(
            "This is an experimental research workspace, not a live price recommendation. "
            "All research records are stored in the standalone Market Intelligence database."
        )
        note.setObjectName("hint")
        note.setWordWrap(True)
        root.addWidget(note)

    def on_show(self):
        self.refresh()

    def refresh(self):
        try:
            initialize(self.db_path)
            with connect(self.db_path) as conn:
                counts = {
                    "commodities": conn.execute("SELECT COUNT(*) FROM commodities WHERE is_active=1").fetchone()[0],
                    "observations": conn.execute("SELECT COUNT(*) FROM observations").fetchone()[0],
                    "locations": conn.execute("SELECT COUNT(*) FROM locations WHERE is_active=1").fetchone()[0],
                    "sources": conn.execute("SELECT COUNT(*) FROM sources WHERE is_active=1").fetchone()[0],
                }
                self.commodity_card.set_value(str(counts["commodities"]), "Across crops and processed products")
                self.observation_card.set_value(f"{counts['observations']:,}", "Imported or collected data points")
                self.location_card.set_value(str(counts["locations"]), "State, district and mandi records")
                self.source_card.set_value(str(counts["sources"]), "Official, industry and local sources")
                self.database_label.setText(f"Separate research database: {self.db_path}")

                commodities = conn.execute(
                    "SELECT commodity_key,name,category,commodity_type,standard_unit FROM commodities "
                    "WHERE is_active=1 ORDER BY category,name"
                ).fetchall()
                self.commodity_table.setRowCount(len(commodities))
                self.commodity_combo.clear()
                for row_index, row in enumerate(commodities):
                    for col, value in enumerate((row["name"], row["category"], row["commodity_type"], row["standard_unit"])):
                        self.commodity_table.setItem(row_index, col, QTableWidgetItem(str(value)))
                    self.commodity_combo.addItem(row["name"], row["commodity_key"])

                sources = conn.execute(
                    "SELECT name,source_type,access_status FROM sources WHERE is_active=1 ORDER BY reliability_tier,name"
                ).fetchall()
                self.source_table.setRowCount(len(sources))
                for row_index, row in enumerate(sources):
                    for col, value in enumerate((row["name"], row["source_type"], row["access_status"])):
                        self.source_table.setItem(row_index, col, QTableWidgetItem(str(value)))
                self._refresh_market_choices()
        except Exception as exc:
            self.status_label.setText(f"Could not refresh Market Intelligence: {exc}")

    def _refresh_market_choices(self, *_):
        commodity_key = self.commodity_combo.currentData()
        self.market_combo.clear()
        self.market_combo.addItem("Auto / unambiguous", None)
        if not commodity_key:
            return
        try:
            with connect(self.db_path) as conn:
                commodity_id = conn.execute(
                    "SELECT id FROM commodities WHERE commodity_key=?", (commodity_key,)
                ).fetchone()
                if not commodity_id:
                    return
                markets = conn.execute(
                    """SELECT DISTINCT market_name FROM observations
                    WHERE dataset_type='mandi_price' AND commodity_id=? AND metric='modal_price'
                      AND quality_status IN ('valid','unreviewed') AND market_name IS NOT NULL
                    ORDER BY market_name""",
                    (commodity_id[0],),
                ).fetchall()
            for row in markets:
                self.market_combo.addItem(str(row[0]), str(row[0]))
        except Exception as exc:
            self.status_label.setText(f"Could not load market choices: {exc}")

    def import_csv(self):
        filename, _ = QFileDialog.getOpenFileName(
            self, "Select normalized market CSV", "", "CSV files (*.csv);;All files (*.*)"
        )
        if not filename:
            return
        dataset_label, ok = QInputDialog.getItem(
            self, "Dataset type", "What kind of observations does this file contain?",
            list(DATASET_OPTIONS.keys()), 0, False
        )
        if not ok:
            return
        with connect(self.db_path) as conn:
            choices = conn.execute(
                "SELECT source_key,name FROM sources WHERE is_active=1 ORDER BY name"
            ).fetchall()
        labels = [f"{row['name']} ({row['source_key']})" for row in choices]
        selected, ok = QInputDialog.getItem(self, "Data source", "Select the original source:", labels, 0, False)
        if not ok or not selected:
            return
        source_key = choices[labels.index(selected)]["source_key"]
        try:
            with connect(self.db_path) as conn:
                seen, inserted = import_observations_csv(
                    conn, filename, DATASET_OPTIONS[dataset_label], source_key
                )
            self.refresh()
            self.status_label.setText(
                f"Imported {inserted} new observations from {seen} rows. "
                f"{seen - inserted} duplicate rows were skipped. Imported records remain marked unreviewed."
            )
        except Exception as exc:
            QMessageBox.critical(self, "CSV import failed", str(exc))

    def add_weather_location(self):
        dialog = WeatherPointDialog(self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        values = dialog.values()
        try:
            with connect(self.db_path) as conn:
                existing = conn.execute(
                    "SELECT id FROM locations WHERE state=? AND district=? AND location_type='weather_point'",
                    (values["state"], values["district"]),
                ).fetchone()
                if existing:
                    location_id = existing[0]
                    conn.execute(
                        "UPDATE locations SET latitude=?,longitude=?,crop_focus=?,is_active=1 WHERE id=?",
                        (values["latitude"], values["longitude"], values["crop_focus"], location_id),
                    )
                    conn.execute(
                        "INSERT OR IGNORE INTO weather_points(location_id,provider,enabled) VALUES (?, 'NASA_POWER', 1)",
                        (location_id,),
                    )
                    conn.execute("UPDATE weather_points SET enabled=1 WHERE location_id=?", (location_id,))
                else:
                    location_id = conn.execute(
                        "INSERT INTO locations(state,district,latitude,longitude,location_type,crop_focus) "
                        "VALUES (?,?,?,?, 'weather_point',?)",
                        (values["state"], values["district"], values["latitude"], values["longitude"], values["crop_focus"]),
                    ).lastrowid
                    conn.execute(
                        "INSERT INTO weather_points(location_id,provider,enabled) VALUES (?, 'NASA_POWER', 1)",
                        (location_id,),
                    )
                conn.commit()
            self.refresh()
            self.status_label.setText(
                f"Weather location saved: {values['district']}, {values['state']}. Verify coordinates before relying on its data."
            )
        except sqlite3.Error as exc:
            QMessageBox.critical(self, "Could not save weather location", str(exc))

    def sync_weather(self):
        if self._weather_worker is not None and self._weather_worker.isRunning():
            return
        self.sync_weather_button.setEnabled(False)
        self.backfill_weather_button.setEnabled(False)
        self.status_label.setText("Syncing recent daily weather from NASA POWER…")
        self._weather_worker = WeatherSyncWorker(self.db_path, self)
        self._weather_worker.completed.connect(self._weather_sync_finished)
        self._weather_worker.start()

    def backfill_weather(self):
        if self._weather_worker is not None and self._weather_worker.isRunning():
            return
        start_year, ok = QInputDialog.getInt(
            self,
            "Historical weather backfill",
            "Download daily weather from calendar year:",
            1981,
            1981,
            date.today().year,
            1,
        )
        if not ok:
            return
        end_date = date.today() - timedelta(days=3)
        response = QMessageBox.question(
            self,
            "Confirm historical download",
            f"CattleFlow will request NASA POWER daily data from 1 January {start_year} through {end_date.isoformat()}. "
            "Requests are split into one calendar year at a time. Existing rows are protected from duplicate insertion. "
            "The first backfill can take several minutes. Continue?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if response != QMessageBox.StandardButton.Yes:
            return
        self.sync_weather_button.setEnabled(False)
        self.backfill_weather_button.setEnabled(False)
        self.status_label.setText(
            f"Historical backfill running from {start_year}. CattleFlow is requesting yearly chunks; keep the application open."
        )
        self._weather_worker = WeatherBackfillWorker(self.db_path, start_year, self)
        self._weather_worker.completed.connect(self._weather_sync_finished)
        self._weather_worker.start()

    def _weather_sync_finished(self, message: str, succeeded: bool):
        self.sync_weather_button.setEnabled(True)
        self.backfill_weather_button.setEnabled(True)
        self.status_label.setText(message)
        self.refresh()
        if succeeded:
            QMessageBox.information(self, "Weather sync", message)
        else:
            QMessageBox.warning(self, "Weather sync", message)

    def open_weather_analytics(self):
        dialog = WeatherAnalyticsDialog(self.db_path, self)
        dialog.exec()

    def run_baseline(self):
        commodity_key = self.commodity_combo.currentData()
        if not commodity_key:
            return
        horizon = int(self.horizon_combo.currentData())
        try:
            with connect(self.db_path) as conn:
                result = price_baseline(
                    conn, commodity_key, horizon_days=horizon, market_name=self.market_combo.currentData()
                )
            if result.get("status") == "ambiguous_series":
                details = result.get("markets") or result.get("units") or []
                message = (
                    f"{result['commodity']} · {horizon} days\n\n"
                    "Status: SELECT A CONSISTENT PRICE SERIES\n"
                    + "Available markets / units: " + ", ".join(details) + "\n\n"
                    + result.get("message", "")
                )
            elif result.get("status") == "insufficient_data":
                message = (
                    f"{result['commodity']} · {horizon} days\n\n"
                    f"Status: INSUFFICIENT DATA\n"
                    f"Available observations: {result.get('observations', 0)}\n"
                    f"Requirement: {result.get('required')}\n\n"
                    f"{result.get('message')}"
                )
            else:
                message = (
                    f"{result['commodity']} · {horizon} days\n\n"
                    f"Experimental baseline: {result['predicted_value']} {result['unit']}\n"
                    f"Descriptive range: {result['lower_bound']} – {result['upper_bound']}\n"
                    f"Target date: {result['target_date']}\n"
                    f"Observations: {result['observations']}\n\n"
                    f"{result['message']}"
                )
            QMessageBox.information(self, "Experimental baseline", message)
        except Exception as exc:
            QMessageBox.critical(self, "Baseline check failed", str(exc))
