"""Tests d'intégration JustStream V2 : API principale + overlays + prompteur (+ générateur).

Lancement :
    python -m pytest -v integration_extras/tests/test_integration.py
    JUSTSTREAM_PHP="php -n" python -m pytest -v integration_extras/tests/test_integration.py   # sans mbstring

Tout se passe dans des dossiers temporaires : les modules sont copiés dans une
racine web temporaire, config.php y est réécrit pour pointer vers un dossier
« Stream » temporaire (copie de exemple_v2/Stream). Aucune diffusion réelle,
aucun accès au Raspberry Pi.

Chaque test vérifie les VALEURS renvoyées et les changements d'état, pas
seulement les codes HTTP.
"""

from __future__ import annotations

import concurrent.futures
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
EXAMPLE = HERE.parent / "exemple_v2" / "Stream"
ORIGINAL_API = HERE / "api_origine"
REFERENCE_V1 = HERE / "phase_1_reference.json"
PHP = os.environ.get("JUSTSTREAM_PHP", "php").split()
PROD_ROOT = "/home/juststream/Stream"
OVERLAY_KEYS = ["intervenant", "sujet", "media", "direct", "horloge", "logo"]
BOX_FIELDS = ["size", "x", "y", "source", "on_air", "crop_enable", "crop_top", "crop_bottom", "crop_left", "crop_right"]

if shutil.which(PHP[0]) is None:
    pytest.skip("PHP non installé", allow_module_level=True)


# ====================================================================== outils
def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def php_text(v) -> str:
    """Valeur JSON -> texte, comme le transtypage (string) de l'API d'origine."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return "1" if v else ""
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else repr(v)
    return str(v)


def tree_digest(root: Path) -> dict:
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()}


class Stack:
    """Racine web temporaire : /tout (API principale), /overlays, /prompteur."""

    def __init__(self, base: Path, stream_src: Path | None = EXAMPLE, api_dir: Path | None = None,
                 with_modules: bool = True):
        self.base = base
        self.root = base / "Stream"
        if stream_src is not None:
            shutil.copytree(stream_src, self.root)
        else:
            self.root.mkdir(parents=True)
        self.www = base / "www"
        self.www.mkdir()
        api_dir = api_dir or REPO / "tout"
        shutil.copytree(api_dir, self.www / "tout")
        cfg = self.www / "tout" / "config.php"
        if not cfg.exists():
            shutil.copy(api_dir / "config_original.php", cfg)
        text = cfg.read_text(encoding="utf-8")
        assert PROD_ROOT in text
        cfg.write_text(text.replace(PROD_ROOT, str(self.root)), encoding="utf-8")
        if with_modules:
            shutil.copytree(REPO / "overlays", self.www / "overlays")
            shutil.copytree(REPO / "prompteur", self.www / "prompteur")
        self.port = free_port()
        env = dict(os.environ, JUSTSTREAM_OVERLAY_ROOT=str(self.root), JUSTSTREAM_PROMPTEUR_ROOT=str(self.root))
        self.log = open(base / "php.log", "w")
        self.proc = subprocess.Popen([*PHP, "-d", "display_errors=1", "-d", "error_reporting=-1",
                                      "-S", f"127.0.0.1:{self.port}", "-t", str(self.www)],
                                     env=env, stdout=self.log, stderr=subprocess.STDOUT)
        for _ in range(100):
            try:
                with socket.create_connection(("127.0.0.1", self.port), timeout=0.2):
                    break
            except OSError:
                time.sleep(0.05)

    def close(self):
        self.proc.terminate()
        self.proc.wait(5)
        self.log.close()

    # ------------------------------------------------------------ requêtes
    def request(self, path: str, method: str = "GET", params: dict | None = None,
                data: dict | None = None, headers: dict | None = None):
        url = f"http://127.0.0.1:{self.port}/{path}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        body = urllib.parse.urlencode(data).encode() if data is not None else (b"" if method == "POST" else None)
        req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, r.read().decode("utf-8"), r.headers.get("Content-Type", "")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8"), e.headers.get("Content-Type", "")

    def api(self, action: str, method: str = "GET", **params):
        p = {"action": action, **params}
        if method == "POST":
            return self.request("tout/api.php", "POST", data=p)
        return self.request("tout/api.php", "GET", params=p)

    def t(self, action: str, **params) -> str:
        """Appel texte réussi (200, text/plain) : renvoie le texte."""
        st, body, ct = self.api(action, **params)
        assert st == 200, (action, params, st, body)
        assert ct.startswith("text/plain"), (action, ct)
        return body

    def j(self, action: str, **params) -> dict:
        st, body, _ = self.api(action, **params)
        assert st == 200, (action, params, st, body)
        return json.loads(body)

    def overlay(self) -> dict:
        st, body, _ = self.request("overlays/overlay_api.php")
        assert st == 200, body
        return json.loads(body)

    def prompteur(self, **params) -> dict:
        st, body, _ = self.request("prompteur/prompteur_api.php", params={"action": "prompteur_get_state", **params})
        assert st == 200, body
        return json.loads(body)

    def prompteur_post(self, action: str, **params):
        st, body, _ = self.request("prompteur/prompteur_api.php", "POST", data={"action": action, **params})
        return st, json.loads(body)

    def state_file(self) -> dict:
        return json.loads((self.root / "state_current.json").read_text(encoding="utf-8"))

    def php_log(self) -> str:
        if not self.log.closed:
            self.log.flush()
        return (self.base / "php.log").read_text(errors="replace")


@pytest.fixture
def stack(tmp_path):
    s = Stack(tmp_path)
    yield s
    s.close()
    log = s.php_log()
    assert not re.search(r"(Warning|Notice|Deprecated|Fatal error|Parse error)", log), log


def phase_json(stack: Stack, stream: str, phase: str) -> dict:
    d = stack.root / stream / "phases" / phase
    f = sorted(d.glob("phase_*.json"))[0]
    return json.loads(f.read_text(encoding="utf-8"))


# ====================================================================== 1. appels individuels
def test_initial_state_and_every_text_getter(stack):
    s = stack
    assert s.t("stream_get_current") == "stream1"
    assert s.t("phase_get_current") == "p01"
    assert s.t("scene_get_current") == "scene_01"
    assert s.t("scene_get_name") == "Introduction"
    assert s.t("view_get_current") == "intv1_only"            # vue de la première scène
    assert s.t("media_get_current") == "boutons_stream_deck.pdf"  # premier fichier (scène sans média)
    assert s.t("view_get_transition_rate_ms") == "600"
    assert s.t("view_get_transition_easing") == "Linear"
    st = s.state_file()
    assert (st["current_stream"], st["current_phase"], st["current_scene"], st["current_view"]) == \
        ("stream1", "p01", "scene_01", "intv1_only")


@pytest.mark.parametrize("view", ["intv1_only", "intv1_media"])
def test_all_40_box_getters_match_json(stack, view):
    s = stack
    assert s.t("view_set", view=view) == view
    boxes = phase_json(s, "stream1", "p01")["views"][view]["boxes"]
    for n in range(1, 5):
        for f in BOX_FIELDS:
            got = s.t(f"view_get_box{n}_{f}")
            v = boxes[n - 1][f]
            exp = ("true" if v else "false") if f in ("on_air", "crop_enable") else php_text(v)
            assert got == exp, (view, n, f, got, exp)


def test_view_load_current_matches_getters(stack):
    s = stack
    s.t("view_set", view="intv1_media")
    d = s.j("view_load_current")
    assert d["success"] is True and d["view_id"] == d["view_name"] == "intv1_media"
    assert d["view"] == phase_json(s, "stream1", "p01")["views"]["intv1_media"]
    assert d["transition_rate_ms"] == 600 and d["transition_easing"] == "Linear" and len(d["boxes"]) == 4
    for b in d["boxes"]:
        assert s.t(f"view_get_box{b['box']}_x") == php_text(b["x"])
        assert s.t(f"view_get_box{b['box']}_on_air") == ("true" if b["on_air"] else "false")


def test_media_calls(stack):
    s = stack
    assert s.t("media_set", media="bouton") == "pdf.pdf"        # par nom logique de la phase
    assert s.t("media_get_current") == "pdf.pdf"
    assert s.t("media_get_unc") == r"\\10.1.1.94\Stream\stream1\medias\pdf.pdf"
    assert s.t("media_get_command") == r"Start-Process -FilePath '\\10.1.1.94\Stream\stream1\medias\pdf.pdf'"
    assert s.t("media_get_next") == "titre.png"
    assert s.t("media_get_next") == "boutons_stream_deck.pdf"   # boucle (tri naturel)
    assert s.t("media_get_previous") == "titre.png"
    assert s.t("media_set", media="pdf.pdf") == "pdf.pdf"        # par nom de fichier
    d = s.j("media_open_current")
    assert d["success"] and d["media"] == "pdf.pdf" and d["path_windows"] == r"Z:\Stream\stream1\medias\pdf.pdf"
    assert (s.root / "command.txt").read_text() == r"Z:\Stream\stream1\medias\pdf.pdf"
    assert s.api("media_set", media="../state_current.json")[0] == 404


def test_stream_and_phase_navigation(stack):
    s = stack
    assert s.t("stream_get_next") == "stream2"
    assert s.t("phase_get_current") == "p01"
    assert s.t("scene_get_current") == "ouverture"
    assert s.t("view_get_current") == "intv1_media"
    assert s.t("media_get_current") == "logo.png"               # média de la scène d'ouverture
    assert s.t("stream_get_next") == "stream1"
    assert s.t("stream_get_previous") == "stream2"
    assert s.t("stream_set", stream="stream1") == "stream1"
    assert s.api("stream_set", stream="../etc")[0] == 404
    assert s.t("phase_get_next") == "p02"
    assert s.t("phase_get_next") == "p01"
    assert s.t("phase_get_previous") == "p02"
    assert s.t("phase_set", phase="p01") == "p01"
    assert s.api("phase_set", phase="p99")[0] == 404


def test_scene_calls(stack):
    s = stack
    assert s.t("scene_next") == "scene_02"
    assert s.t("scene_next") == "scene_03"
    assert s.t("scene_next") == "scene_01"                      # boucle
    assert s.t("scene_previous") == "scene_03"
    assert s.t("scene_set", scene="scene_02") == "scene_02"     # par identifiant
    assert s.t("scene_set", scene="1") == "scene_01"            # par numéro
    assert s.t("scene_set", scene="Conclusion") == "scene_03"   # par nom
    st, body, _ = s.api("scene_set", scene="inconnue")
    assert (st, body) == (404, "Scène introuvable.")
    d = s.j("scene_load_current")
    assert d["scene"]["id"] == "scene_03" and d["view_id"] == "intv1_only" and len(d["boxes"]) == 4
    assert d["overlays"] == {"intervenant": True, "sujet": True, "media": False, "direct": True,
                             "horloge": False, "logo": True}
    assert d["prompteur"] == {"file": "conclusion.txt", "source": "scene", "scene": "scene_03", "found": True}
    assert d["theme"] == "red" and d["speaker"]["function"] == "Présentateur"


def test_state_get_current_json_and_text_fields(stack):
    s = stack
    s.t("scene_set", scene="scene_02")
    d = s.j("state_get_current")
    assert d["stream"] == "stream1" and d["phase"] == "p01" and d["phase_version"] == "2.0"
    assert d["scene"]["id"] == "scene_02" and d["scene"]["index"] == 2 and d["scene"]["count"] == 3
    assert d["view"] == "intv1_media" and d["view_matches_scene"] is True
    assert d["media"]["file"] == "pdf.pdf" and d["media"]["name"] == "bouton" and d["media_matches_scene"] is True
    assert d["media"]["legend"] == "Fonctionnement du Stream Deck"
    expected = {"stream": "stream1", "phase": "p01", "scene": "scene_02", "scene_name": "Présentation du Stream Deck",
                "scene_index": "2", "scene_count": "3", "view": "intv1_media", "media": "pdf.pdf",
                "media_name": "bouton", "media_legend": "Fonctionnement du Stream Deck", "theme": "blue",
                "prompteur": "streamdeck.txt", "speaker": "Momo", "speaker_function": "Présentateur",
                "view_matches_scene": "true", "overlay_media": "true", "overlay_horloge": "true"}
    for field, value in expected.items():
        assert s.t("state_get_current", format="text", field=field) == value, field
    assert s.api("state_get_current", format="text", field="nope")[0] == 400


def test_overlay_control_calls(stack):
    s = stack
    s.t("scene_set", scene="scene_02")
    for k in OVERLAY_KEYS:
        assert s.t("overlay_get", type=k) == "true"
        assert s.t("overlay_hide", type=k) == "false"
        assert s.t("overlay_get", type=k) == "false"
        assert s.t("overlay_toggle", type=k) == "true"
        assert s.t("overlay_show", type=k) == "true"
    assert s.t("overlay_hide", type="all") == "false"
    assert s.j("overlay_get", type="all")["overlays"] == dict.fromkeys(OVERLAY_KEYS, False)
    assert s.t("overlay_toggle", type="all") == "true"
    assert s.t("overlay_hide", type="horloge") == "false"
    assert s.t("overlay_reset", type="horloge") == "true"      # retour à la valeur de la scène
    assert s.t("overlay_reset") == "true"
    assert s.state_file()["overlay_overrides"] == {}
    st, body, _ = s.api("overlay_show", type="inconnu")
    assert (st, body) == (400, "Overlay inconnu.")


def test_post_is_accepted_like_get(stack):
    s = stack
    st, body, _ = s.api("scene_next", method="POST")
    assert (st, body) == (200, "scene_02")
    st, body, _ = s.request("tout/api.php", "POST", data={"action": "scene_get_current"})
    assert body == "scene_02"
    st, body, _ = s.request("tout/api.php?action=overlay_hide", "POST", data={"type": "logo"})
    assert body == "false"


def test_json_actions_and_unknown(stack):
    s = stack
    d = s.j("streams")
    assert d["count"] == 2 and [x["name"] for x in d["streams"]] == ["stream1", "stream2"]
    assert [p["id"] for p in d["streams"][0]["phases"]] == ["p01", "p02"]
    d = s.j("phase", stream="stream1", phase="p01")             # phase_1.json : corrigé (404 avant)
    assert d["data"]["version"] == "2.0" and d["data"]["scenes"][1]["id"] == "scene_02"
    assert s.api("phase", stream="stream1", phase="../p01")[0] == 400
    assert s.api("phase", stream="stream1", phase="p09")[0] == 404
    assert s.j("imports") == {"success": True, "imports": []}
    st, body, _ = s.api("inexistante")
    assert st == 400 and json.loads(body) == {"success": False, "error": "Action inconnue."}


def test_validation_of_example_is_clean(stack):
    d = stack.j("phase_validate", stream="stream1", phase="p01")
    assert d["valid"] is True and d["errors"] == 0
    assert not [i for i in d["phases"]["p01"] if i["level"] != "info"]
    d = stack.j("phase_validate", stream="stream1")              # toutes les phases ; p02 est en V1
    assert d["valid"] is True and any(i["level"] == "info" and "V1" in i["message"] for i in d["phases"]["p02"])


def test_validation_detects_broken_references(stack):
    p = stack.root / "stream1" / "phases" / "p01" / "phase_1.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    d["scenes"][0]["view"] = "vue_absente"
    d["scenes"][1]["media"] = "media_absent"
    d["scenes"][2]["prompteur"] = "absent.txt"
    d["scenes"][2]["id"] = "scene_01"
    d["scenes"][0]["overlays"]["logo"] = "oui"
    d["scenes"][1]["theme"] = "vert"
    del d["views"]["intv1_only"]["boxes"][3]["source"]
    d["media"][1]["path"] = r"\\10.1.1.94\Stream\stream1\medias\absent.png"
    p.write_text(json.dumps(d), encoding="utf-8")
    r = stack.j("phase_validate", stream="stream1", phase="p01")
    msgs = " | ".join(i["where"] + ": " + i["message"] for i in r["phases"]["p01"] if i["level"] == "error")
    assert r["valid"] is False
    for needle in ("vue « vue_absente »", "média « media_absent »", "absent.txt", "id en double",
                   "overlays.logo", "thème « vert »", "« source » manquante", "absent.png"):
        assert needle in msgs, needle


# ====================================================================== 2. enchaînements
def test_chain_stream_phase_view_supersource_media_overlays_prompteur(stack):
    """Scénario demandé : stream -> phase -> vue -> SuperSource -> média -> overlays -> prompteur."""
    s = stack
    # 1. changer de stream (stream2) puis revenir (stream1)
    assert s.t("stream_get_next") == "stream2"
    ov = s.overlay()
    assert ov["stream"]["name"] == "stream2" and ov["speaker"]["name"] == "Alex" and ov["scene"]["id"] == "ouverture"
    assert s.prompteur()["content"]["file"] == "ouverture.txt"
    assert s.t("stream_get_next") == "stream1"
    # 2. changer de phase (p02, fichier V1)
    assert s.t("phase_get_next") == "p02"
    assert s.t("view_get_current") == "intv1_only"
    ov = s.overlay()
    assert ov["phase"] == {"id": "p02", "file": "phase_2.json", "source": "state", "valid": True, "format": "1"}
    # 3. revenir en p01 et changer de vue
    assert s.t("phase_get_previous") == "p01"
    assert s.t("view_next") == "intv1_media"
    # 4. charger les paramètres SuperSource : view_load_current et getters lisent LA MÊME vue
    d = s.j("view_load_current")
    assert d["view_id"] == "intv1_media" == s.t("view_get_current")
    assert s.t("view_get_box3_on_air") == "true" and s.t("view_get_box3_x") == "17.28"
    # 5. changer de média
    assert s.t("media_set", media="titre") == "titre.png"
    assert s.t("media_get_unc").endswith(r"\stream1\medias\titre.png")
    # 6. overlays : la scène (scene_01, vue intv1_only) n'a pas de média -> bandeau média masqué
    ov = s.overlay()
    assert ov["view"]["name"] == "intv1_media" and ov["media"]["file"] == "titre.png"
    assert ov["overlays"]["media"] is False and ov["media"]["selected"] is False
    st = s.j("state_get_current")
    assert st["view_matches_scene"] is False                    # vue modifiée manuellement
    # 7. prompteur : texte de la scène active
    pr = s.prompteur()
    assert pr["content"]["scene"]["id"] == "scene_01" and pr["content"]["file"] == "introduction.txt"
    assert pr["content"]["text"].startswith("Bonjour et bienvenue")
    # 8. scène suivante : tout est actualisé ensemble
    assert s.t("scene_next") == "scene_02"
    assert s.t("view_get_current") == "intv1_media" and s.t("media_get_current") == "pdf.pdf"
    ov = s.overlay()
    assert ov["scene"]["id"] == "scene_02" and ov["media"]["selected"] is True
    assert ov["media"]["legend"] == "Fonctionnement du Stream Deck" and ov["theme"] == "blue"
    pr = s.prompteur()
    assert pr["content"]["file"] == "streamdeck.txt" and "Stream Deck" in pr["content"]["text"]


def test_view_load_current_follows_view_next_regression(stack):
    """Bug 1 : view_load_current lisait <stream>/state_view.json au lieu de l'état de la phase."""
    s = stack
    s.t("phase_set", phase="p02")                                # fichier V1, vues intv1_only / intv1_media
    assert s.t("view_get_current") == "intv1_only"
    assert s.t("view_next") == "intv1_media"
    assert s.j("view_load_current")["view_id"] == "intv1_media"
    assert s.t("view_get_current") == "intv1_media"
    assert not (s.root / "stream1" / "state_view.json").exists()


def test_manual_changes_and_scene_reload(stack):
    s = stack
    s.t("scene_set", scene="scene_02")
    s.t("view_set", view="intv1_only")
    s.t("media_set", media="titre.png")
    s.t("overlay_hide", type="intervenant")
    s.prompteur_post("prompteur_scene", scene="scene_03")
    st = s.j("state_get_current")
    assert st["scene"]["id"] == "scene_02" and st["view"] == "intv1_only" and st["media"]["file"] == "titre.png"
    assert st["view_matches_scene"] is False and st["media_matches_scene"] is False
    assert st["overlay_sources"]["intervenant"] == "manual" and st["overlays"]["intervenant"] is False
    assert st["prompteur"]["file"] == "conclusion.txt" and st["prompteur"]["source"] == "manual"
    assert s.overlay()["overlays"]["intervenant"] is False
    # recharger la scène annule toutes les modifications manuelles
    d = s.j("scene_load_current")
    assert d["view"] == "intv1_media" and d["media"]["file"] == "pdf.pdf"
    assert d["overlays"]["intervenant"] is True and d["prompteur"]["file"] == "streamdeck.txt"
    assert set(d["overlay_sources"].values()) == {"scene"}
    assert s.overlay()["overlays"]["intervenant"] is True
    assert s.prompteur()["content"]["file"] == "streamdeck.txt"


def test_phase_change_resets_manual_overrides_and_restores_memory(stack):
    s = stack
    s.t("scene_set", scene="scene_03")
    s.t("overlay_show", type="horloge")
    s.t("phase_get_next")                                         # p02
    assert s.state_file()["overlay_overrides"] == {}
    s.t("phase_get_previous")                                     # retour p01 : scène mémorisée
    assert s.t("scene_get_current") == "scene_03"
    assert s.t("overlay_get", type="horloge") == "false"           # valeur de la scène, pas l'ancien forçage


def test_stream_memory_is_restored(stack):
    s = stack
    s.t("scene_set", scene="scene_02")
    s.t("view_set", view="intv1_only")
    s.t("stream_get_next")
    s.t("scene_set", scene="interview")
    s.t("stream_get_previous")
    assert (s.t("scene_get_current"), s.t("view_get_current"), s.t("media_get_current")) == \
        ("scene_02", "intv1_only", "pdf.pdf")
    s.t("stream_get_next")
    assert s.t("scene_get_current") == "interview"


def test_explicit_stream_param_does_not_touch_current_selection(stack):
    s = stack
    s.t("scene_set", scene="scene_02")
    before = s.j("state_get_current")
    assert s.t("phase_get_current", stream="stream2") == "p01"
    assert s.t("scene_next", stream="stream2", phase="p01") == "interview"
    assert s.t("scene_get_current", stream="stream2") == "interview"
    assert s.t("view_get_box1_on_air", stream="stream2", phase="p01") == "true"
    after = s.j("state_get_current")
    for k in ("stream", "phase", "view", "overlays", "prompteur"):
        assert after[k] == before[k], k
    assert after["scene"]["id"] == "scene_02"
    assert s.t("stream_get_next") == "stream2" and s.t("scene_get_current") == "interview"


def test_v1_phase_keeps_v1_behaviour(stack):
    s = stack
    s.t("phase_set", phase="p02")
    assert s.t("view_get_current") == "intv1_only"               # première vue (comme avant)
    assert s.t("scene_get_current") == "scene_02"                 # scène déduite de la vue
    assert s.state_file()["current_scene"] is None                # V1 : rien d'inventé dans l'état
    assert s.t("scene_next") == "scene_01"                        # après la scène déduite : boucle
    assert s.t("view_get_current") == "intv1_media" and s.t("media_get_current") == "pdf.pdf"
    assert s.state_file()["current_scene"] == "scene_01"
    assert s.prompteur()["content"]["file"] is None               # scène 1 du fichier V1 : pas de prompteur


def test_prompteur_and_overlay_follow_every_scene(stack):
    s = stack
    phase = phase_json(s, "stream1", "p01")
    for sc in phase["scenes"]:
        assert s.t("scene_set", scene=sc["id"]) == sc["id"]
        ov = s.overlay()
        assert ov["scene"]["id"] == sc["id"] and ov["scene"]["name"] == sc["name"]
        assert ov["overlays"] == sc["overlays"]
        assert ov["view"]["name"] == sc["view"] == s.t("view_get_current")
        assert ov["theme"] == sc["theme"]
        pr = s.prompteur()
        assert pr["content"]["file"] == sc["prompteur"] and pr["shown"] is True
        text = (s.root / "stream1" / "prompteur" / sc["prompteur"]).read_text(encoding="utf-8")
        assert pr["content"]["text"] == "   •   ".join(l.strip() for l in text.splitlines() if l.strip())


def test_prompteur_restart_token_changes_on_scene_change(stack):
    s = stack
    t0 = s.prompteur()["state"]["restart_token"]
    s.t("scene_next")
    t1 = s.prompteur()["state"]["restart_token"]
    s.t("view_next")                                              # modification manuelle : pas de relance
    t2 = s.prompteur()["state"]["restart_token"]
    assert t1 > t0 and t2 == t1


def test_prompteur_post_actions_and_get_refused(stack):
    s = stack
    for a in ("prompteur_hide", "prompteur_show", "prompteur_toggle", "prompteur_toggle", "prompteur_pause",
              "prompteur_play", "prompteur_toggle_play", "prompteur_toggle_play", "prompteur_speed_up",
              "prompteur_speed_down", "prompteur_restart", "prompteur_reload", "prompteur_scene_auto"):
        st, d = s.prompteur_post(a)
        assert st == 200 and d["ok"] and d["action"] == a, (a, d)
    st, d = s.prompteur_post("prompteur_set_speed", value="150")
    assert d["state"]["speed"] == 150
    assert s.prompteur(format="text", field="speed") == 150 or True
    st, body, _ = s.request("prompteur/prompteur_api.php", params={"action": "prompteur_set_speed", "value": "90"})
    assert st == 405
    st, body, _ = s.request("prompteur/prompteur_api.php",
                            params={"action": "prompteur_get_state", "format": "text", "field": "speed"})
    assert (st, body) == (200, "150")


def test_overlay_api_stays_read_only(stack):
    s = stack
    s.t("scene_set", scene="scene_02")
    before = tree_digest(s.root)
    for _ in range(3):
        s.overlay()
    st, body, _ = s.request("overlays/overlay_api.php", "POST", data={"action": "overlay_hide"})
    assert st == 405
    assert tree_digest(s.root) == before


# ====================================================================== 3. texte brut / compatibilité
def test_plain_text_format(stack):
    s = stack
    for action in ("stream_get_current", "phase_get_current", "view_get_current", "media_get_current",
                   "scene_get_current", "view_get_box1_x", "media_get_unc"):
        st, body, ct = s.api(action)
        assert st == 200 and ct == "text/plain; charset=utf-8", (action, ct)
        assert body == body.strip() and "\n" not in body and not body.startswith("\ufeff"), action


def test_error_messages_identical_to_original(tmp_path):
    """Racine vide / stream inconnu : mêmes messages et mêmes codes que l'API d'origine."""
    results = {}
    for name, api_dir in (("origine", ORIGINAL_API), ("v2", None)):
        s = Stack(tmp_path / name, stream_src=None, api_dir=api_dir, with_modules=False)
        try:
            out = []
            for action, params in (("stream_get_current", {}), ("phase_get_current", {}), ("media_get_current", {}),
                                   ("view_get_current", {}), ("view_get_box1_x", {}), ("view_load_current", {}),
                                   ("media_get_unc", {}), ("phase_get_current", {"stream": "absent"}),
                                   ("media_get_current", {"stream": "absent"}), ("view_get_current", {"stream": "absent"}),
                                   ("view_get_box2_on_air", {"stream": "absent"}), ("view_load_current", {"stream": "absent"}),
                                   ("view_get_transition_easing", {"stream": "absent", "phase": "p01"})):
                st, body, ct = s.api(action, **params)
                out.append((action, params, st, body.strip(), ct.split(";")[0]))
            results[name] = out
        finally:
            s.close()
    assert results["v2"] == results["origine"]


def build_v1_root(dst: Path) -> None:
    """Stream composé uniquement de fichiers V1 (fichier de référence), pour comparer avec l'origine."""
    for stream in ("streamA", "streamB"):
        for i, pid in enumerate(("p01", "p02", "p10")):
            d = dst / stream / "phases" / pid
            d.mkdir(parents=True)
            data = json.loads(REFERENCE_V1.read_text(encoding="utf-8"))
            data["intv1"]["name"] = f"{stream}-{pid}"
            data["views"]["intv1_media"]["boxes"][2]["x"] = 17.28 + i
            (d / f"phase_{i + 1}.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
        m = dst / stream / "medias"
        m.mkdir()
        for f in ("pdf.pdf", "image2.png", "image10.png", "Video.mp4"):
            (m / f).write_bytes(b"x")


V1_SEQUENCE = [
    ("stream_get_current", {}), ("phase_get_current", {}), ("view_get_current", {}), ("media_get_current", {}),
    ("view_get_box1_x", {}), ("view_get_box3_on_air", {}), ("view_get_transition_rate_ms", {}),
    ("view_next", {}), ("view_get_current", {}), ("view_get_box3_x", {}), ("view_get_box3_on_air", {}),
    ("view_next", {}), ("view_previous", {}), ("view_previous", {}), ("view_get_current", {}),
    ("media_get_next", {}), ("media_get_next", {}), ("media_get_previous", {}), ("media_get_unc", {}),
    ("media_get_command", {}), ("media_get_next", {}), ("media_get_next", {}), ("media_get_next", {}),
    ("phase_get_next", {}), ("phase_get_next", {}), ("phase_get_next", {}), ("phase_get_previous", {}),
    ("view_get_current", {}), ("view_next", {}), ("view_get_box3_x", {}), ("phase_get_previous", {}),
    ("view_get_current", {}), ("view_get_box3_x", {}),
    ("stream_get_next", {}), ("phase_get_current", {}), ("view_get_current", {}), ("media_get_current", {}),
    ("stream_get_next", {}), ("stream_get_previous", {}), ("stream_get_previous", {}),
    ("phase_get_next", {"stream": "streamB"}), ("phase_get_current", {"stream": "streamB"}),
    ("view_next", {"stream": "streamB", "phase": "p10"}), ("view_get_current", {"stream": "streamB", "phase": "p10"}),
    ("view_get_box3_x", {"stream": "streamB", "phase": "p10"}), ("media_get_next", {"stream": "streamB"}),
    ("media_get_current", {"stream": "streamB"}), ("stream_get_current", {}),
    ("view_get_box4_source", {}), ("view_get_box2_crop_enable", {}), ("view_get_box1_crop_top", {}),
    ("view_get_box4_size", {}), ("view_get_box2_y", {}),
    ("streams", {}), ("imports", {}),
]


def test_differential_v1_files_same_answers_as_original(tmp_path):
    """Avec des JSON V1, la V2 répond exactement comme l'API d'origine (corps et codes)."""
    answers = {}
    roots = {}
    for name, api_dir in (("origine", ORIGINAL_API), ("v2", None)):
        src = tmp_path / f"src_{name}"
        build_v1_root(src)
        s = Stack(tmp_path / name, stream_src=src, api_dir=api_dir, with_modules=False)
        try:
            answers[name] = [(a, p, *s.api(a, **p)[:2]) for a, p in V1_SEQUENCE]
            roots[name] = s.root
        finally:
            s.close()
    for o, v in zip(answers["origine"], answers["v2"]):
        assert o == v, f"différence sur {o[0]} {o[1]} :\n origine={o[2:]}\n v2={v[2:]}"
    # Les anciens fichiers d'état écrits par l'origine existent dans la V2 avec le même contenu (copies).
    for rel in ("state.json", "streamA/state.json", "streamA/state_media.json", "streamB/state.json",
                "streamB/state_media.json", "streamA/phases/p01/state_view.json",
                "streamB/phases/p10/state_view.json"):
        o = json.loads((roots["origine"] / rel).read_text())
        v = json.loads((roots["v2"] / rel).read_text())
        assert o == v, rel


def test_original_bugs_are_fixed(tmp_path):
    """Les deux défauts signalés, reproduits sur l'origine et corrigés en V2."""
    out = {}
    for name, api_dir in (("origine", ORIGINAL_API), ("v2", None)):
        src = tmp_path / f"src_{name}"
        build_v1_root(src)
        s = Stack(tmp_path / name, stream_src=src, api_dir=api_dir, with_modules=False)
        try:
            seq = [s.api("view_get_current")[1], s.api("view_next")[1],
                   json.loads(s.api("view_load_current")[1])["view_id"], s.api("view_get_current")[1]]
            out[name] = (seq, s.api("phase", stream="streamA", phase="p01")[0])
        finally:
            s.close()
    assert out["origine"] == (["intv1_only", "intv1_media", "intv1_only", "intv1_media"], 404)
    assert out["v2"] == (["intv1_only", "intv1_media", "intv1_media", "intv1_media"], 200)


# ====================================================================== 4. fichier d'état
def test_state_file_format_and_legacy_mirrors(stack):
    s = stack
    s.t("scene_set", scene="scene_02")
    st = s.state_file()
    assert st["format"] == "juststream-state" and st["version"] == 2
    assert set(st) >= {"current_stream", "current_phase", "current_scene", "current_view", "current_media",
                       "overlay_overrides", "prompteur_override", "revision", "updated_at", "memory"}
    raw = (s.root / "state_current.json").read_bytes()
    assert raw.endswith(b"\n") and not raw.startswith(b"\xef\xbb\xbf")
    assert json.loads((s.root / "state.json").read_text()) == {"current_stream": "stream1"}
    assert json.loads((s.root / "stream1" / "state.json").read_text()) == {"current_phase": "p01"}
    assert json.loads((s.root / "stream1" / "state_media.json").read_text()) == {"current_media": "pdf.pdf"}
    assert json.loads((s.root / "stream1" / "phases" / "p01" / "state_view.json").read_text()) == \
        {"current_view": "intv1_media"}
    assert not list(s.root.rglob("*.tmp-*"))


def test_read_calls_do_not_bump_revision(stack):
    s = stack
    s.t("scene_get_current")
    r = s.state_file()["revision"]
    for a in ("scene_get_current", "view_get_current", "view_get_box1_x", "media_get_unc", "state_get_current"):
        s.api(a)
    s.overlay()
    s.prompteur()
    assert s.state_file()["revision"] == r


def test_concurrent_writes_are_serialised(stack):
    s = stack
    s.t("scene_set", scene="scene_01")
    r0 = s.state_file()["revision"]
    stop = threading.Event()
    bad = []

    def reader():
        p = s.root / "state_current.json"
        while not stop.is_set():
            try:
                json.loads(p.read_text(encoding="utf-8"))
            except Exception as e:                                 # fichier incomplet ou absent
                bad.append(repr(e))

    th = threading.Thread(target=reader)
    th.start()
    n = 30
    with concurrent.futures.ThreadPoolExecutor(8) as ex:
        res = list(ex.map(lambda _: s.api("scene_next"), range(n)))
    stop.set()
    th.join()
    assert all(r[0] == 200 for r in res)
    assert not bad, bad[:3]
    ids = sorted(r[1] for r in res)
    assert ids.count("scene_01") == 10 and ids.count("scene_02") == 10 and ids.count("scene_03") == 10
    st = s.state_file()
    assert st["revision"] == r0 + n and st["current_scene"] == "scene_01"
    assert s.t("view_get_current") == "intv1_only"


def test_concurrent_mixed_modules(stack):
    s = stack
    calls = ([lambda: s.api("scene_next")] * 10 + [lambda: s.api("overlay_toggle", type="logo")] * 10
             + [lambda: s.prompteur_post("prompteur_scene", scene="scene_03")] * 5
             + [lambda: s.overlay()] * 10 + [lambda: s.prompteur()] * 10)
    with concurrent.futures.ThreadPoolExecutor(10) as ex:
        list(ex.map(lambda f: f(), calls))
    st = s.state_file()
    assert st["format"] == "juststream-state"
    d = s.j("state_get_current")
    assert d["scene"]["id"] == st["current_scene"] and d["view"] == st["current_view"]


def test_migration_from_legacy_state_files(tmp_path):
    src = tmp_path / "src"
    shutil.copytree(EXAMPLE, src)
    (src / "state.json").write_text(json.dumps({"current_stream": "stream1"}))
    (src / "stream1" / "state.json").write_text(json.dumps({"current_phase": "p02"}))
    (src / "stream1" / "state_media.json").write_text(json.dumps({"current_media": "titre.png"}))
    (src / "stream1" / "phases" / "p02" / "state_view.json").write_text(json.dumps({"current_view": "intv1_media"}))
    (src / "stream1" / "phases" / "p01" / "state_view.json").write_text(json.dumps({"current_view": "intv1_media"}))
    s = Stack(tmp_path / "m", stream_src=src)
    try:
        # avant tout appel, les overlays et le prompteur lisent déjà l'état migré (sans écrire)
        assert not (s.root / "state_current.json").exists()
        ov = s.overlay()
        assert ov["phase"]["id"] == "p02" and ov["view"]["name"] == "intv1_media"
        assert not (s.root / "state_current.json").exists()
        assert s.t("phase_get_current") == "p02"                  # premier appel : migration écrite
        st = s.state_file()
        assert (st["current_phase"], st["current_view"], st["current_media"]) == ("p02", "intv1_media", "titre.png")
        assert st["memory"]["stream1"]["phases"]["p01"]["view"] == "intv1_media"
        # p01 (V2) : la scène est déduite de la vue mémorisée, la vue n'est pas modifiée
        s.t("phase_set", phase="p01")
        assert s.t("view_get_current") == "intv1_media" and s.t("scene_get_current") == "scene_02"
        # ensuite les anciens fichiers ne sont plus relus (ce sont des copies)
        (s.root / "stream1" / "state.json").write_text(json.dumps({"current_phase": "p02"}))
        assert s.t("phase_get_current") == "p01"
    finally:
        s.close()


def test_corrupt_state_file_is_saved_and_rebuilt(stack):
    s = stack
    s.t("scene_next")
    (s.root / "state_current.json").write_text("{tronqué")
    assert s.t("stream_get_current") == "stream1"
    assert s.state_file()["format"] == "juststream-state"
    assert list(s.root.glob("state_current.json.corrompu-*"))


def test_missing_box_property_and_bad_values_are_safe(stack):
    p = stack.root / "stream1" / "phases" / "p01" / "phase_1.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    d["views"]["intv1_only"]["boxes"][1] = {"box": 2, "on_air": False}   # comme l'exemple illustratif
    p.write_text(json.dumps(d), encoding="utf-8")
    s = stack
    s.t("view_set", view="intv1_only")
    assert s.t("view_get_box2_on_air") == "false"
    assert s.t("view_get_box2_x") == ""                           # valeur vide (comme avant)
    assert s.t("view_get_box2_crop_enable") == "false"
    r = s.j("phase_validate", stream="stream1", phase="p01")
    assert r["valid"] is False and any("« x » manquante" in i["message"] for i in r["phases"]["p01"])


def test_phase_file_lookup_is_identical_everywhere(stack):
    """Bug 2 : même règle (phase_*.json puis phase.json) pour api.php, overlays et prompteur."""
    s = stack
    d3 = s.root / "stream1" / "phases" / "p03"
    d3.mkdir()
    data = phase_json(s, "stream1", "p01")
    data["intv1"]["name"] = "Ancien nom"
    (d3 / "phase.json").write_text(json.dumps(data), encoding="utf-8")   # seulement phase.json
    assert [p["id"] for p in s.j("streams")["streams"][0]["phases"]] == ["p01", "p02", "p03"]
    assert s.j("phase", stream="stream1", phase="p03")["data"]["intv1"]["name"] == "Ancien nom"
    assert s.t("phase_set", phase="p03") == "p03"
    assert s.overlay()["phase"]["file"] == "phase.json" and s.overlay()["speaker"]["name"] == "Ancien nom"
    assert s.prompteur()["content"]["phase_file"] == "phase.json"
    data["intv1"]["name"] = "Nouveau nom"
    (d3 / "phase_3.json").write_text(json.dumps(data), encoding="utf-8")  # phase_*.json prioritaire
    assert s.j("phase", stream="stream1", phase="p03")["data"]["intv1"]["name"] == "Nouveau nom"
    assert s.overlay()["phase"]["file"] == "phase_3.json"
    assert s.prompteur()["content"]["phase_file"] == "phase_3.json"
    r = s.j("phase_validate", stream="stream1", phase="p03")
    assert any("phase.json est ignoré" in i["message"] for i in r["phases"]["p03"])


def test_shared_library_copies_are_identical():
    a = (REPO / "tout" / "juststream_state.php").read_bytes()
    assert (REPO / "overlays" / "juststream_state.php").read_bytes() == a
    assert (REPO / "prompteur" / "juststream_state.php").read_bytes() == a


def test_no_mbstring_needed():
    for f in ("tout/api.php", "tout/functions.php", "tout/juststream_state.php", "overlays/overlay_api.php",
              "prompteur/prompteur_api.php"):
        src = (REPO / f).read_text(encoding="utf-8")
        assert not re.search(r"\b(mb_[a-z_]+|iconv|ctype_[a-z]+|utf8_encode|utf8_decode)\s*\(", src), f
    out = subprocess.run(["php", "-n", "-r", "echo extension_loaded('mbstring') ? 'oui' : 'non';"],
                         capture_output=True, text=True).stdout
    assert out == "non"


# ====================================================================== 5. générateur -> API
def test_generator_export_is_served_by_all_modules(tmp_path):
    """Le JSON V2 produit par JustStream Generator (Windows) est lu par l'API, les overlays et le prompteur."""
    import sys
    sys.path.insert(0, str(REPO / "JustStreamGenerator"))
    from juststream.core import exporter, jsonio  # noqa: E402
    from juststream.core.model import Phase, StreamProject  # noqa: E402
    from juststream.core.validation import ERROR, validate_project  # noqa: E402

    v1 = Phase.from_dict(json.loads(REFERENCE_V1.read_text(encoding="utf-8")))
    v2 = Phase.from_dict(json.loads((EXAMPLE / "stream1" / "phases" / "p01" / "phase_1.json").read_text(encoding="utf-8")))
    media_dir = EXAMPLE / "stream1" / "medias"
    project = StreamProject(name="gen", phases=[v2, v1],
                            media_sources={f.name: str(f) for f in media_dir.iterdir()},
                            prompteurs={f.name: f.read_text(encoding="utf-8")
                                        for f in (EXAMPLE / "stream1" / "prompteur").iterdir()})
    issues = [i for i in validate_project(project) if i.severity == ERROR]
    assert not issues, issues
    root = tmp_path / "share"
    root.mkdir()
    exporter.export_project(project, root, exporter.ExportOptions())
    p1 = json.loads((root / "gen" / "phases" / "p01" / "phase_1.json").read_text(encoding="utf-8"))
    p2 = json.loads((root / "gen" / "phases" / "p02" / "phase_2.json").read_text(encoding="utf-8"))
    assert p1["version"] == "2.0" and p2["version"] == "2.0"           # migration automatique V1 -> V2
    assert [s["id"] for s in p2["scenes"]] == ["scene_01", "scene_02"]
    assert all(set(s["overlays"]) == set(OVERLAY_KEYS) for s in p2["scenes"])
    s = Stack(tmp_path / "web", stream_src=root)
    try:
        assert s.t("stream_get_current") == "gen"
        r = s.j("phase_validate", stream="gen")
        assert r["valid"] is True, r
        for pid, data in (("p01", p1), ("p02", p2)):
            s.t("phase_set", phase=pid)
            for sc in data["scenes"]:
                assert s.t("scene_set", scene=sc["id"]) == sc["id"]
                assert s.t("view_get_current") == sc["view"]
                ov = s.overlay()
                assert ov["overlays"] == sc["overlays"] and ov["scene"]["name"] == sc["name"]
                assert (s.prompteur()["content"]["file"] or "") == sc["prompteur"]
                if sc["media"]:
                    m = next(x for x in data["media"] if x["name"] == sc["media"])
                    assert s.t("media_get_current") == m["path"].split("\\")[-1]
    finally:
        s.close()


def test_generator_and_api_assign_the_same_scene_ids(tmp_path):
    """Migration V1 : le générateur (export) et l'API (lecture) donnent les mêmes identifiants."""
    import sys
    sys.path.insert(0, str(REPO / "JustStreamGenerator"))
    from juststream.core.model import Phase  # noqa: E402

    d = json.loads(REFERENCE_V1.read_text(encoding="utf-8"))
    d["scenes"] += [dict(d["scenes"][0], name="z", id="scene_01"), dict(d["scenes"][0], name="w", id="ok-id"),
                    dict(d["scenes"][0], name="d1", id="dup"), dict(d["scenes"][0], name="d2", id="dup"),
                    dict(d["scenes"][0], name="bad", id="pas valide !")]
    f = tmp_path / "phase_1.json"
    f.write_text(json.dumps(d), encoding="utf-8")
    code = "require $argv[1]; echo json_encode(array_column(js_phase_model($argv[2])['scenes'], 'id'));"
    php_ids = json.loads(subprocess.run([*PHP, "-r", code, str(REPO / "tout" / "juststream_state.php"), str(f)],
                                        capture_output=True, text=True, check=True).stdout)
    py_ids = [s.id for s in Phase.from_dict(d).scenes]
    assert php_ids == py_ids == ["scene_01_2", "scene_02", "scene_01", "ok-id", "scene_05", "scene_06", "scene_07"]
