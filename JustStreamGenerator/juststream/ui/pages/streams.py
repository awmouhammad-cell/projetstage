"""Gestion du stream : nom, enregistrement, duplication, import, export."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QFormLayout, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem)

from ...core import constants as C
from ...core.model import phase_filename, phase_id
from ...core.paths import is_safe_name, media_unc_path, sanitize_name
from ...core.project_store import list_workspace
from .. import icons
from ..widgets.common import BasePage, Card, button, muted


class StreamsPage(BasePage):
    requires_project = False

    def __init__(self, controller):
        super().__init__(controller, "Streams",
                         "Créer, ouvrir, dupliquer, importer et exporter vos streams.")
        actions = Card()
        at = QLabel("Actions")
        at.setStyleSheet("font-weight: 600;")
        actions.lay.addWidget(at)
        grid = QGridLayout()
        grid.setSpacing(10)
        defs = [
            ("Nouveau stream", "plus", "action:new", True, "Ctrl+N"),
            ("Ouvrir un stream", "folder", "action:open", False, "Ctrl+O — projet local"),
            ("Importer un dossier existant", "import", "action:import_folder", False,
             "Importer un dossier de stream (ex. copié depuis le partage)"),
            ("Importer un JSON de phase", "code", "action:import_json", False,
             "Créer un stream à partir d'un fichier phase_*.json"),
            ("Dupliquer le stream", "copy", "action:duplicate", False, ""),
            ("Enregistrer", "save", "action:save", False, "Ctrl+S — enregistrement local"),
            ("Enregistrer sous…", "save", "action:save_as", False, ""),
            ("Exporter vers le partage", "export", "action:export", True, "Ctrl+E"),
        ]
        self.project_buttons = []
        for i, (text, ic, act, accent, tip) in enumerate(defs):
            b = button(text, ic, accent=accent, tooltip=tip)
            b.clicked.connect(lambda _=False, a=act: self.c.navigate.emit(a))
            grid.addWidget(b, i // 4, i % 4)
            if act in ("action:duplicate", "action:save", "action:save_as", "action:export"):
                self.project_buttons.append(b)
        actions.lay.addLayout(grid)
        self.body_layout.addWidget(actions)

        # --- propriétés du stream courant
        self.props = Card()
        pt = QLabel("Stream courant")
        pt.setStyleSheet("font-weight: 600;")
        self.props.lay.addWidget(pt)
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)
        form.setHorizontalSpacing(14)
        name_row = QHBoxLayout()
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("ex. stream1")
        self.name_edit.setToolTip("Lettres, chiffres, « _ » et « - » uniquement "
                                  "(contrainte de l'action API « phase »).")
        self.name_edit.editingFinished.connect(self._rename)
        self.name_edit.textChanged.connect(self._check_name)
        b_fix = button("Corriger", "edit", tooltip="Remplacer les caractères non autorisés")
        b_fix.clicked.connect(lambda: self.name_edit.setText(sanitize_name(self.name_edit.text())))
        name_row.addWidget(self.name_edit, 1)
        name_row.addWidget(b_fix)
        form.addRow("Nom du stream", name_row)
        self.name_hint = muted("")
        form.addRow("", self.name_hint)
        self.local_lbl = QLabel()
        self.local_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.local_lbl.setWordWrap(True)
        form.addRow("Dossier local", self.local_lbl)
        self.export_lbl = QLabel()
        self.export_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.export_lbl.setWordWrap(True)
        form.addRow("Destination d'export", self.export_lbl)
        self.example_lbl = QLabel()
        self.example_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.example_lbl.setWordWrap(True)
        form.addRow("Chemin UNC d'un média", self.example_lbl)
        self.props.lay.addLayout(form)
        self.tree_lbl = QLabel()
        self.tree_lbl.setStyleSheet("font-family: Consolas, monospace; color: #b9c2d0;")
        self.tree_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.props.lay.addWidget(muted("Arborescence générée (compatible getPhases() : "
                                       "fichiers phase_*.json) :"))
        self.props.lay.addWidget(self.tree_lbl)
        self.body_layout.addWidget(self.props)

        # --- projets locaux
        ws = Card()
        wh = QHBoxLayout()
        wt = QLabel("Projets de l'espace de travail")
        wt.setStyleSheet("font-weight: 600;")
        wh.addWidget(wt)
        wh.addStretch()
        self.ws_lbl = muted("", wrap=False)
        wh.addWidget(self.ws_lbl)
        ws.lay.addLayout(wh)
        self.ws_list = QListWidget()
        self.ws_list.setMinimumHeight(150)
        self.ws_list.itemDoubleClicked.connect(
            lambda it: it.data(Qt.UserRole) and self.c.navigate.emit(f"open:{it.data(Qt.UserRole)}"))
        ws.lay.addWidget(self.ws_list)
        self.body_layout.addWidget(ws)
        self.body_layout.addStretch()

    # ----------------------------------------------------------------------
    def refresh(self) -> None:
        p = self.c.project
        for b in self.project_buttons:
            b.setEnabled(p is not None)
        self.props.setVisible(p is not None)
        s = self.c.settings
        if p:
            self.name_edit.blockSignals(True)
            self.name_edit.setText(p.name)
            self.name_edit.blockSignals(False)
            self._check_name(p.name)
            self.local_lbl.setText(p.local_dir or "Non enregistré (Ctrl+S pour enregistrer "
                                                  f"dans {s.workspace_dir})")
            self.export_lbl.setText(f"{s.export_root()}\\{p.name}")
            self.example_lbl.setText(media_unc_path(s.host, s.share_name, p.name, "fichier.pdf"))
            lines = [f"{p.name}/", f"    {C.MEDIAS_DIRNAME}/   ({len(p.all_media_files())} "
                                   "fichier(s))", f"    {C.PHASES_DIRNAME}/"]
            for i in range(len(p.phases)):
                lines += [f"        {phase_id(i)}/", f"            {phase_filename(i)}"]
            if p.prompteurs:
                lines.append(f"    {s.prompteur_dirname}/   ({len(p.prompteurs)} fichier(s))")
            self.tree_lbl.setText("\n".join(lines))
        self.ws_lbl.setText(s.workspace_dir)
        self.ws_list.clear()
        for d in list_workspace(s.workspace_dir):
            it = QListWidgetItem(icons.icon("folder"), d.name)
            it.setData(Qt.UserRole, str(d))
            it.setToolTip(str(d))
            self.ws_list.addItem(it)
        if self.ws_list.count() == 0:
            self.ws_list.addItem("Aucun projet enregistré pour l'instant")

    def _check_name(self, text: str) -> None:
        ok = is_safe_name(text)
        self.name_edit.setProperty("invalid", not ok)
        self.name_edit.style().unpolish(self.name_edit)
        self.name_edit.style().polish(self.name_edit)
        self.name_hint.setText("" if ok else
                               f"Nom non compatible. Suggestion : {sanitize_name(text)}")

    def _rename(self) -> None:
        p = self.c.project
        new = self.name_edit.text().strip()
        if not p or new == p.name or not new:
            return
        if not is_safe_name(new):
            self.c.message.emit("warning", "Nom invalide : utilisez lettres, chiffres, _ et -.")
            return
        from ...core.project_store import refresh_media_paths

        def do():
            p.name = new
            refresh_media_paths(p, self.c.settings)
        self.mutate("Renommer le stream", do)
        self.c.message.emit("info", f"Stream renommé en « {new} ». Les chemins des médias ont "
                                    "été mis à jour.")
        self.refresh()

