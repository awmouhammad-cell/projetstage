"""Point d'entrée de l'application."""

from __future__ import annotations

import sys
import traceback


def self_check() -> int:
    """Vérification rapide (utile après compilation PyInstaller) : ressources + modèle."""
    from .core import jsonio
    from .core.model import Phase
    from .core.project_store import reference_phase_dict, resource_path
    data = reference_phase_dict()
    text = jsonio.dumps(Phase.from_dict(data).to_dict())
    same = text == resource_path("reference_phase.json").read_text(encoding="utf-8")
    print(f"JustStream Generator : ressources OK, réexport de référence identique = {same}")
    return 0 if same else 1


def main(argv: list[str] | None = None) -> int:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QApplication, QMessageBox

    from .core import constants as C
    from .ui import theme
    from .ui.main_window import MainWindow

    argv = list(sys.argv if argv is None else argv)
    if "--check" in argv:
        return self_check()
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(argv)
    app.setApplicationName(C.APP_NAME)
    app.setOrganizationName(C.ORG_NAME)
    app.setApplicationVersion(C.APP_VERSION)
    app.setFont(QFont("Segoe UI", 10))
    theme.apply_theme(app)

    def excepthook(exc_type, exc, tb):
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        sys.stderr.write(text)
        box = QMessageBox()
        box.setIcon(QMessageBox.Critical)
        box.setWindowTitle("Erreur inattendue")
        box.setText("Une erreur inattendue s'est produite. Votre travail n'est pas perdu : "
                    "enregistrez le projet puis redémarrez le logiciel si besoin.")
        box.setDetailedText(text)
        box.exec()

    sys.excepthook = excepthook

    from PySide6.QtGui import QIcon

    from .core.project_store import resource_path
    app.setWindowIcon(QIcon(str(resource_path("app.png"))))
    win = MainWindow()
    win.show()
    # Argument optionnel : dossier de projet à ouvrir
    if len(argv) > 1:
        win._open_path(argv[1], confirmed=True)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
