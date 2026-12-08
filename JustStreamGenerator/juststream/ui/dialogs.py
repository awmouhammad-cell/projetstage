"""Boîtes de dialogue : nouveau stream, export."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout,
                               QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout)

from ..core import compat, network
from ..core.exporter import ExportError
from ..core.paths import is_safe_name, sanitize_name
from ..core.settings import EXPORT_MODE_CUSTOM, EXPORT_MODE_DRIVE, EXPORT_MODE_UNC
from ..core.validation import ERROR, WARNING, count
from . import icons, theme
from .controller import run_async
from .widgets.common import banner, button, confirm, muted


class NewStreamDialog(QDialog):
    def __init__(self, parent, existing: list[str], default: str = "stream1"):
        super().__init__(parent)
        self.setWindowTitle("Nouveau stream")
        self.setMinimumWidth(480)
        self.existing = set(existing)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 18)
        t = QLabel("Nouveau stream")
        t.setObjectName("PageTitle")
        lay.addWidget(t)
        lay.addWidget(muted("Le stream démarre avec une phase p01 basée sur votre fichier de "
                            "référence : template run_1people_1media, vues intv1_only et "
                            "intv1_media, thèmes red et blue."))
        form = QFormLayout()
        self.name = QLineEdit(default)
        self.name.selectAll()
        self.name.textChanged.connect(self._check)
        form.addRow("Nom du stream", self.name)
        lay.addLayout(form)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        lay.addWidget(self.hint)
        row = QHBoxLayout()
        row.addStretch()
        b_cancel = button("Annuler")
        b_cancel.clicked.connect(self.reject)
        self.b_ok = button("Créer", "plus", accent=True)
        self.b_ok.clicked.connect(self.accept)
        self.b_ok.setDefault(True)
        row.addWidget(b_cancel)
        row.addWidget(self.b_ok)
        lay.addLayout(row)
        self._check(self.name.text())

    def _check(self, text: str) -> None:
        text = text.strip()
        if not is_safe_name(text):
            self.hint.setText(f"<span style='color:{theme.DANGER}'>Utilisez uniquement lettres, "
                              f"chiffres, « _ » et « - ».</span> Suggestion : "
                              f"<b>{sanitize_name(text)}</b>")
            self.b_ok.setEnabled(False)
        elif text in self.existing:
            self.hint.setText(f"<span style='color:{theme.WARNING}'>Un projet local porte déjà "
                              "ce nom.</span>")
            self.b_ok.setEnabled(False)
        else:
            self.hint.setText(f"<span style='color:{theme.SUCCESS}'>Nom compatible avec "
                              "l'API.</span>")
            self.b_ok.setEnabled(True)

    def value(self) -> str:
        return self.name.text().strip()


# ---------------------------------------------------------------------------
class ExportDialog(QDialog):
    def __init__(self, parent, controller):
        super().__init__(parent)
        self.c = controller
        s = controller.settings
        self.setWindowTitle("Exporter le stream")
        self.resize(820, 680)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 16)
        lay.setSpacing(10)
        t = QLabel(f"Exporter « {controller.project.name} »")
        t.setObjectName("PageTitle")
        lay.addWidget(t)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)
        drow = QHBoxLayout()
        self.dest = QComboBox()
        self.dest.addItem(f"Partage UNC — {s.unc_root}", s.unc_root)
        self.dest.addItem(f"Lecteur réseau — {s.windows_path}", s.windows_path)
        if s.custom_export_dir:
            self.dest.addItem(f"Dossier personnalisé — {s.custom_export_dir}",
                              s.custom_export_dir)
        mode_index = {EXPORT_MODE_UNC: 0, EXPORT_MODE_DRIVE: 1,
                      EXPORT_MODE_CUSTOM: 2 if s.custom_export_dir else 0}
        self.dest.setCurrentIndex(mode_index.get(s.export_mode, 0))
        self.dest.currentIndexChanged.connect(self._dest_changed)
        b_other = button("Autre dossier…", "folder")
        b_other.clicked.connect(self._other)
        drow.addWidget(self.dest, 1)
        drow.addWidget(b_other)
        form.addRow("Destination", drow)
        self.target_lbl = QLabel()
        self.target_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        form.addRow("Dossier du stream", self.target_lbl)
        self.net_lbl = QLabel()
        self.net_lbl.setWordWrap(True)
        form.addRow("Disponibilité", self.net_lbl)
        self.valid_lbl = QLabel()
        self.valid_lbl.setWordWrap(True)
        form.addRow("Validation", self.valid_lbl)
        lay.addLayout(form)

        self.legacy = QCheckBox("Écrire aussi phase.json (action API « phase »)")
        self.legacy.setChecked(s.write_legacy_phase_json)
        self.orphans = QCheckBox("Désactiver les phases supprimées du projet (sauvegarde puis "
                                 "retrait de leur JSON)")
        self.orphans.setChecked(s.disable_orphan_phases)
        for cb in (self.legacy, self.orphans):
            cb.toggled.connect(self._invalidate)
            lay.addWidget(cb)
        lay.addWidget(banner("Les fichiers d'état <b>state.json</b>, <b>state_media.json</b>, "
                             "<b>state_view.json</b> et <b>command.txt</b> ne sont jamais "
                             "modifiés. Tout fichier remplacé est d'abord copié dans "
                             "<b>&lt;stream&gt;/_backups/</b>.", "info"))

        self.plan = QTreeWidget()
        self.plan.setHeaderLabels(["Opération", "Fichier"])
        self.plan.setColumnWidth(0, 170)
        self.plan.setRootIsDecorated(False)
        lay.addWidget(self.plan, 2)
        self.result = QPlainTextEdit()
        self.result.setReadOnly(True)
        self.result.setMaximumHeight(160)
        self.result.hide()
        lay.addWidget(self.result, 1)

        row = QHBoxLayout()
        self.status = muted("", wrap=True)
        row.addWidget(self.status, 1)
        self.b_plan = button("Analyser", "eye", tooltip="Simulation : rien n'est écrit")
        self.b_plan.clicked.connect(self._analyse)
        self.b_export = button("Exporter", "export", accent=True)
        self.b_export.clicked.connect(self._export)
        self.b_close = button("Fermer")
        self.b_close.clicked.connect(self.accept)
        row.addWidget(self.b_plan)
        row.addWidget(self.b_export)
        row.addWidget(self.b_close)
        lay.addLayout(row)

        issues = controller.validate()
        n = count(issues)
        self.has_errors = n[ERROR] > 0
        if self.has_errors:
            errs = [str(i) for i in issues if i.severity == ERROR][:6]
            self.valid_lbl.setText(f"<span style='color:{theme.DANGER}'><b>{n[ERROR]} erreur(s)"
                                   "</b> — export impossible :</span><br>" +
                                   "<br>".join(errs))
        else:
            self.valid_lbl.setText(f"<span style='color:{theme.SUCCESS}'><b>Aucune erreur</b>"
                                   f"</span> · {n[WARNING]} avertissement(s)")
        self.dest_ok = False
        self.analysed = False
        self._dest_changed()

    # ----------------------------------------------------------------------
    def root(self) -> str:
        return self.dest.currentData() or ""

    def _other(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Dossier racine « Stream » de destination")
        if d:
            self.dest.addItem(f"Dossier choisi — {d}", d)
            self.dest.setCurrentIndex(self.dest.count() - 1)

    def _invalidate(self) -> None:
        self.analysed = False
        self.plan.clear()
        self._update_buttons()

    def _update_buttons(self) -> None:
        self.b_plan.setEnabled(self.dest_ok and not self.has_errors)
        self.b_export.setEnabled(self.dest_ok and not self.has_errors and self.analysed)

    def _is_network_dest(self) -> bool:
        s = self.c.settings
        return self.root() in (s.unc_root, s.windows_path)

    def _dest_changed(self) -> None:
        self._invalidate()
        root = self.root()
        self.target_lbl.setText(str(Path(root) / self.c.project.name) if root else "—")
        if self.c.settings.offline_mode and self._is_network_dest():
            self.dest_ok = False
            self.net_lbl.setText(f"<span style='color:{theme.MUTED}'>Mode hors ligne : "
                                 "choisissez « Autre dossier… » pour un export local.</span>")
            self._update_buttons()
            return
        self.dest_ok = False
        self.net_lbl.setText("Vérification…")
        self._update_buttons()

        def job():
            p = network.check_path(root, timeout=5)
            w = network.check_write(root, timeout=8) if p.ok else None
            return p, w

        def done(res, err):
            if root != self.root():
                return
            if err:
                self.net_lbl.setText(f"<span style='color:{theme.DANGER}'>{err}</span>")
                return
            p, w = res
            if not p.ok:
                self.net_lbl.setText(f"<span style='color:{theme.DANGER}'>● {p.message}</span> "
                                     f"— {p.detail} Vérifiez le Raspberry Pi, le partage "
                                     "Samba ou le lecteur réseau.")
            elif not w.ok:
                self.net_lbl.setText(f"<span style='color:{theme.DANGER}'>● {w.message}</span> "
                                     f"— {w.detail}")
            else:
                self.dest_ok = True
                self.net_lbl.setText(f"<span style='color:{theme.SUCCESS}'>● Accessible en "
                                     f"écriture</span> — {p.detail}")
                if not self.has_errors:
                    self._analyse()
            self._update_buttons()
        run_async(job, done)

    def _overrides(self, dry: bool) -> dict:
        return dict(dry_run=dry, write_legacy_phase_json=self.legacy.isChecked(),
                    disable_orphan_phases=self.orphans.isChecked())

    def _busy(self, on: bool, text: str = "") -> None:
        for b in (self.b_plan, self.b_export, self.b_close, self.dest):
            b.setEnabled(not on)
        self.status.setText(text)
        if not on:
            self._update_buttons()

    def _analyse(self) -> None:
        root = self.root()
        self._busy(True, "Analyse en cours…")

        def done(report, err):
            self._busy(False)
            self.plan.clear()
            if err:
                self.status.setText(f"<span style='color:{theme.DANGER}'>{err}</span>")
                return
            rows = ([("Écrire", f, theme.ACCENT, "export") for f in report.written] +
                    [("Sauvegarder", f, theme.WARNING, "save") for f in report.backed_up] +
                    [("Retirer (après sauvegarde)", f, theme.DANGER, "trash")
                     for f in report.removed] +
                    [("Inchangé", f, theme.MUTED, "check") for f in report.unchanged] +
                    [("Avertissement", w, theme.WARNING, "alert") for w in report.warnings])
            for op, f, color, ic in rows:
                it = QTreeWidgetItem([op, f])
                it.setIcon(0, icons.icon(ic, color))
                it.setForeground(0, QColor(color))
                it.setToolTip(1, f)
                self.plan.addTopLevelItem(it)
            self.analysed = True
            self.status.setText(f"Simulation : {len(report.written)} écriture(s), "
                                f"{len(report.backed_up)} sauvegarde(s), "
                                f"{len(report.removed)} retrait(s). Rien n'a encore été écrit.")
            self._report = report
            self._update_buttons()
        run_async(lambda: self.c.export(root, **self._overrides(True)), done)

    def _export(self) -> None:
        root = self.root()
        rep = getattr(self, "_report", None)
        if rep and (rep.backed_up or rep.removed):
            if not confirm(self, "Confirmer l'export",
                           f"{len(rep.backed_up)} fichier(s) existant(s) seront remplacés ou "
                           f"retirés après sauvegarde dans _backups/.\n\nContinuer ?",
                           "Exporter"):
                return
        self._busy(True, "Export en cours…")
        stream = self.c.project.name

        def job():
            report = self.c.export(root, **self._overrides(False))
            check = compat.check_stream(root, stream)
            return report, check

        def done(res, err):
            self._busy(False)
            self.result.show()
            if err:
                msg = str(err)
                if not isinstance(err, (ExportError, OSError)):
                    msg = f"Erreur inattendue : {err}"
                elif isinstance(err, OSError):
                    msg = (f"Erreur d'écriture : {err.strerror or err}.\nLa connexion au "
                           "partage a peut-être été interrompue. Les fichiers déjà copiés "
                           "restent en place ; relancez l'export une fois la connexion "
                           "rétablie.")
                self.result.setPlainText(msg)
                self.status.setText(f"<span style='color:{theme.DANGER}'>Échec de "
                                    "l'export.</span>")
                self.c.message.emit("error", "Échec de l'export.")
                return
            report, check = res
            self.result.setPlainText(report.summary() + "\n\n" + check.text())
            ok = check.ok
            self.status.setText(f"<span style='color:{theme.SUCCESS if ok else theme.WARNING}'>"
                                f"Export terminé{' — compatible API' if ok else ' — à vérifier'}"
                                "</span>")
            self.c.message.emit("success" if ok else "warning",
                                f"Stream exporté vers {Path(root) / stream}")
            self.analysed = False
            self._update_buttons()
        run_async(job, done)
