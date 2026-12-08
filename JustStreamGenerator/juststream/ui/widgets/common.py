"""Widgets réutilisables."""

from __future__ import annotations

from PySide6.QtCore import (QEasingCurve, QPropertyAnimation, QSize, Qt, QTimer, Signal)
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractSpinBox, QColorDialog, QDoubleSpinBox, QFrame,
                               QGraphicsOpacityEffect, QHBoxLayout, QLabel, QMessageBox,
                               QPushButton, QScrollArea, QSizePolicy, QSpinBox, QToolButton,
                               QVBoxLayout, QWidget)

from .. import icons, theme


# ---------------------------------------------------------------------------
def button(text: str, icon_name: str | None = None, accent: bool = False,
           danger: bool = False, tooltip: str = "") -> QPushButton:
    b = QPushButton(text)
    if icon_name:
        b.setIcon(icons.icon(icon_name, "white" if accent else theme.TEXT))
        b.setIconSize(icons.ICON_SIZE)
    if accent:
        b.setProperty("accent", True)
    if danger:
        b.setProperty("danger", True)
    if tooltip:
        b.setToolTip(tooltip)
    b.setCursor(Qt.PointingHandCursor)
    return b


def tool_button(icon_name: str, tooltip: str, checkable: bool = False) -> QToolButton:
    b = QToolButton()
    b.setIcon(icons.icon(icon_name, theme.TEXT, theme.ACCENT if checkable else None))
    b.setIconSize(icons.ICON_SIZE)
    b.setToolTip(tooltip)
    b.setCheckable(checkable)
    b.setCursor(Qt.PointingHandCursor)
    return b


def muted(text: str, wrap: bool = True) -> QLabel:
    lbl = QLabel(text)
    lbl.setProperty("muted", True)
    lbl.setWordWrap(wrap)
    return lbl


def banner(text: str, kind: str = "warning") -> QLabel:
    lbl = QLabel(text)
    lbl.setObjectName("Banner" if kind == "warning" else "InfoBanner")
    lbl.setWordWrap(True)
    lbl.setTextFormat(Qt.RichText)
    return lbl


class Card(QFrame):
    def __init__(self, parent=None, margins=16, spacing=10):
        super().__init__(parent)
        self.setObjectName("Card")
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(margins, margins, margins, margins)
        self.lay.setSpacing(spacing)


class StatCard(Card):
    def __init__(self, label: str, icon_name: str, parent=None):
        super().__init__(parent)
        top = QHBoxLayout()
        ic = QLabel()
        ic.setPixmap(icons.pixmap(icon_name, 22, theme.ACCENT))
        self.label = QLabel(label)
        self.label.setObjectName("StatLabel")
        top.addWidget(ic)
        top.addWidget(self.label)
        top.addStretch()
        self.value = QLabel("—")
        self.value.setObjectName("StatValue")
        self.lay.addLayout(top)
        self.lay.addWidget(self.value)

    def set_value(self, v) -> None:
        self.value.setText(str(v))


# ---------------------------------------------------------------------------
class NoWheelMixin:
    """Évite les changements accidentels de valeur à la molette sans focus."""

    def wheelEvent(self, event):  # noqa: N802
        if self.hasFocus():
            super().wheelEvent(event)
        else:
            event.ignore()


class SpinBox(NoWheelMixin, QSpinBox):
    def __init__(self, lo=0, hi=9999, parent=None):
        super().__init__(parent)
        self.setRange(lo, hi)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setKeyboardTracking(False)


class DoubleSpinBox(NoWheelMixin, QDoubleSpinBox):
    def __init__(self, lo=-100.0, hi=100.0, decimals=2, step=0.1, parent=None):
        super().__init__(parent)
        self.setRange(lo, hi)
        self.setDecimals(decimals)
        self.setSingleStep(step)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setKeyboardTracking(False)
        self.setButtonSymbols(QAbstractSpinBox.UpDownArrows)


def set_value_silently(widget, value) -> None:
    widget.blockSignals(True)
    try:
        if hasattr(widget, "setValue"):
            widget.setValue(value)
        elif hasattr(widget, "setChecked"):
            widget.setChecked(bool(value))
        elif hasattr(widget, "setText"):
            widget.setText(value)
    finally:
        widget.blockSignals(False)


# ---------------------------------------------------------------------------
class ColorButton(QPushButton):
    """Sélecteur de couleur qui renvoie une valeur hexadécimale SANS « # »."""

    color_changed = Signal(str)

    def __init__(self, hex_value: str = "336699", parent=None):
        super().__init__(parent)
        self.setFixedSize(QSize(44, 32))
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Choisir une couleur")
        self._hex = ""
        self.set_hex(hex_value)
        self.clicked.connect(self._pick)

    def hex(self) -> str:
        return self._hex

    def set_hex(self, value: str) -> None:
        value = (value or "").lstrip("#").upper()
        self._hex = value
        c = QColor("#" + value) if len(value) == 6 else QColor("#000000")
        border = theme.BORDER if c.isValid() else theme.DANGER
        self.setStyleSheet(f"QPushButton {{ background: {c.name()}; border: 2px solid {border};"
                           f" border-radius: 8px; }} QPushButton:hover {{ border-color: "
                           f"{theme.ACCENT}; }}")

    def _pick(self) -> None:
        start = QColor("#" + self._hex) if len(self._hex) == 6 else QColor("#336699")
        c = QColorDialog.getColor(start, self, "Couleur de fond de l'intervenant")
        if c.isValid():
            value = c.name()[1:].upper()
            self.set_hex(value)
            self.color_changed.emit(value)


# ---------------------------------------------------------------------------
class BasePage(QWidget):
    """Page avec en-tête, zone défilante et état vide « aucun stream ouvert »."""

    requires_project = True
    requires_phase = False

    def __init__(self, controller, title: str, subtitle: str = "", scroll: bool = True):
        super().__init__()
        self.c = controller
        self._stale = True
        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 22, 28, 18)
        outer.setSpacing(14)
        head = QHBoxLayout()
        titles = QVBoxLayout()
        titles.setSpacing(2)
        t = QLabel(title)
        t.setObjectName("PageTitle")
        titles.addWidget(t)
        if subtitle:
            s = QLabel(subtitle)
            s.setObjectName("PageSubtitle")
            s.setWordWrap(True)
            titles.addWidget(s)
        head.addLayout(titles, 1)
        self.header_actions = QHBoxLayout()
        self.header_actions.setSpacing(8)
        head.addLayout(self.header_actions)
        outer.addLayout(head)

        self.empty = QWidget()
        el = QVBoxLayout(self.empty)
        el.addStretch()
        ic = QLabel()
        ic.setPixmap(icons.pixmap("stream", 56, theme.MUTED))
        ic.setAlignment(Qt.AlignCenter)
        el.addWidget(ic)
        self.empty_label = QLabel("Aucun stream ouvert")
        self.empty_label.setAlignment(Qt.AlignCenter)
        self.empty_label.setStyleSheet("font-size: 14pt; font-weight: 600;")
        el.addWidget(self.empty_label)
        hint = muted("Créez un nouveau stream ou ouvrez-en un depuis l'accueil.")
        hint.setAlignment(Qt.AlignCenter)
        el.addWidget(hint)
        row = QHBoxLayout()
        row.addStretch()
        b_new = button("Nouveau stream", "plus", accent=True)
        b_new.clicked.connect(lambda: self.c.navigate.emit("action:new"))
        b_open = button("Ouvrir un stream", "folder")
        b_open.clicked.connect(lambda: self.c.navigate.emit("action:open"))
        row.addWidget(b_new)
        row.addWidget(b_open)
        row.addStretch()
        el.addLayout(row)
        el.addStretch()
        outer.addWidget(self.empty, 1)

        self.body = QWidget()
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(0, 0, 0, 0)
        self.body_layout.setSpacing(14)
        if scroll:
            area = QScrollArea()
            area.setWidgetResizable(True)
            area.setFrameShape(QFrame.NoFrame)
            area.setWidget(self.body)
            self.container = area
        else:
            self.container = self.body
        outer.addWidget(self.container, 1)

        controller.project_changed.connect(self.mark_stale)
        controller.phase_selected.connect(lambda _i: self.mark_stale())
        controller.data_changed.connect(self._on_data_changed)
        controller.settings_changed.connect(self.mark_stale)

    # -- rafraîchissement paresseux -----------------------------------------
    def _on_data_changed(self, sender) -> None:
        if sender is not self:
            self.mark_stale()

    def mark_stale(self) -> None:
        self._stale = True
        if self.isVisible():
            QTimer.singleShot(0, self.refresh_if_needed)

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        self.refresh_if_needed()

    def refresh_if_needed(self) -> None:
        if not self._stale or not self.isVisible():
            return
        self._stale = False
        has = self.c.project is not None and (not self.requires_phase or self.c.phase is not None)
        show_body = has or not self.requires_project
        self.empty.setVisible(not show_body)
        self.container.setVisible(show_body)
        for i in range(self.header_actions.count()):
            w = self.header_actions.itemAt(i).widget()
            if w:
                w.setEnabled(show_body)
        if show_body:
            self.refresh()

    def refresh(self) -> None:  # à surcharger
        pass

    # -- utilitaires -----------------------------------------------------------
    def mutate(self, label, fn, merge_key=None):
        return self.c.mutate(label, fn, sender=self, merge_key=merge_key)


def confirm(parent, title: str, text: str, ok: str = "Confirmer") -> bool:
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Question)
    box.setWindowTitle(title)
    box.setText(text)
    yes = box.addButton(ok, QMessageBox.AcceptRole)
    box.addButton("Annuler", QMessageBox.RejectRole)
    box.exec()
    return box.clickedButton() is yes


def error(parent, title: str, text: str, detail: str = "") -> None:
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Critical)
    box.setWindowTitle(title)
    box.setText(text)
    if detail:
        box.setDetailedText(detail)
    box.exec()


def info(parent, title: str, text: str, detail: str = "") -> None:
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Information)
    box.setWindowTitle(title)
    box.setText(text)
    if detail:
        box.setDetailedText(detail)
    box.exec()


# ---------------------------------------------------------------------------
class Toast(QFrame):
    """Notification discrète en bas à droite, avec fondu."""

    COLORS = {"info": theme.ACCENT, "success": theme.SUCCESS,
              "warning": theme.WARNING, "error": theme.DANGER}
    ICONS = {"info": "check", "success": "check", "warning": "alert", "error": "alert"}

    def __init__(self, parent: QWidget, level: str, text: str):
        super().__init__(parent)
        color = self.COLORS.get(level, theme.ACCENT)
        self.setStyleSheet(f"QFrame {{ background: {theme.SURFACE_2}; border: 1px solid "
                           f"{theme.BORDER}; border-left: 4px solid {color}; "
                           f"border-radius: 10px; }} QLabel {{ border: none; background: "
                           f"transparent; }}")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 10, 14, 10)
        ic = QLabel()
        ic.setPixmap(icons.pixmap(self.ICONS.get(level, "check"), 18, color))
        lbl = QLabel(text)
        lbl.setWordWrap(True)
        lbl.setMaximumWidth(380)
        lay.addWidget(ic, 0, Qt.AlignTop)
        lay.addWidget(lbl, 1)
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Maximum)
        self.effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.effect)
        self.anim = QPropertyAnimation(self.effect, b"opacity", self)
        self.anim.setDuration(220)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.adjustSize()

    def show_for(self, ms: int, offset_y: int) -> None:
        p = self.parentWidget()
        self.move(p.width() - self.width() - 24, p.height() - self.height() - 40 - offset_y)
        self.show()
        self.raise_()
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.start()
        QTimer.singleShot(ms, self._fade_out)

    def _fade_out(self) -> None:
        self.anim.stop()
        self.anim.setStartValue(1.0)
        self.anim.setEndValue(0.0)
        self.anim.finished.connect(self.deleteLater)
        self.anim.start()


class ToastManager:
    def __init__(self, host: QWidget):
        self.host = host
        self.toasts: list[Toast] = []

    def show(self, level: str, text: str) -> None:
        self.toasts = [t for t in self.toasts if _alive(t)]
        offset = sum(t.height() + 8 for t in self.toasts)
        t = Toast(self.host, level, text)
        self.toasts.append(t)
        t.show_for(4500 if level != "error" else 7000, offset)


def _alive(w) -> bool:
    try:
        w.isVisible()
        return True
    except RuntimeError:
        return False


def h_line() -> QFrame:
    f = QFrame()
    f.setFrameShape(QFrame.HLine)
    f.setStyleSheet(f"color: {theme.BORDER};")
    return f
