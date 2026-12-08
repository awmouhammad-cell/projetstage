"""Tests du cœur métier (sans interface)."""

import json
import os
from pathlib import Path

import pytest

from conftest import REFERENCE, REFERENCE_V2, strip_v2
from juststream.core import jsonio, network
from juststream.core import supersource as SS
from juststream.core.compat import check_stream
from juststream.core.exporter import (ExportError, ExportOptions, ProtectedFileError,
                                      _guard, export_project)
from juststream.core.model import Box, Phase, Scene
from juststream.core.project_store import (add_media_file, import_phase_json,
                                           import_stream_folder, new_phase, new_project,
                                           open_project, save_project)
from juststream.core.undo import SnapshotHistory
from juststream.core.validation import ERROR, has_errors, validate_phase, validate_project

MINI_PDF = (b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
            b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
            b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 100]>>endobj\n"
            b"trailer<</Root 1 0 R>>\n%%EOF\n")


def opts(settings, **kw):
    return ExportOptions(host=settings.host, share_name=settings.share_name, **kw)


# ---------------------------------------------------------------- import/export
def test_reference_import_and_reexport_is_lossless():
    original_text = REFERENCE.read_text(encoding="utf-8")
    original = json.loads(original_text)
    phase = Phase.from_dict(jsonio.loads(original_text).data)
    # V1 -> V2 : seules les informations V2 sont ajoutées, rien n'est perdu ni modifié
    out = phase.to_dict()
    assert strip_v2(out) == original
    assert out["version"] == "2.0" and list(out)[0] == "version"
    assert [s["id"] for s in out["scenes"]] == ["scene_01", "scene_02"]
    assert out["scenes"][0]["overlays"]["media"] is True and out["scenes"][1]["overlays"]["media"] is False
    assert phase.source_version == "1" and len(phase.migration_notes) == 2
    # Un fichier V2 est réexporté octet pour octet (UTF-8 sans BOM, indentation 2, saut de ligne final)
    v2_text = REFERENCE_V2.read_text(encoding="utf-8")
    assert jsonio.dumps(Phase.from_dict(jsonio.loads(v2_text).data).to_dict()) == v2_text
    # et la migration est stable : V1 migré puis relu = identique
    assert jsonio.dumps(Phase.from_dict(json.loads(jsonio.dumps(out))).to_dict()) == jsonio.dumps(out)
    # types conservés
    box3 = phase.views["intv1_media"].boxes[2]
    assert box3.x == 17.28 and isinstance(box3.source, str) and box3.source == "3"
    assert phase.views["intv1_only"].boxes[0].x == 16 and isinstance(
        phase.views["intv1_only"].boxes[0].x, int)
    assert not has_errors(validate_phase(phase))


def test_unknown_fields_are_preserved():
    data = json.loads(REFERENCE.read_text(encoding="utf-8"))
    data["custom_root"] = {"a": [1, 2]}
    data["intv1"]["extra"] = "x"
    data["media"][0]["mime"] = "application/pdf"
    data["scenes"][1]["duration"] = 12
    data["views"]["intv1_only"]["label"] = "Solo"
    data["views"]["intv1_only"]["boxes"][2]["border"] = {"w": 2}
    data["intv2"] = {"name": "invité", "bgccolor": "112233", "box": 2}
    phase = Phase.from_dict(json.loads(json.dumps(data)))
    phase.primary_speaker.name = "Momo"           # modification d'un champ connu
    out = phase.to_dict()
    data["intv1"]["name"] = "Momo"
    assert strip_v2(out) == data
    assert list(out.keys()) == ["version"] + list(data.keys())  # ordre des clés conservé
    assert out["scenes"][1]["duration"] == 12 and out["intv2"]["name"] == "invité"


def test_unc_path_serialization(settings, tmp_path):
    project = new_project("stream1")
    pdf = tmp_path / "pdf.pdf"
    pdf.write_bytes(MINI_PDF)
    m = add_media_file(project, project.phases[0], str(pdf), settings)
    assert m.path == r"\\10.1.1.94\Stream\stream1\medias\pdf.pdf"
    text = jsonio.dumps(project.phases[0].to_dict())
    assert '"\\\\\\\\10.1.1.94\\\\Stream\\\\stream1\\\\medias\\\\pdf.pdf"' in text
    assert json.loads(text)["media"][0]["path"] == m.path


# ---------------------------------------------------------------- création
def test_create_new_stream_is_valid(settings):
    project = new_project("mon_stream")
    issues = validate_project(project, settings)
    assert not has_errors(issues), [str(i) for i in issues]
    phase = project.phases[0]
    assert phase.template == "run_1people_1media"
    assert list(phase.views) == ["intv1_only", "intv1_media"]
    assert phase.themes == ["red", "blue"]
    assert [b.box for b in phase.views["intv1_media"].boxes] == [1, 2, 3, 4]


def test_invalid_stream_name_is_rejected(settings):
    project = new_project("mon stream été")
    assert has_errors(validate_project(project, settings))


def test_multiple_phases_local_save_and_reopen(settings):
    project = new_project("stream2")
    project.phases.append(new_phase())
    project.phases.append(new_phase())
    project.phases[2].primary_speaker.name = "Troisième"
    report = save_project(project, settings)
    root = Path(settings.workspace_dir) / "stream2"
    for i in (1, 2, 3):
        assert (root / "phases" / f"p0{i}" / f"phase_{i}.json").is_file()
    assert report.written
    reopened = open_project(root, settings)
    assert len(reopened.phases) == 3
    assert reopened.phases[2].primary_speaker.name == "Troisième"


def test_add_pdf_media_and_export(settings, stream_root, tmp_path):
    project = new_project("stream1")
    phase = project.phases[0]
    pdf = tmp_path / "source" / "Présentation d'équipe.pdf"
    pdf.parent.mkdir()
    pdf.write_bytes(MINI_PDF)
    m = add_media_file(project, phase, str(pdf), settings)
    assert m.file_name == "Presentation_dequipe.pdf"        # pas d'apostrophe
    m.page = 3
    m.focus_top = [100, 20, 400, 250]
    phase.scenes[0].media = m.name
    phase.scenes[0].view = "intv1_media"
    export_project(project, stream_root, opts(settings))
    copied = stream_root / "stream1" / "medias" / m.file_name
    assert copied.read_bytes() == MINI_PDF
    data = json.loads((stream_root / "stream1/phases/p01/phase_1.json").read_text("utf-8"))
    assert data["media"][0]["page"] == 3
    assert data["media"][0]["focus_top"] == [100, 20, 400, 250]


def test_unsupported_media_extension(settings, tmp_path):
    project = new_project("s")
    f = tmp_path / "x.exe"
    f.write_bytes(b"x")
    with pytest.raises(ValueError):
        add_media_file(project, project.phases[0], str(f), settings)


# ---------------------------------------------------------------- SuperSource
def test_modify_box_and_four_boxes_order(settings, stream_root):
    project = new_project("stream1")
    view = project.phases[0].views["intv1_media"]
    view.boxes[2].x = -8.5
    view.boxes[2].size = 0.5
    view.boxes[2].source = "7"
    export_project(project, stream_root, opts(settings))
    data = json.loads((stream_root / "stream1/phases/p01/phase_1.json").read_text("utf-8"))
    boxes = data["views"]["intv1_media"]["boxes"]
    assert [b["box"] for b in boxes] == [1, 2, 3, 4]
    assert boxes[2]["x"] == -8.5 and boxes[2]["size"] == 0.5 and boxes[2]["source"] == "7"
    assert list(boxes[0].keys()) == ["box", "on_air", "source", "size", "x", "y",
                                     "crop_enable", "crop_top", "crop_bottom",
                                     "crop_left", "crop_right"]


def test_box_order_and_types_validation():
    phase = new_phase()
    v = phase.views["intv1_only"]
    v.boxes[0], v.boxes[1] = v.boxes[1], v.boxes[0]
    v.boxes[3].source = 7
    v.boxes[2].x = "abc"
    msgs = [str(i) for i in validate_phase(phase) if i.severity == ERROR]
    assert any("l'ordre doit" in m for m in msgs)
    assert any("source doit être une chaîne" in m for m in msgs)
    assert any("x doit être un nombre" in m for m in msgs)
    v.boxes.pop()
    assert any("3 box(es)" in str(i) for i in validate_phase(phase))
    v.ensure_four_boxes()
    assert [b.box for b in v.boxes] == [1, 2, 3, 4]


def test_mapper_roundtrip():
    m = SS.Mapper(1600, 900)
    r = m.box_rect(16, 0, 1)                       # box 1 de la référence
    assert (r.left, r.top, r.width, r.height) == (800, 0, 1600, 900)
    r = m.box_rect(-8, 4.5, 0.5)                   # quart haut-gauche
    assert (r.left, r.top, r.width, r.height) == (0, 0, 800, 450)
    assert m.position_from_rect_center(400, 225) == (-8, 4.5)
    v = m.visible_rect(0, 0, 1, True, 0, 0, 16, 0)  # crop moitié gauche
    assert (v.left, v.width) == (800, 800)
    assert SS.round_value(17.280000001) == 17.28 and SS.round_value(16.0) == 16


# ---------------------------------------------------------------- références
def test_scene_view_references_and_rename():
    phase = new_phase()
    phase.scenes.append(Scene(name="b", view="inexistante", media="nope", theme="green"))
    errs = [str(i) for i in validate_phase(phase) if i.severity == ERROR]
    assert any("vue « inexistante »" in e for e in errs)
    assert any("média « nope »" in e for e in errs)
    assert any("thème « green »" in e for e in errs)
    phase.scenes.pop()
    phase.scenes.append(Scene(id="scene_02", name="c", view="intv1_only", theme="red"))
    n = phase.rename_view("intv1_only", "solo")
    assert n == 2 and all(s.view == "solo" for s in phase.scenes)
    assert list(phase.views) == ["solo", "intv1_media"]       # ordre conservé
    assert phase.rename_theme("red", "rouge") == 2
    assert not has_errors(validate_phase(phase))


def test_duplicate_scene_names_detected():
    phase = new_phase()
    phase.scenes.append(Scene(name="scène 1", view="intv1_only", theme="red"))
    assert any("en double" in str(i) for i in validate_phase(phase))


# ---------------------------------------------------------------- export / réseau
def test_local_export_and_compat(settings, stream_root):
    project = new_project("stream1")
    project.phases.append(new_phase())
    project.prompteurs["test.txt"] = "Bonjour à tous\n"
    project.phases[0].scenes[0].prompteur = "test.txt"
    report = export_project(project, stream_root, opts(settings))
    assert "phases/p01/phase_1.json" in report.written
    assert (stream_root / "stream1/prompteur/test.txt").read_text("utf-8") == "Bonjour à tous\n"
    assert not (stream_root / "stream1/.juststream").exists()    # pas de méta sur le partage
    rep = check_stream(stream_root, "stream1")
    assert rep.ok, rep.text()
    assert rep.phases == ["p01", "p02"]
    raw = (stream_root / "stream1/phases/p01/phase_1.json").read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf") and raw.endswith(b"}\n")


def test_dry_run_writes_nothing(settings, stream_root):
    project = new_project("stream1")
    report = export_project(project, stream_root, opts(settings, dry_run=True))
    assert report.written and not (stream_root / "stream1").exists()


def test_unreachable_share(settings, tmp_path):
    project = new_project("stream1")
    missing = tmp_path / "pas_monte" / "Stream"
    with pytest.raises(ExportError) as exc:
        export_project(project, missing, opts(settings))
    assert "inaccessible" in str(exc.value)
    assert not missing.exists()                    # rien n'a été créé localement
    assert not network.check_path(str(missing)).ok
    assert not network.check_write(str(missing)).ok
    assert not network.check_api("").ok


def test_write_permission_check(stream_root):
    res = network.check_write(str(stream_root))
    assert res.ok
    assert list(stream_root.iterdir()) == []       # fichier de test supprimé


def test_export_blocked_on_errors(settings, stream_root):
    project = new_project("stream1")
    project.phases[0].scenes[0].view = "inconnue"
    with pytest.raises(ExportError):
        export_project(project, stream_root, opts(settings))
    assert not (stream_root / "stream1").exists()


def test_state_files_are_protected(settings, stream_root):
    project = new_project("stream1")
    project.phases.append(new_phase())
    project.phases.append(new_phase())
    export_project(project, stream_root, opts(settings))
    sd = stream_root / "stream1"
    protected = {
        stream_root / "state.json": b'{"current_stream": "stream1"}',
        stream_root / "command.txt": b"Z:\\Stream\\stream1\\medias\\a.pdf",
        sd / "state.json": b'{"current_phase": "p03"}',
        sd / "state_media.json": b'{"current_media": "a.pdf"}',
        sd / "state_view.json": b'{"current_view": "intv1_only"}',
        sd / "phases/p01/state_view.json": b'{"current_view": "intv1_media"}',
        sd / "phases/p03/state_view.json": b'{"current_view": "intv1_only"}',
    }
    for p, content in protected.items():
        p.write_bytes(content)
        os.utime(p, (1_000_000_000, 1_000_000_000))
    # Nouvelle exportation : modification + suppression de la phase 3 (orpheline)
    project.phases[0].primary_speaker.name = "Nouveau nom"
    project.phases.pop()
    report = export_project(project, stream_root, opts(settings))
    for p, content in protected.items():
        assert p.read_bytes() == content, p
        assert p.stat().st_mtime == 1_000_000_000, p
    assert not (sd / "phases/p03/phase_3.json").exists()          # phase désactivée
    assert (sd / "phases/p03").is_dir()                            # dossier conservé
    assert any("phases/p03/phase_3.json" in b for b in report.backed_up)
    assert any("phases/p01/phase_1.json" in b for b in report.backed_up)
    backup = Path(report.backup_dir)
    assert (backup / "phases/p01/phase_1.json").is_file()
    assert not any(is_state for is_state in (backup / "phases/p03").iterdir()
                   if is_state.name == "state_view.json")
    with pytest.raises(ProtectedFileError):
        _guard(sd / "state_view.json")
    assert check_stream(stream_root, "stream1").phases == ["p01", "p02"]


def test_backup_before_replacement(settings, stream_root):
    project = new_project("stream1")
    export_project(project, stream_root, opts(settings))
    first = (stream_root / "stream1/phases/p01/phase_1.json").read_bytes()
    r2 = export_project(project, stream_root, opts(settings))
    assert r2.unchanged and not r2.backed_up                 # rien à sauvegarder
    project.phases[0].themes.append("green")
    r3 = export_project(project, stream_root, opts(settings))
    assert (Path(r3.backup_dir) / "phases/p01/phase_1.json").read_bytes() == first


def test_stray_phase_files_are_cleaned(settings, stream_root):
    sd = stream_root / "stream1/phases/p01"
    sd.mkdir(parents=True)
    (sd / "phase_ancien.json").write_text("{}", encoding="utf-8")
    export_project(new_project("stream1"), stream_root, opts(settings))
    assert sorted(os.listdir(sd)) == ["phase_1.json"]


# ---------------------------------------------------------------- import dossier
def test_import_existing_folder(settings, tmp_path):
    src = tmp_path / "Stream" / "stream1"
    (src / "phases/p01").mkdir(parents=True)
    (src / "phases/p10").mkdir(parents=True)
    (src / "phases/p2").mkdir(parents=True)
    (src / "medias").mkdir()
    (src / "medias/pdf.pdf").write_bytes(MINI_PDF)
    ref = REFERENCE.read_text(encoding="utf-8")
    for d in ("p01", "p10", "p2"):
        (src / "phases" / d / "phase_1.json").write_text(ref, encoding="utf-8")
    (src / "phases/p10/phase_1.json").write_bytes(b"\xef\xbb\xbf" + ref.encode())
    (src / "test.txt").write_text("Texte prompteur", encoding="utf-8")
    project = import_stream_folder(src, settings.host, settings.share_name)
    assert project.name == "stream1" and len(project.phases) == 3
    assert project.media_sources["pdf.pdf"].endswith("pdf.pdf")
    assert project.phases[0].media[0].auto_path is True
    assert project.prompteurs["test.txt"] == "Texte prompteur"
    notes = " ".join(str(n) for n in project.import_notes)
    assert "BOM" in notes and "renumérotée" in notes
    assert not has_errors(validate_project(project, settings))


def test_import_single_reference_json(settings):
    project = import_phase_json(REFERENCE, settings.host, settings.share_name)
    assert project.name == "stream1"
    assert strip_v2(project.phases[0].to_dict()) == json.loads(REFERENCE.read_text("utf-8"))


def test_json_errors_are_readable():
    with pytest.raises(jsonio.JsonLoadError) as exc:
        jsonio.loads('{"a": 1,}')
    assert "ligne 1" in str(exc.value)
    res = jsonio.loads('{"a": 1, "a": 2}')
    assert res.data == {"a": 2} and res.duplicate_keys


def test_undo_history():
    h = SnapshotHistory()
    h.record(1, "a")
    h.record(2, "drag", merge_key="box")
    h.record(3, "drag", merge_key="box")          # fusionné
    assert h.undo(4) == 2
    assert h.undo(2) == 1
    assert h.redo(1) == 2
    assert h.can_undo() and h.can_redo()


def test_box_reset_transform():
    b = Box(box=1, x=5, y=3, size=0.4, crop_enable=True, crop_left=4)
    b.reset_transform()
    assert (b.x, b.y, b.size, b.crop_enable, b.crop_left) == (0, 0, 1, False, 0)


# ---------------------------------------------------------------- format V2
def test_v2_validation_of_references():
    phase = new_phase()
    phase.scenes.append(Scene(id="scene_01", name="x", view="intv1_only", theme="red",
                              overlays={"intervenant": True, "sujet": "oui", "media": True,
                                        "direct": True, "horloge": True, "logo": True, "meteo": True}))
    phase.scenes.append(Scene(id="mauvais id", name="y", view="intv1_only", theme="red", prompteur="absent.txt"))
    issues = [str(i) for i in validate_phase(phase, prompteurs={})]
    text = "\n".join(issues)
    assert "identifiant « scene_01 » en double" in text
    assert "identifiant « mauvais id » invalide" in text
    assert "overlays.sujet doit être true ou false" in text
    assert "overlay inconnu « meteo »" in text
    assert "bandeau média est activé mais la scène n'a pas de média" in text
    assert "« absent.txt » absent du projet" in text


def test_v2_example_is_valid_and_partial_boxes_are_completed():
    data = json.loads(REFERENCE_V2.read_text(encoding="utf-8"))
    phase = Phase.from_dict(data)
    prompteurs = {s["prompteur"]: "x" for s in data["scenes"] if s["prompteur"]}
    assert not has_errors(validate_phase(phase, prompteurs=prompteurs))
    # Exemple illustratif de l'utilisateur : boxes 2 à 4 réduites à {"box", "on_air"}
    data["views"]["intv1_only"]["boxes"][1] = {"box": 2, "on_air": False}
    phase = Phase.from_dict(data)
    out = phase.to_dict()["views"]["intv1_only"]["boxes"][1]
    assert list(out) == ["box", "on_air", "source", "size", "x", "y", "crop_enable", "crop_top",
                         "crop_bottom", "crop_left", "crop_right"]
    assert any("complétée(s) par défaut" in str(i) for i in validate_phase(phase, prompteurs=prompteurs))


def test_v1_scene_ids_match_the_api_rule():
    """Mêmes identifiants que juststream_state.php (scene_01... en évitant les collisions)."""
    data = json.loads(REFERENCE.read_text(encoding="utf-8"))
    data["scenes"].append(dict(data["scenes"][0], name="z", id="scene_01"))
    data["scenes"].append(dict(data["scenes"][0], name="w", id="ok-id"))
    phase = Phase.from_dict(data)
    assert [s.id for s in phase.scenes] == ["scene_01_2", "scene_02", "scene_01", "ok-id"]
