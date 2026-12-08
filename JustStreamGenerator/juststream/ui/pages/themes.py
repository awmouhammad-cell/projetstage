"""Gestion des noms de thèmes (tableau « themes »)."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QInputDialog, QListWidget, QListWidgetItem

from .. import icons
from ..widgets.common import BasePage, Card, banner, button, confirm, muted, tool_button


class ThemesPage(BasePage):
    requires_phase = True

    def __init__(self, controller):
        super().__init__(controller, "Thèmes",
                         "Liste des noms de thèmes disponibles pour les scènes de la phase.")
        card = Card()
        row = QHBoxLayout()
        b_add = button("Ajouter", "plus", accent=True)
        b_add.clicked.connect(self._add)
        self.b_ren = button("Renommer", "edit")
        self.b_ren.clicked.connect(self._rename)
        self.b_del = button("Supprimer", "trash", danger=True)
        self.b_del.clicked.connect(self._delete)
        b_up = tool_button("up", "Monter")
        b_up.clicked.connect(lambda: self._move(-1))
        b_down = tool_button("down", "Descendre")
        b_down.clicked.connect(lambda: self._move(1))
        for w in (b_add, self.b_ren, self.b_del):
            row.addWidget(w)
        row.addStretch()
        row.addWidget(b_up)
        row.addWidget(b_down)
        card.lay.addLayout(row)
        self.list = QListWidget()
        self.list.setMinimumHeight(220)
        self.list.itemDoubleClicked.connect(lambda _i: self._rename())
        card.lay.addWidget(self.list)
        r2 = QHBoxLayout()
        b_all = button("Appliquer cette liste à toutes les phases", "copy")
        b_all.clicked.connect(self._apply_all)
        r2.addWidget(b_all)
        r2.addStretch()
        card.lay.addLayout(r2)
        self.body_layout.addWidget(card)
        self.body_layout.addWidget(banner(
            "Seuls les <b>noms</b> des thèmes sont gérés (tableau <b>themes</b>, ex. red, "
            "blue). Aucune propriété supplémentaire n'est ajoutée au JSON tant que sa "
            "compatibilité avec la régie n'est pas vérifiée.", "info"))
        self.usage = muted("")
        self.body_layout.addWidget(self.usage)
        self.body_layout.addStretch()

    def current(self) -> str | None:
        it = self.list.currentItem()
        return it.data(Qt.UserRole) if it else None

    def refresh(self) -> None:
        ph = self.c.phase
        keep = self.current()
        self.list.clear()
        for t in ph.theme_names():
            n = sum(1 for s in ph.scenes if s.theme == t)
            it = QListWidgetItem(icons.icon("themes"), f"{t}     ·  {n} scène(s)")
            it.setData(Qt.UserRole, t)
            self.list.addItem(it)
            if t == keep:
                self.list.setCurrentItem(it)
        if self.list.currentRow() < 0 and self.list.count():
            self.list.setCurrentRow(0)
        self.usage.setText(f"{len(ph.theme_names())} thème(s) dans cette phase.")

    def _ask(self, title: str, default: str = "") -> str | None:
        name, ok = QInputDialog.getText(self, title, "Nom du thème :", text=default)
        name = name.strip()
        if not ok or not name:
            return None
        if name in self.c.phase.theme_names():
            self.c.message.emit("warning", f"Le thème « {name} » existe déjà.")
            return None
        return name

    def _add(self) -> None:
        name = self._ask("Nouveau thème")
        if name:
            ph = self.c.phase
            self.mutate("Ajouter un thème", lambda: ph.themes.append(name))
            self.refresh()

    def _rename(self) -> None:
        old = self.current()
        if not old:
            return
        new = self._ask("Renommer le thème", old)
        if new:
            ph = self.c.phase
            n = self.mutate("Renommer le thème", lambda: ph.rename_theme(old, new))
            self.c.message.emit("info", f"Thème renommé ; {n} scène(s) mise(s) à jour.")
            self.refresh()

    def _delete(self) -> None:
        t, ph = self.current(), self.c.phase
        if not t:
            return
        users = [s.name for s in ph.scenes if s.theme == t]
        if len(ph.theme_names()) <= 1:
            self.c.message.emit("warning", "Une phase doit conserver au moins un thème.")
            return
        msg = f"Supprimer le thème « {t} » ?"
        if users:
            msg += ("\n\nScènes concernées : " + ", ".join(map(str, users)) +
                    "\nElles passeront au premier thème restant.")
        if not confirm(self, "Supprimer le thème", msg, "Supprimer"):
            return

        def do():
            ph.themes.remove(t)
            fallback = ph.theme_names()[0]
            for s in ph.scenes:
                if s.theme == t:
                    s.theme = fallback
        self.mutate("Supprimer le thème", do)
        self.refresh()

    def _move(self, d: int) -> None:
        t, ph = self.current(), self.c.phase
        if t is None:
            return
        i = ph.themes.index(t)
        j = i + d
        if 0 <= j < len(ph.themes):
            def do():
                ph.themes[i], ph.themes[j] = ph.themes[j], ph.themes[i]
            self.mutate("Réorganiser les thèmes", do)
            self.refresh()

    def _apply_all(self) -> None:
        p, src = self.c.project, list(self.c.phase.themes)
        if not confirm(self, "Appliquer à toutes les phases",
                       f"Remplacer la liste des thèmes de toutes les phases par : "
                       f"{', '.join(map(str, src))} ?\n\nLes scènes utilisant un thème absent "
                       "seront signalées par la validation."):
            return

        def do():
            for ph in p.phases:
                ph.themes = list(src)
        self.mutate("Thèmes appliqués à toutes les phases", do)
        self.c.message.emit("success", "Liste des thèmes appliquée à toutes les phases.")

