"""Tableau de bord."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QGridLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QVBoxLayout)

from ...core import compat, jsonio
from ...core import constants as C
from ...core.validation import count
from .. import icons, theme
from ..controller import run_async
from ..widgets.common import BasePage, Card, StatCard, button, muted

NET_COLORS = {"ok": theme.SUCCESS, "down": theme.DANGER, "offline": theme.MUTED,
              "checking": theme.WARNING}
NET_TEXT = {"ok": "Partage disponible", "down": "Partage indisponible",
            "offline": "Mode hors ligne", "checking": "Vérification…"}


def _scan_streams(root: Path) -> list[dict]:
    """Liste les streams d'un dossier racine (lecture seule, logique getStreams)."""
    out = []
    if not root.is_dir():
        return out
    for d in root.iterdir():
        if not d.is_dir() or d.name == "state.json" or d.name.startswith("."):
            continue
        phases = compat.php_get_phases(d)
        scenes = sum(len(p["data"].get("scenes", []) or [])
                     for p in phases if isinstance(p["data"], dict))
        medias = len(compat.php_get_all_medias(d))
        out.append({"name": d.name, "path": str(d), "phases": len(phases),
                    "scenes": scenes, "medias": medias,
                    "local": (d / C.PROJECT_META_DIRNAME).is_dir()})
    from ...core.paths import natural_key
    return sorted(out, key=lambda s: natural_key(s["name"]))


class HomePage(BasePage):
    requires_project = False

    def __init__(self, controller):
        super().__init__(controller, "Accueil",
                         "Préparez vos configurations de régie sans écrire une ligne de JSON.")
        b_new = button("Nouveau stream", "plus", accent=True)
        b_new.clicked.connect(lambda: self.c.navigate.emit("action:new"))
        b_open = button("Ouvrir un stream", "folder")
        b_open.clicked.connect(lambda: self.c.navigate.emit("action:open"))
        self.b_export = button("Exporter", "export",
                               tooltip="Exporter le stream courant vers le partage réseau")
        self.b_export.clicked.connect(lambda: self.c.navigate.emit("action:export"))
        for b in (b_new, b_open, self.b_export):
            self.header_actions.addWidget(b)

        # --- stream courant
        cur = Card()
        head = QHBoxLayout()
        self.cur_title = QLabel()
        self.cur_title.setObjectName("StreamName")
        self.cur_state = muted("", wrap=False)
        head.addWidget(self.cur_title)
        head.addStretch()
        head.addWidget(self.cur_state)
        cur.lay.addLayout(head)
        grid = QGridLayout()
        grid.setSpacing(12)
        self.stat_phases = StatCard("Phases", "phases")
        self.stat_scenes = StatCard("Scènes", "scenes")
        self.stat_medias = StatCard("Médias", "media")
        self.stat_valid = StatCard("Validation", "check")
        for i, w in enumerate((self.stat_phases, self.stat_scenes, self.stat_medias,
                               self.stat_valid)):
            grid.addWidget(w, 0, i)
        cur.lay.addLayout(grid)
        self.body_layout.addWidget(cur)

        # --- réseau + récents
        row = QHBoxLayout()
        row.setSpacing(14)
        net = Card()
        nh = QHBoxLayout()
        ic = QLabel()
        ic.setPixmap(icons.pixmap("wifi", 22, theme.ACCENT))
        t = QLabel("Connexion réseau")
        t.setStyleSheet("font-weight: 600;")
        nh.addWidget(ic)
        nh.addWidget(t)
        nh.addStretch()
        net.lay.addLayout(nh)
        self.net_dot = QLabel()
        self.net_msg = muted("")
        net.lay.addWidget(self.net_dot)
        net.lay.addWidget(self.net_msg)
        nb = QHBoxLayout()
        b_check = button("Vérifier", "refresh")
        b_check.clicked.connect(self.c.check_network)
        b_set = button("Paramètres", "settings")
        b_set.clicked.connect(lambda: self.c.navigate.emit("settings"))
        nb.addWidget(b_check)
        nb.addWidget(b_set)
        nb.addStretch()
        net.lay.addLayout(nb)
        net.lay.addStretch()
        row.addWidget(net, 1)

        rec = Card()
        rt = QLabel("Derniers projets ouverts")
        rt.setStyleSheet("font-weight: 600;")
        rec.lay.addWidget(rt)
        self.recent = QListWidget()
        self.recent.setMinimumHeight(140)
        self.recent.itemDoubleClicked.connect(self._open_item)
        rec.lay.addWidget(self.recent)
        rec.lay.addWidget(muted("Double-cliquez pour ouvrir."))
        row.addWidget(rec, 2)
        self.body_layout.addLayout(row)

        # --- streams existants
        sc = Card()
        sh = QHBoxLayout()
        st = QLabel("Streams existants")
        st.setStyleSheet("font-weight: 600;")
        sh.addWidget(st)
        sh.addStretch()
        b_ref = button("Actualiser", "refresh")
        b_ref.clicked.connect(self._scan)
        sh.addWidget(b_ref)
        sc.lay.addLayout(sh)
        cols = QHBoxLayout()
        lv = QVBoxLayout()
        lv.addWidget(muted("Projets locaux (espace de travail)"))
        self.local_list = QListWidget()
        self.local_list.itemDoubleClicked.connect(self._open_item)
        lv.addWidget(self.local_list)
        rv = QVBoxLayout()
        self.share_title = muted("Sur le partage réseau")
        rv.addWidget(self.share_title)
        self.share_list = QListWidget()
        self.share_list.setToolTip("Double-cliquez pour importer une copie locale de ce stream.")
        self.share_list.itemDoubleClicked.connect(self._import_item)
        rv.addWidget(self.share_list)
        cols.addLayout(lv)
        cols.addLayout(rv)
        sc.lay.addLayout(cols)
        sc.lay.addWidget(muted("Les streams du partage sont lus en lecture seule. "
                               "Double-cliquez pour en importer une copie locale modifiable."))
        self.body_layout.addWidget(sc, 1)

        controller.network_status.connect(self._net)
        controller.dirty_changed.connect(lambda _d: self.mark_stale())
        self._net(controller.net_state, controller.net_message)

    # ----------------------------------------------------------------------
    def refresh(self) -> None:
        p = self.c.project
        self.b_export.setEnabled(p is not None)
        if p:
            self.cur_title.setText(f"Stream courant : {p.name}")
            self.cur_state.setText("Modifications non enregistrées" if self.c.dirty
                                   else (f"Enregistré dans {p.local_dir}" if p.local_dir
                                         else "Jamais enregistré"))
            self.stat_phases.set_value(len(p.phases))
            self.stat_scenes.set_value(sum(len(ph.scenes) for ph in p.phases))
            self.stat_medias.set_value(len(p.all_media_files()))
            n = count(self.c.validate())
            self.stat_valid.set_value("OK" if not n["error"] else f"{n['error']} err.")
            self.stat_valid.value.setStyleSheet(
                f"color: {theme.SUCCESS if not n['error'] else theme.DANGER};")
        else:
            self.cur_title.setText("Aucun stream ouvert")
            self.cur_state.setText("")
            for s in (self.stat_phases, self.stat_scenes, self.stat_medias, self.stat_valid):
                s.set_value("—")
        self.recent.clear()
        for path in self.c.settings.recent_projects:
            it = QListWidgetItem(icons.icon("folder"), f"{Path(path).name}    —    {path}")
            it.setData(Qt.UserRole, path)
            if not Path(path).is_dir():
                it.setForeground(Qt.gray)
                it.setToolTip("Dossier introuvable")
            self.recent.addItem(it)
        if not self.c.settings.recent_projects:
            self.recent.addItem("Aucun projet récent")
        self._scan()

    def _fill(self, widget: QListWidget, streams: list[dict], icon_name: str) -> None:
        widget.clear()
        for s in streams:
            it = QListWidgetItem(icons.icon(icon_name),
                                 f"{s['name']}   ·   {s['phases']} phase(s), {s['scenes']} "
                                 f"scène(s), {s['medias']} média(s)")
            it.setData(Qt.UserRole, s["path"])
            widget.addItem(it)
        if not streams:
            widget.addItem("Aucun stream")

    def _scan(self) -> None:
        ws = self.c.settings.workspace_dir
        try:
            local = [s for s in _scan_streams(Path(ws)) if s["local"]]
        except (OSError, jsonio.JsonLoadError):
            local = []
        self._fill(self.local_list, local, "folder")
        if self.c.settings.offline_mode:
            self.share_title.setText("Sur le partage réseau (mode hors ligne)")
            self.share_list.clear()
            return
        root = Path(self.c.settings.export_root())
        self.share_title.setText(f"Sur le partage réseau : {root}")
        self.share_list.clear()
        self.share_list.addItem("Lecture en cours…")

        def done(res, err):
            if err or res is None:
                self.share_list.clear()
                self.share_list.addItem("Partage inaccessible")
            else:
                self._fill(self.share_list, res, "stream")

        from ...core import network

        def job():
            if not network.check_path(str(root), timeout=4).ok:
                return None
            return _scan_streams(root)
        run_async(job, done)

    def _open_item(self, item) -> None:
        path = item.data(Qt.UserRole)
        if path:
            self.c.navigate.emit(f"open:{path}")

    def _import_item(self, item) -> None:
        path = item.data(Qt.UserRole)
        if path:
            self.c.navigate.emit(f"import:{path}")

    def _net(self, state: str, message: str) -> None:
        color = NET_COLORS.get(state, theme.MUTED)
        self.net_dot.setText(f"<span style='color:{color}; font-size:14pt'>●</span> "
                             f"<b>{NET_TEXT.get(state, state)}</b>")
        self.net_msg.setText(message)
