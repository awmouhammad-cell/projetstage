"""Éditeur des textes du prompteur."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QComboBox, QFileDialog, QHBoxLayout, QInputDialog, QLabel,
                               QListWidget, QListWidgetItem, QPlainTextEdit, QSplitter,
                               QVBoxLayout, QWidget)

from ...core import jsonio
from ...core.model import phase_id
from ...core.paths import sanitize_file_name, unique_name
from ...core.project_store import read_text_file
from .. import icons
from ..widgets.common import BasePage, Card, banner, button, confirm, error, muted


def _txt_name(text: str) -> str:
    name = sanitize_file_name(text.strip() or "texte")
    return name if name.lower().endswith(".txt") else name.rsplit(".", 1)[0] + ".txt"


class PrompteurPage(BasePage):
    def __init__(self, controller):
        super().__init__(controller, "Prompteur",
                         "Préparez les textes (.txt) et associez-les aux scènes. Le prompteur "
                         "n'est pas piloté par le logiciel.", scroll=False)
        split = QSplitter(Qt.Horizontal)
        left = Card()
        row = QHBoxLayout()
        b_new = button("Nouveau", "plus", accent=True)
        b_new.clicked.connect(self._new)
        b_imp = button("Importer TXT…", "import")
        b_imp.clicked.connect(self._import)
        row.addWidget(b_new)
        row.addWidget(b_imp)
        left.lay.addLayout(row)
        self.list = QListWidget()
        self.list.currentRowChanged.connect(self._select)
        left.lay.addWidget(self.list, 1)
        row2 = QHBoxLayout()
        self.b_ren = button("Renommer", "edit")
        self.b_ren.clicked.connect(self._rename)
        self.b_del = button("Supprimer", "trash", danger=True)
        self.b_del.clicked.connect(self._delete)
        row2.addWidget(self.b_ren)
        row2.addWidget(self.b_del)
        left.lay.addLayout(row2)
        split.addWidget(left)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(8, 0, 0, 0)
        self.title = QLabel()
        self.title.setObjectName("StreamName")
        rl.addWidget(self.title)
        self.editor = QPlainTextEdit()
        f = QFont()
        f.setPointSize(14)
        self.editor.setFont(f)
        self.editor.setPlaceholderText("Rédigez ici le texte du prompteur…")
        self.editor.textChanged.connect(self._text_changed)
        rl.addWidget(self.editor, 1)
        self.stats = muted("", wrap=False)
        rl.addWidget(self.stats)
        act = QHBoxLayout()
        self.b_save = button("Enregistrer dans le projet", "save", accent=True)
        self.b_save.clicked.connect(self._commit)
        self.b_export = button("Exporter en fichier…", "export")
        self.b_export.clicked.connect(self._export)
        act.addWidget(self.b_save)
        act.addWidget(self.b_export)
        act.addStretch()
        rl.addLayout(act)

        assoc = Card()
        assoc.lay.addWidget(QLabel("Associer à une scène de la phase courante"))
        ar = QHBoxLayout()
        self.scene_combo = QComboBox()
        ar.addWidget(self.scene_combo, 1)
        self.b_assoc = button("Associer", "link")
        self.b_assoc.clicked.connect(self._associate)
        self.b_unassoc = button("Retirer le prompteur", "x",
                                tooltip="La scène n'aura plus de prompteur")
        self.b_unassoc.clicked.connect(self._unassociate)
        ar.addWidget(self.b_assoc)
        ar.addWidget(self.b_unassoc)
        assoc.lay.addLayout(ar)
        self.usage = muted("")
        assoc.lay.addWidget(self.usage)
        rl.addWidget(assoc)
        split.addWidget(right)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 3)
        self.body_layout.addWidget(split, 1)
        self.dest = banner("", "info")
        self.body_layout.addWidget(self.dest)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(600)
        self._timer.timeout.connect(self._commit)
        self._editing: str | None = None

    # ----------------------------------------------------------------------
    def current_name(self) -> str | None:
        it = self.list.currentItem()
        return it.data(Qt.UserRole) if it else None

    def refresh(self) -> None:
        p = self.c.project
        keep = self.current_name()
        self.list.blockSignals(True)
        self.list.clear()
        for name in sorted(p.prompteurs):
            it = QListWidgetItem(icons.icon("prompteur"), name)
            it.setData(Qt.UserRole, name)
            self.list.addItem(it)
        self.list.blockSignals(False)
        names = sorted(p.prompteurs)
        if names:
            self.list.setCurrentRow(names.index(keep) if keep in names else 0)
        self._select(self.list.currentRow())
        self.scene_combo.clear()
        if self.c.phase:
            for i, s in enumerate(self.c.phase.scenes):
                self.scene_combo.addItem(f"{s.name}   (prompteur : {s.prompteur or 'aucun'})", i)
        self.dest.setText(f"Les fichiers sont exportés dans <b>{p.name}/"
                          f"{self.c.settings.prompteur_dirname}/</b>. La scène référence "
                          "uniquement le nom du fichier (ex. « test.txt »), comme dans "
                          "phase_1.json. L'emplacement exact attendu par la régie n'est pas "
                          "défini dans le code PHP fourni : modifiable dans les Paramètres.")

    def _select(self, _row: int) -> None:
        if self._timer.isActive():
            self._commit()          # enregistre la frappe en cours sur l'ancien fichier
        name = self.current_name()
        self._editing = name
        has = name is not None
        for w in (self.editor, self.b_ren, self.b_del, self.b_save, self.b_export,
                  self.b_assoc):
            w.setEnabled(has)
        self.editor.blockSignals(True)
        self.editor.setPlainText(self.c.project.prompteurs.get(name, "") if has else "")
        self.editor.blockSignals(False)
        self.title.setText(name or "Aucun fichier de prompteur")
        self._stats()
        users = []
        for i, ph in enumerate(self.c.project.phases):
            users += [f"{phase_id(i)} › {s.name}" for s in ph.scenes if s.prompteur == name]
        self.usage.setText("Utilisé par : " + (", ".join(users) or "aucune scène") if has
                           else "")

    def _stats(self) -> None:
        t = self.editor.toPlainText()
        words = len(t.split())
        self.stats.setText(f"{len(t)} caractères · {words} mots · ≈ {words / 150:.1f} min "
                           "de lecture (150 mots/min)")

    def _text_changed(self) -> None:
        self._stats()
        self._timer.start()

    def _commit(self) -> None:
        self._timer.stop()
        name, p = self._editing, self.c.project
        if not name or not p or name not in p.prompteurs:
            return
        text = self.editor.toPlainText()
        if p.prompteurs.get(name) != text:
            self.mutate("Texte du prompteur", lambda: p.prompteurs.__setitem__(name, text),
                        merge_key=f"prompt-{name}")

    def _new(self) -> None:
        p = self.c.project
        name, ok = QInputDialog.getText(self, "Nouveau texte", "Nom du fichier :",
                                        text=unique_name("texte", [n[:-4] for n in
                                                                   p.prompteurs]) + ".txt")
        if not ok:
            return
        fname = _txt_name(name)
        if fname in p.prompteurs:
            self.c.message.emit("warning", f"« {fname} » existe déjà.")
            return
        self.mutate("Nouveau texte de prompteur", lambda: p.prompteurs.__setitem__(fname, ""))
        self.refresh()
        self._goto(fname)
        self.editor.setFocus()

    def _goto(self, fname: str) -> None:
        for r in range(self.list.count()):
            if self.list.item(r).data(Qt.UserRole) == fname:
                self.list.setCurrentRow(r)

    def _import(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(self, "Importer des fichiers texte", "",
                                                "Texte (*.txt)")
        p = self.c.project
        if not files:
            return
        loaded = {}
        for f in files:
            fname = _txt_name(Path(f).name)
            if fname in p.prompteurs and not confirm(self, "Fichier existant",
                                                     f"Remplacer « {fname} » ?", "Remplacer"):
                continue
            loaded[fname] = read_text_file(Path(f))
        if loaded:
            self.mutate("Importer des textes", lambda: p.prompteurs.update(loaded))
            self.refresh()
            self._goto(next(iter(loaded)))

    def _rename(self) -> None:
        old, p = self.current_name(), self.c.project
        if not old:
            return
        name, ok = QInputDialog.getText(self, "Renommer", "Nouveau nom :", text=old)
        if not ok:
            return
        new = _txt_name(name)
        if new == old:
            return
        if new in p.prompteurs:
            self.c.message.emit("warning", f"« {new} » existe déjà.")
            return

        def do():
            p.prompteurs[new] = p.prompteurs.pop(old)
            for ph in p.phases:
                for s in ph.scenes:
                    if s.prompteur == old:
                        s.prompteur = new
        self.mutate("Renommer le texte", do)
        self.refresh()
        self._goto(new)

    def _delete(self) -> None:
        name, p = self.current_name(), self.c.project
        if not name or not confirm(self, "Supprimer", f"Supprimer « {name} » du projet ?\n"
                                   "Les scènes qui l'utilisent n'auront plus de prompteur.",
                                   "Supprimer"):
            return

        def do():
            p.prompteurs.pop(name, None)
            for ph in p.phases:
                for s in ph.scenes:
                    if s.prompteur == name:
                        s.prompteur = ""
        self.mutate("Supprimer le texte", do)
        self.refresh()

    def _export(self) -> None:
        name = self.current_name()
        if not name:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Exporter le texte", name, "Texte (*.txt)")
        if path:
            try:
                jsonio.write_text_atomic(path, self.editor.toPlainText())
                self.c.message.emit("success", f"Texte enregistré : {path}")
            except OSError as exc:
                error(self, "Export impossible", str(exc))

    def _associate(self) -> None:
        name, ph = self.current_name(), self.c.phase
        i = self.scene_combo.currentData()
        if name is None or ph is None or i is None:
            return
        self._commit()
        s = ph.scenes[i]
        self.mutate("Associer le prompteur", lambda: setattr(s, "prompteur", name))
        self.refresh()
        self.c.message.emit("success", f"« {name} » associé à la scène « {s.name} ».")

    def _unassociate(self) -> None:
        ph, i = self.c.phase, self.scene_combo.currentData()
        if ph is None or i is None:
            return
        s = ph.scenes[i]
        self.mutate("Retirer le prompteur", lambda: setattr(s, "prompteur", ""))
        self.refresh()
