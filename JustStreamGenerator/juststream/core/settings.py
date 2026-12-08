"""Paramètres de l'application (fichier JSON local, aucun compte, aucun cloud)."""

from __future__ import annotations

import os
import sys
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from . import constants as C
from . import jsonio
from .paths import unc_root

EXPORT_MODE_UNC = "unc"
EXPORT_MODE_DRIVE = "drive"
EXPORT_MODE_CUSTOM = "custom"


def app_data_dir() -> Path:
    override = os.environ.get("JUSTSTREAM_CONFIG_DIR")
    if override:
        return Path(override)
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(base) / "JustStreamGenerator"
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "JustStreamGenerator"


def default_workspace() -> Path:
    docs = Path.home() / "Documents"
    return (docs if docs.exists() else Path.home()) / "JustStream Generator" / "Projets"


@dataclass
class Settings:
    # Réseau / infrastructure
    host: str = C.DEFAULT_HOST
    share_name: str = C.DEFAULT_SHARE_NAME
    raspberry_root: str = C.DEFAULT_RASPBERRY_ROOT
    windows_path: str = C.DEFAULT_WINDOWS_PATH
    export_mode: str = EXPORT_MODE_UNC
    custom_export_dir: str = ""
    offline_mode: bool = False
    api_url: str = ""                     # ex. http://10.1.1.94/api.php (optionnel)
    network_check_interval_s: int = 20

    # Projet local
    workspace_dir: str = field(default_factory=lambda: str(default_workspace()))
    prompteur_dirname: str = C.DEFAULT_PROMPTEUR_DIRNAME
    recent_projects: list = field(default_factory=list)

    # Export
    write_legacy_phase_json: bool = False   # écrire aussi phase.json (action "phase")
    disable_orphan_phases: bool = True      # désactiver les phases supprimées
    backup_keep: int = 30

    # SuperSource : sources ATEM connues (identifiants en CHAÎNES) + libellés
    sources: list = field(default_factory=lambda: [
        {"id": str(i), "label": f"Entrée {i}"} for i in range(1, 9)])

    # Interface
    grid_step: float = 1.0
    show_grid: bool = True
    window_geometry: str = ""

    # ---------------------------------------------------------------- dérivés
    @property
    def unc_root(self) -> str:
        return unc_root(self.host, self.share_name)

    def export_root(self) -> str:
        if self.export_mode == EXPORT_MODE_DRIVE:
            return self.windows_path
        if self.export_mode == EXPORT_MODE_CUSTOM:
            return self.custom_export_dir
        return self.unc_root

    def add_recent(self, path: str, limit: int = 10) -> None:
        path = str(path)
        self.recent_projects = [p for p in self.recent_projects if p != path]
        self.recent_projects.insert(0, path)
        del self.recent_projects[limit:]

    # ------------------------------------------------------------ persistance
    @classmethod
    def file_path(cls) -> Path:
        return app_data_dir() / "settings.json"

    @classmethod
    def load(cls, path: Path | None = None) -> "Settings":
        path = path or cls.file_path()
        s = cls()
        if not path.is_file():
            return s
        try:
            data = jsonio.load_file(path).data
        except jsonio.JsonLoadError:
            return s
        if isinstance(data, dict):
            names = {f.name for f in fields(cls)}
            for k, v in data.items():
                if k in names:
                    default = getattr(s, k)
                    if type(default) is type(v) or (isinstance(default, float)
                                                     and isinstance(v, int)):
                        setattr(s, k, v)
        return s

    def save(self, path: Path | None = None) -> None:
        path = path or self.file_path()
        jsonio.write_json(path, asdict(self))
