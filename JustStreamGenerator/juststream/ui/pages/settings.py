"""Paramètres : réseau, destination d'export, espace de travail, sources ATEM."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QFileDialog, QFormLayout, QGroupBox,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QRadioButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout)

from ...core import network
from ...core.paths import media_unc_path
from ...core.settings import EXPORT_MODE_CUSTOM, EXPORT_MODE_DRIVE, EXPORT_MODE_UNC
from .. import theme
from ..controller import run_async
from ..widgets.common import BasePage, SpinBox, banner, button, muted


class SettingsPage(BasePage):
    requires_project = False

    def __init__(self, controller):
        super().__init__(controller, "Paramètres",
                         "Chemins réseau, destination d'export et préférences. Enregistrés "
                         "localement sur ce PC.")
        b_save = button("Enregistrer les paramètres", "save", accent=True)
        b_save.clicked.connect(self._save)
        self.header_actions.addWidget(b_save)

        # --- réseau
        g = QGroupBox("Infrastructure réseau")
        f = QFormLayout(g)
        f.setLabelAlignment(Qt.AlignRight)
        self.host = QLineEdit()
        self.host.setPlaceholderText("10.1.1.94")
        f.addRow("Adresse IP du Raspberry Pi", self.host)
        self.share = QLineEdit()
        self.share.setPlaceholderText("Stream")
        f.addRow("Nom du partage Samba", self.share)
        self.rpi_root = QLineEdit()
        f.addRow("Dossier sur le Raspberry Pi", self.rpi_root)
        drow = QHBoxLayout()
        self.win_path = QLineEdit()
        b_wp = button("…", tooltip="Choisir le dossier")
        b_wp.clicked.connect(lambda: self._browse(self.win_path))
        drow.addWidget(self.win_path, 1)
        drow.addWidget(b_wp)
        f.addRow("Lecteur réseau Windows", drow)
        self.unc_preview = muted("")
        f.addRow("Chemin UNC des médias", self.unc_preview)
        self.api_url = QLineEdit()
        self.api_url.setPlaceholderText("http://10.1.1.94/api.php (optionnel)")
        self.api_url.setToolTip("Utilisée uniquement pour l'action en lecture seule "
                                "« streams ». Aucune action de navigation n'est appelée.")
        f.addRow("URL de l'API (facultatif)", self.api_url)
        for w in (self.host, self.share):
            w.textChanged.connect(self._preview)
        self.body_layout.addWidget(g)

        # --- destination
        g2 = QGroupBox("Destination de l'export")
        v2 = QVBoxLayout(g2)
        self.mode_group = QButtonGroup(self)
        self.r_unc = QRadioButton()
        self.r_drive = QRadioButton()
        self.r_custom = QRadioButton("Dossier personnalisé")
        for i, r in enumerate((self.r_unc, self.r_drive, self.r_custom)):
            self.mode_group.addButton(r, i)
            v2.addWidget(r)
        crow = QHBoxLayout()
        self.custom = QLineEdit()
        self.custom.setPlaceholderText("Choisissez un dossier « Stream » de destination")
        b_c = button("Parcourir…", "folder")
        b_c.clicked.connect(lambda: self._browse(self.custom))
        crow.addWidget(self.custom, 1)
        crow.addWidget(b_c)
        v2.addLayout(crow)
        self.offline = QCheckBox("Mode hors ligne (aucun accès au partage, export réseau "
                                 "désactivé)")
        v2.addWidget(self.offline)

        trow = QHBoxLayout()
        b_conn = button("Tester la connexion", "wifi")
        b_conn.clicked.connect(self._test_conn)
        b_write = button("Tester l'écriture", "edit")
        b_write.clicked.connect(self._test_write)
        b_api = button("Tester l'API (lecture seule)", "code")
        b_api.clicked.connect(self._test_api)
        for b in (b_conn, b_write, b_api):
            trow.addWidget(b)
        trow.addStretch()
        v2.addLayout(trow)
        self.test_result = QLabel()
        self.test_result.setWordWrap(True)
        self.test_result.setTextInteractionFlags(Qt.TextSelectableByMouse)
        v2.addWidget(self.test_result)
        v2.addWidget(muted("Le test d'écriture crée puis supprime immédiatement un petit "
                           "fichier temporaire (.jsg_write_test_….tmp) à la racine ; "
                           "getStreams() n'énumérant que les dossiers, il est invisible "
                           "pour l'API."))
        self.body_layout.addWidget(g2)

        # --- export / projet
        g3 = QGroupBox("Projets et export")
        f3 = QFormLayout(g3)
        f3.setLabelAlignment(Qt.AlignRight)
        wrow = QHBoxLayout()
        self.workspace = QLineEdit()
        b_w = button("Parcourir…", "folder")
        b_w.clicked.connect(lambda: self._browse(self.workspace))
        wrow.addWidget(self.workspace, 1)
        wrow.addWidget(b_w)
        f3.addRow("Espace de travail local", wrow)
        self.prompt_dir = QLineEdit()
        self.prompt_dir.setToolTip("Sous-dossier du stream où sont exportés les .txt")
        f3.addRow("Dossier du prompteur", self.prompt_dir)
        self.legacy = QCheckBox("Écrire aussi phase.json (nécessaire à l'action API « phase »)")
        self.legacy.setToolTip("L'action « phase » ne lit que phase.json alors que getPhases() "
                               "ne détecte que phase_*.json. Les deux fichiers seront "
                               "identiques.")
        f3.addRow("", self.legacy)
        self.orphans = QCheckBox("Désactiver sur le partage les phases supprimées du projet "
                                 "(JSON sauvegardé puis retiré)")
        f3.addRow("", self.orphans)
        self.keep = SpinBox(1, 500)
        f3.addRow("Sauvegardes conservées", self.keep)
        self.interval = SpinBox(5, 600)
        self.interval.setSuffix(" s")
        f3.addRow("Vérification réseau toutes les", self.interval)
        self.body_layout.addWidget(g3)

        # --- sources
        g4 = QGroupBox("Sources vidéo ATEM (proposées dans l'éditeur SuperSource)")
        v4 = QVBoxLayout(g4)
        self.sources = QTableWidget(0, 2)
        self.sources.setHorizontalHeaderLabels(["Identifiant (chaîne)", "Libellé"])
        self.sources.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.sources.verticalHeader().hide()
        self.sources.setMinimumHeight(200)
        v4.addWidget(self.sources)
        srow = QHBoxLayout()
        b_sa = button("Ajouter", "plus")
        b_sa.clicked.connect(lambda: self._add_source("", ""))
        b_sd = button("Supprimer", "trash", danger=True)
        b_sd.clicked.connect(lambda: self.sources.removeRow(self.sources.currentRow()))
        srow.addWidget(b_sa)
        srow.addWidget(b_sd)
        srow.addStretch()
        v4.addLayout(srow)
        v4.addWidget(muted("Les libellés restent sur ce PC : seul l'identifiant est écrit dans "
                           "le JSON (champ « source »)."))
        self.body_layout.addWidget(g4)
        self.body_layout.addWidget(banner(
            "Incohérence à vérifier dans votre installation : api.txt construit les chemins "
            "UNC avec <b>\\\\10.1.1.94\\Stream</b> codé en dur, tandis que config.txt "
            "associe <b>/home/juststream/Stream</b> à <b>Z:\\Stream</b>. Si le lecteur Z: "
            "pointe déjà sur le partage « Stream », le chemin réel serait Z:\\ et non "
            "Z:\\Stream."))
        self.body_layout.addStretch()

    # ----------------------------------------------------------------------
    def refresh(self) -> None:
        s = self.c.settings
        self.host.setText(s.host)
        self.share.setText(s.share_name)
        self.rpi_root.setText(s.raspberry_root)
        self.win_path.setText(s.windows_path)
        self.api_url.setText(s.api_url)
        {EXPORT_MODE_UNC: self.r_unc, EXPORT_MODE_DRIVE: self.r_drive,
         EXPORT_MODE_CUSTOM: self.r_custom}.get(s.export_mode, self.r_unc).setChecked(True)
        self.custom.setText(s.custom_export_dir)
        self.offline.setChecked(s.offline_mode)
        self.workspace.setText(s.workspace_dir)
        self.prompt_dir.setText(s.prompteur_dirname)
        self.legacy.setChecked(s.write_legacy_phase_json)
        self.orphans.setChecked(s.disable_orphan_phases)
        self.keep.setValue(s.backup_keep)
        self.interval.setValue(s.network_check_interval_s)
        self.sources.setRowCount(0)
        for src in s.sources:
            if isinstance(src, dict):
                self._add_source(str(src.get("id", "")), str(src.get("label", "")))
        self._preview()

    def _preview(self) -> None:
        from ...core.paths import unc_root
        root = unc_root(self.host.text() or "?", self.share.text() or "?")
        self.r_unc.setText(f"Partage UNC : {root}  (recommandé, identique à l'API)")
        self.r_drive.setText(f"Lecteur réseau Windows : {self.win_path.text() or '—'}")
        name = self.c.project.name if self.c.project else "stream1"
        self.unc_preview.setText(media_unc_path(self.host.text() or "?",
                                                self.share.text() or "?", name, "pdf.pdf"))

    def _add_source(self, sid: str, label: str) -> None:
        r = self.sources.rowCount()
        self.sources.insertRow(r)
        self.sources.setItem(r, 0, QTableWidgetItem(sid))
        self.sources.setItem(r, 1, QTableWidgetItem(label))

    def _browse(self, edit: QLineEdit) -> None:
        d = QFileDialog.getExistingDirectory(self, "Choisir un dossier", edit.text())
        if d:
            edit.setText(d)

    def _collect(self) -> None:
        s = self.c.settings
        s.host = self.host.text().strip() or s.host
        s.share_name = self.share.text().strip() or s.share_name
        s.raspberry_root = self.rpi_root.text().strip()
        s.windows_path = self.win_path.text().strip()
        s.api_url = self.api_url.text().strip()
        s.export_mode = {0: EXPORT_MODE_UNC, 1: EXPORT_MODE_DRIVE,
                         2: EXPORT_MODE_CUSTOM}[max(0, self.mode_group.checkedId())]
        s.custom_export_dir = self.custom.text().strip()
        s.offline_mode = self.offline.isChecked()
        s.workspace_dir = self.workspace.text().strip() or s.workspace_dir
        s.prompteur_dirname = self.prompt_dir.text().strip().strip("/\\") or "prompteur"
        s.write_legacy_phase_json = self.legacy.isChecked()
        s.disable_orphan_phases = self.orphans.isChecked()
        s.backup_keep = self.keep.value()
        s.network_check_interval_s = self.interval.value()
        sources = []
        for r in range(self.sources.rowCount()):
            sid = (self.sources.item(r, 0).text() if self.sources.item(r, 0) else "").strip()
            lbl = (self.sources.item(r, 1).text() if self.sources.item(r, 1) else "").strip()
            if sid:
                sources.append({"id": sid, "label": lbl})
        s.sources = sources

    def _save(self) -> None:
        self._collect()
        self.c.apply_settings()
        self.c.message.emit("success", "Paramètres enregistrés.")

    # --- tests --------------------------------------------------------------
    def _show(self, ok: bool, text: str) -> None:
        color = theme.SUCCESS if ok else theme.DANGER
        self.test_result.setText(f"<span style='color:{color}'>●</span> {text}")

    def _target(self) -> str:
        self._collect()
        return self.c.settings.export_root()

    def _test_conn(self) -> None:
        target, host = self._target(), self.c.settings.host
        self._show(True, "Test en cours…")

        def job():
            h = network.check_host(host)
            p = network.check_path(target)
            return h, p

        def done(res, err):
            if err:
                return self._show(False, str(err))
            h, p = res
            self._show(h.ok and p.ok, f"{h.message} {h.detail}<br>{target} : {p.message}. "
                                      f"{p.detail}")
        run_async(job, done)

    def _test_write(self) -> None:
        target = self._target()
        self._show(True, "Test d'écriture en cours…")
        run_async(lambda: network.check_write(target),
                  lambda r, e: self._show(bool(r and r.ok),
                                          str(e) if e else f"{target} : {r.message}. "
                                                           f"{r.detail}"))

    def _test_api(self) -> None:
        self._collect()
        url = self.c.settings.api_url
        self._show(True, "Interrogation de l'API (action « streams », lecture seule)…")
        run_async(lambda: network.check_api(url),
                  lambda r, e: self._show(bool(r and r.ok),
                                          str(e) if e else f"{r.message}<br>{r.detail}"))
