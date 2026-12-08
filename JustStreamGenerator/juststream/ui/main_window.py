"""Fenêtre principale."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QByteArray, QEasingCurve, QPropertyAnimation, Qt, QTimer
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QDockWidget, QFileDialog,
                               QGraphicsOpacityEffect, QHBoxLayout, QInputDialog, QLabel,
                               QMainWindow, QMessageBox, QPushButton, QStackedWidget,
                               QVBoxLayout, QWidget)

from ..core import constants as C
from ..core import jsonio
from ..core.model import phase_id
from ..core.paths import is_safe_name, sanitize_name
from ..core.project_store import duplicate_project, list_workspace
from . import icons, theme
from .controller import AppController
from .dialogs import ExportDialog, NewStreamDialog
from .pages.home import HomePage
from .pages.medias import MediasPage
from .pages.phases import PhasesPage
from .pages.prompteur import PrompteurPage
from .pages.scenes import ScenesPage
from .pages.settings import SettingsPage
from .pages.speaker import SpeakerPage
from .pages.streams import StreamsPage
from .pages.supersource import SuperSourcePage
from .pages.themes import ThemesPage
from .widgets.common import ToastManager, button, error, info, tool_button
from .widgets.json_panel import JsonPanel

NAV = [
    ("home", "Accueil", "home", HomePage),
    ("streams", "Streams", "stream", StreamsPage),
    ("phases", "Phases", "phases", PhasesPage),
    ("speaker", "Intervenant", "user", SpeakerPage),
    ("medias", "Médias", "media", MediasPage),
    ("scenes", "Scènes", "scenes", ScenesPage),
    ("supersource", "SuperSource", "supersource", SuperSourcePage),
    ("prompteur", "Prompteur", "prompteur", PrompteurPage),
    ("themes", "Thèmes", "themes", ThemesPage),
    ("settings", "Paramètres", "settings", SettingsPage),
]
NET_COLORS = {"ok": theme.SUCCESS, "down": theme.DANGER, "offline": theme.MUTED,
              "checking": theme.WARNING}
NET_TEXT = {"ok": "Partage disponible", "down": "Partage indisponible",
            "offline": "Hors ligne", "checking": "Vérification…"}


class MainWindow(QMainWindow):
    def __init__(self, controller: AppController | None = None):
        super().__init__()
        self.c = controller or AppController()
        self.setWindowTitle(C.APP_NAME)
        self.setWindowIcon(icons.icon("logo", theme.ACCENT))
        self.resize(1440, 900)
        self.setMinimumSize(1024, 640)
        self.toasts = ToastManager(self)

        central = QWidget()
        central.setObjectName("Content")
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_sidebar())
        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(0)
        right.addWidget(self._build_topbar())
        self.stack = QStackedWidget()
        self.stack.setObjectName("Pages")
        self.pages: dict[str, QWidget] = {}
        for key, _label, _ic, cls in NAV:
            page = cls(self.c)
            self.pages[key] = page
            self.stack.addWidget(page)
        right.addWidget(self.stack, 1)
        root.addLayout(right, 1)
        self.setCentralWidget(central)

        self.json_panel = JsonPanel(self.c)
        self.dock = QDockWidget("Aperçu JSON et validation", self)
        self.dock.setObjectName("JsonDock")
        self.dock.setWidget(self.json_panel)
        self.dock.setFeatures(QDockWidget.DockWidgetClosable | QDockWidget.DockWidgetMovable)
        self.addDockWidget(Qt.RightDockWidgetArea, self.dock)
        self.dock.visibilityChanged.connect(self.t_json.setChecked)
        self.resizeDocks([self.dock], [360], Qt.Horizontal)

        self.statusBar().showMessage("Prêt")
        self._build_actions()

        c = self.c
        c.navigate.connect(self._navigate)
        c.message.connect(self.toasts.show)
        c.dirty_changed.connect(lambda _d: self._update_title())
        c.project_changed.connect(self._project_changed)
        c.phase_selected.connect(self._phase_selected)
        c.data_changed.connect(lambda _s: self._refresh_phase_combo())
        c.history_changed.connect(self._update_history)
        c.network_status.connect(self._net)
        self._project_changed()
        self._net(c.net_state, c.net_message)
        self.go("home")
        self._restore_geometry()
        QTimer.singleShot(300, c.check_network)

    # ------------------------------------------------------------ construction
    def _build_sidebar(self) -> QWidget:
        side = QWidget()
        side.setObjectName("Sidebar")
        side.setFixedWidth(220)
        lay = QVBoxLayout(side)
        lay.setContentsMargins(12, 16, 12, 12)
        lay.setSpacing(4)
        brand = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(icons.pixmap("logo", 30, theme.ACCENT))
        names = QVBoxLayout()
        names.setSpacing(0)
        t = QLabel("JustStream")
        t.setObjectName("AppTitle")
        st = QLabel("Generator · V1")
        st.setObjectName("AppSubtitle")
        names.addWidget(t)
        names.addWidget(st)
        brand.addWidget(logo)
        brand.addLayout(names)
        brand.addStretch()
        lay.addLayout(brand)
        lay.addSpacing(18)
        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.nav_buttons: dict[str, QPushButton] = {}
        for i, (key, label, ic, _cls) in enumerate(NAV):
            if key == "settings":
                lay.addStretch()
            b = QPushButton(f"  {label}")
            b.setObjectName("NavButton")
            b.setCheckable(True)
            b.setIcon(icons.icon(ic, theme.MUTED, theme.ACCENT))
            b.setIconSize(icons.ICON_SIZE)
            b.setCursor(Qt.PointingHandCursor)
            if i < 9:
                b.setToolTip(f"{label} (Ctrl+{i + 1})")
            b.clicked.connect(lambda _=False, k=key: self.go(k))
            self.nav_group.addButton(b)
            self.nav_buttons[key] = b
            lay.addWidget(b)
        lay.addSpacing(8)
        self.net_label = QLabel()
        self.net_label.setWordWrap(True)
        self.net_label.setStyleSheet(f"color: {theme.MUTED}; padding: 6px 8px;")
        self.net_label.setCursor(Qt.PointingHandCursor)
        self.net_label.mousePressEvent = lambda _e: self.c.check_network()
        lay.addWidget(self.net_label)
        return side

    def _build_topbar(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("TopBar")
        bar.setFixedHeight(58)
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(20, 8, 14, 8)
        lay.setSpacing(8)
        ic = QLabel()
        ic.setPixmap(icons.pixmap("stream", 20, theme.ACCENT))
        lay.addWidget(ic)
        self.stream_label = QLabel()
        self.stream_label.setObjectName("StreamName")
        lay.addWidget(self.stream_label)
        lay.addSpacing(18)
        self.phase_lbl = QLabel("Phase")
        self.phase_lbl.setStyleSheet(f"color: {theme.MUTED};")
        lay.addWidget(self.phase_lbl)
        self.phase_combo = QComboBox()
        self.phase_combo.setMinimumWidth(240)
        self.phase_combo.setToolTip("Phase en cours d'édition (Intervenant, Médias, Scènes, "
                                    "SuperSource, Thèmes)")
        self.phase_combo.currentIndexChanged.connect(self.c.select_phase)
        lay.addWidget(self.phase_combo)
        lay.addStretch()
        self.t_undo = tool_button("undo", "Annuler (Ctrl+Z)")
        self.t_undo.clicked.connect(self.c.undo)
        self.t_redo = tool_button("redo", "Rétablir (Ctrl+Y)")
        self.t_redo.clicked.connect(self.c.redo)
        lay.addWidget(self.t_undo)
        lay.addWidget(self.t_redo)
        self.b_save = button("Enregistrer", "save", tooltip="Enregistrer localement (Ctrl+S)")
        self.b_save.clicked.connect(self.save)
        self.b_export = button("Exporter", "export", accent=True,
                               tooltip="Exporter vers le partage réseau (Ctrl+E)")
        self.b_export.clicked.connect(self.export)
        lay.addWidget(self.b_save)
        lay.addWidget(self.b_export)
        self.t_json = tool_button("code", "Afficher l'aperçu JSON (F4)", checkable=True)
        self.t_json.toggled.connect(lambda on: self.dock.setVisible(on))
        lay.addWidget(self.t_json)
        return bar

    def _build_actions(self) -> None:
        def act(seq, fn):
            a = QAction(self)
            a.setShortcut(QKeySequence(seq))
            a.triggered.connect(fn)
            self.addAction(a)
        act(QKeySequence.New, self.new_stream)
        act(QKeySequence.Open, self.open_stream)
        act(QKeySequence.Save, self.save)
        act("Ctrl+Shift+S", self.save_as)
        act("Ctrl+E", self.export)
        act(QKeySequence.Undo, self._undo_shortcut)
        act("Ctrl+Y", self.c.redo)
        act("Ctrl+Shift+Z", self.c.redo)
        act("F4", lambda: self.dock.setVisible(not self.dock.isVisible()))
        act("F5", self.json_panel.run_validation)
        for i, (key, *_r) in enumerate(NAV[:9]):
            act(f"Ctrl+{i + 1}", lambda k=key: self.go(k))

    def _undo_shortcut(self) -> None:
        # L'éditeur de texte du prompteur garde sa propre annulation fine.
        from PySide6.QtWidgets import QApplication, QPlainTextEdit
        w = QApplication.focusWidget()
        if (isinstance(w, QPlainTextEdit) and not w.isReadOnly()
                and w.document().isUndoAvailable()):
            w.undo()
            return
        self.c.undo()

    # ------------------------------------------------------------ navigation
    def go(self, key: str) -> None:
        page = self.pages.get(key)
        if page is None:
            return
        self.nav_buttons[key].setChecked(True)
        if self.stack.currentWidget() is page:
            return
        self.stack.setCurrentWidget(page)
        effect = QGraphicsOpacityEffect(page)
        page.setGraphicsEffect(effect)
        anim = QPropertyAnimation(effect, b"opacity", page)
        anim.setDuration(160)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.finished.connect(lambda: page.setGraphicsEffect(None))
        anim.start(QPropertyAnimation.DeleteWhenStopped)
        per_phase = key in ("speaker", "medias", "scenes", "supersource", "themes")
        self.phase_combo.setEnabled(self.c.project is not None)
        self.phase_lbl.setStyleSheet(f"color: {theme.ACCENT if per_phase else theme.MUTED};")

    def _navigate(self, target: str) -> None:
        if target.startswith("action:"):
            {
                "new": self.new_stream, "open": self.open_stream, "save": self.save,
                "save_as": self.save_as, "export": self.export,
                "import_folder": self.import_folder, "import_json": self.import_json,
                "duplicate": self.duplicate,
            }.get(target[7:], lambda: None)()
        elif target.startswith("open:"):
            self._open_path(target[5:])
        elif target.startswith("import:"):
            self._import_path(target[7:])
        else:
            self.go(target)

    # ------------------------------------------------------------ état
    def _update_title(self) -> None:
        p = self.c.project
        name = p.name if p else "Aucun stream"
        star = " •" if self.c.dirty else ""
        self.stream_label.setText(f"{name}{star}")
        self.stream_label.setToolTip("Modifications non enregistrées" if self.c.dirty else "")
        self.setWindowTitle(f"{name}{' *' if self.c.dirty else ''} — {C.APP_NAME}")
        has = p is not None
        self.b_save.setEnabled(has)
        self.b_export.setEnabled(has)

    def _refresh_phase_combo(self) -> None:
        p = self.c.project
        self.phase_combo.blockSignals(True)
        self.phase_combo.clear()
        if p:
            for i, ph in enumerate(p.phases):
                self.phase_combo.addItem(icons.icon("phases"),
                                         f"{phase_id(i)}  ·  {len(ph.scenes)} scène(s)")
            self.phase_combo.setCurrentIndex(self.c.phase_index)
        self.phase_combo.setEnabled(p is not None)
        self.phase_combo.blockSignals(False)
        self._update_title()

    def _project_changed(self) -> None:
        self._refresh_phase_combo()
        self._update_history()

    def _phase_selected(self, index: int) -> None:
        self._refresh_phase_combo()
        self.statusBar().showMessage(f"Phase {phase_id(index)} sélectionnée", 2500)

    def _update_history(self) -> None:
        h = self.c.history
        self.t_undo.setEnabled(h.can_undo())
        self.t_redo.setEnabled(h.can_redo())
        self.t_undo.setToolTip(f"Annuler : {h.undo_label()} (Ctrl+Z)" if h.can_undo()
                               else "Rien à annuler")
        self.t_redo.setToolTip(f"Rétablir : {h.redo_label()} (Ctrl+Y)" if h.can_redo()
                               else "Rien à rétablir")

    def _net(self, state: str, message: str) -> None:
        color = NET_COLORS.get(state, theme.MUTED)
        self.net_label.setText(f"<span style='color:{color}'>●</span> "
                               f"{NET_TEXT.get(state, state)}")
        self.net_label.setToolTip(message + "\nCliquez pour vérifier.")

    # ------------------------------------------------------------ fichiers
    def _confirm_discard(self) -> bool:
        if not self.c.dirty or self.c.project is None:
            return True
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle("Modifications non enregistrées")
        box.setText(f"Le stream « {self.c.project.name} » contient des modifications non "
                    "enregistrées.")
        b_save = box.addButton("Enregistrer", QMessageBox.AcceptRole)
        b_drop = box.addButton("Ne pas enregistrer", QMessageBox.DestructiveRole)
        box.addButton("Annuler", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is b_save:
            return self.save()
        return box.clickedButton() is b_drop

    def new_stream(self) -> None:
        if not self._confirm_discard():
            return
        existing = [d.name for d in list_workspace(self.c.settings.workspace_dir)]
        n = 1
        while f"stream{n}" in existing:
            n += 1
        dlg = NewStreamDialog(self, existing, f"stream{n}")
        if dlg.exec():
            self.c.new_project(dlg.value())
            self.c.message.emit("success", f"Stream « {dlg.value()} » créé avec la phase p01.")
            self.go("phases")

    def open_stream(self) -> None:
        if not self._confirm_discard():
            return
        d = QFileDialog.getExistingDirectory(self, "Ouvrir un projet de stream",
                                             self.c.settings.workspace_dir)
        if d:
            self._open_path(d, confirmed=True)

    def _open_path(self, path: str, confirmed: bool = False) -> None:
        if not confirmed and not self._confirm_discard():
            return
        if not Path(path).is_dir():
            error(self, "Ouverture impossible", f"Le dossier n'existe plus :\n{path}")
            return
        try:
            p = self.c.open_folder(path)
        except (OSError, jsonio.JsonLoadError, ValueError) as exc:
            error(self, "Ouverture impossible", str(exc))
            return
        if not p.phases:
            self.c.message.emit("warning", "Aucune phase détectée dans ce dossier "
                                           "(fichiers phase_*.json attendus dans phases/pXX/).")
        else:
            self.c.message.emit("success", f"Stream « {p.name} » ouvert "
                                           f"({len(p.phases)} phase(s)).")
        self._report_import_notes(p)
        self.go("phases")

    def import_folder(self) -> None:
        if not self._confirm_discard():
            return
        start = self.c.settings.export_root() if not self.c.settings.offline_mode else ""
        d = QFileDialog.getExistingDirectory(self, "Importer un dossier de stream existant",
                                             start)
        if d:
            self._import_path(d, confirmed=True)

    def _import_path(self, path: str, confirmed: bool = False) -> None:
        if not confirmed and not self._confirm_discard():
            return
        try:
            p = self.c.import_folder(path)
        except (OSError, jsonio.JsonLoadError, ValueError) as exc:
            error(self, "Import impossible", str(exc))
            return
        p.local_dir = None    # copie locale : enregistrée dans l'espace de travail
        self.c.message.emit("success", f"« {p.name} » importé : {len(p.phases)} phase(s), "
                                       f"{len(p.media_sources)} fichier(s) média. "
                                       "Enregistrez pour créer la copie locale.")
        self._report_import_notes(p)
        self.go("phases")

    def import_json(self) -> None:
        if not self._confirm_discard():
            return
        f, _ = QFileDialog.getOpenFileName(self, "Importer un JSON de phase", "",
                                           "JSON (*.json)")
        if not f:
            return
        try:
            p = self.c.import_phase_json(f)
        except jsonio.JsonLoadError as exc:
            error(self, "JSON invalide", "Le fichier n'a pas pu être importé.", str(exc))
            return
        except (OSError, ValueError) as exc:
            error(self, "Import impossible", str(exc))
            return
        self.c.message.emit("success", f"JSON importé dans le stream « {p.name} ».")
        self._report_import_notes(p)
        self.go("phases")

    def _report_import_notes(self, p) -> None:
        if p.import_notes:
            info(self, "Remarques sur l'import",
                 f"{len(p.import_notes)} remarque(s) lors de l'import (fichiers d'origine non "
                 "modifiés).", "\n".join(str(n) for n in p.import_notes))

    def duplicate(self) -> None:
        p = self.c.project
        if not p:
            return
        name, ok = QInputDialog.getText(self, "Dupliquer le stream", "Nom du nouveau stream :",
                                        text=sanitize_name(f"{p.name}_copie"))
        if not ok:
            return
        name = name.strip()
        if not is_safe_name(name):
            error(self, "Nom invalide", "Utilisez uniquement lettres, chiffres, « _ » et « - ».")
            return
        if not self._confirm_discard():
            return
        dup = duplicate_project(p, name)
        from ..core.project_store import refresh_media_paths
        refresh_media_paths(dup, self.c.settings)
        self.c.set_project(dup, dirty=True)
        self.c.message.emit("success", f"Stream dupliqué sous « {name} ». Enregistrez-le pour "
                                       "créer son dossier.")

    def save(self) -> bool:
        if not self.c.project:
            return False
        p = self.c.project
        if not p.local_dir:
            target = Path(self.c.settings.workspace_dir) / p.name
            if target.exists() and any(target.iterdir()):
                if QMessageBox.question(
                        self, "Dossier existant",
                        f"Le dossier {target} existe déjà.\nL'enregistrement remplacera ses "
                        "fichiers de phase (une sauvegarde sera conservée).\n\nContinuer ?"
                ) != QMessageBox.Yes:
                    return False
        try:
            self.c.save()
        except OSError as exc:
            error(self, "Enregistrement impossible", f"Impossible d'enregistrer le projet :\n"
                                                     f"{exc}")
            return False
        self.c.message.emit("success", f"Enregistré dans {p.local_dir}")
        return True

    def save_as(self) -> None:
        if not self.c.project:
            return
        d = QFileDialog.getExistingDirectory(self, "Enregistrer le projet dans…",
                                             self.c.settings.workspace_dir)
        if not d:
            return
        target = Path(d)
        if target.name != self.c.project.name:
            target = target / self.c.project.name
        try:
            self.c.save(str(target))
        except OSError as exc:
            error(self, "Enregistrement impossible", str(exc))
            return
        self.c.message.emit("success", f"Enregistré dans {target}")

    def export(self) -> None:
        if not self.c.project:
            return
        ExportDialog(self, self.c).exec()

    # ------------------------------------------------------------ fenêtre
    def _restore_geometry(self) -> None:
        g = self.c.settings.window_geometry
        if g:
            try:
                self.restoreGeometry(QByteArray.fromBase64(g.encode()))
            except Exception:  # noqa: BLE001
                pass

    def closeEvent(self, e):  # noqa: N802
        if not self._confirm_discard():
            e.ignore()
            return
        self.c.settings.window_geometry = bytes(self.saveGeometry().toBase64()).decode()
        self.c.save_settings()
        e.accept()
