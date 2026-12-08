"""Tests de l'API du générateur web (generateur_api.php) — sur des copies temporaires.

Lancement :  python -m pytest -v tests/test_generateur_api.py
Prérequis :  PHP >= 8.1 en ligne de commande, pytest.

Chaque test copie le module et un dossier « Stream » d'exemple dans un dossier
temporaire, puis lance le serveur PHP intégré : aucun dossier réel n'est touché.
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
REPO = HERE.parent.parent
MODULE = REPO / "generateur"
EXAMPLE = REPO / "JustStreamGenerator" / "examples" / "Stream"

if shutil.which("php") is None:
    pytest.skip("PHP non installé", allow_module_level=True)

STATE_FILES = ["state.json", "stream1/state.json", "stream1/phases/p01/state_view.json",
               "stream1/state_media.json", "stream1/command.txt"]


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Env:
    def __init__(self, tmp: Path, overrides=None):
        self.mod = tmp / "generateur"
        shutil.copytree(MODULE, self.mod)
        self.root = tmp / "Stream"
        shutil.copytree(EXAMPLE, self.root)
        self.s1 = self.root / "stream1"
        (self.root / "state.json").write_text('{"current_stream":"stream1"}')
        (self.s1 / "state.json").write_text('{"current_phase":"p01"}')
        (self.s1 / "state_media.json").write_text('{"current_media":0}')
        (self.s1 / "phases/p01/state_view.json").write_text('{"current_view":"intv1_only"}')
        (self.s1 / "command.txt").write_text("next")
        if overrides:
            src = (self.mod / "generateur_api.php").read_text(encoding="utf-8")
            line = f"$CFG = array_replace($CFG, json_decode({json.dumps(json.dumps(overrides))}, true));"
            (self.mod / "generateur_api.php").write_text(src.replace("// @@OVERRIDES@@", line), encoding="utf-8")
        self.port = free_port()
        self.proc = subprocess.Popen(["php", "-S", f"127.0.0.1:{self.port}", "-t", str(self.mod)],
                                     env=dict(os.environ, JUSTSTREAM_GENERATEUR_ROOT=str(self.root)),
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(50):
            try:
                urllib.request.urlopen(self.url("info"), timeout=1)
                break
            except Exception:
                time.sleep(0.1)
        self.state_hashes = {f: sha(self.root / f) for f in STATE_FILES}

    def url(self, action, **q):
        q["action"] = action
        return f"http://127.0.0.1:{self.port}/generateur_api.php?" + urllib.parse.urlencode(q)

    def req(self, action, method="GET", body=None, headers=None, **q):
        r = urllib.request.Request(self.url(action, **q), method=method, data=body, headers=headers or {})
        try:
            with urllib.request.urlopen(r, timeout=20) as resp:
                raw = resp.read()
                status = resp.status
        except urllib.error.HTTPError as e:
            raw, status = e.read(), e.code
        try:
            return status, json.loads(raw)
        except ValueError:
            return status, raw

    def export(self, payload, **headers):
        return self.req("export", "POST", json.dumps(payload).encode(),
                        dict({"Content-Type": "application/json"}, **headers))

    def phases_texts(self, stream="stream1"):
        st, d = self.req("load", stream=stream)
        assert st == 200, d
        return [p["text"] for p in d["phases"]]

    def close(self):
        self.proc.kill()
        self.proc.wait()


import urllib.parse  # noqa: E402


@pytest.fixture
def env(tmp_path):
    e = Env(tmp_path)
    yield e
    e.close()
    for f, h in e.state_hashes.items():
        assert sha(e.root / f) == h, f"fichier d'état modifié : {f}"


def payload(env, **kw):
    p = {"stream": "stream1", "dry_run": False, "options": {}, "phases": env.phases_texts(),
         "prompteurs": {}, "medias": {"pdf.pdf": None, "titre.png": None, "boutons_stream_deck.pdf": None}}
    p.update(kw)
    return p


# ---------------------------------------------------------------- lecture
def test_info_and_streams(env):
    st, d = env.req("info")
    assert st == 200 and d["root_ok"] and d["host"] == "10.1.1.94"
    st, d = env.req("streams")
    assert [s["name"] for s in d["streams"]] == ["stream1"]
    assert d["streams"][0]["phases"] == 2


def test_load_matches_files(env):
    st, d = env.req("load", stream="stream1")
    assert st == 200
    assert [p["dir"] for p in d["phases"]] == ["p01", "p02"]
    assert d["phases"][0]["text"] == (env.s1 / "phases/p01/phase_1.json").read_text(encoding="utf-8")
    assert set(d["prompteurs"]) == {"ouverture.txt", "test.txt"}
    assert {m["file"] for m in d["medias"]} == {"pdf.pdf", "titre.png", "boutons_stream_deck.pdf"}


def test_load_rejects_bad_names(env):
    for name in ["../etc", "stream1/../..", "", "_backups", "state.json"]:
        st, d = env.req("load", stream=name)
        assert st == 400, name


def test_media_served_and_traversal_refused(env):
    st, body = env.req("media", stream="stream1", file="titre.png")
    assert st == 200 and body == (env.s1 / "medias/titre.png").read_bytes()
    for f in ["../phases/p01/phase_1.json", "state.json", "..%2Fstate.json"]:
        st, _ = env.req("media", stream="stream1", file=f)
        assert st == 404, f


def test_load_decodes_cp1252_text(env):
    (env.s1 / "prompteur/ancien.txt").write_bytes("Café à l'écran".encode("cp1252"))
    _, d = env.req("load", stream="stream1")
    assert d["prompteurs"]["ancien.txt"] == "Café à l'écran"
    (env.s1 / "prompteur/ancien.txt").unlink()


# ---------------------------------------------------------------- export
def test_dry_run_writes_nothing(env):
    before = {p: sha(p) for p in env.root.rglob("*") if p.is_file()}
    st, d = env.export(payload(env, dry_run=True))
    assert st == 200 and d["dry_run"] and d["written"] == []
    assert len(d["unchanged"]) == 2 + 3
    after = {p: sha(p) for p in env.root.rglob("*") if p.is_file()}
    assert before == after


def test_export_writes_with_backup(env):
    texts = env.phases_texts()
    data = json.loads(texts[0])
    data["intv1"]["name"] = "Camille"
    texts[0] = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    st, d = env.export(payload(env, phases=texts, prompteurs={"nouveau.txt": "Bonjour é"}))
    assert st == 200, d
    assert d["written"] == ["phases/p01/phase_1.json", "prompteur/nouveau.txt"]
    assert d["backed_up"] == ["phases/p01/phase_1.json"]
    assert (env.s1 / "phases/p01/phase_1.json").read_text(encoding="utf-8") == texts[0]
    assert (env.s1 / "prompteur/nouveau.txt").read_bytes() == "Bonjour é".encode()
    backup = env.s1 / "_backups" / os.listdir(env.s1 / "_backups")[0] / "phases/p01/phase_1.json"
    assert json.loads(backup.read_text(encoding="utf-8"))["intv1"]["name"] == "momo"
    assert [p["id"] for p in d["compat"]["phases"]] == ["p01", "p02"]
    assert not list(env.root.rglob(".jsg_*"))


def test_orphan_phase_removed_with_backup_state_view_kept(env):
    texts = env.phases_texts()[:1]
    (env.s1 / "phases/p02/state_view.json").write_text("{}")
    st, d = env.export(payload(env, phases=texts))
    assert st == 200, d
    assert d["removed"] == ["phases/p02/phase_2.json"]
    assert (env.s1 / "phases/p02/state_view.json").exists()
    assert not (env.s1 / "phases/p02/phase_2.json").exists()
    assert any("p02" in w for w in d["warnings"])


def test_legacy_phase_json_option(env):
    st, d = env.export(payload(env, options={"legacy_phase_json": True}))
    assert st == 200
    assert (env.s1 / "phases/p01/phase.json").read_bytes() == (env.s1 / "phases/p01/phase_1.json").read_bytes()


def test_export_refuses_protected_and_bad_names(env):
    for bad in [{"prompteurs": {"state.json": "x"}}, {"prompteurs": {"../evil.txt": "x"}},
                {"prompteurs": {"command.txt": "x"}}, {"medias": {"state_media.json": None}},
                {"medias": {"x.php": None}}, {"stream": "../stream1"}, {"stream": "_backups"},
                {"phases": ["﻿{}"]}, {"phases": ["[1,2]"]}, {"phases": ['{"views":{}}']},
                {"phases": []}, {"medias": {"a.png": "ffffffffffffffffffffffffffffffff"}}]:
        st, d = env.export(payload(env, **bad))
        assert st == 400, (bad, d)


def test_export_requires_post_and_same_origin(env):
    st, _ = env.req("export")
    assert st == 405
    st, _ = env.export(payload(env), Origin="http://evil.example")
    assert st == 403
    st, _ = env.export(payload(env), **{"Sec-Fetch-Site": "cross-site"})
    assert st == 403


def test_new_stream_created_only_under_root(env):
    texts = env.phases_texts()
    st, d = env.export(payload(env, stream="stream2", phases=texts,
                               medias={"pdf.pdf": {"from_stream": "stream1"}}))
    assert st == 200, d
    assert (env.root / "stream2/medias/pdf.pdf").read_bytes() == (env.s1 / "medias/pdf.pdf").read_bytes()
    assert sorted(os.listdir(env.root)) == ["state.json", "stream1", "stream2"]


def test_chunked_upload_then_export(env):
    data = os.urandom(5 * 1024 * 1024 + 123)
    uid = "0123456789abcdef0123456789abcdef"
    chunk = 2 * 1024 * 1024
    for off in range(0, len(data), chunk):
        st, d = env.req("upload", "POST", data[off:off + chunk], {"Content-Type": "application/octet-stream"},
                        id=uid, offset=off, size=len(data), name="video.mp4")
        assert st == 200, d
    assert d["done"]
    st, d = env.req("upload", "POST", b"x", {"Content-Type": "application/octet-stream"},
                    id=uid, offset=999, size=10, name="video.mp4")
    assert st == 409
    st, _ = env.req("upload", "POST", b"x", {}, id=uid, offset=0, size=1, name="evil.php")
    assert st == 400
    st, d = env.export(payload(env, medias={"video.mp4": uid}))
    assert st == 200, d
    assert (env.s1 / "medias/video.mp4").read_bytes() == data


def test_network_restriction(tmp_path):
    e = Env(tmp_path, overrides={"allowed_networks": ["10.9.9.0/24"]})
    try:
        st, d = e.req("info")
        assert st == 403
    finally:
        e.close()


def test_missing_root_is_never_created(tmp_path):
    e = Env(tmp_path, overrides={"stream_root": str(tmp_path / "absent")})
    try:
        st, d = e.req("info")
        assert d["root_ok"] is False
        st, d = e.export({"stream": "s", "phases": ['{"views":{"a":{}}}']})
        assert st == 400 and not (tmp_path / "absent").exists()
    finally:
        e.close()
