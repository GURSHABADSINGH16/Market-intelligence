"""Light/dark styles matching the former CattleFlow desktop workspace."""
from __future__ import annotations


def build_stylesheet(mode: str = "light") -> str:
    """Return the application-wide Qt stylesheet for the requested mode."""
    if mode == "dark":
        return _dark_stylesheet()
    return _light_stylesheet()


def _light_stylesheet() -> str:
    return r"""
    QWidget {
        background: #f5f5f5;
        color: #26332c;
        font-family: "Segoe UI";
        font-size: 10pt;
    }
    QMainWindow, QDialog {
        background: #f5f5f5;
    }
    QFrame#sidebar {
        background: #1d3b2a;
        border: none;
    }
    QLabel#brand {
        background: transparent;
        color: #f5f8f5;
        font-size: 17pt;
        font-weight: 700;
        padding: 4px 8px;
    }
    QLabel#sidebarTagline {
        background: transparent;
        color: #b9c9bf;
        font-size: 8pt;
        letter-spacing: 1px;
        padding: 0 9px;
    }
    QLabel#sidebarNote, QLabel#sidebarHint {
        background: transparent;
        color: #d0ddd4;
        font-size: 8.5pt;
        padding: 5px 9px;
    }
    QPushButton#nav {
        background: transparent;
        color: #edf4ef;
        border: none;
        border-radius: 7px;
        text-align: left;
        padding: 11px 14px;
        min-height: 22px;
        font-weight: 500;
    }
    QPushButton#nav:hover {
        background: #294b37;
    }
    QPushButton#nav:checked {
        background: #2d8750;
        color: #ffffff;
        font-weight: 700;
    }
    QPushButton#navfoot {
        background: transparent;
        color: #e2ece5;
        border: none;
        border-radius: 7px;
        text-align: left;
        padding: 10px 10px;
    }
    QPushButton#navfoot:hover {
        background: #294b37;
    }
    QPushButton {
        background: #2d8750;
        color: #ffffff;
        border: 1px solid #267544;
        border-radius: 6px;
        padding: 8px 13px;
        min-height: 20px;
        font-weight: 600;
    }
    QPushButton:hover {
        background: #267545;
    }
    QPushButton:pressed {
        background: #205f39;
    }
    QPushButton:disabled {
        background: #b8c8bd;
        color: #f5f5f5;
        border-color: #b8c8bd;
    }
    QLabel#pageTitle {
        color: #26332c;
        font-size: 16pt;
        font-weight: 600;
        background: transparent;
    }
    QLabel#sectionTitle {
        color: #26332c;
        font-size: 10.5pt;
        font-weight: 600;
        background: transparent;
    }
    QLabel#hint, QLabel#marketMetricNote {
        color: #7c8981;
        background: transparent;
    }
    QFrame#marketMetricCard {
        background: #edf3ef;
        border: 1px solid #dce6df;
        border-radius: 7px;
    }
    QLabel#marketMetricTitle {
        color: #65736a;
        background: transparent;
        font-size: 9pt;
    }
    QLabel#marketMetricValue {
        color: #263c2f;
        background: transparent;
        font-size: 17pt;
        font-weight: 650;
    }
    QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QTextEdit, QPlainTextEdit {
        background: #ffffff;
        color: #26332c;
        border: 1px solid #d5ded8;
        border-radius: 5px;
        padding: 6px 8px;
        selection-background-color: #2d8750;
        selection-color: #ffffff;
    }
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus,
    QTextEdit:focus, QPlainTextEdit:focus {
        border: 1px solid #2d8750;
    }
    QComboBox QAbstractItemView {
        background: #ffffff;
        color: #26332c;
        selection-background-color: #dcebe1;
        selection-color: #1d3b2a;
        border: 1px solid #d5ded8;
    }
    QTableWidget, QTableView {
        background: #ffffff;
        alternate-background-color: #f0f4f1;
        color: #26332c;
        gridline-color: #dce3de;
        border: 1px solid #dce3de;
        border-radius: 5px;
        selection-background-color: #d6e9dc;
        selection-color: #173c26;
    }
    QHeaderView::section {
        background: #e5eeea;
        color: #26332c;
        border: none;
        border-right: 1px solid #d8e2db;
        border-bottom: 1px solid #d8e2db;
        padding: 8px 6px;
        font-weight: 600;
    }
    QTabWidget::pane {
        border: 1px solid #dce3de;
        background: #f5f5f5;
        top: -1px;
    }
    QTabBar::tab {
        background: #e8eeea;
        color: #314139;
        border: 1px solid #dce3de;
        padding: 8px 14px;
        margin-right: 2px;
    }
    QTabBar::tab:selected {
        background: #2d8750;
        color: #ffffff;
        font-weight: 600;
    }
    QScrollBar:vertical {
        background: #edf1ee;
        width: 12px;
        margin: 0;
    }
    QScrollBar::handle:vertical {
        background: #b7c6bc;
        min-height: 24px;
        border-radius: 5px;
    }
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
        height: 0;
    }
    QToolTip {
        background: #1d3b2a;
        color: #ffffff;
        border: 1px solid #2d8750;
        padding: 5px;
    }
    QMessageBox, QFileDialog {
        background: #f5f5f5;
    }
    """


def _dark_stylesheet() -> str:
    return r"""
    QWidget {
        background: #242a26;
        color: #e7ece8;
        font-family: "Segoe UI";
        font-size: 10pt;
    }
    QMainWindow, QDialog {
        background: #242a26;
    }
    QFrame#sidebar {
        background: #172d22;
        border: none;
    }
    QLabel#brand {
        background: transparent;
        color: #f5f8f5;
        font-size: 17pt;
        font-weight: 700;
        padding: 4px 8px;
    }
    QLabel#sidebarTagline {
        background: transparent;
        color: #b3c4b9;
        font-size: 8pt;
        letter-spacing: 1px;
        padding: 0 9px;
    }
    QLabel#sidebarNote, QLabel#sidebarHint {
        background: transparent;
        color: #c4d1c9;
        font-size: 8.5pt;
        padding: 5px 9px;
    }
    QPushButton#nav {
        background: transparent;
        color: #edf4ef;
        border: none;
        border-radius: 7px;
        text-align: left;
        padding: 11px 14px;
        min-height: 22px;
        font-weight: 500;
    }
    QPushButton#nav:hover {
        background: #294535;
    }
    QPushButton#nav:checked {
        background: #2d8750;
        color: #ffffff;
        font-weight: 700;
    }
    QPushButton#navfoot {
        background: transparent;
        color: #e2ece5;
        border: none;
        border-radius: 7px;
        text-align: left;
        padding: 10px;
    }
    QPushButton#navfoot:hover {
        background: #294535;
    }
    QPushButton {
        background: #2d8750;
        color: #ffffff;
        border: 1px solid #267544;
        border-radius: 6px;
        padding: 8px 13px;
        min-height: 20px;
        font-weight: 600;
    }
    QPushButton:hover { background: #35975a; }
    QPushButton:pressed { background: #205f39; }
    QPushButton:disabled {
        background: #46564b;
        color: #aebbb2;
        border-color: #46564b;
    }
    QLabel#pageTitle, QLabel#sectionTitle {
        color: #edf3ee;
        background: transparent;
    }
    QLabel#pageTitle { font-size: 16pt; font-weight: 600; }
    QLabel#sectionTitle { font-size: 10.5pt; font-weight: 600; }
    QLabel#hint, QLabel#marketMetricNote {
        color: #aab8ae;
        background: transparent;
    }
    QFrame#marketMetricCard {
        background: #303a33;
        border: 1px solid #3f4c43;
        border-radius: 7px;
    }
    QLabel#marketMetricTitle {
        color: #b6c3b9;
        background: transparent;
        font-size: 9pt;
    }
    QLabel#marketMetricValue {
        color: #f0f5f1;
        background: transparent;
        font-size: 17pt;
        font-weight: 650;
    }
    QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QTextEdit, QPlainTextEdit {
        background: #303832;
        color: #edf2ee;
        border: 1px solid #4a584e;
        border-radius: 5px;
        padding: 6px 8px;
        selection-background-color: #2d8750;
        selection-color: #ffffff;
    }
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus,
    QTextEdit:focus, QPlainTextEdit:focus { border: 1px solid #4ca66d; }
    QComboBox QAbstractItemView {
        background: #303832;
        color: #edf2ee;
        selection-background-color: #355e43;
        selection-color: #ffffff;
        border: 1px solid #4a584e;
    }
    QTableWidget, QTableView {
        background: #282f2a;
        alternate-background-color: #303832;
        color: #e7ece8;
        gridline-color: #414b44;
        border: 1px solid #414b44;
        border-radius: 5px;
        selection-background-color: #355e43;
        selection-color: #ffffff;
    }
    QHeaderView::section {
        background: #354139;
        color: #edf2ee;
        border: none;
        border-right: 1px solid #465249;
        border-bottom: 1px solid #465249;
        padding: 8px 6px;
        font-weight: 600;
    }
    QTabWidget::pane {
        border: 1px solid #414b44;
        background: #242a26;
        top: -1px;
    }
    QTabBar::tab {
        background: #303832;
        color: #dce5de;
        border: 1px solid #414b44;
        padding: 8px 14px;
        margin-right: 2px;
    }
    QTabBar::tab:selected {
        background: #2d8750;
        color: #ffffff;
        font-weight: 600;
    }
    QScrollBar:vertical { background: #2a322c; width: 12px; margin: 0; }
    QScrollBar::handle:vertical { background: #56665a; min-height: 24px; border-radius: 5px; }
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
    QToolTip {
        background: #172d22;
        color: #ffffff;
        border: 1px solid #4ca66d;
        padding: 5px;
    }
    QMessageBox, QFileDialog { background: #242a26; }
    """
