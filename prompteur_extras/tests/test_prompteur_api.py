"""Tests de l'API du prompteur (prompteur_api.php) — sur des copies temporaires.

Lancement :  python -m pytest -v tests/test_prompteur_api.py
Prérequis :  PHP >= 8.1 en ligne de commande, pytest.

Le module est copié dans un dossier temporaire pour chaque test : le vrai
data/prompteur_state.json n'est jamais modifié, et le dossier des streams est
un « Stream » temporaire dont l'empreinte est vérifiée après chaque test.
"""

import concurrent.futures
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
MODULE = HERE.parent.parent / "prompteur"
FIX = HERE / "fixtures"
REFERENCE = FIX / "phase_1_reference.json"

# JUSTSTREAM_PHP="php -n" : exécute les tests sans aucune extension (ni mbstring, ni ctype, ni iconv).
PHP = os.environ.get("JUSTSTREAM_PHP", "php").split()

if shutil.which("php") is None:
    pytest.skip("PHP non installé", allow_module_level=True)

RUNNER = r"""
$a = json_decode($argv[1], true);
$_GET = $a['get']; $_POST = $a['post'];
foreach ($a['server'] as $k => $v) { $_SERVER[$k] = $v; }
ob_start();
include $a['api'];
$body = ob_get_clean();
echo json_encode(['status' => http_response_code() ?: 200, 'body' => $body]);
"""


def snapshot(root: Path) -> dict:
    out = {}
    for p in sorted(root.rglob("*")):
        st = p.lstat()
        if p.is_symlink():
            out[str(p)] = ("link", os.readlink(p))
        elif p.is_dir():
            out[str(p)] = ("dir", st.st_mtime_ns)
        else:
            out[str(p)] = (hashlib.sha256(p.read_bytes()).hexdigest(), st.st_mtime_ns)
    return out


class Env:
    """Module copié + dossier Stream temporaires."""

    def __init__(self, tmp: Path):
        self.tmp = tmp
        self.mod = tmp / "prompteur"
        shutil.copytree(MODULE, self.mod)
        self.root = tmp / "Stream"
        self.s1 = self.root / "stream1"
        (self.s1 / "phases" / "p01").mkdir(parents=True)
        (self.s1 / "medias").mkdir()
        (self.s1 / "prompteur").mkdir()
        shutil.copy(REFERENCE, self.s1 / "phases" / "p01" / "phase_1.json")
        shutil.copy(FIX / "test.txt", self.s1 / "prompteur" / "test.txt")
        (self.s1 / "medias" / "pdf.pdf").write_bytes(b"%PDF")
        self.overrides = {}
        self.write_config()

    def write_config(self, **over):
        """Remplace le marqueur // @@OVERRIDES@@ de la copie de api.php."""
        self.overrides.update(over)
        src = (MODULE / "prompteur_api.php").read_text(encoding="utf-8")
        line = f"$CFG = array_replace($CFG, json_decode({json.dumps(json.dumps(self.overrides))}, true));"
        assert "// @@OVERRIDES@@" in src
        (self.mod / "prompteur_api.php").write_text(src.replace("// @@OVERRIDES@@", line), encoding="utf-8")

    @property
    def state_file(self) -> Path:
        return self.mod / "prompteur_state.json"

    def call(self, action=None, method="GET", ip="127.0.0.1", headers=None, **params):
        get = dict(params)
        if action is not None:
            get["action"] = action
        server = {"REQUEST_METHOD": method, "REMOTE_ADDR": ip, "HTTP_HOST": "10.1.1.94"}
        for k, v in (headers or {}).items():
            server["HTTP_" + k.upper().replace("-", "_")] = v
        arg = {"get": get, "post": {}, "server": server, "api": str(self.mod / "prompteur_api.php")}
        env = dict(os.environ, JUSTSTREAM_PROMPTEUR_ROOT=str(self.root))
        out = subprocess.run([*PHP, "-r", RUNNER, json.dumps(arg)], env=env,
                             capture_output=True, text=True, timeout=30)
        assert out.stderr == "", out.stderr
        res = json.loads(out.stdout)
        body = res["body"]
        try:
            data = json.loads(body)
        except ValueError:
            data = body
        return res["status"], data

    def state(self):
        st, d = self.call("prompteur_get_state")
        assert st == 200, d
        return d

    def post(self, action, **kw):
        return self.call(action, method="POST", **kw)


@pytest.fixture
def env(tmp_path, request):
    e = Env(tmp_path)
    before = snapshot(e.root)
    yield e
    # Le dossier des streams n'est JAMAIS modifié, quelles que soient les actions.
    if "allow_stream_changes" not in request.keywords:
        assert snapshot(e.root) == before, "le dossier des streams a été modifié !"


def wjson(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def set_phase(e: Env, fn, name="phase_1.json", phase="p01"):
    d = json.loads(REFERENCE.read_text(encoding="utf-8"))
    fn(d)
    wjson(e.s1 / "phases" / phase / name, d)


# ====================================================================== lecture du texte
def test_text_of_inferred_scene(env):
    d = env.state()
    c = d["content"]
    assert d["ok"] and d["api"] == "juststream-prompteur"
    assert (c["stream"], c["phase"], c["view"]) == ("stream1", "p01", "intv1_only")
    assert c["scene"] == {"index": 2, "id": "scene_02", "name": "explication des boutons sans media",
                          "source": "inferred"}
    assert c["file"] == "test.txt" and c["dir"] == "stream1/prompteur"
    assert c["text"] == ("Bonjour à toutes et à tous.   •   "
                         "Aujourd'hui, nous découvrons les boutons du Stream Deck.")
    assert d["shown"] is True
    assert d["state"]["visible"] and d["state"]["playing"] and d["state"]["speed"] == 120
    assert d["display"]["height"] == 60 and d["display"]["font_size"] == 28


@pytest.mark.allow_stream_changes
def test_scene_without_prompteur_hides_band(env):
    wjson(env.s1 / "phases" / "p01" / "state_view.json", {"current_view": "intv1_media"})
    d = env.state()
    assert d["content"]["scene"]["index"] == 1
    assert d["content"]["text"] == "" and d["shown"] is False
    assert d["content"]["reason"] == "aucun prompteur pour cette scène"


@pytest.mark.allow_stream_changes
def test_search_order_of_text_dirs(env):
    (env.s1 / "prompteur" / "test.txt").unlink()
    (env.s1 / "phases" / "p01" / "test.txt").write_text("depuis la phase", encoding="utf-8")
    (env.s1 / "test.txt").write_text("depuis le stream", encoding="utf-8")
    c = env.state()["content"]
    assert c["text"] == "depuis la phase" and c["dir"] == "stream1/phases/p01"
    (env.s1 / "prompteur" / "test.txt").write_text("depuis prompteur", encoding="utf-8")
    assert env.state()["content"]["text"] == "depuis prompteur"


@pytest.mark.allow_stream_changes
def test_missing_file(env):
    (env.s1 / "prompteur" / "test.txt").unlink()
    d = env.state()
    assert d["shown"] is False and d["content"]["reason"] == "fichier introuvable"
    assert any("introuvable" in w for w in d["warnings"])


@pytest.mark.allow_stream_changes
@pytest.mark.parametrize("name", ["../../../etc/passwd", "../prompteur/test.txt", "a/test.txt",
                                  "C:\\test.txt", "test.php", ".test.txt", "test.txt\u0000.php",
                                  "x" * 200 + ".txt"])
def test_dangerous_file_names_refused(env, name):
    set_phase(env, lambda d: d["scenes"][1].update(prompteur=name))
    d = env.state()
    assert d["content"]["text"] == "" and d["shown"] is False
    assert d["content"]["reason"] == "nom de fichier refusé"


@pytest.mark.allow_stream_changes
def test_symlink_outside_root_ignored(env, tmp_path):
    secret = tmp_path / "secret.txt"
    secret.write_text("SECRET", encoding="utf-8")
    (env.s1 / "prompteur" / "test.txt").unlink()
    (env.s1 / "prompteur" / "test.txt").symlink_to(secret)
    d = env.state()
    assert "SECRET" not in json.dumps(d) and d["shown"] is False


@pytest.mark.allow_stream_changes
@pytest.mark.parametrize("raw,expected", [
    ("\ufeffAvec BOM\r\nLigne 2\r\n".encode("utf-8"), "Avec BOM   •   Ligne 2"),
    ("Été à Noël\n".encode("cp1252"), "Été à Noël"),
    ("\ufeffUnicode Bloc-notes\r\n".encode("utf-16-le"), "Unicode Bloc-notes"),
    (b"\n\n  ligne   avec   espaces  \n\n\tdeux\n", "ligne avec espaces   •   deux"),
    (b"<script>alert(1)</script>\x07", "<script>alert(1)</script>"),
])
def test_encodings_and_single_line(env, raw, expected):
    (env.s1 / "prompteur" / "test.txt").write_bytes(raw)
    assert env.state()["content"]["text"] == expected


@pytest.mark.allow_stream_changes
def test_size_limits(env):
    (env.s1 / "prompteur" / "test.txt").write_bytes(b"a" * 70000)
    d = env.state()
    assert d["shown"] is False and d["content"]["reason"] == "fichier trop volumineux"
    (env.s1 / "prompteur" / "test.txt").write_bytes(b"b " * 30000)
    assert env.state()["content"]["length"] == 10000


def test_known_hash_omits_text(env):
    d = env.state()
    h = d["content"]["text_hash"]
    _, d2 = env.call("prompteur_get_state", known=h)
    assert "text" not in d2["content"] and d2["content"]["text_unchanged"] is True
    _, d3 = env.call("prompteur_get_state", known="0000000000000000")
    assert d3["content"]["text"] == d["content"]["text"]


def test_text_format_for_companion(env):
    assert env.call("prompteur_get_state", format="text", field="visible") == (200, 1)
    assert env.call("prompteur_get_state", format="text", field="speed") == (200, 120)
    st, body = env.call("prompteur_get_state", format="text", field="file")
    assert body == "test.txt"
    assert env.call("prompteur_get_state", format="text", field="inconnu")[0] == 400


@pytest.mark.allow_stream_changes
def test_ambiguous_scene(env):
    set_phase(env, lambda d: d["scenes"].append(
        {"name": "autre", "view": "intv1_only", "media": "", "theme": "red", "prompteur": "autre.txt"}))
    d = env.state()
    assert d["content"]["scene"] is None and d["shown"] is False
    assert any("indéterminée" in w for w in d["warnings"])
    # V2 : le choix explicite d'une scène lève l'ambiguïté
    st, _ = env.post("prompteur_scene", scene="autre")
    assert st == 200 and env.state()["content"]["file"] == "autre.txt"


@pytest.mark.allow_stream_changes
def test_disambiguation_by_media(env):
    set_phase(env, lambda d: d["scenes"].append(
        {"name": "média", "view": "intv1_only", "media": "bouton", "theme": "red", "prompteur": "x.txt"}))
    wjson(env.s1 / "state_media.json", {"current_media": "pdf.pdf"})
    assert env.state()["content"]["scene"]["name"] == "média"


# ====================================================================== actions
def test_all_actions(env):
    def act(a, **kw):
        st, d = env.post(a, **kw)
        assert st == 200 and d["ok"] and d["action"] == a, d
        return d["state"]

    assert act("prompteur_hide")["visible"] is False
    assert env.state()["shown"] is False
    assert act("prompteur_show")["visible"] is True
    assert act("prompteur_toggle")["visible"] is False
    assert act("prompteur_toggle")["visible"] is True
    assert act("prompteur_pause")["playing"] is False
    assert act("prompteur_play")["playing"] is True
    assert act("prompteur_toggle_play")["playing"] is False
    assert act("prompteur_toggle_play")["playing"] is True
    assert act("prompteur_speed_up")["speed"] == 140
    assert act("prompteur_speed_down")["speed"] == 120
    assert act("prompteur_set_speed", value="250")["speed"] == 250
    assert act("prompteur_set_speed", value="9999")["speed"] == 600
    for _ in range(40):
        s = act("prompteur_speed_down")
    assert s["speed"] == 20
    r0 = s["restart_token"]
    assert act("prompteur_restart")["restart_token"] == r0 + 1
    s = act("prompteur_reload")
    assert s["reload_token"] == 1 and s["last_action"] == "prompteur_reload"
    saved = json.loads(env.state_file.read_text(encoding="utf-8"))
    assert saved["revision"] == s["revision"] and saved["speed"] == 20
    assert env.state()["state"]["revision"] == s["revision"]


@pytest.mark.parametrize("value", ["", "-5", "abc", "1e3", "12.5"])
def test_set_speed_invalid(env, value):
    st, d = env.post("prompteur_set_speed", value=value)
    assert st == 400 and d["ok"] is False


@pytest.mark.allow_stream_changes
def test_manual_scene_and_phase_change(env):
    wjson(env.s1 / "phases" / "p01" / "state_view.json", {"current_view": "intv1_media"})
    assert env.state()["shown"] is False                       # scène 1 : pas de prompteur
    st, d = env.post("prompteur_scene", scene="2")
    assert st == 200 and d["state"]["scene_mode"] == "manual" and d["state"]["scene"] == "scene_02"
    c = env.state()["content"]
    assert c["scene"]["source"] == "manual" and c["file"] == "test.txt"
    st, d = env.post("prompteur_scene", scene="explication des boutons")
    assert st == 200 and d["state"]["scene"] == "scene_01"
    assert env.post("prompteur_scene", scene="scene_02")[0] == 200
    assert env.post("prompteur_scene", scene="99")[0] == 400
    assert env.post("prompteur_scene")[0] == 400
    env.post("prompteur_scene", scene="2")
    # changement de phase : le choix manuel ne s'applique plus
    shutil.copytree(env.s1 / "phases" / "p01", env.s1 / "phases" / "p02")
    (env.s1 / "phases" / "p02" / "state_view.json").unlink()
    # V2 : la phase est changée dans l'état central (comme le ferait api.php?action=phase_get_next)
    central = json.loads((env.root / "state_current.json").read_text(encoding="utf-8"))
    central.update(current_phase="p02", current_view=None, current_scene=None, prompteur_override=None)
    wjson(env.root / "state_current.json", central)
    c = env.state()["content"]
    assert c["phase"] == "p02" and c["scene"]["source"] == "inferred"
    st, d = env.post("prompteur_scene_auto")
    assert d["state"]["scene_mode"] == "auto" and d["state"]["scene"] == "scene_02"   # scène active


# ====================================================================== sécurité
def test_get_refused_for_actions(env):
    st, d = env.call("prompteur_show", method="GET")
    assert st == 405 and "POST" in d["error"]
    env.write_config(allow_get_actions=True)
    assert env.call("prompteur_hide", method="GET")[0] == 200


def test_unknown_action(env):
    assert env.post("prompteur_delete")[0] == 400
    assert env.post("../../etc")[0] == 400


@pytest.mark.parametrize("ip,ok", [("10.1.1.50", True), ("192.168.1.20", True), ("::1", True),
                                   ("::ffff:10.1.1.20", True), ("8.8.8.8", False),
                                   ("2001:db8::1", False), ("", False)])
def test_allowed_networks(env, ip, ok):
    st, _ = env.post("prompteur_hide", ip=ip)
    assert (st == 200) is ok
    assert (env.call("prompteur_get_state", ip=ip)[0] == 200) is ok


def test_token(env):
    env.write_config(api_token="s3cret")
    assert env.post("prompteur_hide")[0] == 401
    assert env.post("prompteur_hide", headers={"X-Prompteur-Token": "faux"})[0] == 401
    assert env.post("prompteur_hide", headers={"X-Prompteur-Token": "s3cret"})[0] == 200
    assert env.post("prompteur_show", token="s3cret")[0] == 200
    assert env.call("prompteur_get_state")[0] == 200          # lecture sans jeton


@pytest.mark.parametrize("headers,ok", [
    ({"Origin": "http://site-malveillant.example"}, False),
    ({"Sec-Fetch-Site": "cross-site"}, False),
    ({"Origin": "null"}, False),
    ({"Origin": "http://10.1.1.94", "Sec-Fetch-Site": "same-origin"}, True),
    ({}, True),                                               # Companion n'envoie pas d'Origin
])
def test_cross_site_requests(env, headers, ok):
    assert (env.post("prompteur_hide", headers=headers)[0] == 200) is ok


def test_corrupted_state_file(env):
    env.state_file.write_text("{cassé", encoding="utf-8")
    d = env.state()
    assert d["state"]["visible"] is True and any("illisible" in w for w in d["warnings"])
    assert env.post("prompteur_pause")[0] == 200
    assert json.loads(env.state_file.read_text(encoding="utf-8"))["playing"] is False
    assert list(env.state_file.parent.glob("prompteur_state.json.corrompu-*"))


def test_hostile_state_values_sanitized(env):
    wjson(env.state_file, {"visible": "oui", "playing": 1, "speed": 1e9, "revision": -3,
                           "scene_mode": "manual", "scene": 1, "scene_context": "../x/y"})
    s = env.state()["state"]
    assert s["visible"] is True and s["playing"] is True and s["speed"] == 600
    assert s["revision"] == 0 and s["scene_mode"] == "auto"


def test_state_dir_not_writable(env, tmp_path):
    env.write_config(state_file=str(tmp_path / "absent" / "prompteur_state.json"))
    st, d = env.post("prompteur_hide")
    assert st == 500 and "écriture" in d["error"]
    assert env.call("prompteur_get_state")[0] == 200          # la lecture reste possible


def test_missing_stream_root(env, tmp_path):
    env.root.rename(tmp_path / "ailleurs")
    try:
        d = env.state()
        assert d["content"]["unavailable"] is True and d["shown"] is False
    finally:
        (tmp_path / "ailleurs").rename(env.root)


def test_no_write_outside_data_dir():
    full = (MODULE / "prompteur_api.php").read_text(encoding="utf-8")
    src = full.split("LECTURE DE L'INFRASTRUCTURE", 1)[1].split("   API\n", 1)[0]
    for f in ("file_put_contents", "fopen", "unlink", "rename(", "mkdir", "copy(", "touch(",
              "exec(", "system(", "passthru", "proc_open", "popen"):
        assert f not in src, f
    import re
    for code in (full,):
        assert not re.search(r"(require|include)(_once)?[^;]*functions\.php", code)
    api = full
    for f in ("exec(", "system(", "passthru", "proc_open", "popen"):
        assert f not in api, f


# ====================================================================== cohérence avec votre api.php
@pytest.mark.allow_stream_changes
def test_same_context_as_existing_api(env, tmp_path):
    wjson(env.root / "state.json", {"current_stream": "stream1"})
    wjson(env.s1 / "state.json", {"current_phase": "p01"})
    wjson(env.s1 / "phases" / "p01" / "state_view.json", {"current_view": "intv1_media"})
    work = tmp_path / "php"
    work.mkdir()
    cfg = (FIX / "config_original.php").read_text(encoding="utf-8")
    (work / "config.php").write_text(cfg.replace("'/home/juststream/Stream'", repr(str(env.root))),
                                     encoding="utf-8")
    for f in ("api.php", "functions.php"):
        shutil.copy(FIX / f, work / f)

    def real(action):
        code = f"$_GET = ['action' => '{action}']; include {json.dumps(str(work / 'api.php'))};"
        return subprocess.run([*PHP, "-r", code], capture_output=True, text=True).stdout

    c = env.state()["content"]
    assert c["stream"] == real("stream_get_current")
    assert c["phase"] == real("phase_get_current")
    assert c["view"] == real("view_get_current")


# ====================================================================== HTTP réel (php -S)
def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


@pytest.fixture
def server(env):
    port = free_port()
    e = dict(os.environ, JUSTSTREAM_PROMPTEUR_ROOT=str(env.root), PHP_CLI_SERVER_WORKERS="6")
    proc = subprocess.Popen([*PHP, "-S", f"127.0.0.1:{port}", "-t", str(env.mod)], env=e,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}/prompteur_api.php"
    for _ in range(50):
        try:
            urllib.request.urlopen(base + "?action=prompteur_get_state", timeout=1)
            break
        except Exception:
            time.sleep(0.1)
    yield base
    proc.terminate()
    proc.wait(5)


def http(url, method="GET", data=None, headers=None):
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.headers, json.loads(r.read())
    except urllib.error.HTTPError as err:
        return err.code, err.headers, json.loads(err.read())


def test_http_post_like_companion(server):
    st, h, d = http(server + "?action=prompteur_pause", "POST", b"")
    assert st == 200 and d["state"]["playing"] is False
    assert h["Content-Type"].startswith("application/json") and "no-store" in h["Cache-Control"]
    # corps JSON ou formulaire, comme le permet le module Generic HTTP de Companion
    st, _, d = http(server, "POST", json.dumps({"action": "prompteur_set_speed", "value": 300}).encode(),
                    {"Content-Type": "application/json"})
    assert st == 200 and d["state"]["speed"] == 300
    st, _, d = http(server, "POST", b"action=prompteur_hide",
                    {"Content-Type": "application/x-www-form-urlencoded"})
    assert st == 200 and d["state"]["visible"] is False
    st, _, d = http(server + "?action=prompteur_show")
    assert st == 405


def test_http_concurrent_posts_are_serialized(server):
    n = 40
    with concurrent.futures.ThreadPoolExecutor(8) as ex:
        res = list(ex.map(lambda _: http(server + "?action=prompteur_toggle", "POST", b""), range(n)))
    assert all(r[0] == 200 for r in res)
    revs = sorted(r[2]["state"]["revision"] for r in res)
    assert revs == list(range(1, n + 1))                      # aucune mise à jour perdue
    st, _, d = http(server + "?action=prompteur_get_state")
    assert d["state"]["revision"] == n and d["state"]["visible"] is True   # nombre pair de bascules
