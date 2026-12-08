"""Gestion des phases (p01, p02...)."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QFormLayout, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem)

from ...core import constants as C
from ...core.model import phase_filename, phase_id
from ...core.project_store import new_phase
from .. import icons
from ..widgets.common import BasePage, Card, banner, button, confirm, muted, tool_button


class PhasesPage(BasePage):
    def __init__(self, controller):
        super().__init__(controller, "Phases",
                         "Un stream contient plusieurs phases. Chacune génère "
                         "phases/pXX/phase_N.json.", scroll=False)
        row = QHBoxLayout()
        row.setSpacing(14)

        left = Card()
        tools = QHBoxLayout()
        self.b_add = button("Ajouter", "plus", accent=True,
                            tooltip="Nouvelle phase basée sur le fichier de référence")
        self.b_add.clicked.connect(self._add)
        self.b_dup = button("Dupliquer", "copy")
        self.b_dup.clicked.connect(self._duplicate)
        self.b_del = button("Supprimer", "trash", danger=True)
        self.b_del.clicked.connect(self._delete)
        self.b_up = tool_button("up", "Monter")
        self.b_up.clicked.connect(lambda: self._move(-1))
        self.b_down = tool_button("down", "Descendre")
        self.b_down.clicked.connect(lambda: self._move(1))
        for w in (self.b_add, self.b_dup, self.b_del):
            tools.addWidget(w)
        tools.addStretch()
        tools.addWidget(self.b_up)
        tools.addWidget(self.b_down)
        left.lay.addLayout(tools)
        self.list = QListWidget()
        self.list.setDragDropMode(QAbstractItemView.InternalMove)
        self.list.model().rowsMoved.connect(self._rows_moved)
        self.list.currentRowChanged.connect(self._select)
        self.list.itemDoubleClicked.connect(lambda _i: self.c.navigate.emit("scenes"))
        left.lay.addWidget(self.list, 1)
        left.lay.addWidget(muted("Glissez-déposez pour réorganiser. Les identifiants p01, p02… "
                                 "suivent toujours l'ordre affiché (tri naturel)."))
        row.addWidget(left, 1)

        right = Card()
        self.detail_title = QLabel()
        self.detail_title.setObjectName("StreamName")
        right.lay.addWidget(self.detail_title)
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)
        self.path_lbl = QLabel()
        self.path_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        form.addRow("Fichier", self.path_lbl)
        self.template_edit = QLineEdit()
        self.template_edit.setToolTip(f"Valeur par défaut : {C.DEFAULT_TEMPLATE}")
        self.template_edit.editingFinished.connect(self._template)
        form.addRow("Template", self.template_edit)
        self.stats = QLabel()
        self.stats.setWordWrap(True)
        form.addRow("Contenu", self.stats)
        right.lay.addLayout(form)
        nav = QGridLayout()
        nav.setSpacing(8)
        for n, (text, ic, page) in enumerate( (("Intervenant", "user", "speaker"), ("Médias", "media", "medias"),
                               ("Scènes", "scenes", "scenes"),
                               ("SuperSource", "supersource", "supersource"))):
            b = button(text, ic)
            b.clicked.connect(lambda _=False, p=page: self.c.navigate.emit(p))
            nav.addWidget(b, n // 2, n % 2)
        right.lay.addLayout(nav)
        right.lay.addWidget(banner(
            "Réorganiser ou supprimer des phases renumérote les dossiers. À l'export, une phase "
            "retirée voit son JSON sauvegardé puis retiré du partage (son dossier et "
            "<b>state_view.json</b> restent intacts). Le fichier <b>state.json</b> du stream "
            "n'est jamais modifié : la régie peut pointer sur un autre numéro de phase."))
        right.lay.addStretch()
        row.addWidget(right, 1)
        self.body_layout.addLayout(row, 1)

    # ----------------------------------------------------------------------
    def refresh(self) -> None:
        p = self.c.project
        self.list.blockSignals(True)
        self.list.clear()
        for i, ph in enumerate(p.phases):
            name = ph.primary_speaker.name if "intv1" in ph.speakers else ""
            it = QListWidgetItem(icons.icon("phases"),
                                 f"{phase_id(i)}   ·   {len(ph.scenes)} scène(s), "
                                 f"{len(ph.media)} média(s), {len(ph.views)} vue(s)"
                                 + (f"   ·   {name}" if name else ""))
            it.setData(Qt.UserRole, i)
            self.list.addItem(it)
        self.list.setCurrentRow(self.c.phase_index)
        self.list.blockSignals(False)
        self._detail()

    def _detail(self) -> None:
        p, ph, i = self.c.project, self.c.phase, self.c.phase_index
        has = ph is not None
        for w in (self.b_dup, self.b_del, self.b_up, self.b_down, self.template_edit):
            w.setEnabled(has)
        if not has:
            self.detail_title.setText("Aucune phase")
            return
        self.detail_title.setText(f"Phase {phase_id(i)}")
        self.path_lbl.setText(f"{p.name}/phases/{phase_id(i)}/{phase_filename(i)}")
        self.template_edit.setText(str(ph.template))
        self.stats.setText(
            f"Intervenant : {ph.primary_speaker.name or '—'}<br>"
            f"Médias : {', '.join(ph.media_names()) or 'aucun'}<br>"
            f"Scènes : {', '.join(str(s.name) for s in ph.scenes) or 'aucune'}<br>"
            f"Vues : {', '.join(ph.views) or 'aucune'}<br>"
            f"Thèmes : {', '.join(ph.theme_names()) or 'aucun'}")
        self.b_up.setEnabled(i > 0)
        self.b_down.setEnabled(i < len(p.phases) - 1)
        self.b_del.setEnabled(len(p.phases) > 1)

    def _select(self, row: int) -> None:
        if row >= 0:
            self.c.select_phase(row)
            self._detail()

    def _add(self) -> None:
        p = self.c.project

        def do():
            p.phases.append(new_phase())
        self.mutate("Ajouter une phase", do)
        self.c.select_phase(len(p.phases) - 1)
        self.refresh()
        self.c.message.emit("success", f"Phase {phase_id(len(p.phases) - 1)} ajoutée.")

    def _duplicate(self) -> None:
        p, i = self.c.project, self.c.phase_index
        self.mutate("Dupliquer la phase", lambda: p.phases.insert(i + 1, p.phases[i].clone()))
        self.c.select_phase(i + 1)
        self.refresh()

    def _delete(self) -> None:
        p, i = self.c.project, self.c.phase_index
        if len(p.phases) <= 1:
            return
        if not confirm(self, "Supprimer la phase",
                       f"Supprimer la phase {phase_id(i)} et tout son contenu (scènes, vues, "
                       "références de médias) ?\n\nLes phases suivantes seront renumérotées. "
                       "Vous pourrez annuler avec Ctrl+Z.", "Supprimer"):
            return
        self.mutate("Supprimer la phase", lambda: p.phases.pop(i))
        self.c.phase_index = min(i, len(p.phases) - 1)
        self.c.phase_selected.emit(self.c.phase_index)
        self.refresh()

    def _move(self, delta: int) -> None:
        p, i = self.c.project, self.c.phase_index
        j = i + delta
        if not 0 <= j < len(p.phases):
            return

        def do():
            p.phases[i], p.phases[j] = p.phases[j], p.phases[i]
        self.mutate("Réorganiser les phases", do)
        self.c.select_phase(j)
        self.refresh()

    def _rows_moved(self, *_args) -> None:
        p = self.c.project
        order = [self.list.item(r).data(Qt.UserRole) for r in range(self.list.count())]
        if order == list(range(len(p.phases))):
            return
        selected_old = self.c.phase_index

        def do():
            p.phases[:] = [p.phases[k] for k in order]
        self.mutate("Réorganiser les phases", do)
        self.c.phase_index = order.index(selected_old)
        self.c.phase_selected.emit(self.c.phase_index)
        self.refresh()

    def _template(self) -> None:
        ph = self.c.phase
        val = self.template_edit.text().strip() or C.DEFAULT_TEMPLATE
        if ph and val != ph.template:
            self.mutate("Modifier le template", lambda: setattr(ph, "template", val))

