"""Configuration de l'intervenant (intv1)."""

from __future__ import annotations

import re

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QFormLayout, QHBoxLayout, QLabel, QLineEdit, QWidget

from ...core import constants as C
from ...core.model import phase_id
from ..widgets.common import (BasePage, Card, ColorButton, SpinBox, banner, button, confirm,
                              muted, set_value_silently)

HEX = re.compile(r"^#?[0-9A-Fa-f]{6}$")


class SpeakerPage(BasePage):
    requires_phase = True

    def __init__(self, controller):
        super().__init__(controller, "Intervenant",
                         "Intervenant principal de la phase (objet « intv1 » du JSON).")
        row = QHBoxLayout()
        row.setSpacing(14)
        card = Card()
        self.title = QLabel()
        self.title.setObjectName("StreamName")
        card.lay.addWidget(self.title)
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(12)

        self.name = QLineEdit()
        self.name.setPlaceholderText("Nom affiché de l'intervenant")
        self.name.textEdited.connect(self._name)
        form.addRow("Nom (name)", self.name)

        self.function = QLineEdit()
        self.function.setPlaceholderText("Ex. Présentateur — affiché sous le nom dans l'overlay")
        self.function.textEdited.connect(self._function)
        form.addRow("Fonction (function)", self.function)

        crow = QHBoxLayout()
        self.color_btn = ColorButton()
        self.color_btn.color_changed.connect(self._color)
        self.hex = QLineEdit()
        self.hex.setMaxLength(7)
        self.hex.setFixedWidth(110)
        self.hex.setPlaceholderText("336699")
        self.hex.setToolTip("6 caractères hexadécimaux, sans « # »")
        self.hex.editingFinished.connect(self._hex)
        crow.addWidget(self.color_btn)
        crow.addWidget(self.hex)
        crow.addStretch()
        form.addRow("Couleur de fond (bgccolor)", crow)

        brow = QHBoxLayout()
        self.box = SpinBox(1, C.BOX_COUNT)
        self.box.setFixedWidth(90)
        self.box.valueChanged.connect(self._box)
        brow.addWidget(self.box)
        self.box_info = muted("")
        brow.addWidget(self.box_info, 1)
        form.addRow("Box SuperSource (box)", brow)

        self.template = QLabel()
        form.addRow("Template", self.template)
        card.lay.addLayout(form)

        act = QHBoxLayout()
        b_all = button("Appliquer à toutes les phases", "copy",
                       tooltip="Copier nom, fonction, couleur et box dans toutes les phases du stream")
        b_all.clicked.connect(self._apply_all)
        act.addWidget(b_all)
        act.addStretch()
        card.lay.addLayout(act)
        card.lay.addStretch()
        row.addWidget(card, 3)

        prev = Card()
        prev.lay.addWidget(muted("Aperçu de la couleur"))
        self.swatch = QWidget()
        self.swatch.setMinimumHeight(150)
        prev.lay.addWidget(self.swatch)
        self.swatch_lbl = QLabel()
        self.swatch_lbl.setAlignment(Qt.AlignCenter)
        prev.lay.addWidget(self.swatch_lbl)
        prev.lay.addStretch()
        row.addWidget(prev, 2)
        self.body_layout.addLayout(row)
        self.body_layout.addWidget(banner(
            "V1 : un seul intervenant. Le modèle de données accepte déjà <b>intv2</b>, "
            "<b>intv3</b>… (ils sont conservés à l'import/export) pour une évolution future.",
            "info"))
        self.extra_lbl = muted("")
        self.body_layout.addWidget(self.extra_lbl)
        self.body_layout.addStretch()

    # ----------------------------------------------------------------------
    def refresh(self) -> None:
        ph = self.c.phase
        sp = ph.primary_speaker
        self.title.setText(f"Phase {phase_id(self.c.phase_index)} — intv1")
        if self.name.text() != str(sp.name):
            self.name.setText(str(sp.name))
        if self.function.text() != str(sp.function):
            self.function.setText(str(sp.function))
        self.hex.setText(str(sp.bgccolor))
        self.color_btn.set_hex(str(sp.bgccolor))
        set_value_silently(self.box, sp.box if isinstance(sp.box, int) else 1)
        self.template.setText(str(ph.template))
        self._preview()
        others = [k for k in ph.speakers if k != "intv1"]
        self.extra_lbl.setText(f"Autres intervenants présents dans le JSON (conservés, non "
                               f"éditables en V1) : {', '.join(others)}" if others else "")

    def _preview(self) -> None:
        sp = self.c.phase.primary_speaker
        val = str(sp.bgccolor)
        c = QColor("#" + val) if HEX.match(val) else None
        if c is None:
            self.swatch.setStyleSheet("background: transparent; border: 2px dashed #e5484d;"
                                      " border-radius: 12px;")
            self.swatch_lbl.setText("Couleur invalide")
        else:
            self.swatch.setStyleSheet(f"background: {c.name()}; border-radius: 12px;")
            self.swatch_lbl.setText(f"<b>{sp.name or 'Intervenant'}</b> · bgccolor = "
                                    f"\"{val}\"")
        boxes_on = []
        for vname, v in self.c.phase.views.items():
            if isinstance(sp.box, int) and 1 <= sp.box <= len(v.boxes):
                state = "à l'antenne" if v.boxes[sp.box - 1].on_air is True else "hors antenne"
                boxes_on.append(f"{vname} : {state}")
        self.box_info.setText(" · ".join(boxes_on))

    def _name(self, text: str) -> None:
        sp = self.c.phase.primary_speaker
        self.mutate("Nom de l'intervenant", lambda: setattr(sp, "name", text),
                    merge_key=f"speaker-name-{id(sp)}")
        self._preview()

    def _function(self, text: str) -> None:
        sp = self.c.phase.primary_speaker
        self.mutate("Fonction de l'intervenant", lambda: setattr(sp, "function", text),
                    merge_key=f"speaker-function-{id(sp)}")

    def _set_color(self, value: str) -> None:
        sp = self.c.phase.primary_speaker
        value = value.lstrip("#").upper()
        if value == sp.bgccolor:
            return
        self.mutate("Couleur de l'intervenant", lambda: setattr(sp, "bgccolor", value))
        self.hex.setText(value)
        self.color_btn.set_hex(value)
        self._preview()

    def _color(self, value: str) -> None:
        self._set_color(value)

    def _hex(self) -> None:
        text = self.hex.text().strip()
        if HEX.match(text):
            self._set_color(text)
        else:
            self.c.message.emit("warning", "Couleur invalide : saisissez 6 caractères "
                                           "hexadécimaux (ex. 336699).")
            self.hex.setText(str(self.c.phase.primary_speaker.bgccolor))

    def _box(self, value: int) -> None:
        sp = self.c.phase.primary_speaker
        self.mutate("Box de l'intervenant", lambda: setattr(sp, "box", value))
        self._preview()

    def _apply_all(self) -> None:
        p, src = self.c.project, self.c.phase.primary_speaker
        if not confirm(self, "Appliquer à toutes les phases",
                       f"Copier « {src.name} », la couleur {src.bgccolor} et la box {src.box} "
                       f"dans les {len(p.phases)} phases ?"):
            return

        def do():
            for ph in p.phases:
                sp = ph.primary_speaker
                sp.name, sp.function, sp.bgccolor, sp.box = src.name, src.function, src.bgccolor, src.box
        self.mutate("Intervenant appliqué à toutes les phases", do)
        self.c.message.emit("success", "Intervenant appliqué à toutes les phases.")
