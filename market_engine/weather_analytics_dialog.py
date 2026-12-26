"""PySide6 dialog for weather analytics in CattleFlow."""
from __future__ import annotations

from datetime import date
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
    QHeaderView,
)

from .db import connect
from .weather_analytics import (
    annual_temperature_series,
    list_weather_locations,
    monthly_weather_summary,
    rainfall_anomaly,
    seasonal_rainfall_series,
)


def _number(value, suffix="", decimals=1):
    if value is None:
        return "—"
    return f"{value:,.{decimals}f}{suffix}"


def _table_item(value: str, align_right: bool = False) -> QTableWidgetItem:
    item = QTableWidgetItem(value)
    if align_right:
        item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    return item


class WeatherAnalyticsDialog(QDialog):
    """Explore rainfall completeness, seasonal anomalies and temperature history."""

    def __init__(self, db_path: str | Path, parent=None):
        super().__init__(parent)
        self.db_path = Path(db_path)
        self.setWindowTitle("Weather Analytics · Market Intelligence")
        self.resize(1120, 760)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(10)

        heading = QLabel("Weather Analytics")
        heading.setObjectName("pageTitle")
        subtitle = QLabel(
            "Historical summaries from daily weather observations. Incomplete periods are labelled, not treated as zero."
        )
        subtitle.setObjectName("hint")
        subtitle.setWordWrap(True)
        root.addWidget(heading)
        root.addWidget(subtitle)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("Location"))
        self.location_combo = QComboBox()
        self.location_combo.setMinimumWidth(220)
        controls.addWidget(self.location_combo, 2)
        controls.addWidget(QLabel("Year"))
        self.year_combo = QComboBox()
        controls.addWidget(self.year_combo)
        controls.addWidget(QLabel("Season"))
        self.season_combo = QComboBox()
        self.season_combo.addItem("Monsoon (Jun–Sep)", "monsoon")
        self.season_combo.addItem("Rabi sowing (Oct–Dec)", "rabi_sowing")
        self.season_combo.addItem("Winter (Jan–Feb)", "winter")
        self.season_combo.addItem("Calendar year", "annual")
        controls.addWidget(self.season_combo)
        self.refresh_button = QPushButton("Update analysis")
        self.refresh_button.clicked.connect(self.refresh_analysis)
        controls.addWidget(self.refresh_button)
        root.addLayout(controls)

        self.summary_label = QLabel("Loading weather locations…")
        self.summary_label.setWordWrap(True)
        self.summary_label.setObjectName("sectionTitle")
        root.addWidget(self.summary_label)

        self.coverage_label = QLabel(
            "Method: rainfall totals require 100% daily coverage; temperature averages require at least 95%. "
            "Rainfall anomaly uses complete NASA POWER seasons in 1991–2020 and is not an official IMD normal."
        )
        self.coverage_label.setObjectName("hint")
        self.coverage_label.setWordWrap(True)
        root.addWidget(self.coverage_label)

        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)

        self.monthly_table = self._make_table(
            ["Month", "Rainfall", "Rain coverage", "Mean temp.", "Mean daily max", "Mean daily min", "Mean temp. coverage", "Mean RH"]
        )
        monthly_tab = QWidget()
        monthly_layout = QVBoxLayout(monthly_tab)
        monthly_layout.addWidget(self.monthly_table)
        self.tabs.addTab(monthly_tab, "Monthly detail")

        self.seasonal_table = self._make_table(["Year", "Rainfall (mm)", "Coverage", "Status"])
        seasonal_tab = QWidget()
        seasonal_layout = QVBoxLayout(seasonal_tab)
        seasonal_layout.addWidget(self.seasonal_table)
        self.tabs.addTab(seasonal_tab, "Seasonal rainfall history")

        self.temperature_table = self._make_table(
            ["Year", "Mean temperature", "Mean daily max", "Mean daily min", "Coverage", "Status"]
        )
        temperature_tab = QWidget()
        temperature_layout = QVBoxLayout(temperature_tab)
        temperature_layout.addWidget(self.temperature_table)
        self.tabs.addTab(temperature_tab, "Annual temperature")

        footer = QHBoxLayout()
        footer.addStretch(1)
        close_button = QPushButton("Close")
        close_button.clicked.connect(self.accept)
        footer.addWidget(close_button)
        root.addLayout(footer)

        self.location_combo.currentIndexChanged.connect(self.refresh_analysis)
        self.year_combo.currentIndexChanged.connect(self.refresh_analysis)
        self.season_combo.currentIndexChanged.connect(self.refresh_analysis)
        self._load_locations()

    @staticmethod
    def _make_table(headers):
        table = QTableWidget(0, len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        table.setAlternatingRowColors(True)
        table.verticalHeader().setVisible(False)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        return table

    def _load_locations(self):
        try:
            with connect(self.db_path) as conn:
                locations = list_weather_locations(conn)
                year_range = conn.execute(
                    """SELECT MIN(CAST(substr(observed_on,1,4) AS INTEGER)),
                              MAX(CAST(substr(observed_on,1,4) AS INTEGER))
                       FROM observations WHERE dataset_type='weather' AND metric='precipitation'"""
                ).fetchone()
            self.location_combo.clear()
            for row in locations:
                label = ", ".join(part for part in (row["district"], row["state"]) if part)
                self.location_combo.addItem(label, int(row["id"]))
            self.year_combo.clear()
            first_year = int(year_range[0]) if year_range and year_range[0] else 1981
            last_year = int(year_range[1]) if year_range and year_range[1] else date.today().year
            for year in range(last_year, first_year - 1, -1):
                self.year_combo.addItem(str(year), year)
            if not locations:
                self.summary_label.setText("No enabled NASA POWER weather locations are available. Add one from Market Intelligence.")
                self.refresh_button.setEnabled(False)
                return
            self.refresh_analysis()
        except Exception as exc:
            self.summary_label.setText(f"Could not load weather analytics: {exc}")
            self.refresh_button.setEnabled(False)

    def refresh_analysis(self, *_):
        location_id = self.location_combo.currentData()
        year = self.year_combo.currentData()
        season = self.season_combo.currentData()
        if location_id is None or year is None or season is None:
            return
        year = int(year)
        try:
            with connect(self.db_path) as conn:
                monthly = monthly_weather_summary(conn, int(location_id), year)
                seasonal = seasonal_rainfall_series(conn, int(location_id), 1981, year, season=season)
                anomaly = rainfall_anomaly(
                    conn, int(location_id), year, season=season,
                    baseline_start_year=1991, baseline_end_year=2020,
                    minimum_baseline_years=10,
                )
                temperatures = annual_temperature_series(conn, int(location_id), 1981, year)
                latest = conn.execute(
                    """SELECT MAX(observed_on) FROM observations
                       WHERE dataset_type='weather' AND location_id=? AND metric='precipitation'""",
                    (int(location_id),),
                ).fetchone()[0]

            self._fill_monthly(monthly)
            self._fill_seasonal(seasonal)
            self._fill_temperature(temperatures)

            selected = next((row for row in seasonal if row["year"] == year), None)
            if anomaly["status"] == "ready":
                direction = "above" if anomaly["anomaly_mm"] > 0 else "below" if anomaly["anomaly_mm"] < 0 else "at"
                percentage = (
                    f" ({abs(anomaly['anomaly_pct']):,.1f}%)"
                    if anomaly["anomaly_pct"] is not None else " (percentage not defined: zero baseline)"
                )
                anomaly_text = (
                    f"{abs(anomaly['anomaly_mm']):,.1f} mm{percentage} {direction} "
                    f"the 1991–2020 NASA POWER reference average; {anomaly['baseline_year_count']} complete baseline seasons."
                )
            elif anomaly["status"] == "insufficient_baseline_data":
                anomaly_text = (
                    f"Not enough complete baseline seasons: {anomaly['baseline_year_count']} available; "
                    "at least 10 are required."
                )
            else:
                anomaly_text = "Selected season is incomplete or has insufficient daily coverage; anomaly not calculated."

            if selected and selected["status"] == "complete":
                rain_text = f"{selected['rainfall_total_mm']:,.1f} mm"
            elif selected:
                rain_text = f"Incomplete · {selected['coverage_pct']:.1f}% coverage"
            else:
                rain_text = "No seasonal record"
            self.summary_label.setText(
                f"{self.location_combo.currentText()} · {year} · {selected['season_label'] if selected else season}: "
                f"{rain_text}.\nRainfall anomaly: {anomaly_text}\nLatest stored precipitation date: {latest or 'none'}"
            )
        except Exception as exc:
            self.summary_label.setText(f"Weather analysis failed: {exc}")
            QMessageBox.warning(self, "Weather analytics", str(exc))

    def _fill_monthly(self, rows):
        self.monthly_table.setRowCount(len(rows))
        for index, row in enumerate(rows):
            if row["rainfall_total_mm"] is not None:
                rainfall = _number(row["rainfall_total_mm"], " mm")
            elif row["rainfall_observed_days"]:
                rainfall = f"Partial: {_number(row['rainfall_partial_sum_mm'], ' mm')}"
            else:
                rainfall = "No data"
            if row["temperature_mean_c"] is None:
                temperature = "—"
                tmax = "—"
                tmin = "—"
            else:
                temperature = _number(row["temperature_mean_c"], " °C")
                tmax = _number(row["temperature_max_daily_mean_c"], " °C")
                tmin = _number(row["temperature_min_daily_mean_c"], " °C")
            values = (
                row["month_name"], rainfall,
                f"{row['rainfall_observed_days']}/{row['expected_days']} ({row['rainfall_coverage_pct']:.1f}%)",
                temperature, tmax, tmin,
                f"{row['temperature_mean_c_coverage_pct']:.1f}%",
                _number(row["relative_humidity_mean_pct"], " %"),
            )
            for col, value in enumerate(values):
                self.monthly_table.setItem(index, col, _table_item(str(value), col > 0))

    def _fill_seasonal(self, rows):
        self.seasonal_table.setRowCount(len(rows))
        for index, row in enumerate(rows):
            rainfall = _number(row["rainfall_total_mm"], " mm") if row["rainfall_total_mm"] is not None else (
                f"Partial: {_number(row['observed_partial_sum_mm'], ' mm')}" if row["observed_days"] else "—"
            )
            values = (str(row["year"]), rainfall, f"{row['coverage_pct']:.1f}%", row["status"].replace("_", " ").title())
            for col, value in enumerate(values):
                self.seasonal_table.setItem(index, col, _table_item(str(value), col > 0))

    def _fill_temperature(self, rows):
        self.temperature_table.setRowCount(len(rows))
        for index, row in enumerate(rows):
            values = (
                str(row["year"]), _number(row["mean_temp_c"], " °C"),
                _number(row["mean_daily_max_c"], " °C"), _number(row["mean_daily_min_c"], " °C"),
                f"{row['mean_temp_coverage_pct']:.1f}%", row["status"].replace("_", " ").title(),
            )
            for col, value in enumerate(values):
                self.temperature_table.setItem(index, col, _table_item(str(value), col > 0))
