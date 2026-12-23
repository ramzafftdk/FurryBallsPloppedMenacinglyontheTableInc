"""Colours and the stylesheet. Everything is big, calm and high-contrast."""
from __future__ import annotations

SIZES = {"normal": 17, "large": 20, "xlarge": 24}

INK = "#1b2733"
MUTED = "#4a5a6a"
PAPER = "#f6f8fb"
CARD = "#ffffff"
LINE = "#c9d3de"
BLUE = "#1f5fa8"
BLUE_DARK = "#174a84"
BLUE_SOFT = "#e3eefa"
GREEN = "#1e7b3c"
GREEN_SOFT = "#e2f4e7"
AMBER = "#8a5a00"
AMBER_SOFT = "#fdf1d8"
RED = "#b3261e"
RED_SOFT = "#fbe4e2"


def base_size(text_size: str) -> int:
    return SIZES.get(text_size, SIZES["large"])


def apply(app, text_size: str) -> None:
    """Set the app-wide font and stylesheet for a word size."""
    from PySide6.QtGui import QFont
    f = QFont("Segoe UI")
    f.setPointSize(base_size(text_size))
    app.setFont(f)
    app.setStyleSheet(stylesheet(text_size))


def stylesheet(text_size: str) -> str:
    b = base_size(text_size)
    return f"""
    QWidget {{ font-family: "Segoe UI", "Segoe UI Emoji"; font-size: {b}pt; color: {INK}; }}
    QMainWindow, QStackedWidget, #screen {{ background: {PAPER}; }}
    QLabel#title {{ font-size: {b + 10}pt; font-weight: 600; }}
    QLabel#subtitle {{ font-size: {b + 3}pt; font-weight: 600; }}
    QLabel#muted {{ color: {MUTED}; font-size: {b - 2}pt; }}
    QLabel#step {{ font-size: {b + 6}pt; }}
    QLabel#icon {{ font-size: {b * 4}pt; }}
    QLabel#ok {{ background: {GREEN_SOFT}; color: {GREEN}; border-radius: 10px; padding: 12px; }}
    QLabel#warn {{ background: {AMBER_SOFT}; color: {AMBER}; border-radius: 10px; padding: 12px; }}
    QLabel#info {{ background: {BLUE_SOFT}; color: {BLUE_DARK}; border-radius: 10px; padding: 12px; }}
    QPushButton {{ background: {CARD}; border: 2px solid {LINE}; border-radius: 12px;
                   padding: 12px 22px; min-height: 36px; }}
    QPushButton:hover {{ border-color: {BLUE}; background: {BLUE_SOFT}; }}
    QPushButton:focus {{ border-color: {BLUE}; }}
    QPushButton:disabled {{ color: #9aa7b4; border-color: #e1e6ec; }}
    QPushButton#primary {{ background: {BLUE}; color: white; border-color: {BLUE}; font-weight: 600; }}
    QPushButton#primary:hover {{ background: {BLUE_DARK}; }}
    QPushButton#tile {{ font-size: {b + 5}pt; font-weight: 600; text-align: left; padding: 24px;
                        border-radius: 18px; min-height: 90px; }}
    QPushButton#tileMain {{ font-size: {b + 7}pt; font-weight: 600; text-align: left; padding: 26px;
                            border-radius: 18px; min-height: 100px; background: {BLUE}; color: white;
                            border-color: {BLUE}; }}
    QPushButton#tileMain:hover {{ background: {BLUE_DARK}; }}
    QPushButton#tileHelp {{ font-size: {b + 5}pt; font-weight: 600; text-align: left; padding: 24px;
                            border-radius: 18px; min-height: 90px; background: {AMBER_SOFT};
                            border-color: #e7c27a; }}
    QPushButton#link {{ background: transparent; border: none; color: {MUTED}; font-size: {b - 3}pt;
                        text-decoration: underline; padding: 4px; min-height: 0; }}
    QPushButton#choice {{ text-align: left; padding: 16px 22px; }}
    QPushButton#good {{ background: {GREEN_SOFT}; border-color: {GREEN}; color: {GREEN}; text-align: left; padding: 16px 22px; }}
    QPushButton#bad {{ background: {AMBER_SOFT}; border-color: #e7c27a; color: {AMBER}; text-align: left; padding: 16px 22px; }}
    QPushButton#danger {{ background: {RED}; color: white; border-color: {RED}; font-weight: 600; }}
    QFrame#card {{ background: {CARD}; border: 2px solid {LINE}; border-radius: 16px; }}
    QFrame#rulecard {{ background: {CARD}; border: 3px solid {BLUE}; border-radius: 18px; }}
    QFrame#bar {{ background: {CARD}; border-top: 2px solid {LINE}; }}
    QFrame#navkey {{ background: #e6edf5; border-top: 2px solid {LINE}; }}
    QLabel#navkeytext {{ font-size: {b - 2}pt; color: {INK}; background: transparent; }}
    QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox {{
        background: white; border: 2px solid {LINE}; border-radius: 10px; padding: 8px; }}
    QLineEdit:focus, QTextEdit:focus {{ border-color: {BLUE}; }}
    QCheckBox, QRadioButton {{ spacing: 14px; padding: 6px; }}
    QCheckBox::indicator, QRadioButton::indicator {{ width: {b + 8}px; height: {b + 8}px; }}
    QListWidget {{ background: white; border: 2px solid {LINE}; border-radius: 10px; }}
    QListWidget::item {{ padding: 12px; border-bottom: 1px solid #e6ebf0; }}
    QListWidget::item:selected {{ background: {BLUE_SOFT}; color: {INK}; }}
    QScrollArea {{ border: none; background: transparent; }}
    QTabBar::tab {{ padding: 10px 18px; border: 2px solid {LINE}; border-bottom: none;
                    border-top-left-radius: 10px; border-top-right-radius: 10px; background: #eef2f6; }}
    QTabBar::tab:selected {{ background: white; font-weight: 600; }}
    QMenu {{ font-size: {b}pt; padding: 8px; background: white; border: 2px solid {LINE}; }}
    QMenu::item {{ padding: 10px 26px; }}
    QMenu::item:selected {{ background: {BLUE_SOFT}; }}
    """
