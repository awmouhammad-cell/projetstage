"""Prévisualisation des médias selon leur format."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QPlainTextEdit, QStackedWidget,
                               QVBoxLayout, QWidget)

from ...core.paths import media_kind
from .. import icons, theme
from .common import button, muted


class _ScaledLabel(QLabel):
    def __init__(self):
        super().__init__()
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumSize(200, 140)
        self._pm: QPixmap | None = None

    def set_pixmap(self, pm: QPixmap | None) -> None:
        self._pm = pm
        self._apply()

    def resizeEvent(self, e):  # noqa: N802
        super().resizeEvent(e)
        self._apply()

    def _apply(self) -> None:
        if self._pm and not self._pm.isNull():
            self.setPixmap(self._pm.scaled(self.size(), Qt.KeepAspectRatio,
                                           Qt.SmoothTransformation))
        else:
            self.clear()


class MediaPreview(QWidget):
    """Affiche une image, une page de PDF, une vidéo ou un texte."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.path: str | None = None
        self.pdf_doc = None
        self.player = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.stack = QStackedWidget()
        self.stack.setMinimumHeight(220)
        self.stack.setStyleSheet("background: #050608; border-radius: 10px;")
        lay.addWidget(self.stack, 1)

        self.image = _ScaledLabel()
        self.stack.addWidget(self.image)                 # 0
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.stack.addWidget(self.text)                  # 1
        self.placeholder = QWidget()
        pl = QVBoxLayout(self.placeholder)
        pl.addStretch()
        self.ph_icon = QLabel()
        self.ph_icon.setAlignment(Qt.AlignCenter)
        pl.addWidget(self.ph_icon)
        self.ph_text = muted("")
        self.ph_text.setAlignment(Qt.AlignCenter)
        pl.addWidget(self.ph_text)
        pl.addStretch()
        self.stack.addWidget(self.placeholder)           # 2
        self.video_host = QWidget()
        self.video_layout = QVBoxLayout(self.video_host)
        self.video_layout.setContentsMargins(0, 0, 0, 0)
        self.stack.addWidget(self.video_host)            # 3

        bar = QHBoxLayout()
        self.info = muted("", wrap=False)
        bar.addWidget(self.info, 1)
        self.b_play = button("Lecture", "play")
        self.b_play.clicked.connect(self._toggle_play)
        self.b_play.hide()
        self.b_open = button("Ouvrir", "eye", tooltip="Ouvrir avec l'application par défaut")
        self.b_open.clicked.connect(self._open_external)
        bar.addWidget(self.b_play)
        bar.addWidget(self.b_open)
        lay.addLayout(bar)
        self.clear()

    # ----------------------------------------------------------------------
    def clear(self, message: str = "Aucun média sélectionné") -> None:
        self._stop_video()
        self.path = None
        self.ph_icon.setPixmap(icons.pixmap("media", 48, theme.MUTED))
        self.ph_text.setText(message)
        self.stack.setCurrentIndex(2)
        self.info.setText("")
        self.b_open.setEnabled(False)

    def pdf_page_count(self) -> int:
        if self.pdf_doc is not None:
            try:
                return int(self.pdf_doc.pageCount())
            except Exception:  # noqa: BLE001
                return 0
        return 0

    def show_file(self, path: str | None, page: int = 1) -> None:
        self._stop_video()
        if not path or not Path(path).is_file():
            self.clear("Fichier source introuvable" if path else "Fichier source inconnu")
            self.path = path
            return
        self.path = path
        self.b_open.setEnabled(True)
        ext = Path(path).suffix.lower().lstrip(".")
        kind = media_kind(ext)
        size_kb = Path(path).stat().st_size / 1024
        size = f"{size_kb / 1024:.1f} Mo" if size_kb > 1024 else f"{size_kb:.0f} Ko"
        self.info.setText(f"{Path(path).name} · {size}")
        if kind == "image":
            img = QImage(path)
            if img.isNull():
                return self._placeholder("media", "Image illisible")
            self.image.set_pixmap(QPixmap.fromImage(img))
            self.info.setText(self.info.text() + f" · {img.width()}×{img.height()}")
            self.stack.setCurrentIndex(0)
        elif kind == "pdf":
            self._show_pdf(path, page)
        elif kind == "text":
            from ...core.project_store import read_text_file
            self.text.setPlainText(read_text_file(Path(path))[:20000])
            self.stack.setCurrentIndex(1)
        elif kind == "video":
            self._show_video(path)
        else:
            self._placeholder("file", f"Aperçu non disponible pour .{ext}\n"
                                      "Utilisez « Ouvrir » pour vérifier le fichier.")

    def _placeholder(self, icon_name: str, text: str) -> None:
        self.ph_icon.setPixmap(icons.pixmap(icon_name, 48, theme.MUTED))
        self.ph_text.setText(text)
        self.stack.setCurrentIndex(2)

    # --- PDF --------------------------------------------------------------
    def _show_pdf(self, path: str, page: int) -> None:
        try:
            from PySide6.QtPdf import QPdfDocument
        except ImportError:
            return self._placeholder("pdf", "Module PDF indisponible")
        if self.pdf_doc is None:
            self.pdf_doc = QPdfDocument(self)
        self.pdf_doc.close()
        self.pdf_doc.load(path)
        n = self.pdf_page_count()
        if n <= 0:
            return self._placeholder("pdf", "PDF illisible ou protégé")
        idx = max(0, min(n - 1, page - 1))
        size = self.pdf_doc.pagePointSize(idx)
        scale = 1600 / max(1.0, size.width())
        img = self.pdf_doc.render(idx, QSize(int(size.width() * scale),
                                             int(size.height() * scale)))
        if img.isNull():
            return self._placeholder("pdf", "Rendu de la page impossible")
        page_img = QImage(img.size(), QImage.Format_RGB32)
        page_img.fill(Qt.white)                 # les pages PDF ont un fond transparent
        painter = QPainter(page_img)
        painter.drawImage(0, 0, img)
        painter.end()
        self.image.set_pixmap(QPixmap.fromImage(page_img))
        self.info.setText(self.info.text() + f" · page {idx + 1}/{n}")
        self.stack.setCurrentIndex(0)

    # --- vidéo ------------------------------------------------------------
    def _show_video(self, path: str) -> None:
        try:
            from PySide6.QtMultimedia import QMediaPlayer
            from PySide6.QtMultimediaWidgets import QVideoWidget
        except ImportError:
            return self._placeholder("video", "Lecture vidéo indisponible")
        if self.player is None:
            self.player = QMediaPlayer(self)
            self.video_widget = QVideoWidget()
            self.video_layout.addWidget(self.video_widget)
            self.player.setVideoOutput(self.video_widget)
        self.player.setSource(QUrl.fromLocalFile(path))
        self.stack.setCurrentIndex(3)
        self.b_play.show()
        self.b_play.setText("Lecture")

    def _toggle_play(self) -> None:
        if not self.player:
            return
        from PySide6.QtMultimedia import QMediaPlayer
        if self.player.playbackState() == QMediaPlayer.PlayingState:
            self.player.pause()
            self.b_play.setText("Lecture")
        else:
            self.player.play()
            self.b_play.setText("Pause")

    def _stop_video(self) -> None:
        self.b_play.hide()
        if self.player is not None:
            self.player.stop()

    def _open_external(self) -> None:
        if self.path:
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.path))
