"""Tests de l'API overlay (overlay_api.php) — exécutés sur des dossiers temporaires.

Lancement :  python -m pytest -v tests/test_overlay_api.py
Prérequis :  PHP >= 8.1 en ligne de commande, pytest.
"""

import hashlib
import json
import os
import shutil
import socket
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
MODULE = HERE.parent.parent / "overlays"
FIX = HERE / "fixtures"
REFERENCE = FIX / "phase_1_reference.json"

# JUSTSTREAM_PHP="php -n" : exécute les tests sans aucune extension (ni mbstring, ni ctype, ni iconv).
PHP = os.environ.get("JUSTSTREAM_PHP", "php").split()

if shutil.which("php") is None:
    pytest.skip("PHP non installé", allow_module_level=True)


# ------------------------------------------------------------------ outils
def make_stream_root(tmp_path: Path) -> Path:
    root = tmp_path / "Stream"
    (root / "stream1" / "phases" / "p01").mkdir(parents=True)
    (root / "stream1" / "medias").mkdir()
    shutil.copy(REFERENCE, root / "stream1" / "phases" / "p01" / "phase_1.json")
    (root / "stream1" / "medias" / "pdf.pdf").write_bytes(b"%PDF-1.4 test")
    return root


def write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")


def snapshot(root: Path) -> dict:
    """Empreinte complète de l'arborescence : chemins, contenus, dates de modification."""
    out = {}
    for p in sorted(root.rglob("*")):
        st = p.lstat()
        if p.is_symlink():
            out[str(p)] = ("link", os.readlink(p), st.st_mtime_ns)
        elif p.is_dir():
            out[str(p)] = ("dir", st.st_mtime_ns)
        else:
            out[str(p)] = ("file", hashlib.sha256(p.read_bytes()).hexdigest(), st.st_mtime_ns)
    return out


def call(root: Path) -> dict:
    env = dict(os.environ, JUSTSTREAM_OVERLAY_ROOT=str(root))
    out = subprocess.run([*PHP, str(MODULE / "overlay_api.php")], env=env,
                         capture_output=True, text=True, timeout=30)
    assert out.stderr == "", out.stderr
    return json.loads(out.stdout)


@pytest.fixture
def root(tmp_path):
    return make_stream_root(tmp_path)


@pytest.fixture(autouse=True)
def readonly_guard(request, tmp_path):
    """Chaque test vérifie à la fin qu'aucun fichier n'a été créé, modifié ni supprimé."""
    holder = {}
    request.node.readonly = holder
    yield
    before = holder.get("before")
    if before is not None:
        assert snapshot(holder["root"]) == before, "l'API overlay a modifié le dossier !"


def guarded(request, root: Path) -> None:
    request.node.readonly.update(root=root, before=snapshot(root))


# ------------------------------------------------------------------ cas nominaux
def test_no_state_files_uses_fallback_without_writing(request, root):
    guarded(request, root)
    d = call(root)
    assert d["ok"] is True and d["read_only"] is True
    assert d["stream"] == {"name": "stream1", "source": "fallback"}
    assert d["phase"]["id"] == "p01" and d["phase"]["source"] == "fallback"
    assert d["phase"]["file"] == "phase_1.json"
    assert d["view"] == {"name": "intv1_only", "source": "fallback"}
    assert d["speaker"] == {"name": "momo", "function": "", "color": "336699", "box": 1}
    # sans state_media.json : aucun média n'est considéré comme affiché
    assert d["media"]["selected"] is False
    assert d["scene"]["name"] == "explication des boutons sans media"
    assert d["scene"]["source"] == "inferred"
    assert d["themes"] == ["red", "blue"] and d["theme"] == "red"
    assert not (root / "state.json").exists()
    assert not (root / "stream1" / "state.json").exists()
    assert not (root / "stream1" / "state_media.json").exists()


def test_state_files_are_read(request, root):
    write(root / "state.json", {"current_stream": "stream1"})
    write(root / "stream1" / "state.json", {"current_phase": "p01"})
    write(root / "stream1" / "state_media.json", {"current_media": "pdf.pdf"})
    write(root / "stream1" / "phases" / "p01" / "state_view.json", {"current_view": "intv1_media"})
    guarded(request, root)
    for _ in range(3):
        d = call(root)
    assert d["stream"]["source"] == "state" and d["phase"]["source"] == "state"
    assert d["view"] == {"name": "intv1_media", "source": "state"}
    m = d["media"]
    assert m["selected"] is True and m["name"] == "bouton" and m["file"] == "pdf.pdf"
    assert m["legend"] == "Bouton du stream deck" and m["page"] == 3
    assert d["scene"]["name"] == "explication des boutons"
    assert d["warnings"] == []


def test_media_hidden_when_view_has_no_media(request, root):
    write(root / "stream1" / "state_media.json", {"current_media": "pdf.pdf"})
    write(root / "stream1" / "phases" / "p01" / "state_view.json", {"current_view": "intv1_only"})
    guarded(request, root)
    d = call(root)
    assert d["media"]["selected"] is False
    assert "vue" in d["media"]["reason"] and d["overlays"]["media"] is False


def test_media_not_in_phase(request, root):
    (root / "stream1" / "medias" / "autre.png").write_bytes(b"x")
    write(root / "stream1" / "state_media.json", {"current_media": "autre.png"})
    write(root / "stream1" / "phases" / "p01" / "state_view.json", {"current_view": "intv1_media"})
    guarded(request, root)
    d = call(root)
    assert d["media"]["selected"] is False and d["media"]["in_phase"] is False


def test_phase_file_rule_is_harmonised(request, root):
    """V2 : règle unique dans tous les modules — phase_*.json d'abord, phase.json en secours."""
    data = json.loads(REFERENCE.read_text(encoding="utf-8"))
    data["intv1"]["name"] = "Depuis phase.json"
    write(root / "stream1" / "phases" / "p01" / "phase.json", json.dumps(data))
    guarded(request, root)
    d = call(root)
    assert d["phase"]["file"] == "phase_1.json"
    assert d["speaker"]["name"] == "momo"
    (root / "stream1" / "phases" / "p01" / "phase_1.json").unlink()
    guarded(request, root)
    d = call(root)
    assert d["phase"]["file"] == "phase.json" and d["speaker"]["name"] == "Depuis phase.json"


def test_natural_sort_and_current_stream(request, tmp_path):
    root = make_stream_root(tmp_path)
    for name in ("stream10", "stream2"):
        shutil.copytree(root / "stream1", root / name)
    write(root / "state.json", {"current_stream": "stream10"})
    guarded(request, root)
    assert call(root)["stream"] == {"name": "stream10", "source": "state"}


# ------------------------------------------------------------------ données invalides / malveillantes
@pytest.mark.parametrize("value", ["../stream1", "/etc", "stream1/../..", "", 12, None, ["stream1"],
                                   "inexistant"])
def test_bad_current_stream_is_rejected(request, root, value):
    write(root / "state.json", {"current_stream": value})
    guarded(request, root)
    d = call(root)
    assert d["stream"] == {"name": "stream1", "source": "fallback"}


@pytest.mark.parametrize("value", ["../../etc", "p01/..", "p01\\..", "p99", "p01\u0000"])
def test_bad_current_phase_is_rejected(request, root, value):
    write(root / "stream1" / "state.json", {"current_phase": value})
    guarded(request, root)
    d = call(root)
    assert d["phase"]["id"] == "p01" and d["phase"]["source"] == "fallback"


@pytest.mark.parametrize("value", ["../../../../etc/passwd", "..\\..\\x", "/etc/passwd", ".htaccess",
                                   "medias/pdf.pdf", "pdf.pdf\u0000.txt", "x" * 300, 5])
def test_bad_current_media_is_rejected(request, root, value):
    """Valeur refusée : même repli que media_get_current (premier fichier de medias/), sans écriture."""
    write(root / "stream1" / "state_media.json", {"current_media": value})
    write(root / "stream1" / "phases" / "p01" / "state_view.json", {"current_view": "intv1_media"})
    guarded(request, root)
    d = call(root)
    assert d["media"]["file"] == "pdf.pdf" and d["media"]["source"] == "fallback"


def test_symlink_outside_root_is_refused(request, root, tmp_path):
    secret = tmp_path / "secret.pdf"
    secret.write_text("secret")
    (root / "stream1" / "medias" / "lien.pdf").symlink_to(secret)
    write(root / "stream1" / "state_media.json", {"current_media": "lien.pdf"})
    write(root / "stream1" / "phases" / "p01" / "state_view.json", {"current_view": "intv1_media"})
    guarded(request, root)
    d = call(root)
    assert d["media"]["selected"] is False


def test_invalid_state_json_and_bom(request, root):
    write(root / "state.json", "{pas du json")
    (root / "stream1" / "state.json").write_bytes(b"\xef\xbb\xbf" + b'{"current_phase":"p01"}')
    guarded(request, root)
    d = call(root)
    assert d["ok"] is True and d["stream"]["source"] == "fallback"
    assert d["phase"]["source"] == "state"            # V2 : le BOM UTF-8 est accepté
    write(root / "state_current.json", "{pas du json")
    guarded(request, root)
    d = call(root)
    assert d["ok"] is True and any("illisible" in w for w in d["warnings"])


def test_invalid_phase_json(request, root):
    write(root / "stream1" / "phases" / "p01" / "phase_1.json", "{invalide")
    guarded(request, root)
    d = call(root)
    assert d["ok"] is True and d["phase"]["valid"] is False and d["speaker"] is None


def test_text_is_returned_raw_but_cleaned(request, root):
    data = json.loads(REFERENCE.read_text(encoding="utf-8"))
    data["intv1"]["name"] = "<img src=x onerror=alert(1)>\n\tMomo" + "x" * 400
    data["intv1"]["bgccolor"] = "red;background:url(x)"
    write(root / "stream1" / "phases" / "p01" / "phase_1.json", json.dumps(data))
    guarded(request, root)
    d = call(root)
    name = d["speaker"]["name"]
    assert name.startswith("<img src=x onerror=alert(1)> Momo")   # échappement côté affichage
    assert len(name) == 200 and "\n" not in name and "\t" not in name
    assert d["speaker"]["color"] is None


def test_ambiguous_scene_is_not_invented(request, root):
    data = json.loads(REFERENCE.read_text(encoding="utf-8"))
    data["scenes"].append({"name": "doublon", "view": "intv1_only", "media": "", "theme": "blue",
                           "prompteur": ""})
    write(root / "stream1" / "phases" / "p01" / "phase_1.json", json.dumps(data))
    guarded(request, root)
    d = call(root)
    assert d["scene"] is None and d["theme"] is None
    assert any("indéterminée" in w for w in d["warnings"])


def test_scene_disambiguated_by_media(request, root):
    data = json.loads(REFERENCE.read_text(encoding="utf-8"))
    data["scenes"].append({"name": "même vue, sans média", "view": "intv1_media", "media": "",
                           "theme": "blue", "prompteur": ""})
    write(root / "stream1" / "phases" / "p01" / "phase_1.json", json.dumps(data))
    write(root / "stream1" / "state_media.json", {"current_media": "pdf.pdf"})
    write(root / "stream1" / "phases" / "p01" / "state_view.json", {"current_view": "intv1_media"})
    guarded(request, root)
    assert call(root)["scene"]["name"] == "explication des boutons"


def test_missing_root(tmp_path):
    d = call(tmp_path / "absent")
    assert d["ok"] is False and "inaccessible" in d["error"]


def test_empty_root(request, tmp_path):
    root = tmp_path / "Stream"
    root.mkdir()
    guarded(request, root)
    d = call(root)
    assert d["ok"] is True and d["stream"] is None and d["media"]["selected"] is False


def test_does_not_include_existing_functions():
    src = (MODULE / "overlay_api.php").read_text(encoding="utf-8")
    import re
    assert not re.search(r"(require|include)(_once)?[^;]*functions\.php", src)
    assert re.findall(r"(?:require|include)(?:_once)?\s+([^;]+);", src) == ["__DIR__ . '/juststream_state.php'"]
    for forbidden in ("file_put_contents", "fopen", "unlink", "rename(",
                      "mkdir", "touch(", "copy(", "exec(", "shell_exec", "system(", "passthru",
                      "proc_open", "popen"):
        assert forbidden not in src, forbidden


# ------------------------------------------------------------------ cohérence avec votre api.php
class RealApi:
    def __init__(self, workdir: Path, root: Path):
        workdir.mkdir(parents=True, exist_ok=True)
        cfg = (FIX / "config_original.php").read_text(encoding="utf-8")
        (workdir / "config.php").write_text(cfg.replace("'/home/juststream/Stream'", repr(str(root))),
                                            encoding="utf-8")
        for f in ("api.php", "functions.php"):
            shutil.copy(FIX / f, workdir / f)
        self.dir = workdir

    def text(self, **params) -> str:
        code = f"$_GET = json_decode($argv[1], true); include {json.dumps(str(self.dir / 'api.php'))};"
        return subprocess.run([*PHP, "-r", code, json.dumps(params)], capture_output=True,
                              text=True, timeout=30).stdout


def test_same_answers_as_existing_api_when_state_is_valid(request, tmp_path):
    root = make_stream_root(tmp_path)
    shutil.copytree(root / "stream1", root / "stream2")
    shutil.copytree(root / "stream2" / "phases" / "p01", root / "stream2" / "phases" / "p02")
    write(root / "state.json", {"current_stream": "stream2"})
    write(root / "stream2" / "state.json", {"current_phase": "p02"})
    write(root / "stream2" / "state_media.json", {"current_media": "pdf.pdf"})
    write(root / "stream2" / "phases" / "p02" / "state_view.json", {"current_view": "intv1_media"})
    guarded(request, root)
    api = RealApi(tmp_path / "php", root)
    d = call(root)
    assert d["stream"]["name"] == api.text(action="stream_get_current")
    assert d["phase"]["id"] == api.text(action="phase_get_current")
    assert d["view"]["name"] == api.text(action="view_get_current")
    assert d["media"]["file"] == api.text(action="media_get_current")


# ------------------------------------------------------------------ HTTP (php -S)
def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


@pytest.fixture
def server(tmp_path):
    root = make_stream_root(tmp_path)
    port = free_port()
    env = dict(os.environ, JUSTSTREAM_OVERLAY_ROOT=str(root))
    proc = subprocess.Popen([*PHP, "-S", f"127.0.0.1:{port}", "-t", str(MODULE)], env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}"
    for _ in range(50):
        try:
            urllib.request.urlopen(base + "/overlay_api.php", timeout=1)
            break
        except Exception:
            time.sleep(0.1)
    yield base, root
    proc.terminate()
    proc.wait(5)


def test_http_headers_and_methods(request, server):
    base, root = server
    guarded(request, root)
    r = urllib.request.urlopen(base + "/overlay_api.php?action=stream_get_next", timeout=5)
    assert r.headers["Content-Type"].startswith("application/json")
    assert "no-store" in r.headers["Cache-Control"]
    assert r.headers["Access-Control-Allow-Origin"] == "*"
    assert json.loads(r.read())["ok"] is True          # aucun paramètre n'a d'effet
    for method in ("POST", "PUT", "DELETE"):
        req = urllib.request.Request(base + "/overlay_api.php", data=b"x", method=method)
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(req, timeout=5)
        assert e.value.code == 405
