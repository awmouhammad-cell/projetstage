"""Intégration avec le VRAI code PHP fourni (api.txt / function.txt / config.txt).

Les fichiers PHP sont exécutés tels quels (PHP CLI) ; seul STREAM_ROOT est
redirigé vers un dossier temporaire. Ignoré si PHP n'est pas installé.
"""

import json
from pathlib import Path

from conftest import strip_v2, REFERENCE
from juststream.core.exporter import ExportOptions, export_project
from juststream.core.project_store import add_media_file, import_phase_json, new_phase, new_project
from test_core import MINI_PDF


def _opts(settings, **kw):
    return ExportOptions(host=settings.host, share_name=settings.share_name, **kw)


def test_php_detects_exported_streams_and_phases(php, settings, stream_root):
    project = new_project("stream1")
    project.phases += [new_phase(), new_phase()]
    export_project(project, stream_root, _opts(settings))
    export_project(new_project("stream10"), stream_root, _opts(settings))
    export_project(new_project("stream2"), stream_root, _opts(settings))
    data = php.call_json(action="streams")
    assert data["success"] is True
    names = [s["name"] for s in data["streams"]]
    assert names == ["stream1", "stream2", "stream10"]          # tri naturel PHP
    s1 = data["streams"][0]
    assert [p["id"] for p in s1["phases"]] == ["p01", "p02", "p03"]
    assert all(p["valid"] and p["error"] is None for p in s1["phases"])


def test_php_reads_boxes_by_index(php, settings, stream_root):
    project = new_project("stream1")
    v = project.phases[0].views["intv1_only"]          # 1re vue = vue courante par défaut
    v.boxes[2].x = -8.25
    v.boxes[2].source = "7"
    v.boxes[2].on_air = True
    v.boxes[3].crop_enable = True
    v.boxes[3].crop_left = 4.5
    export_project(project, stream_root, _opts(settings))
    q = dict(stream="stream1", phase="p01")
    assert php.call(action="view_get_current", **q) == "intv1_only"
    assert php.call(action="view_get_box3_x", **q) == "-8.25"
    assert php.call(action="view_get_box3_source", **q) == "7"
    assert php.call(action="view_get_box3_on_air", **q) == "true"
    assert php.call(action="view_get_box4_crop_enable", **q) == "true"
    assert php.call(action="view_get_box4_crop_left", **q) == "4.5"
    assert php.call(action="view_get_box1_size", **q) == "1"
    assert php.call(action="view_get_transition_rate_ms", **q) == "600"
    assert php.call(action="view_get_transition_easing", **q) == "Linear"
    loaded = php.call_json(action="view_load_current", **q)
    assert loaded["success"] and len(loaded["boxes"]) == 4


def test_php_media_unc_matches_json(php, settings, stream_root, tmp_path):
    project = new_project("stream1")
    pdf = tmp_path / "pdf.pdf"
    pdf.write_bytes(MINI_PDF)
    m = add_media_file(project, project.phases[0], str(pdf), settings)
    export_project(project, stream_root, _opts(settings))
    unc = php.call(action="media_get_unc", stream="stream1")
    assert unc == m.path == r"\\10.1.1.94\Stream\stream1\medias\pdf.pdf"
    assert php.call(action="media_get_command", stream="stream1") == \
        f"Start-Process -FilePath '{m.path}'"


def test_php_reference_roundtrip(php, settings, stream_root, tmp_path):
    """phase_1.json importé puis réexporté est lu à l'identique par PHP."""
    project = import_phase_json(REFERENCE, settings.host, settings.share_name)
    pdf = tmp_path / "pdf.pdf"
    pdf.write_bytes(MINI_PDF)
    project.media_sources["pdf.pdf"] = str(pdf)
    export_project(project, stream_root, _opts(settings, write_legacy_phase_json=True))
    exported = stream_root / "stream1/phases/p01/phase_1.json"
    assert strip_v2(json.loads(exported.read_text("utf-8"))) == json.loads(REFERENCE.read_text("utf-8"))
    # L'API d'origine (action "phase" : phase.json seulement, option d'export activée ici)
    # lit le JSON V2 sans erreur : les champs V2 sont simplement ignorés par l'ancienne API.
    data = php.call_json(action="phase", stream="stream1", phase="p01")
    assert data["success"] and data["data"] == json.loads(exported.read_text("utf-8"))


def test_php_phase_action_without_legacy_file(php, settings, stream_root):
    export_project(new_project("stream1"), stream_root, _opts(settings))
    data = php.call_json(action="phase", stream="stream1", phase="p01")
    assert data["success"] is False            # incohérence documentée de l'API


def test_export_does_not_touch_state_written_by_php(php, settings, stream_root):
    project = new_project("stream1")
    project.phases.append(new_phase())
    export_project(project, stream_root, _opts(settings))
    # La régie navigue : PHP écrit ses fichiers d'état
    assert php.call(action="stream_get_next") == "stream1"
    assert php.call(action="phase_get_next", stream="stream1") == "p02"
    assert php.call(action="view_next", stream="stream1", phase="p02") == "intv1_media"
    states = {p: p.read_bytes() for p in Path(stream_root).rglob("state*.json")}
    assert len(states) == 3
    project.phases[1].primary_speaker.name = "Modifié"
    export_project(project, stream_root, _opts(settings))
    for p, content in states.items():
        assert p.read_bytes() == content
    assert php.call(action="phase_get_current", stream="stream1") == "p02"
    assert php.call(action="view_get_current", stream="stream1", phase="p02") == "intv1_media"
