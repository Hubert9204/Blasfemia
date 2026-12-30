"""Original desktop design system for Heretic 3D."""
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont,QPalette,QColor
from PySide6.QtWidgets import QApplication,QFrame,QLabel,QPushButton,QVBoxLayout,QHBoxLayout,QSizePolicy

BG='#10151c';PANEL='#19212c';PANEL2='#202b38';INK='#0e151d';TEXT='#e5edf5';MUTED='#9aabbd';AMBER='#ffbf73';TEAL='#5ed8b2';BORDER='#344151'
STYLE="""
QWidget { background: #10151c; color: #e5edf5; font-size: 13px; }
QMainWindow { background: #10151c; }
QFrame#card, QFrame#rail, QFrame#inspector { background:#19212c; border: 1px solid #2b3948; border-radius:12px; }
QFrame#header { background:#151d27; border-bottom:1px solid #2b3948; }
QFrame#footer { background:#151d27; border-top:1px solid #2b3948; }
QFrame#toolbar { background:#19212c; border:1px solid #2b3948; border-radius:10px; }
QFrame#stat { background:#121b24; border:1px solid #2e3b4a; border-radius:8px; }
QFrame#divider { background:#2e3b4a; min-height:1px; max-height:1px; }
QLabel { background: transparent; border:none; }
QLabel[role="muted"] { color:#9aabbd; font-size:12px; }
QLabel[role="small"] { color:#93a5b7; font-size:11px; }
QLabel[role="title"] { color:#e5edf5; font-size:20px; font-weight:700; }
QLabel[role="heading"] { color:#e5edf5; font-size:15px; font-weight:650; }
QLabel[role="section"] { color:#9fb3c7; font-size:11px; font-weight:700; padding-top:6px; }
QLabel[role="value"] { color:#e5edf5; font-size:23px; font-weight:650; }
QLabel[role="brand"] { color:#ffbf73; font-size:23px; font-weight:800; letter-spacing:1px; }
QLabel[role="success"] { color:#5ed8b2; font-weight:650; }
QLabel[role="warning"] { color:#ffbf73; }
QLabel[role="danger"] { color:#ff8c91; }
QPushButton, QToolButton { background:#263444; border:1px solid #344659; color:#e5edf5; border-radius:7px; padding:7px 12px; min-height:20px; font-weight:550; }
QPushButton:hover, QToolButton:hover { background:#32475a; border-color:#567185; }
QPushButton:pressed, QToolButton:pressed { background:#172a38; }
QPushButton:disabled, QToolButton:disabled { background:#202a35; color:#6a7988; border-color:#2d3946; }
QPushButton[role="primary"] { background:#55d4ac; color:#102a24; border:1px solid #5ed8b2; font-weight:750; }
QPushButton[role="primary"]:hover { background:#83e5c7; }
QPushButton[role="primary"]:disabled { background:#29433f; color:#76938b; border-color:#344b48; }
QPushButton[role="amber"] { background:#ffbf73; color:#241d16; border:1px solid #ffbf73; font-weight:700; }
QPushButton[role="amber"]:hover { background:#ffd49f; }
QPushButton[role="amber"]:disabled { background:#3d342e; color:#887969; border-color:#493d34; }
QPushButton[role="danger"] { background:#562c37; color:#ffb3b7; border:1px solid #8a4451; }
QPushButton[role="danger"]:hover { background:#823d4a; }
QPushButton[role="danger"]:disabled { background:#2a252c; color:#735b65; border-color:#3a3038; }
QPushButton[role="ghost"] { background:transparent; color:#afbdcb; border:1px solid transparent; }
QPushButton[role="ghost"]:hover { background:#283645; border-color:#35475a; color:#fff; }
QPushButton[role="nav"] { background:transparent; color:#99aab9; border:none; border-radius:7px; padding:9px 18px; font-size:13px; font-weight:650; }
QPushButton[role="nav"]:checked { background:#293a47; color:#85e6c6; }
QPushButton[role="nav"]:hover { color:#e5edf5; background:#243441; }
QPushButton[role="compact"] { padding:5px 9px; font-size:12px; min-height:17px; }
QPushButton[role="compact"]:checked { background:#304b48; color:#83e5c7; border-color:#537a73; }
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit { background:#111a24; border:1px solid #344354; border-radius:6px; padding:6px 8px; color:#e5edf5; selection-background-color:#376759; min-height:20px; }
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus { border-color:#5ed8b2; }
QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QComboBox:disabled { color:#748391; background:#1b2631; }
QComboBox::drop-down { subcontrol-origin: padding; subcontrol-position: top right; width:24px; border-left:1px solid #344354; }
QComboBox::down-arrow { image:url(ASSET/arrow-down.xpm); width:12px; height:7px; }
QAbstractSpinBox::up-arrow { image:url(ASSET/arrow-up.xpm); width:12px; height:7px; }
QAbstractSpinBox::down-arrow { image:url(ASSET/arrow-down.xpm); width:12px; height:7px; }
QComboBox QAbstractItemView { background:#202c38; color:#e5edf5; selection-background-color:#34584e; border:1px solid #405263; }
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button { width:17px; background:#263444; border:none; }
QAbstractSpinBox::up-button:hover, QAbstractSpinBox::down-button:hover { background:#3b5365; }
QCheckBox { background:transparent; color:#c7d4e0; spacing:8px; }
QCheckBox::indicator { width:16px; height:16px; border:1px solid #536478; border-radius:4px; background:#111a24; }
QCheckBox::indicator:checked { background:#5ed8b2; border-color:#5ed8b2; image:url(ASSET/check.xpm); }
QCheckBox::indicator:disabled { background:#26313b; border-color:#394653; }
QCheckBox:disabled { color:#758491; }
QTabWidget::pane { border:none; background:#19212c; }
QTabBar::tab { background:transparent; color:#9aabbd; padding:9px 11px; border-bottom:2px solid #2c3948; font-weight:600; }
QTabBar::tab:selected { color:#79dfbd; border-bottom:2px solid #5ed8b2; }
QTabBar::tab:hover { color:#e5edf5; }
QScrollArea { border:none; background:transparent; }
QScrollBar:vertical { width:9px; margin:2px; background:transparent; }
QScrollBar::handle:vertical { background:#46576a; border-radius:4px; min-height:30px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }
QScrollBar:horizontal { height:9px; margin:2px; background:transparent; }
QScrollBar::handle:horizontal { background:#46576a; border-radius:4px; min-width:30px; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width:0; }
QListWidget, QTreeWidget { background:#111a24; border:1px solid #314151; border-radius:8px; outline:0; padding:3px; }
QListWidget::item { padding:9px 6px; border-radius:5px; }
QListWidget::item:hover { background:#20333e; }
QListWidget::item:selected { background:#264c43; color:#bdf6e3; }
QProgressBar { background:#111a24; border:1px solid #334455; border-radius:6px; color:#e5edf5; height:13px; text-align:center; }
QProgressBar::chunk { background:#5ed8b2; border-radius:5px; }
QSlider::groove:horizontal { height:5px; border-radius:2px; background:#3b4a59; }
QSlider::handle:horizontal { background:#5ed8b2; border:2px solid #a4f0d7; width:14px; margin:-6px 0; border-radius:8px; }
QSlider::sub-page:horizontal { background:#458e7b; border-radius:2px; }
QMenu { background:#202c38; border:1px solid #405263; padding:5px; border-radius:6px; }
QMenu::item { padding:7px 14px; }
QMenu::item:selected { background:#34584e; border-radius:4px; }
QToolTip { color:#e5edf5; background:#253342; border:1px solid #43586b; padding:5px; }
QSplitter::handle { background:#10151c; width:7px; }
QDialog { background:#19212c; }
"""

def apply_theme(app):
    app.setStyle('Fusion')
    pal=QPalette()
    for role,hexval in ((QPalette.Window,BG),(QPalette.WindowText,TEXT),(QPalette.Base,INK),(QPalette.AlternateBase,PANEL2),(QPalette.Text,TEXT),(QPalette.Button,PANEL2),(QPalette.ButtonText,TEXT),(QPalette.Highlight,'#376759'),(QPalette.HighlightedText,TEXT),(QPalette.PlaceholderText,MUTED),(QPalette.ToolTipBase,PANEL2),(QPalette.ToolTipText,TEXT)):
        pal.setColor(role,QColor(hexval))
    pal.setColor(QPalette.Disabled,QPalette.Text,QColor('#778594'))
    app.setPalette(pal);app.setFont(QFont('Sans Serif',10));app.setStyleSheet(STYLE.replace("ASSET",str(Path(__file__).parent / "assets")))

def label(text='',role=None,wrap=False):
    w=QLabel(text)
    if role:w.setProperty('role',role)
    if wrap:w.setWordWrap(True)
    return w

def btn(text,fn=None,role=None,tooltip=None):
    w=QPushButton(text);w.setCursor(Qt.PointingHandCursor)
    if role:w.setProperty('role',role)
    if fn:w.clicked.connect(fn)
    if tooltip:w.setToolTip(tooltip)
    return w

def panel(role='card',margins=(14,14,14,14),spacing=9):
    w=QFrame();w.setObjectName(role)
    lay=QVBoxLayout(w);lay.setContentsMargins(*margins);lay.setSpacing(spacing)
    return w,lay

def row(spacing=7):
    lay=QHBoxLayout();lay.setContentsMargins(0,0,0,0);lay.setSpacing(spacing);return lay

def divider():
    w=QFrame();w.setObjectName('divider');return w
