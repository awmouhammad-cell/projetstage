"""Direction artistique : mode sombre, noir / anthracite, accent bleu."""

BG = "#0b0d10"
PANEL = "#13161b"
SURFACE = "#1a1e25"
SURFACE_2 = "#222731"
BORDER = "#2a303b"
TEXT = "#e6e9ef"
MUTED = "#8b93a1"
ACCENT = "#2f81f7"
ACCENT_HOVER = "#4c94ff"
ACCENT_DARK = "#1f5fbf"
DANGER = "#e5484d"
WARNING = "#f5a524"
SUCCESS = "#30a46c"

# Couleurs des boxes SuperSource 1 à 4
BOX_COLORS = ["#2f81f7", "#30a46c", "#f5a524", "#a371f7"]

QSS = f"""
* {{
    font-family: "Segoe UI", "Inter", "Noto Sans", sans-serif;
    font-size: 10pt;
    color: {TEXT};
}}
QMainWindow, QDialog {{ background: {BG}; }}
QWidget#Content, QStackedWidget#Pages {{ background: {BG}; }}
QWidget#Sidebar {{ background: {PANEL}; border-right: 1px solid {BORDER}; }}
QWidget#TopBar {{ background: {PANEL}; border-bottom: 1px solid {BORDER}; }}
QLabel#AppTitle {{ font-size: 13pt; font-weight: 700; }}
QLabel#AppSubtitle, QLabel.muted, QLabel[muted="true"] {{ color: {MUTED}; }}
QLabel#PageTitle {{ font-size: 18pt; font-weight: 700; }}
QLabel#PageSubtitle {{ color: {MUTED}; font-size: 10pt; }}
QLabel#StatValue {{ font-size: 22pt; font-weight: 700; color: {TEXT}; }}
QLabel#StatLabel {{ color: {MUTED}; }}
QLabel#Banner {{
    background: rgba(245,165,36,0.10); border: 1px solid rgba(245,165,36,0.35);
    border-radius: 8px; padding: 8px 10px; color: #f3c77a;
}}
QLabel#InfoBanner {{
    background: rgba(47,129,247,0.10); border: 1px solid rgba(47,129,247,0.35);
    border-radius: 8px; padding: 8px 10px; color: #a9c8ff;
}}
QLabel#StreamName {{ font-size: 12pt; font-weight: 600; }}

QPushButton#NavButton {{
    text-align: left; padding: 9px 14px; border: none; border-radius: 8px;
    background: transparent; color: {MUTED}; font-weight: 500;
}}
QPushButton#NavButton:hover {{ background: {SURFACE}; color: {TEXT}; }}
QPushButton#NavButton:checked {{ background: rgba(47,129,247,0.16); color: {TEXT}; }}

QFrame#Card {{
    background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 12px;
}}
QFrame#DropZone {{
    background: {PANEL}; border: 2px dashed {BORDER}; border-radius: 12px;
}}
QFrame#DropZone[active="true"] {{ border-color: {ACCENT}; background: rgba(47,129,247,0.08); }}

QPushButton {{
    background: {SURFACE_2}; border: 1px solid {BORDER}; border-radius: 8px;
    padding: 7px 14px;
}}
QPushButton:hover {{ border-color: {ACCENT}; background: #262c37; }}
QPushButton:pressed {{ background: {SURFACE}; }}
QPushButton:disabled {{ color: #59606c; border-color: {SURFACE_2}; }}
QPushButton[accent="true"] {{ background: {ACCENT}; border-color: {ACCENT}; color: white;
    font-weight: 600; }}
QPushButton[accent="true"]:hover {{ background: {ACCENT_HOVER}; }}
QPushButton[accent="true"]:disabled {{ background: {ACCENT_DARK}; color: #b7c8e6; }}
QPushButton[danger="true"]:hover {{ border-color: {DANGER}; color: #ff9ea1; }}
QToolButton {{
    background: transparent; border: 1px solid transparent; border-radius: 8px; padding: 6px;
}}
QToolButton:hover {{ background: {SURFACE_2}; border-color: {BORDER}; }}
QToolButton:checked {{ background: rgba(47,129,247,0.18); border-color: {ACCENT}; }}
QToolButton:disabled {{ color: #59606c; }}

QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit, QTextEdit {{
    background: {PANEL}; border: 1px solid {BORDER}; border-radius: 7px;
    padding: 5px 8px; selection-background-color: {ACCENT};
}}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus,
QPlainTextEdit:focus, QTextEdit:focus {{ border-color: {ACCENT}; }}
QLineEdit[invalid="true"] {{ border-color: {DANGER}; }}
QLineEdit:read-only {{ color: {MUTED}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{
    background: {SURFACE}; border: 1px solid {BORDER}; selection-background-color: {ACCENT};
    outline: none;
}}
QSpinBox::up-button, QDoubleSpinBox::up-button,
QSpinBox::down-button, QDoubleSpinBox::down-button {{ width: 16px; border: none; }}

QListWidget, QTreeWidget, QTableWidget {{
    background: {PANEL}; border: 1px solid {BORDER}; border-radius: 10px; outline: none;
    alternate-background-color: {SURFACE};
}}
QListWidget::item, QTreeWidget::item {{ padding: 7px 6px; border-radius: 6px; }}
QListWidget::item:hover, QTreeWidget::item:hover {{ background: {SURFACE_2}; }}
QListWidget::item:selected, QTreeWidget::item:selected, QTableWidget::item:selected {{
    background: rgba(47,129,247,0.25); color: {TEXT};
}}
QHeaderView::section {{
    background: {SURFACE}; color: {MUTED}; border: none; border-bottom: 1px solid {BORDER};
    padding: 6px;
}}
QTableWidget {{ gridline-color: {BORDER}; }}

QCheckBox, QRadioButton {{ spacing: 8px; }}
QCheckBox::indicator, QRadioButton::indicator {{
    width: 16px; height: 16px; border: 1px solid {BORDER}; background: {PANEL};
}}
QCheckBox::indicator {{ border-radius: 4px; }}
QRadioButton::indicator {{ border-radius: 8px; }}
QCheckBox::indicator:checked, QRadioButton::indicator:checked {{
    background: {ACCENT}; border-color: {ACCENT};
}}

QGroupBox {{
    background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 12px;
    margin-top: 14px; padding: 14px 12px 10px 12px; font-weight: 600;
}}
QGroupBox::title {{
    subcontrol-origin: margin; left: 14px; padding: 0 6px; color: {MUTED};
}}

QTabWidget::pane {{ border: none; }}
QTabBar::tab {{
    background: transparent; color: {MUTED}; padding: 8px 14px; border: none;
    border-bottom: 2px solid transparent;
}}
QTabBar::tab:selected {{ color: {TEXT}; border-bottom-color: {ACCENT}; }}

QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #333a46; border-radius: 4px; min-height: 30px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #333a46; border-radius: 4px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}

QSplitter::handle {{ background: {BORDER}; }}
QSplitter::handle:horizontal {{ width: 1px; }}
QSplitter::handle:vertical {{ height: 1px; }}
QDockWidget {{ titlebar-close-icon: none; }}
QDockWidget::title {{ background: {PANEL}; padding: 8px; color: {MUTED}; }}
QToolTip {{
    background: {SURFACE_2}; color: {TEXT}; border: 1px solid {BORDER}; padding: 6px;
    border-radius: 6px;
}}
QStatusBar {{ background: {PANEL}; color: {MUTED}; border-top: 1px solid {BORDER}; }}
QMenu {{ background: {SURFACE}; border: 1px solid {BORDER}; padding: 4px; }}
QMenu::item {{ padding: 6px 18px; border-radius: 5px; }}
QMenu::item:selected {{ background: {ACCENT}; }}
QMessageBox QLabel {{ min-width: 320px; }}
QProgressBar {{
    background: {PANEL}; border: 1px solid {BORDER}; border-radius: 6px; text-align: center;
}}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 6px; }}
"""


def apply_theme(app) -> None:
    """Style Fusion + palette sombre + feuille de style (appelé au démarrage)."""
    from PySide6.QtGui import QColor, QPalette

    app.setStyle("Fusion")
    pal = QPalette()
    roles = {
        QPalette.Window: BG, QPalette.WindowText: TEXT, QPalette.Base: PANEL,
        QPalette.AlternateBase: SURFACE, QPalette.ToolTipBase: SURFACE_2,
        QPalette.ToolTipText: TEXT, QPalette.Text: TEXT, QPalette.Button: SURFACE_2,
        QPalette.ButtonText: TEXT, QPalette.BrightText: "#ffffff", QPalette.Highlight: ACCENT,
        QPalette.HighlightedText: "#ffffff", QPalette.Link: ACCENT_HOVER,
        QPalette.PlaceholderText: "#5f6673", QPalette.Mid: BORDER, QPalette.Dark: PANEL,
    }
    for role, color in roles.items():
        pal.setColor(role, QColor(color))
    for role in (QPalette.Text, QPalette.WindowText, QPalette.ButtonText):
        pal.setColor(QPalette.Disabled, role, QColor("#59606c"))
    app.setPalette(pal)
    app.setStyleSheet(QSS)
