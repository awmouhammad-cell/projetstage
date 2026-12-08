"""Aperçu 16:9 interactif des quatre boxes SuperSource.

Toutes les conversions pixels <-> unités ATEM passent par core.supersource.Mapper.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from ..core import supersource as SS
from ..core.model import View
from . import theme

HANDLE = 9


class SuperSourceCanvas(QWidget):
    box_selected = Signal(int)                        # index 0..3
    box_moved = Signal(int, object, object)           # index, x, y (unités ATEM)
    box_resized = Signal(int, object)                 # index, size
    interaction_finished = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(480, 270)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.view: View | None = None
        self.selected = 0
        self.show_grid = True
        self.snap = True
        self.grid_step = 1.0
        self.source_labels: dict[str, str] = {}
        self._drag = None   # ("move"|"resize", index, offset/anchor)

    # ------------------------------------------------------------ données
    def set_view(self, view: View | None) -> None:
        self.view = view
        self.update()

    def set_selected(self, index: int) -> None:
        self.selected = index
        self.update()

    # ------------------------------------------------------------ géométrie
    def frame_rect(self) -> QRectF:
        m = 16
        w, h = self.width() - 2 * m, self.height() - 2 * m
        if w / 16 * 9 <= h:
            fw, fh = w, w / 16 * 9
        else:
            fw, fh = h / 9 * 16, h
        return QRectF((self.width() - fw) / 2, (self.height() - fh) / 2, fw, fh)

    def mapper(self) -> SS.Mapper:
        f = self.frame_rect()
        return SS.Mapper(f.width(), f.height())

    def _to_qrect(self, r: SS.Rect) -> QRectF:
        f = self.frame_rect()
        return QRectF(f.left() + r.left, f.top() + r.top, r.width, r.height)

    def box_qrect(self, i: int) -> QRectF:
        b = self.view.boxes[i]
        return self._to_qrect(self.mapper().box_rect(b.x, b.y, b.size))

    def visible_qrect(self, i: int) -> QRectF:
        b = self.view.boxes[i]
        return self._to_qrect(self.mapper().visible_rect(
            b.x, b.y, b.size, b.crop_enable is True,
            b.crop_top, b.crop_bottom, b.crop_left, b.crop_right))

    def _valid(self) -> bool:
        return self.view is not None and len(self.view.boxes) == 4 and self.view.raw_boxes is None

    # ------------------------------------------------------------ rendu
    def paintEvent(self, _event):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(theme.BG))
        f = self.frame_rect()
        p.fillRect(f, QColor("#050608"))

        if self.show_grid:
            mp = self.mapper()
            step = max(0.25, self.grid_step)
            pen = QPen(QColor(255, 255, 255, 18), 1)
            p.setPen(pen)
            x = 0.0
            while x <= SS.HALF_W:
                for sx in {x, -x}:
                    px, _ = mp.unit_to_px(sx, 0)
                    p.drawLine(QPointF(f.left() + px, f.top()), QPointF(f.left() + px, f.bottom()))
                x += step
            y = 0.0
            while y <= SS.HALF_H:
                for sy in {y, -y}:
                    _, py = mp.unit_to_px(0, sy)
                    p.drawLine(QPointF(f.left(), f.top() + py), QPointF(f.right(), f.top() + py))
                y += step
            p.setPen(QPen(QColor(255, 255, 255, 50), 1, Qt.DashLine))
            p.drawLine(QPointF(f.center().x(), f.top()), QPointF(f.center().x(), f.bottom()))
            p.drawLine(QPointF(f.left(), f.center().y()), QPointF(f.right(), f.center().y()))

        if self._valid():
            p.save()
            p.setClipRect(self.rect())
            # Ordre de superposition supposé : box 1 au premier plan (non vérifié).
            for i in reversed(range(4)):
                self._paint_box(p, i)
            p.restore()
            # Hors du cadre 16:9 : non visible à l'antenne -> assombri
            shade = QColor(theme.BG)
            shade.setAlpha(170)
            r = self.rect()
            p.fillRect(QRectF(0, 0, r.width(), f.top()), shade)
            p.fillRect(QRectF(0, f.bottom(), r.width(), r.height() - f.bottom()), shade)
            p.fillRect(QRectF(0, f.top(), f.left(), f.height()), shade)
            p.fillRect(QRectF(f.right(), f.top(), r.width() - f.right(), f.height()), shade)
        elif self.view is not None:
            p.setPen(QColor(theme.DANGER))
            p.drawText(f, Qt.AlignCenter, "Cette vue ne contient pas exactement 4 boxes.\n"
                                          "Utilisez « Réparer les boxes ».")

        p.setPen(QPen(QColor(theme.BORDER), 1.5))
        p.setBrush(Qt.NoBrush)
        p.drawRect(f)
        p.setPen(QColor(theme.MUTED))
        small = QFont(self.font())
        small.setPointSizeF(8)
        p.setFont(small)
        p.drawText(QRectF(f.left(), f.bottom() + 1, f.width(), 14), Qt.AlignRight,
                   "Aperçu approximatif — les valeurs numériques font foi")
        p.end()

    def _paint_box(self, p: QPainter, i: int) -> None:
        b = self.view.boxes[i]
        color = QColor(theme.BOX_COLORS[i])
        full = self.box_qrect(i)
        vis = self.visible_qrect(i)
        on_air = b.on_air is True
        sel = i == self.selected

        if on_air:
            fill = QColor(color)
            fill.setAlpha(70 if sel else 50)
            p.fillRect(vis, fill)
            p.setPen(QPen(color, 2.5 if sel else 1.5))
        else:
            p.setPen(QPen(QColor(color.red(), color.green(), color.blue(), 130), 1.2,
                          Qt.DashLine))
        p.setBrush(Qt.NoBrush)
        p.drawRect(vis)
        if b.crop_enable is True and vis != full:
            p.setPen(QPen(QColor(color.red(), color.green(), color.blue(), 90), 1, Qt.DotLine))
            p.drawRect(full)

        label_font = QFont(self.font())
        label_font.setBold(True)
        p.setFont(label_font)
        src = str(b.source)
        label = f"Box {i + 1}  ·  src {src}"
        if self.source_labels.get(src):
            label += f" ({self.source_labels[src]})"
        if not on_air:
            label += "  ·  OFF"
        tag = QRectF(vis.left() + 6, vis.top() + 6, max(60.0, min(vis.width() - 12, 320)), 22)
        bg = QColor(theme.BG)
        bg.setAlpha(190)
        p.fillRect(tag, bg)
        p.setPen(color if on_air else QColor(theme.MUTED))
        p.drawText(tag.adjusted(6, 0, -4, 0), Qt.AlignVCenter | Qt.AlignLeft, label)

        if sel:
            p.setPen(QPen(QColor("white"), 1))
            p.setBrush(QBrush(color))
            for pt in self._handles(full):
                p.drawRect(QRectF(pt.x() - HANDLE / 2, pt.y() - HANDLE / 2, HANDLE, HANDLE))
            p.setBrush(Qt.NoBrush)

    @staticmethod
    def _handles(r: QRectF):
        return [r.topLeft(), r.topRight(), r.bottomLeft(), r.bottomRight()]

    # ------------------------------------------------------------ souris
    def _hit_handle(self, pos: QPointF) -> bool:
        if not self._valid():
            return False
        for pt in self._handles(self.box_qrect(self.selected)):
            if abs(pos.x() - pt.x()) <= HANDLE and abs(pos.y() - pt.y()) <= HANDLE:
                return True
        return False

    def _hit_box(self, pos: QPointF) -> int | None:
        if not self._valid():
            return None
        # priorité : boxes à l'antenne, au premier plan (1 -> 4), puis hors antenne
        for want_on in (True, False):
            for i in range(4):
                if (self.view.boxes[i].on_air is True) == want_on and \
                        self.visible_qrect(i).contains(pos):
                    return i
        return None

    def mousePressEvent(self, e):  # noqa: N802
        if e.button() != Qt.LeftButton or not self._valid():
            return
        pos = e.position()
        if self._hit_handle(pos):
            self._drag = ("resize", self.selected, None)
            return
        hit = self._hit_box(pos)
        if hit is None:
            return
        if hit != self.selected:
            self.selected = hit
            self.box_selected.emit(hit)
        c = self.box_qrect(hit).center()
        self._drag = ("move", hit, QPointF(pos.x() - c.x(), pos.y() - c.y()))
        self.update()

    def mouseMoveEvent(self, e):  # noqa: N802
        pos = e.position()
        if self._drag is None:
            if self._hit_handle(pos):
                self.setCursor(Qt.SizeFDiagCursor)
            elif self._hit_box(pos) is not None:
                self.setCursor(Qt.OpenHandCursor)
            else:
                self.unsetCursor()
            return
        kind, i, off = self._drag
        f = self.frame_rect()
        mp = self.mapper()
        free = bool(e.modifiers() & Qt.ShiftModifier)
        if kind == "move":
            self.setCursor(Qt.ClosedHandCursor)
            cx = pos.x() - off.x() - f.left()
            cy = pos.y() - off.y() - f.top()
            x, y = mp.px_to_unit(cx, cy)
            if self.snap and not free:
                x, y = SS.snap(x, self.grid_step), SS.snap(y, self.grid_step)
            self.box_moved.emit(i, SS.round_value(x), SS.round_value(y))
        else:
            center = self.box_qrect(i).center()
            half_w = abs(pos.x() - center.x())
            half_h = abs(pos.y() - center.y()) * 16 / 9
            size = max(half_w, half_h) * 2 / f.width()
            if self.snap and not free:
                size = SS.snap(size, 0.05)
            size = min(SS.EDIT_SIZE_RANGE[1], max(0.05, size))
            self.box_resized.emit(i, SS.round_value(size))

    def mouseReleaseEvent(self, e):  # noqa: N802
        if self._drag is not None:
            self._drag = None
            self.unsetCursor()
            self.interaction_finished.emit()

    def keyPressEvent(self, e):  # noqa: N802
        if not self._valid():
            return super().keyPressEvent(e)
        step = 1.0 if e.modifiers() & Qt.ShiftModifier else 0.1
        b = self.view.boxes[self.selected]
        try:
            x, y = float(b.x), float(b.y)
        except (TypeError, ValueError):
            return
        moves = {Qt.Key_Left: (-step, 0), Qt.Key_Right: (step, 0),
                 Qt.Key_Up: (0, step), Qt.Key_Down: (0, -step)}
        if e.key() in moves:
            dx, dy = moves[e.key()]
            self.box_moved.emit(self.selected, SS.round_value(x + dx), SS.round_value(y + dy))
            self.interaction_finished.emit()
        elif e.key() in (Qt.Key_1, Qt.Key_2, Qt.Key_3, Qt.Key_4):
            self.selected = e.key() - Qt.Key_1
            self.box_selected.emit(self.selected)
            self.update()
        else:
            super().keyPressEvent(e)
