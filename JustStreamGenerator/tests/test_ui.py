"""Tests de l'interface (Qt hors écran). Aucune boîte de dialogue modale n'est ouverte."""

import json
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from conftest import REFERENCE, strip_v2  # noqa: E402
from test_core import MINI_PDF  # noqa: E402


@pytest.fixture(scope="module")
def app():
    from juststream.ui import theme
    a = QApplication.instance() or QApplication([])
    theme.apply_theme(a)
    return a


@pytest.fixture
def window(app, settings, stream_root):
    from juststream.core.settings import EXPORT_MODE_CUSTOM
    from juststream.ui.controller import AppController
    from juststream.ui.main_window import MainWindow
    settings.export_mode = EXPORT_MODE_CUSTOM
    settings.custom_export_dir = str(stream_root)
    settings.offline_mode = True            # pas de vérification réseau en tâche de fond
    c = AppController(settings)
    w = MainWindow(c)
    w.show()
    yield w
    c.set_dirty(False)
    w.close()


def pump(app, n=10):
    for _ in range(n):
        app.processEvents()


def wait_json_panel(app, window, timeout=5.0):
    """Attend l'actualisation différée (250 ms) du panneau JSON."""
    import time
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        pump(app)
        if not window.json_panel._timer.isActive():
            pump(app)
            return
        time.sleep(0.02)


def test_all_pages_without_project(app, window):
    for key in window.pages:
        window.go(key)
        pump(app)
        assert window.stack.currentWidget() is window.pages[key]
    assert not window.b_export.isEnabled()


def test_all_pages_with_reference(app, window):
    c = window.c
    c.import_phase_json(str(REFERENCE))
    for key in window.pages:
        window.go(key)
        pump(app)
    wait_json_panel(app, window)
    # V1 importé : affiché au format V2 (migration), sans rien perdre
    shown = json.loads(window.json_panel.current_text())
    assert shown["version"] == "2.0" and strip_v2(shown) == json.loads(REFERENCE.read_text(encoding="utf-8"))
    assert "valide" in window.json_panel.summary.text()


def test_create_stream_phases_and_save(app, window, settings):
    c = window.c
    c.new_project("ui_stream")
    window.go("phases")
    pump(app)
    page = window.pages["phases"]
    page._add()
    page._add()
    assert len(c.project.phases) == 3 and c.phase_index == 2
    page._move(-1)
    assert c.phase_index == 1
    c.undo()
    assert c.phase_index <= 2
    assert window.save() is True
    assert (settings and c.project.local_dir)
    assert not c.dirty


def test_media_import_and_scene_link(app, window, tmp_path):
    c = window.c
    c.new_project("s1")
    pdf = tmp_path / "Mon doc.pdf"
    pdf.write_bytes(MINI_PDF)
    window.go("medias")
    pump(app)
    window.pages["medias"].add_files([str(pdf)])
    m = c.phase.media[0]
    assert m.file_name == "Mon_doc.pdf"
    assert m.path == r"\\10.1.1.94\Stream\s1\medias\Mon_doc.pdf"
    window.go("scenes")
    pump(app)
    sc = window.pages["scenes"]
    sc.list.setCurrentRow(0)
    sc._set("media", m.name)
    sc._set("view", "intv1_media")
    assert c.phase.scenes[0].media == m.name
    # renommer le média met à jour la scène
    window.go("medias")
    pump(app)
    mp = window.pages["medias"]
    mp.name.setText("doc")
    mp._rename()
    assert c.phase.scenes[0].media == "doc"


def test_supersource_edit_undo_redo(app, window):
    c = window.c
    c.import_phase_json(str(REFERENCE))
    window.go("supersource")
    pump(app)
    page = window.pages["supersource"]
    page.view_combo.setCurrentIndex(page.view_combo.findData("intv1_media"))
    page._select_box(2)
    page._moved(2, -8, 4.5)
    page._moved(2, -7.5, 4.5)               # fusionné avec le déplacement précédent
    page._interaction_done()
    page._resized(2, 0.5)
    page._interaction_done()
    page._set("source", "7")
    box = c.phase.views["intv1_media"].boxes[2]
    assert (box.x, box.y, box.size, box.source) == (-7.5, 4.5, 0.5, "7")
    c.undo()
    c.undo()
    box = c.phase.views["intv1_media"].boxes[2]
    assert (box.x, box.size, box.source) == (-7.5, 1, "3")
    c.undo()
    box = c.phase.views["intv1_media"].boxes[2]
    assert box.x == 17.28
    c.redo()
    assert c.phase.views["intv1_media"].boxes[2].x == -7.5
    page._reset()
    b = c.phase.views["intv1_media"].boxes[2]
    assert (b.x, b.y, b.size) == (0, 0, 1)
    window.json_panel.refresh()
    data = json.loads(window.json_panel.current_text())
    assert [x["box"] for x in data["views"]["intv1_media"]["boxes"]] == [1, 2, 3, 4]


def test_canvas_mouse_drag(app, window):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    c = window.c
    c.new_project("drag")
    window.go("supersource")
    pump(app)
    page = window.pages["supersource"]
    canvas = page.canvas
    canvas.resize(800, 450)
    pump(app)
    page._select_box(0)
    start = canvas.visible_qrect(0).center().toPoint()
    QTest.mousePress(canvas, Qt.LeftButton, Qt.NoModifier, start)
    QTest.mouseMove(canvas, start + QPoint(80, 0))
    QTest.mouseRelease(canvas, Qt.LeftButton, Qt.NoModifier, start + QPoint(80, 0))
    pump(app)
    b = c.phase.views["intv1_only"].boxes[0]
    assert b.x != 16 and isinstance(b.x, (int, float))


def test_export_from_controller(app, window, stream_root):
    c = window.c
    c.new_project("exp")
    rep = c.export(str(stream_root))
    assert (stream_root / "exp/phases/p01/phase_1.json").is_file()
    assert not rep.dry_run


def test_view_rename_updates_scenes(app, window):
    c = window.c
    c.import_phase_json(str(REFERENCE))
    ph = c.phase
    n = c.mutate("rename", lambda: ph.rename_view("intv1_only", "solo"))
    assert n == 1 and ph.scenes[1].view == "solo"
    assert not any(i.severity == "error" for i in c.validate())


def test_v2_scene_id_overlays_and_speaker_function(app, window):
    c = window.c
    c.new_project("v2ui")
    window.go("scenes")
    pump(app)
    sc = window.pages["scenes"]
    sc._add()
    s = c.phase.scenes[-1]
    assert s.id == "scene_02" and s.overlays["media"] is False
    sc.sid.setText("bad id!")                       # refusé par le validateur de saisie
    sc.sid.setText("intro")
    sc._set_id()
    assert s.id == "intro"
    sc.ov_boxes["horloge"].setChecked(False)
    assert s.overlays["horloge"] is False
    sc._duplicate()
    assert c.phase.scenes[-1].id == "intro_copie"
    window.go("speaker")
    pump(app)
    sp = window.pages["speaker"]
    sp.function.setText("Présentateur")
    sp._function("Présentateur")
    wait_json_panel(app, window)
    d = json.loads(window.json_panel.current_text())
    assert d["version"] == "2.0" and d["intv1"]["function"] == "Présentateur"
    assert [x["id"] for x in d["scenes"]] == ["scene_01", "intro", "intro_copie"]
    assert d["scenes"][1]["overlays"]["horloge"] is False
    assert not any(i.severity == "error" for i in c.validate())
