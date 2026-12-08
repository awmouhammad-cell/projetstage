"""Gestionnaire de médias d'une phase."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QFileDialog, QFormLayout, QFrame, QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QSplitter, QVBoxLayout, QWidget)

from ...core import constants as C
from ...core.paths import media_kind, media_unc_path
from ...core.project_store import add_media_file
from .. import icons, theme
from ..widgets.common import (BasePage, Card, DoubleSpinBox, SpinBox, banner, button, confirm,
                              error, muted, set_value_silently)
from ..widgets.media_preview import MediaPreview

KIND_ICONS = {"image": "media", "video": "video", "pdf": "pdf", "text": "prompteur",
              "office": "file", "unknown": "file"}
FILTER = "Médias autorisés (" + " ".join(f"*.{e}" for e in C.ALLOWED_MEDIA_EXTENSIONS) + ")"


class DropZone(QFrame):
    files_dropped = Signal(list)

    def __init__(self):
        super().__init__()
        self.setObjectName("DropZone")
        self.setAcceptDrops(True)
        self.setMinimumHeight(70)
        lay = QHBoxLayout(self)
        ic = QLabel()
        ic.setPixmap(icons.pixmap("import", 26, theme.MUTED))
        lay.addStretch()
        lay.addWidget(ic)
        lay.addWidget(muted("Glissez-déposez vos fichiers ici", wrap=False))
        lay.addStretch()

    def _active(self, on: bool) -> None:
        self.setProperty("active", on)
        self.style().unpolish(self)
        self.style().polish(self)

    def dragEnterEvent(self, e):  # noqa: N802
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
            self._active(True)

    def dragLeaveEvent(self, _e):  # noqa: N802
        self._active(False)

    def dropEvent(self, e):  # noqa: N802
        self._active(False)
        files = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if files:
            self.files_dropped.emit(files)


class MediasPage(BasePage):
    requires_phase = True

    def __init__(self, controller):
        super().__init__(controller, "Médias",
                         "Fichiers affichés pendant la phase. Ils sont copiés dans medias/ "
                         "lors de l'export.", scroll=False)
        self.setAcceptDrops(True)
        b_imp = button("Importer…", "import", accent=True)
        b_imp.clicked.connect(self._import_dialog)
        self.header_actions.addWidget(b_imp)

        split = QSplitter(Qt.Horizontal)
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 8, 0)
        self.list = QListWidget()
        self.list.currentRowChanged.connect(self._select)
        ll.addWidget(self.list, 1)
        self.drop = DropZone()
        self.drop.files_dropped.connect(self.add_files)
        ll.addWidget(self.drop)
        row = QHBoxLayout()
        self.b_del = button("Supprimer", "trash", danger=True)
        self.b_del.clicked.connect(self._delete)
        self.b_dup = button("Dupliquer", "copy",
                            tooltip="Même fichier avec un autre nom logique (ex. autre page)")
        self.b_dup.clicked.connect(self._duplicate)
        row.addWidget(self.b_dup)
        row.addWidget(self.b_del)
        row.addStretch()
        ll.addLayout(row)
        split.addWidget(left)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(8, 0, 0, 0)
        self.preview = MediaPreview()
        rl.addWidget(self.preview, 3)
        self.form_card = Card()
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)
        form.setHorizontalSpacing(12)
        self.name = QLineEdit()
        self.name.setToolTip("Nom logique utilisé par les scènes (champ « name »)")
        self.name.editingFinished.connect(self._rename)
        form.addRow("Nom logique", self.name)
        self.legend = QLineEdit()
        self.legend.textEdited.connect(self._legend)
        form.addRow("Légende", self.legend)
        prow = QHBoxLayout()
        self.page = SpinBox(1, 9999)
        self.page.setFixedWidth(100)
        self.page.valueChanged.connect(self._page)
        self.page_info = muted("", wrap=False)
        prow.addWidget(self.page)
        prow.addWidget(self.page_info, 1)
        form.addRow("Page", prow)
        frow = QGridLayout()
        self.focus = []
        for i in range(4):
            sp = DoubleSpinBox(-100000, 100000, 2, 1)
            sp.setToolTip(f"focus_top[{i}] — signification non documentée")
            sp.valueChanged.connect(lambda v, k=i: self._focus(k, v))
            self.focus.append(sp)
            frow.addWidget(QLabel(f"[{i}]"), 0, 2 * i)
            frow.addWidget(sp, 0, 2 * i + 1)
        form.addRow("focus_top", frow)
        form.addRow("", muted("La signification des 4 valeurs de focus_top n'est pas documentée "
                              "dans les fichiers fournis : saisie numérique uniquement."))
        frow2 = QHBoxLayout()
        self.file_lbl = QLabel()
        self.file_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.file_lbl.setWordWrap(True)
        b_rep = button("Remplacer…", "refresh", tooltip="Choisir un autre fichier source")
        b_rep.clicked.connect(self._replace)
        frow2.addWidget(self.file_lbl, 1)
        frow2.addWidget(b_rep)
        form.addRow("Fichier source", frow2)
        self.path = QLineEdit()
        self.path.editingFinished.connect(self._path)
        form.addRow("Chemin JSON (path)", self.path)
        self.auto = QCheckBox("Chemin UNC automatique (\\\\hôte\\partage\\stream\\medias\\…)")
        self.auto.toggled.connect(self._auto)
        form.addRow("", self.auto)
        self.form_card.lay.addLayout(form)
        rl.addWidget(self.form_card, 4)
        split.addWidget(right)
        split.setStretchFactor(0, 2)
        split.setStretchFactor(1, 5)
        self.body_layout.addWidget(split, 1)
        self.body_layout.addWidget(banner(
            "Formats acceptés par l'API : " + ", ".join(C.ALLOWED_MEDIA_EXTENSIONS) +
            ". Les noms de fichiers sont normalisés (sans accents, espaces ni apostrophes) "
            "pour rester compatibles avec la commande PowerShell de l'API.", "info"))

    # ----------------------------------------------------------------------
    def dragEnterEvent(self, e):  # noqa: N802
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):  # noqa: N802
        self.add_files([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])

    def current(self):
        ph = self.c.phase
        r = self.list.currentRow()
        return ph.media[r] if ph and 0 <= r < len(ph.media) else None

    def refresh(self) -> None:
        ph = self.c.phase
        row = self.list.currentRow()
        self.list.blockSignals(True)
        self.list.clear()
        used = {s.media for s in ph.scenes}
        for m in ph.media:
            kind = media_kind(m.extension)
            src = self.c.project.media_sources.get(m.file_name)
            ok = bool(src) and Path(src).is_file()
            it = QListWidgetItem(icons.icon(KIND_ICONS[kind], theme.TEXT if ok else theme.DANGER),
                                 f"{m.name}\n{m.file_name}"
                                 + ("" if m.name in used else "   · non utilisé"))
            if not ok:
                it.setToolTip("Fichier source introuvable")
            self.list.addItem(it)
        self.list.blockSignals(False)
        if ph.media:
            self.list.setCurrentRow(min(max(row, 0), len(ph.media) - 1))
        self._select(self.list.currentRow())

    def _select(self, _row: int) -> None:
        m = self.current()
        self.form_card.setEnabled(m is not None)
        self.b_del.setEnabled(m is not None)
        self.b_dup.setEnabled(m is not None)
        if m is None:
            self.preview.clear("Aucun média dans cette phase.\nImportez un fichier ou "
                               "glissez-le ici.")
            for w in (self.name, self.legend, self.path):
                w.clear()
            self.file_lbl.clear()
            return
        self.name.setText(str(m.name))
        self.legend.setText(str(m.legend))
        set_value_silently(self.page, m.page if isinstance(m.page, int) else 1)
        ft = m.focus_top if isinstance(m.focus_top, list) else []
        for i, sp in enumerate(self.focus):
            v = ft[i] if i < len(ft) and isinstance(ft[i], (int, float)) else 0
            set_value_silently(sp, float(v))
        src = self.c.project.media_sources.get(m.file_name)
        self.file_lbl.setText(src or "Inconnu — utilisez « Remplacer… » pour relier le fichier")
        self.path.setText(str(m.path))
        self.path.setReadOnly(m.auto_path)
        set_value_silently(self.auto, m.auto_path)
        self.preview.show_file(src, m.page if isinstance(m.page, int) else 1)
        is_pdf = m.extension == "pdf"
        n = self.preview.pdf_page_count() if is_pdf else 0
        self.page_info.setText(f"sur {n} page(s)" if n else
                               ("" if is_pdf else "(utile pour les PDF)"))

    # --- ajout ------------------------------------------------------------
    def _import_dialog(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(self, "Importer des médias", "",
                                                FILTER + ";;Tous les fichiers (*.*)")
        if files:
            self.add_files(files)

    def add_files(self, files: list[str]) -> None:
        p, ph = self.c.project, self.c.phase
        if not p or not ph:
            return
        added, errors = [], []

        def do():
            for f in files:
                try:
                    added.append(add_media_file(p, ph, f, self.c.settings))
                except (ValueError, FileNotFoundError) as exc:
                    errors.append(f"{Path(f).name} : {exc}")
        self.mutate("Importer des médias", do)
        self.refresh()
        if added:
            self.list.setCurrentRow(len(ph.media) - 1)
            self.c.message.emit("success", f"{len(added)} média(s) ajouté(s).")
        if errors:
            error(self, "Import de médias", "Certains fichiers n'ont pas été importés.",
                  "\n".join(errors))

    # --- édition ----------------------------------------------------------
    def _rename(self) -> None:
        m, ph = self.current(), self.c.phase
        new = self.name.text().strip()
        if not m or new == m.name:
            return
        if not new or new in ph.media_names():
            self.c.message.emit("warning", "Nom logique vide ou déjà utilisé.")
            self.name.setText(str(m.name))
            return
        old = m.name
        n = self.mutate("Renommer le média", lambda: ph.rename_media(old, new))
        if n:
            self.c.message.emit("info", f"{n} scène(s) mise(s) à jour.")
        self.refresh()

    def _legend(self, text: str) -> None:
        m = self.current()
        if m:
            self.mutate("Légende du média", lambda: setattr(m, "legend", text),
                        merge_key=f"legend-{id(m)}")

    def _page(self, value: int) -> None:
        m = self.current()
        if m:
            self.mutate("Page du média", lambda: setattr(m, "page", value),
                        merge_key=f"page-{id(m)}")
            src = self.c.project.media_sources.get(m.file_name)
            if m.extension == "pdf":
                self.preview.show_file(src, value)

    def _focus(self, k: int, v: float) -> None:
        m = self.current()
        if not m:
            return
        from ...core.model import clean_number

        def do():
            ft = list(m.focus_top) if isinstance(m.focus_top, list) else []
            ft += [0] * (4 - len(ft))
            ft[k] = clean_number(round(v, 2))
            m.focus_top = ft
        self.mutate("focus_top", do, merge_key=f"focus-{id(m)}-{k}")

    def _path(self) -> None:
        m = self.current()
        if m and not m.auto_path and self.path.text() != m.path:
            self.mutate("Chemin du média", lambda: setattr(m, "path", self.path.text()))
            self.refresh()

    def _auto(self, on: bool) -> None:
        m, p, s = self.current(), self.c.project, self.c.settings
        if not m:
            return

        def do():
            m.auto_path = on
            if on and m.file_name:
                m.path = media_unc_path(s.host, s.share_name, p.name, m.file_name)
        self.mutate("Chemin automatique", do)
        self._select(self.list.currentRow())

    def _replace(self) -> None:
        m, p = self.current(), self.c.project
        if not m:
            return
        f, _ = QFileDialog.getOpenFileName(self, "Fichier source du média", "", FILTER)
        if not f:
            return
        ext = Path(f).suffix.lower().lstrip(".")
        if ext not in C.ALLOWED_MEDIA_EXTENSIONS:
            error(self, "Format refusé", f"Le format .{ext} n'est pas accepté par l'API.")
            return
        if ext != m.extension:
            from ...core.paths import sanitize_file_name
            new_fname = sanitize_file_name(Path(f).name)
        else:
            new_fname = m.file_name

        def do():
            p.media_sources[new_fname] = str(Path(f).resolve())
            if new_fname != m.file_name:
                s = self.c.settings
                m.path = media_unc_path(s.host, s.share_name, p.name, new_fname)
                m.auto_path = True
        self.mutate("Remplacer le fichier du média", do)
        self.refresh()

    def _duplicate(self) -> None:
        m, ph = self.current(), self.c.phase
        if not m:
            return
        import copy

        from ...core.paths import unique_name

        def do():
            dup = copy.deepcopy(m)
            dup.name = unique_name(m.name, ph.media_names())
            ph.media.insert(ph.media.index(m) + 1, dup)
        self.mutate("Dupliquer le média", do)
        self.refresh()
        self.list.setCurrentRow(self.list.currentRow() + 1)

    def _delete(self) -> None:
        m, ph = self.current(), self.c.phase
        if not m:
            return
        users = [s.name for s in ph.scenes if s.media == m.name]
        msg = f"Retirer le média « {m.name} » de la phase ?"
        if users:
            msg += ("\n\nIl est utilisé par : " + ", ".join(map(str, users)) +
                    ".\nCes scènes passeront à « aucun média ».")
        msg += "\n\nLe fichier source n'est pas supprimé du disque."
        if not confirm(self, "Supprimer le média", msg, "Supprimer"):
            return
        name = m.name

        def do():
            ph.media.remove(m)
            for s in ph.scenes:
                if s.media == name:
                    s.media = ""
        self.mutate("Supprimer le média", do)
        self.refresh()
