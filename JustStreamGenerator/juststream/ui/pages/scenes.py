"""Éditeur de scènes d'une phase."""

from __future__ import annotations

import copy

from PySide6.QtCore import QRegularExpression, Qt
from PySide6.QtGui import QRegularExpressionValidator
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QFormLayout, QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QSplitter, QWidget)

from ...core import constants as C
from ...core.model import Scene, default_overlays, unique_scene_id
from ...core.paths import unique_name
from .. import icons, theme
from ..widgets.common import BasePage, Card, button, confirm, muted, tool_button

NONE_MEDIA = "(aucun média)"
NONE_PROMPT = "(aucun prompteur)"
OVERLAY_LABELS = {"intervenant": "Intervenant", "sujet": "Sujet", "media": "Média",
                  "direct": "Direct", "horloge": "Horloge", "logo": "Logo"}


class ScenesPage(BasePage):
    requires_phase = True

    def __init__(self, controller):
        super().__init__(controller, "Scènes",
                         "Chaque scène a un identifiant unique et définit sa vue SuperSource, "
                         "son média, son thème, son prompteur et les overlays visibles.",
                         scroll=False)
        split = QSplitter(Qt.Horizontal)
        left = Card()
        tools = QHBoxLayout()
        b_add = button("Ajouter", "plus", accent=True)
        b_add.clicked.connect(self._add)
        self.b_dup = button("Dupliquer", "copy")
        self.b_dup.clicked.connect(self._duplicate)
        self.b_del = button("Supprimer", "trash", danger=True)
        self.b_del.clicked.connect(self._delete)
        self.b_up = tool_button("up", "Monter")
        self.b_up.clicked.connect(lambda: self._move(-1))
        self.b_down = tool_button("down", "Descendre")
        self.b_down.clicked.connect(lambda: self._move(1))
        for w in (b_add, self.b_dup, self.b_del):
            tools.addWidget(w)
        tools.addStretch()
        tools.addWidget(self.b_up)
        tools.addWidget(self.b_down)
        left.lay.addLayout(tools)
        self.list = QListWidget()
        self.list.setDragDropMode(QAbstractItemView.InternalMove)
        self.list.model().rowsMoved.connect(self._rows_moved)
        self.list.currentRowChanged.connect(self._select)
        left.lay.addWidget(self.list, 1)
        left.lay.addWidget(muted("Glissez-déposez pour réorganiser les scènes."))
        split.addWidget(left)

        right = Card()
        self.title = QLabel()
        self.title.setObjectName("StreamName")
        right.lay.addWidget(self.title)
        self.form = QWidget()
        form = QFormLayout(self.form)
        form.setLabelAlignment(Qt.AlignRight)
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(12)
        self.sid = QLineEdit()
        self.sid.setValidator(QRegularExpressionValidator(QRegularExpression(r"[A-Za-z0-9_-]{1,64}")))
        self.sid.setToolTip("Identifiant utilisé par Companion : api.php?action=scene_set&scene=<id>")
        self.sid.editingFinished.connect(self._set_id)
        form.addRow("Identifiant", self.sid)

        self.name = QLineEdit()
        self.name.editingFinished.connect(self._rename)
        form.addRow("Nom", self.name)

        self.view = QComboBox()
        self.view.activated.connect(lambda _i: self._set("view", self.view.currentData()))
        vrow = QHBoxLayout()
        vrow.addWidget(self.view, 1)
        b_v = tool_button("supersource", "Éditer les vues SuperSource")
        b_v.clicked.connect(lambda: self.c.navigate.emit("supersource"))
        vrow.addWidget(b_v)
        form.addRow("Vue", vrow)

        self.media = QComboBox()
        self.media.activated.connect(lambda _i: self._set("media", self.media.currentData()))
        mrow = QHBoxLayout()
        mrow.addWidget(self.media, 1)
        b_m = tool_button("media", "Gérer les médias")
        b_m.clicked.connect(lambda: self.c.navigate.emit("medias"))
        mrow.addWidget(b_m)
        form.addRow("Média", mrow)

        self.theme = QComboBox()
        self.theme.activated.connect(lambda _i: self._set("theme", self.theme.currentData()))
        trow = QHBoxLayout()
        trow.addWidget(self.theme, 1)
        b_t = tool_button("themes", "Gérer les thèmes")
        b_t.clicked.connect(lambda: self.c.navigate.emit("themes"))
        trow.addWidget(b_t)
        form.addRow("Thème", trow)

        self.prompt = QComboBox()
        self.prompt.activated.connect(lambda _i: self._set("prompteur",
                                                           self.prompt.currentData()))
        prow = QHBoxLayout()
        prow.addWidget(self.prompt, 1)
        b_p = tool_button("prompteur", "Éditer les textes du prompteur")
        b_p.clicked.connect(lambda: self.c.navigate.emit("prompteur"))
        prow.addWidget(b_p)
        form.addRow("Prompteur", prow)

        grid = QGridLayout()
        self.ov_boxes: dict[str, QCheckBox] = {}
        for i, key in enumerate(C.OVERLAY_KEYS):
            cb = QCheckBox(OVERLAY_LABELS[key])
            cb.setObjectName(f"overlay_{key}")
            cb.toggled.connect(lambda on, k=key: self._set_overlay(k, on))
            self.ov_boxes[key] = cb
            grid.addWidget(cb, i // 3, i % 3)
        form.addRow("Overlays visibles", grid)
        right.lay.addWidget(self.form)
        self.warn = QLabel()
        self.warn.setWordWrap(True)
        self.warn.setStyleSheet(f"color: {theme.DANGER};")
        right.lay.addWidget(self.warn)
        right.lay.addStretch()
        split.addWidget(right)
        split.setStretchFactor(0, 2)
        split.setStretchFactor(1, 3)
        self.body_layout.addWidget(split, 1)

    # ----------------------------------------------------------------------
    def current(self) -> Scene | None:
        ph, r = self.c.phase, self.list.currentRow()
        return ph.scenes[r] if ph and 0 <= r < len(ph.scenes) else None

    def _problems(self, s: Scene) -> list[str]:
        ph, out = self.c.phase, []
        if s.view not in ph.views:
            out.append(f"vue « {s.view} » introuvable")
        if s.media and s.media not in ph.media_names():
            out.append(f"média « {s.media} » introuvable")
        if s.theme not in ph.theme_names():
            out.append(f"thème « {s.theme} » introuvable")
        if s.prompteur and s.prompteur not in self.c.project.prompteurs:
            out.append(f"fichier prompteur « {s.prompteur} » absent du projet")
        return out

    def refresh(self) -> None:
        ph = self.c.phase
        row = self.list.currentRow()
        self.list.blockSignals(True)
        self.list.clear()
        for i, s in enumerate(ph.scenes):
            bad = self._problems(s)
            details = f"{s.id} · {s.view} · {s.media or 'sans média'} · {s.theme}"
            it = QListWidgetItem(icons.icon("alert" if bad else "scenes",
                                            theme.DANGER if bad else theme.TEXT),
                                 f"{i + 1}. {s.name}\n{details}")
            it.setData(Qt.UserRole, i)
            if bad:
                it.setToolTip("\n".join(bad))
            self.list.addItem(it)
        self.list.blockSignals(False)
        if ph.scenes:
            self.list.setCurrentRow(min(max(row, 0), len(ph.scenes) - 1))
        self._select(self.list.currentRow())

    @staticmethod
    def _fill(combo: QComboBox, values: list[str], current: str, none_label: str | None):
        combo.blockSignals(True)
        combo.clear()
        if none_label is not None:
            combo.addItem(none_label, "")
        for v in values:
            combo.addItem(v, v)
        idx = combo.findData(current)
        if idx < 0 and current:
            combo.addItem(icons.icon("alert", theme.DANGER), f"{current}  (introuvable)",
                          current)
            idx = combo.count() - 1
        combo.setCurrentIndex(max(idx, 0))
        combo.blockSignals(False)

    def _select(self, _row: int) -> None:
        s, ph = self.current(), self.c.phase
        n = len(ph.scenes) if ph else 0
        self.form.setEnabled(s is not None)
        for w in (self.b_dup, self.b_del):
            w.setEnabled(s is not None)
        r = self.list.currentRow()
        self.b_up.setEnabled(s is not None and r > 0)
        self.b_down.setEnabled(s is not None and r < n - 1)
        if s is None:
            self.title.setText("Aucune scène")
            self.warn.clear()
            return
        self.title.setText(f"Scène {r + 1} / {n}")
        self.sid.setText(str(s.id))
        self.name.setText(str(s.name))
        ov = s.overlays if isinstance(s.overlays, dict) else {}
        for k, cb in self.ov_boxes.items():
            cb.blockSignals(True)
            cb.setChecked(ov.get(k) is True)
            cb.blockSignals(False)
        self._fill(self.view, ph.view_names(), s.view, None)
        self._fill(self.media, ph.media_names(), s.media, NONE_MEDIA)
        self._fill(self.theme, ph.theme_names(), s.theme, None)
        self._fill(self.prompt, sorted(self.c.project.prompteurs), s.prompteur, NONE_PROMPT)
        bad = self._problems(s)
        self.warn.setText(("⚠ " + " · ".join(bad)) if bad else "")

    def _set(self, field: str, value) -> None:
        s = self.current()
        if s is None or value is None or getattr(s, field) == value:
            return
        self.mutate(f"Scène : {field}", lambda: setattr(s, field, value))
        self.refresh()

    def _set_id(self) -> None:
        s, ph = self.current(), self.c.phase
        new = self.sid.text().strip()
        if not s or new == s.id:
            return
        if not C.SCENE_ID_REGEX.match(new) or new in [x.id for x in ph.scenes if x is not s]:
            self.c.message.emit("warning", "Identifiant vide, invalide ou déjà utilisé.")
            self.sid.setText(str(s.id))
            return
        self.mutate("Identifiant de la scène", lambda: setattr(s, "id", new))
        self.refresh()

    def _set_overlay(self, key: str, on: bool) -> None:
        s = self.current()
        if s is None:
            return
        ov = dict(s.overlays) if isinstance(s.overlays, dict) else default_overlays(s.media)
        if ov.get(key) is on:
            return
        ov[key] = on
        self.mutate(f"Overlay {key}", lambda: setattr(s, "overlays", ov))
        self.refresh()

    def _rename(self) -> None:
        s, ph = self.current(), self.c.phase
        new = self.name.text().strip()
        if not s or new == s.name:
            return
        if not new or new in [x.name for x in ph.scenes if x is not s]:
            self.c.message.emit("warning", "Nom de scène vide ou déjà utilisé.")
            self.name.setText(str(s.name))
            return
        self.mutate("Renommer la scène", lambda: setattr(s, "name", new))
        self.refresh()

    def _add(self) -> None:
        ph = self.c.phase
        names = {s.name for s in ph.scenes}
        n = len(ph.scenes) + 1
        while f"scène {n}" in names:
            n += 1
        scene = Scene(id=ph.new_scene_id(), name=f"scène {n}",
                      view=next(iter(ph.views), ""), media="",
                      theme=(ph.theme_names() or [""])[0], prompteur="",
                      overlays=default_overlays(""))
        self.mutate("Ajouter une scène", lambda: ph.scenes.append(scene))
        self.refresh()
        self.list.setCurrentRow(len(ph.scenes) - 1)
        self.name.setFocus()
        self.name.selectAll()

    def _duplicate(self) -> None:
        s, ph = self.current(), self.c.phase
        if not s:
            return
        dup = copy.deepcopy(s)
        dup.name = unique_name(f"{s.name} (copie)", [x.name for x in ph.scenes], " ")
        dup.id = unique_scene_id(f"{s.id}_copie", {x.id for x in ph.scenes})
        idx = ph.scenes.index(s) + 1
        self.mutate("Dupliquer la scène", lambda: ph.scenes.insert(idx, dup))
        self.refresh()
        self.list.setCurrentRow(idx)

    def _delete(self) -> None:
        s, ph = self.current(), self.c.phase
        if not s or not confirm(self, "Supprimer la scène",
                                f"Supprimer la scène « {s.name} » ?", "Supprimer"):
            return
        self.mutate("Supprimer la scène", lambda: ph.scenes.remove(s))
        self.refresh()

    def _move(self, d: int) -> None:
        ph, i = self.c.phase, self.list.currentRow()
        j = i + d
        if not (0 <= i < len(ph.scenes) and 0 <= j < len(ph.scenes)):
            return

        def do():
            ph.scenes[i], ph.scenes[j] = ph.scenes[j], ph.scenes[i]
        self.mutate("Réorganiser les scènes", do)
        self.refresh()
        self.list.setCurrentRow(j)

    def _rows_moved(self, *_a) -> None:
        ph = self.c.phase
        order = [self.list.item(r).data(Qt.UserRole) for r in range(self.list.count())]
        if order == list(range(len(ph.scenes))):
            return
        cur = self.list.currentItem().data(Qt.UserRole) if self.list.currentItem() else 0

        def do():
            ph.scenes[:] = [ph.scenes[k] for k in order]
        self.mutate("Réorganiser les scènes", do)
        self.refresh()
        self.list.setCurrentRow(order.index(cur))

