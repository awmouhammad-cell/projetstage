"""Contrôleur central : projet courant, phase sélectionnée, historique, réseau."""

from __future__ import annotations

import traceback
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTimer, Signal

from ..core import network, project_store
from ..core.exporter import ExportOptions, ExportReport, export_project
from ..core.model import Phase, StreamProject
from ..core.settings import Settings
from ..core.undo import SnapshotHistory
from ..core.validation import Issue, validate_project


# ---------------------------------------------------------------------------
# Exécution asynchrone (opérations réseau potentiellement bloquantes)
# ---------------------------------------------------------------------------
class _Emitter(QObject):
    done = Signal(object, object)   # (résultat, exception)


class _Task(QRunnable):
    def __init__(self, fn: Callable, emitter: _Emitter):
        super().__init__()
        self.fn = fn
        self.emitter = emitter

    def run(self):
        try:
            res = self.fn()
            self.emitter.done.emit(res, None)
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            self.emitter.done.emit(None, exc)


_live_emitters: set = set()


def run_async(fn: Callable, callback: Callable[[object, object], None]) -> None:
    """Exécute fn() dans un thread ; callback(résultat, erreur) dans le thread UI."""
    em = _Emitter()
    _live_emitters.add(em)

    def finish(res, err):
        _live_emitters.discard(em)
        callback(res, err)

    em.done.connect(finish)
    QThreadPool.globalInstance().start(_Task(fn, em))


# ---------------------------------------------------------------------------
class AppController(QObject):
    project_changed = Signal()          # nouveau projet, annuler/rétablir
    data_changed = Signal(object)       # émetteur de la modification
    phase_selected = Signal(int)
    dirty_changed = Signal(bool)
    history_changed = Signal()
    settings_changed = Signal()
    network_status = Signal(str, str)   # état ("ok", "down", "offline", "checking"), message
    message = Signal(str, str)          # (niveau, texte) pour les notifications
    navigate = Signal(str)              # demande de changement de page

    def __init__(self, settings: Settings | None = None):
        super().__init__()
        self.settings = settings or Settings.load()
        self.project: StreamProject | None = None
        self.phase_index = 0
        self.history = SnapshotHistory()
        self._dirty = False
        self.net_state = "checking"
        self.net_message = ""
        self._checking = False
        self.net_timer = QTimer(self)
        self.net_timer.timeout.connect(self.check_network)
        self._restart_net_timer()

    # ------------------------------------------------------------ propriétés
    @property
    def phase(self) -> Phase | None:
        if not self.project or not self.project.phases:
            return None
        self.phase_index = max(0, min(self.phase_index, len(self.project.phases) - 1))
        return self.project.phases[self.phase_index]

    @property
    def dirty(self) -> bool:
        return self._dirty

    def set_dirty(self, value: bool) -> None:
        if value != self._dirty:
            self._dirty = value
            self.dirty_changed.emit(value)

    # ------------------------------------------------------------ mutations
    def mutate(self, label: str, fn: Callable[[], object], sender=None,
               merge_key: str | None = None):
        """Applique une modification avec possibilité d'annulation."""
        if self.project is None:
            return None
        before = None if self.history.will_merge(merge_key) else self.project.snapshot()
        result = fn()
        self.history.record(before, label, merge_key)
        self.set_dirty(True)
        self.data_changed.emit(sender)
        self.history_changed.emit()
        return result

    def undo(self) -> None:
        if self.project is None or not self.history.can_undo():
            return
        label = self.history.undo_label()
        state = self.history.undo(self.project.snapshot())
        self.project.restore(state)
        self.set_dirty(True)
        self.project_changed.emit()
        self.history_changed.emit()
        self.message.emit("info", f"Annulé : {label}")

    def redo(self) -> None:
        if self.project is None or not self.history.can_redo():
            return
        label = self.history.redo_label()
        state = self.history.redo(self.project.snapshot())
        self.project.restore(state)
        self.set_dirty(True)
        self.project_changed.emit()
        self.history_changed.emit()
        self.message.emit("info", f"Rétabli : {label}")

    # ------------------------------------------------------------ projet
    def set_project(self, project: StreamProject, dirty: bool = False) -> None:
        self.project = project
        self.phase_index = 0
        self.history.clear()
        self._dirty = not dirty
        self.set_dirty(dirty)
        self.project_changed.emit()
        self.phase_selected.emit(0)
        self.history_changed.emit()
        if project.local_dir:
            self.settings.add_recent(project.local_dir)
            self.save_settings()

    def select_phase(self, index: int) -> None:
        if self.project and 0 <= index < len(self.project.phases) and index != self.phase_index:
            self.phase_index = index
            self.phase_selected.emit(index)

    def new_project(self, name: str) -> None:
        project = project_store.new_project(name)
        self.set_project(project, dirty=True)

    def open_folder(self, folder: str) -> StreamProject:
        project = project_store.open_project(folder, self.settings)
        self.set_project(project, dirty=False)
        return project

    def import_folder(self, folder: str) -> StreamProject:
        """Import d'un dossier existant (ex. depuis le partage) : nouveau projet local."""
        project = project_store.import_stream_folder(
            folder, self.settings.host, self.settings.share_name,
            self.settings.prompteur_dirname)
        self.set_project(project, dirty=True)
        return project

    def import_phase_json(self, path: str) -> StreamProject:
        project = project_store.import_phase_json(path, self.settings.host,
                                                  self.settings.share_name)
        self.set_project(project, dirty=True)
        return project

    def save(self, target_dir: str | None = None) -> ExportReport:
        assert self.project is not None
        report = project_store.save_project(self.project, self.settings, target_dir)
        self.settings.add_recent(self.project.local_dir)
        self.save_settings()
        self.set_dirty(False)
        self.data_changed.emit(None)
        return report

    def export_options(self, **overrides) -> ExportOptions:
        s = self.settings
        opts = ExportOptions(
            prompteur_dirname=s.prompteur_dirname,
            write_legacy_phase_json=s.write_legacy_phase_json,
            disable_orphan_phases=s.disable_orphan_phases,
            backup_keep=s.backup_keep,
            host=s.host, share_name=s.share_name,
        )
        for k, v in overrides.items():
            setattr(opts, k, v)
        return opts

    def export(self, target_root: str, **overrides) -> ExportReport:
        assert self.project is not None
        report = export_project(self.project, target_root, self.export_options(**overrides))
        if not report.dry_run:
            self.data_changed.emit(None)
        return report

    def validate(self) -> list[Issue]:
        if self.project is None:
            return []
        return validate_project(self.project, self.settings)

    # ------------------------------------------------------------ paramètres
    def save_settings(self) -> None:
        try:
            self.settings.save()
        except OSError as exc:
            self.message.emit("error", f"Impossible d'enregistrer les paramètres : {exc}")

    def apply_settings(self) -> None:
        self.save_settings()
        if self.project:
            project_store.refresh_media_paths(self.project, self.settings)
        self._restart_net_timer()
        self.settings_changed.emit()
        self.data_changed.emit(None)
        self.check_network()

    # ------------------------------------------------------------ réseau
    def _restart_net_timer(self) -> None:
        self.net_timer.stop()
        if not self.settings.offline_mode:
            self.net_timer.start(max(5, self.settings.network_check_interval_s) * 1000)

    def check_network(self) -> None:
        if self.settings.offline_mode:
            self._set_net("offline", "Mode hors ligne : aucun accès au partage.")
            return
        if self._checking:
            return
        self._checking = True
        root = self.settings.export_root()
        host = self.settings.host

        def job():
            res = network.check_path(root, timeout=5)
            if res.ok:
                return ("ok", f"Partage disponible : {root}")
            h = network.check_host(host, timeout=2)
            if h.ok:
                return ("down", f"Le Raspberry Pi répond mais {root} est inaccessible "
                                f"({res.message}).")
            return ("down", f"Partage indisponible : {res.message}. {res.detail}")

        def done(res, err):
            self._checking = False
            if err:
                self._set_net("down", f"Erreur de vérification réseau : {err}")
            else:
                self._set_net(*res)

        if self.net_state not in ("ok", "down"):
            self._set_net("checking", "Vérification du partage…")
        run_async(job, done)

    def _set_net(self, state: str, message: str) -> None:
        changed = (state, message) != (self.net_state, self.net_message)
        previous = self.net_state
        self.net_state, self.net_message = state, message
        if changed:
            self.network_status.emit(state, message)
            if previous == "ok" and state == "down":
                self.message.emit("error", "Connexion au partage perdue. " + message)

    # ------------------------------------------------------------ utilitaires
    def project_label(self) -> str:
        if not self.project:
            return "Aucun stream ouvert"
        return self.project.name

    def local_dir(self) -> Path | None:
        return Path(self.project.local_dir) if self.project and self.project.local_dir else None
