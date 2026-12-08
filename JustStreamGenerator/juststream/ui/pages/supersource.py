"""Éditeur visuel SuperSource : vues et quatre boxes."""

from __future__ import annotations

import copy

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QFormLayout, QGridLayout,
                               QHBoxLayout, QInputDialog, QLabel, QSplitter, QToolButton,
                               QVBoxLayout, QWidget)

from ...core import constants as C
from ...core import supersource as SS
from ...core.model import View
from ...core.paths import unique_name
from .. import theme
from ..supersource_canvas import SuperSourceCanvas
from ..widgets.common import (BasePage, Card, DoubleSpinBox, SpinBox, banner, button, confirm,
                              muted, set_value_silently, tool_button)


class SuperSourcePage(BasePage):
    requires_phase = True

    def __init__(self, controller):
        super().__init__(controller, "SuperSource",
                         "Compositions vidéo de l'ATEM : 4 boxes par vue, toujours dans "
                         "l'ordre 1 → 4.", scroll=False)
        self.box_index = 0

        # --- barre des vues
        vbar = QHBoxLayout()
        vbar.addWidget(QLabel("Vue"))
        self.view_combo = QComboBox()
        self.view_combo.setMinimumWidth(240)
        self.view_combo.currentIndexChanged.connect(self._view_changed)
        vbar.addWidget(self.view_combo)
        for ic, fn, tip in (("plus", self._new_view, "Nouvelle vue"),
                            ("edit", self._rename_view,
                             "Renommer la vue (les scènes sont mises à jour)"),
                            ("copy", self._dup_view, "Dupliquer la vue"),
                            ("trash", self._del_view, "Supprimer la vue")):
            b = tool_button(ic, tip)
            b.clicked.connect(fn)
            vbar.addWidget(b)
        vbar.addSpacing(16)
        vbar.addWidget(QLabel("Transition"))
        self.rate = SpinBox(0, 60000)
        self.rate.setSuffix(" ms")
        self.rate.setSingleStep(50)
        self.rate.setToolTip("transition_rate_ms")
        self.rate.valueChanged.connect(self._rate)
        vbar.addWidget(self.rate)
        self.easing = QComboBox()
        self.easing.setToolTip("transition_easing — seules les valeurs vérifiées sont proposées")
        self.easing.activated.connect(self._easing)
        vbar.addWidget(self.easing)
        vbar.addStretch()
        self.body_layout.addLayout(vbar)

        split = QSplitter(Qt.Horizontal)
        # --- canevas
        cw = QWidget()
        cl = QVBoxLayout(cw)
        cl.setContentsMargins(0, 0, 8, 0)
        tb = QHBoxLayout()
        self.t_grid = tool_button("grid", "Afficher la grille", checkable=True)
        self.t_grid.toggled.connect(self._grid)
        self.t_snap = tool_button("magnet", "Magnétisme sur la grille (Maj = libre)",
                                  checkable=True)
        self.t_snap.toggled.connect(self._snap)
        self.grid_step = QComboBox()
        for v in (0.5, 1.0, 2.0, 4.0):
            self.grid_step.addItem(f"Grille {v:g}", v)
        self.grid_step.currentIndexChanged.connect(self._grid_step)
        b_undo = tool_button("undo", "Annuler (Ctrl+Z)")
        b_undo.clicked.connect(self.c.undo)
        b_redo = tool_button("redo", "Rétablir (Ctrl+Y)")
        b_redo.clicked.connect(self.c.redo)
        for w in (self.t_grid, self.t_snap, self.grid_step):
            tb.addWidget(w)
        tb.addStretch()
        hint = muted("Glisser : déplacer", wrap=False)
        hint.setToolTip("Glisser : déplacer · Coins : redimensionner · Maj : sans magnétisme"
                        "\nFlèches : ajuster de 0,1 (Maj : 1) · Touches 1-4 : choisir la box")
        tb.addWidget(hint)
        tb.addWidget(b_undo)
        tb.addWidget(b_redo)
        cl.addLayout(tb)
        self.canvas = SuperSourceCanvas()
        self.canvas.box_selected.connect(self._select_box)
        self.canvas.box_moved.connect(self._moved)
        self.canvas.box_resized.connect(self._resized)
        self.canvas.interaction_finished.connect(self._interaction_done)
        cl.addWidget(self.canvas, 1)
        cl.addWidget(banner(
            "<b>Aperçu approximatif.</b> Les unités et limites SuperSource ne sont pas "
            "documentées dans vos fichiers : l'aperçu suppose un cadre de 32×18 unités centré "
            "en (0,0), <i>size</i> 1 = plein cadre, box 1 au premier plan. Les valeurs "
            "numériques sont enregistrées telles quelles et font foi."))
        split.addWidget(cw)

        # --- propriétés
        pw = QWidget()
        pw.setMinimumWidth(330)
        pw.setMaximumWidth(400)
        pl = QVBoxLayout(pw)
        pl.setContentsMargins(8, 0, 0, 0)
        sel = QHBoxLayout()
        self.box_group = QButtonGroup(self)
        self.box_buttons = []
        for i in range(4):
            b = QToolButton()
            b.setText(f"Box {i + 1}")
            b.setCheckable(True)
            b.setMinimumWidth(56)
            b.setStyleSheet(f"QToolButton {{ border: 1px solid {theme.BORDER}; padding: 7px; }}"
                            f" QToolButton:checked {{ background: {theme.BOX_COLORS[i]}; "
                            f"color: white; border-color: {theme.BOX_COLORS[i]}; "
                            f"font-weight: 600; }}")
            self.box_group.addButton(b, i)
            sel.addWidget(b)
            self.box_buttons.append(b)
        self.box_group.idClicked.connect(self._select_box)
        pl.addLayout(sel)

        self.props = Card()
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)
        form.setVerticalSpacing(9)
        self.on_air = QCheckBox("À l'antenne (on_air)")
        self.on_air.toggled.connect(lambda v: self._set("on_air", v))
        form.addRow("", self.on_air)
        self.source = QComboBox()
        self.source.setEditable(True)
        self.source.setToolTip("Identifiant de source ATEM, enregistré en chaîne (ex. \"3\")")
        self.source.lineEdit().editingFinished.connect(self._source_edited)
        self.source.activated.connect(lambda _i: self._source_edited())
        form.addRow("Source", self.source)
        self.size = DoubleSpinBox(*SS.EDIT_SIZE_RANGE, decimals=2, step=0.05)
        self.size.valueChanged.connect(lambda v: self._set("size", SS.round_value(v), "size"))
        form.addRow("Taille (size)", self.size)
        self.x = DoubleSpinBox(*SS.EDIT_X_RANGE, decimals=2, step=0.1)
        self.x.valueChanged.connect(lambda v: self._set("x", SS.round_value(v), "x"))
        form.addRow("Position X", self.x)
        self.y = DoubleSpinBox(*SS.EDIT_Y_RANGE, decimals=2, step=0.1)
        self.y.valueChanged.connect(lambda v: self._set("y", SS.round_value(v), "y"))
        form.addRow("Position Y", self.y)
        self.crop_enable = QCheckBox("Activer le crop (crop_enable)")
        self.crop_enable.toggled.connect(lambda v: self._set("crop_enable", v))
        form.addRow("", self.crop_enable)
        grid = QGridLayout()
        self.crops = {}
        for n, (f, lbl) in enumerate((("crop_top", "Haut"), ("crop_bottom", "Bas"),
                                      ("crop_left", "Gauche"), ("crop_right", "Droite"))):
            sp = DoubleSpinBox(0, SS.EDIT_CROP_MAX, decimals=2, step=0.1)
            sp.valueChanged.connect(lambda v, k=f: self._set(k, SS.round_value(v), k))
            self.crops[f] = sp
            grid.addWidget(QLabel(lbl), n // 2, (n % 2) * 2)
            grid.addWidget(sp, n // 2, (n % 2) * 2 + 1)
        form.addRow("Crop", grid)
        self.props.lay.addLayout(form)
        r = QHBoxLayout()
        b_reset = button("Réinitialiser", "reset",
                         tooltip="size 1, x 0, y 0, crop désactivé à 0 (source et antenne "
                                 "conservées)")
        b_reset.clicked.connect(self._reset)
        r.addWidget(b_reset)
        self.b_repair = button("Réparer les boxes", "check",
                               tooltip="Recréer exactement les boxes 1 à 4 dans l'ordre")
        self.b_repair.clicked.connect(self._repair)
        r.addWidget(self.b_repair)
        r.addStretch()
        self.props.lay.addLayout(r)
        pl.addWidget(self.props)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        self.summary.setStyleSheet("font-family: Consolas, monospace; font-size: 9pt;")
        pl.addWidget(self.summary)
        self.usage = muted("")
        pl.addWidget(self.usage)
        pl.addStretch()
        split.addWidget(pw)
        split.setStretchFactor(0, 5)
        split.setStretchFactor(1, 2)
        self.body_layout.addWidget(split, 1)

        s = controller.settings
        self.t_grid.setChecked(s.show_grid)
        self.t_snap.setChecked(True)
        idx = self.grid_step.findData(s.grid_step)
        self.grid_step.setCurrentIndex(idx if idx >= 0 else 1)

    # ------------------------------------------------------------ helpers
    def current_view_name(self) -> str | None:
        return self.view_combo.currentData()

    def current_view(self) -> View | None:
        name = self.current_view_name()
        return self.c.phase.views.get(name) if self.c.phase and name is not None else None

    def current_box(self):
        v = self.current_view()
        if v is None or v.raw_boxes is not None or self.box_index >= len(v.boxes):
            return None
        return v.boxes[self.box_index]

    # ------------------------------------------------------------ refresh
    def refresh(self) -> None:
        ph = self.c.phase
        keep = self.current_view_name()
        self.view_combo.blockSignals(True)
        self.view_combo.clear()
        for name in ph.views:
            users = sum(1 for s in ph.scenes if s.view == name)
            self.view_combo.addItem(f"{name}   ({users} scène(s))", name)
        idx = self.view_combo.findData(keep)
        self.view_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.view_combo.blockSignals(False)
        self.canvas.source_labels = {s["id"]: s.get("label", "")
                                     for s in self.c.settings.sources if isinstance(s, dict)}
        self._load_view()

    def _view_changed(self, _i: int) -> None:
        self._load_view()

    def _load_view(self) -> None:
        v = self.current_view()
        self.canvas.set_view(v)
        has = v is not None
        self.props.setEnabled(has)
        for w in (self.rate, self.easing):
            w.setEnabled(has)
        if not has:
            self.summary.setText("Aucune vue dans cette phase.")
            return
        set_value_silently(self.rate, v.transition_rate_ms
                           if isinstance(v.transition_rate_ms, int) else 0)
        self.easing.clear()
        easings = list(C.VERIFIED_EASINGS)
        for other in self.c.phase.views.values():
            e = other.transition_easing
            if isinstance(e, str) and e not in easings:
                easings.append(e)       # valeur déjà présente dans le fichier importé
        for e in easings:
            self.easing.addItem(e if e in C.VERIFIED_EASINGS else f"{e} (non vérifié)", e)
        self.easing.setCurrentIndex(max(0, self.easing.findData(v.transition_easing)))
        self.b_repair.setVisible(v.raw_boxes is not None or len(v.boxes) != 4 or
                                 [b.box for b in v.boxes] != [1, 2, 3, 4])
        self._load_box()
        users = [s.name for s in self.c.phase.scenes if s.view == self.current_view_name()]
        self.usage.setText("Utilisée par : " + (", ".join(map(str, users)) or "aucune scène"))

    def _load_box(self) -> None:
        self.box_buttons[self.box_index].setChecked(True)
        self.canvas.set_selected(self.box_index)
        b = self.current_box()
        self.props.setEnabled(b is not None)
        if b is None:
            return
        set_value_silently(self.on_air, b.on_air is True)
        self.source.blockSignals(True)
        self.source.clear()
        ids = []
        for s in self.c.settings.sources:
            if isinstance(s, dict) and s.get("id"):
                ids.append(str(s["id"]))
                self.source.addItem(f"{s['id']} — {s.get('label', '')}", str(s["id"]))
        if str(b.source) not in ids:
            self.source.addItem(str(b.source), str(b.source))
        self.source.setCurrentIndex(self.source.findData(str(b.source)))
        self.source.setEditText(str(b.source))
        self.source.blockSignals(False)

        def num(v):
            return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else 0.0
        set_value_silently(self.size, num(b.size))
        set_value_silently(self.x, num(b.x))
        set_value_silently(self.y, num(b.y))
        set_value_silently(self.crop_enable, b.crop_enable is True)
        for f, sp in self.crops.items():
            set_value_silently(sp, num(getattr(b, f)))
            sp.setEnabled(b.crop_enable is True)
        self._summary()

    def _summary(self) -> None:
        v = self.current_view()
        if v is None or v.raw_boxes is not None:
            return
        lines = ["box on_air src  size     x      y   crop"]
        for b in v.boxes:
            crop = (f"{b.crop_top}/{b.crop_bottom}/{b.crop_left}/{b.crop_right}"
                    if b.crop_enable is True else "—")
            lines.append(f"{str(b.box):>3} {'oui' if b.on_air is True else 'non':>6} "
                         f"{str(b.source):>4} {str(b.size):>5} {str(b.x):>6} {str(b.y):>6}   "
                         f"{crop}")
        self.summary.setText("<pre>" + "\n".join(lines) + "</pre>")

    # ------------------------------------------------------------ boxes
    def _select_box(self, i: int) -> None:
        self.box_index = i
        self._load_box()

    def _set(self, field: str, value, merge: str | None = None) -> None:
        b = self.current_box()
        if b is None or getattr(b, field) == value:
            return
        key = f"box-{id(b)}-{merge}" if merge else None
        self.mutate(f"Box {self.box_index + 1} : {field}",
                    lambda: setattr(b, field, value), merge_key=key)
        if field == "crop_enable":
            for sp in self.crops.values():
                sp.setEnabled(bool(value))
        self.canvas.update()
        self._summary()

    def _source_edited(self) -> None:
        text = self.source.currentText().strip()
        data = self.source.currentData()
        # « 3 — Entrée 3 » -> "3"
        value = str(data) if data is not None and text.startswith(str(data)) else \
            text.split("—")[0].strip()
        if value:
            self._set("source", value)

    def _moved(self, i: int, x, y) -> None:
        v = self.current_view()
        if v is None:
            return
        b = v.boxes[i]
        if (b.x, b.y) == (x, y):
            return

        def do():
            b.x, b.y = x, y
        self.mutate(f"Déplacer la box {i + 1}", do, merge_key=f"drag-{id(b)}")
        self.canvas.update()
        if i == self.box_index:
            set_value_silently(self.x, float(x))
            set_value_silently(self.y, float(y))
        self._summary()

    def _resized(self, i: int, size) -> None:
        v = self.current_view()
        if v is None:
            return
        b = v.boxes[i]
        if b.size == size:
            return
        self.mutate(f"Redimensionner la box {i + 1}", lambda: setattr(b, "size", size),
                    merge_key=f"resize-{id(b)}")
        self.canvas.update()
        if i == self.box_index:
            set_value_silently(self.size, float(size))
        self._summary()

    def _interaction_done(self) -> None:
        self.c.history.break_merge()

    def _reset(self) -> None:
        b = self.current_box()
        if b is None:
            return
        self.mutate(f"Réinitialiser la box {self.box_index + 1}", b.reset_transform)
        self._load_box()
        self.canvas.update()

    def _repair(self) -> None:
        v = self.current_view()
        if v and confirm(self, "Réparer les boxes",
                         "Recréer la liste des boxes 1 à 4 dans l'ordre ? Les boxes valides "
                         "sont conservées, les manquantes sont ajoutées hors antenne."):
            self.mutate("Réparer les boxes", v.ensure_four_boxes)
            self._load_view()

    # ------------------------------------------------------------ vue
    def _rate(self, value: int) -> None:
        v = self.current_view()
        if v is not None and v.transition_rate_ms != value:
            self.mutate("Durée de transition", lambda: setattr(v, "transition_rate_ms", value),
                        merge_key=f"rate-{id(v)}")

    def _easing(self, _i: int) -> None:
        v, val = self.current_view(), self.easing.currentData()
        if v is not None and val and v.transition_easing != val:
            self.mutate("Courbe de transition", lambda: setattr(v, "transition_easing", val))

    def _ask_name(self, title: str, default: str) -> str | None:
        name, ok = QInputDialog.getText(self, title, "Nom de la vue (identifiant) :",
                                        text=default)
        name = name.strip()
        if not ok or not name:
            return None
        if name in self.c.phase.views:
            self.c.message.emit("warning", f"La vue « {name} » existe déjà.")
            return None
        return name

    def _new_view(self) -> None:
        ph = self.c.phase
        name = self._ask_name("Nouvelle vue", unique_name("nouvelle_vue", ph.views))
        if not name:
            return
        self.mutate("Créer une vue", lambda: ph.views.__setitem__(name, View.default()))
        self.refresh()
        self.view_combo.setCurrentIndex(self.view_combo.findData(name))

    def _dup_view(self) -> None:
        ph, cur = self.c.phase, self.current_view_name()
        if cur is None:
            return
        name = self._ask_name("Dupliquer la vue", unique_name(f"{cur}_copie", ph.views))
        if not name:
            return
        self.mutate("Dupliquer la vue",
                    lambda: ph.views.__setitem__(name, copy.deepcopy(ph.views[cur])))
        self.refresh()
        self.view_combo.setCurrentIndex(self.view_combo.findData(name))

    def _rename_view(self) -> None:
        ph, cur = self.c.phase, self.current_view_name()
        if cur is None:
            return
        name = self._ask_name("Renommer la vue", cur)
        if not name:
            return
        n = self.mutate("Renommer la vue", lambda: ph.rename_view(cur, name))
        self.c.message.emit("info", f"Vue renommée ; {n} scène(s) mise(s) à jour.")
        self.refresh()
        self.view_combo.setCurrentIndex(self.view_combo.findData(name))

    def _del_view(self) -> None:
        ph, cur = self.c.phase, self.current_view_name()
        if cur is None:
            return
        users = [s.name for s in ph.scenes if s.view == cur]
        if len(ph.views) <= 1:
            self.c.message.emit("warning", "Une phase doit conserver au moins une vue.")
            return
        msg = f"Supprimer la vue « {cur} » ?"
        if users:
            msg += ("\n\nScènes concernées : " + ", ".join(map(str, users)) +
                    "\nElles seront basculées sur la première vue restante.")
        if not confirm(self, "Supprimer la vue", msg, "Supprimer"):
            return

        def do():
            del ph.views[cur]
            fallback = next(iter(ph.views))
            for s in ph.scenes:
                if s.view == cur:
                    s.view = fallback
        self.mutate("Supprimer la vue", do)
        self.refresh()

    # ------------------------------------------------------------ affichage
    def _grid(self, on: bool) -> None:
        self.canvas.show_grid = on
        self.c.settings.show_grid = on
        self.canvas.update()

    def _snap(self, on: bool) -> None:
        self.canvas.snap = on

    def _grid_step(self, _i: int) -> None:
        v = self.grid_step.currentData()
        if v:
            self.canvas.grid_step = float(v)
            self.c.settings.grid_step = float(v)
            self.canvas.update()

