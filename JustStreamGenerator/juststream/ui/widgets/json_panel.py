"""Panneau latéral : aperçu JSON en temps réel + liste de validation."""

from __future__ import annotations

import re

from PySide6.QtCore import QTimer
from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat
from PySide6.QtWidgets import (QApplication, QComboBox, QFileDialog, QGridLayout, QHBoxLayout, QLabel,
                               QPlainTextEdit, QTabWidget, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from ...core import jsonio
from ...core.model import phase_filename, phase_id
from ...core.validation import ERROR, INFO, WARNING, count
from .. import icons, theme
from .common import button, error, muted


def _fmt(color: str, bold: bool = False) -> QTextCharFormat:
    f = QTextCharFormat()
    f.setForeground(QColor(color))
    if bold:
        f.setFontWeight(QFont.Bold)
    return f


class JsonHighlighter(QSyntaxHighlighter):
    RULES = [
        (re.compile(r'"(?:[^"\\]|\\.)*"(?=\s*:)'), _fmt("#7fb4ff")),          # clés
        (re.compile(r':\s*("(?:[^"\\]|\\.)*")'), _fmt("#a5d6a7")),            # chaînes
        (re.compile(r'(?<=[\[,\s])("(?:[^"\\]|\\.)*")(?=\s*[,\]\n])'), _fmt("#a5d6a7")),
        (re.compile(r'\b-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?\b'), _fmt("#f5c26b")),  # nombres
        (re.compile(r'\b(true|false|null)\b'), _fmt("#c792ea", True)),
        (re.compile(r'[{}\[\]]'), _fmt(theme.MUTED)),
    ]

    def highlightBlock(self, text: str) -> None:  # noqa: N802
        for rx, fmt in self.RULES:
            for m in rx.finditer(text):
                g = 1 if rx.groups else 0
                self.setFormat(m.start(g), m.end(g) - m.start(g), fmt)
        # Les clés en dernier pour ne pas être recolorées
        for m in self.RULES[0][0].finditer(text):
            self.setFormat(m.start(), m.end() - m.start(), self.RULES[0][1])


class JsonPanel(QWidget):
    def __init__(self, controller, parent=None):
        super().__init__(parent)
        self.c = controller
        self.setMinimumWidth(300)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 10)
        self.tabs = QTabWidget()
        lay.addWidget(self.tabs)

        # --- onglet JSON
        jw = QWidget()
        jl = QVBoxLayout(jw)
        jl.setContentsMargins(0, 8, 0, 0)
        top = QHBoxLayout()
        self.phase_combo = QComboBox()
        self.phase_combo.setToolTip("Phase affichée")
        self.phase_combo.currentIndexChanged.connect(self._render)
        self.file_label = muted("", wrap=False)
        top.addWidget(self.phase_combo, 1)
        top.addWidget(self.file_label)
        jl.addLayout(top)
        self.editor = QPlainTextEdit()
        self.editor.setReadOnly(True)
        self.editor.setLineWrapMode(QPlainTextEdit.NoWrap)
        mono = QFont("Consolas")
        mono.setStyleHint(QFont.Monospace)
        mono.setPointSize(9)
        self.editor.setFont(mono)
        self.highlighter = JsonHighlighter(self.editor.document())
        jl.addWidget(self.editor, 1)
        row = QGridLayout()
        row.setSpacing(6)
        b_copy = button("Copier", "copy", tooltip="Copier le JSON dans le presse-papiers")
        b_copy.clicked.connect(self._copy)
        b_check = button("Vérifier", "check", tooltip="Vérifier la validité (F5)")
        b_check.clicked.connect(self.run_validation)
        b_imp = button("Importer…", "import", tooltip="Importer un JSON de phase existant")
        b_imp.clicked.connect(lambda: self.c.navigate.emit("action:import_json"))
        b_exp = button("Exporter…", "export", tooltip="Enregistrer ce JSON dans un fichier")
        b_exp.clicked.connect(self._export_file)
        for i, b in enumerate((b_copy, b_check, b_imp, b_exp)):
            row.addWidget(b, i // 2, i % 2)
        jl.addLayout(row)
        self.tabs.addTab(jw, icons.icon("code"), "JSON")

        # --- onglet validation
        vw = QWidget()
        vl = QVBoxLayout(vw)
        vl.setContentsMargins(0, 8, 0, 0)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        vl.addWidget(self.summary)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Emplacement", "Message"])
        self.tree.setRootIsDecorated(False)
        self.tree.setWordWrap(True)
        self.tree.setColumnWidth(0, 150)
        vl.addWidget(self.tree, 1)
        b_val = button("Relancer la vérification", "refresh")
        b_val.clicked.connect(self.run_validation)
        vl.addWidget(b_val)
        self.tabs.addTab(vw, icons.icon("alert"), "Validation")

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self.refresh)
        controller.data_changed.connect(lambda _s: self._timer.start())
        controller.project_changed.connect(self._timer.start)
        controller.phase_selected.connect(self._sync_phase)
        controller.settings_changed.connect(self._timer.start)
        self.refresh()

    # ----------------------------------------------------------------------
    def _sync_phase(self, index: int) -> None:
        if 0 <= index < self.phase_combo.count():
            self.phase_combo.setCurrentIndex(index)

    def refresh(self) -> None:
        p = self.c.project
        self.phase_combo.blockSignals(True)
        self.phase_combo.clear()
        if p:
            for i, _ in enumerate(p.phases):
                self.phase_combo.addItem(f"{phase_id(i)}  —  {phase_filename(i)}")
            self.phase_combo.setCurrentIndex(min(self.c.phase_index, len(p.phases) - 1))
        self.phase_combo.blockSignals(False)
        self._render()
        self.run_validation()

    def current_text(self) -> str:
        p = self.c.project
        i = self.phase_combo.currentIndex()
        if not p or not (0 <= i < len(p.phases)):
            return ""
        try:
            return jsonio.dumps(p.phases[i].to_dict())
        except (TypeError, ValueError) as exc:
            return f"// JSON impossible à générer : {exc}"

    def _render(self) -> None:
        text = self.current_text()
        sb = self.editor.verticalScrollBar().value()
        self.editor.setPlainText(text)
        self.editor.verticalScrollBar().setValue(sb)
        p = self.c.project
        i = self.phase_combo.currentIndex()
        self.file_label.setText(f"{p.name}/phases/{phase_id(i)}/" if p and i >= 0 else "")

    def run_validation(self) -> None:
        issues = self.c.validate()
        self.tree.clear()
        colors = {ERROR: theme.DANGER, WARNING: theme.WARNING, INFO: theme.MUTED}
        names = {ERROR: "alert", WARNING: "alert", INFO: "check"}
        order = {ERROR: 0, WARNING: 1, INFO: 2}
        for iss in sorted(issues, key=lambda x: order[x.severity]):
            it = QTreeWidgetItem([iss.location, iss.message])
            it.setIcon(0, icons.icon(names[iss.severity], colors[iss.severity]))
            it.setForeground(1, QColor(colors[iss.severity] if iss.severity != INFO
                                       else theme.TEXT))
            it.setToolTip(1, iss.message)
            self.tree.addTopLevelItem(it)
        n = count(issues)
        if not self.c.project:
            self.summary.setText("Aucun stream ouvert.")
        elif n[ERROR]:
            self.summary.setText(f"<b style='color:{theme.DANGER}'>{n[ERROR]} erreur(s)</b> "
                                 f"bloquante(s) · {n[WARNING]} avertissement(s) · "
                                 f"{n[INFO]} info(s)")
        else:
            self.summary.setText(f"<b style='color:{theme.SUCCESS}'>JSON valide</b> · "
                                 f"{n[WARNING]} avertissement(s) · {n[INFO]} info(s)")
        self.tabs.setTabText(1, f"Validation ({n[ERROR]}/{n[WARNING]})" if self.c.project
                             else "Validation")

    def _copy(self) -> None:
        QApplication.clipboard().setText(self.current_text())
        self.c.message.emit("success", "JSON copié dans le presse-papiers.")

    def _export_file(self) -> None:
        text = self.current_text()
        if not text:
            return
        i = max(0, self.phase_combo.currentIndex())
        path, _ = QFileDialog.getSaveFileName(self, "Exporter le JSON de la phase",
                                              phase_filename(i), "JSON (*.json)")
        if not path:
            return
        try:
            jsonio.write_text_atomic(path, text)
            self.c.message.emit("success", f"JSON enregistré : {path}")
        except OSError as exc:
            error(self, "Export impossible", f"Impossible d'écrire le fichier :\n{exc}")

