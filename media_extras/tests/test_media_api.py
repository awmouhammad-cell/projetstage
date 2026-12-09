"""Tests de media_api.php avec la VRAIE API principale (copie de l'API d'origine).

Lancement :  python3 -m pytest -q media_extras/tests/test_media_api.py
Sans extension PHP :  JUSTSTREAM_PHP="php -n" python3 -m pytest -q …
"""
import hashlib
import json
import os
import threading
import time
import urllib.parse
from pathlib import Path

import pytest

from stack import Stack, http

SPECIAL = "Mon fichier (été) #1 & co+%.pdf"


XYWH = "$CFG['focus_top_format'] = 'xywh';"     # cadrage focus_top activé (désactivé par défaut)


@pytest.fixture
def stack(tmp_path):
    st = Stack(tmp_path, XYWH)
    yield st
    problems = st.php_problems()
    st.close()
    assert not problems, "\n".join(problems)


def make_stack(tmp_path, overrides):
    return Stack(tmp_path / "s2", overrides)


# ---------------------------------------------------------------- aides
def api(st, action, **params):
    q = urllib.parse.urlencode(dict(action=action, **params))
    return http("GET", f"{st.api_url}?{q}")


def m_url(st, action, **params):
    return st.media_base + "media_api.php?" + urllib.parse.urlencode(dict(action=action, **params), quote_via=urllib.parse.quote)


def post(st, action, headers=None, **params):
    return http("POST", m_url(st, action, **params), headers=headers, data=b"")


def state(st, **params):
    r = http("GET", m_url(st, "media_get_state", **params))
    assert r.status == 200, r.text
    return r.json()


def text_field(st, field):
    r = http("GET", m_url(st, "media_get_state", format="text", field=field))
    assert r.status == 200
    return r.text


def select(st, file):
    """Sélectionne un média avec le système existant (Next Media de l'API principale)."""
    for _ in range(30):
        if api(st, "media_get_current").text == file:
            return
        assert api(st, "media_get_next").status == 200
    raise AssertionError("média introuvable : " + file)


def fetch(st, file, stream="stream1", headers=None, method="GET"):
    return http(method, m_url(st, "file", stream=stream, file=file), headers=headers)


def tree(root: Path):
    out = {}
    for p in sorted(root.rglob("*")):
        if p.is_symlink():
            out[str(p.relative_to(root))] = "lien:" + os.readlink(p)
        elif p.is_file():
            out[str(p.relative_to(root))] = (p.stat().st_mtime_ns, hashlib.sha1(p.read_bytes()).hexdigest())
    return out


# ---------------------------------------------------------------- installation
def test_diagnostic(stack):
    d = http("GET", m_url(stack, "diagnostic")).json()
    assert d["ok"] is True, json.dumps(d, indent=1)
    c = d["checks"]
    assert c["api"]["stream"] == "stream1" and c["api"]["phase"] == "p01" and c["api"]["media"] == "doc.pdf"
    assert c["media_courant"]["info"]["kind"] == "pdf"
    assert c["pdfjs"]["ok"]


def test_initial_state_is_hidden_and_reads_the_real_selection(stack):
    s = state(stack)
    assert s["show"] is False and s["visible"] is False and s["shown"] is None
    sel = s["selection"]
    assert (sel["stream"], sel["phase"], sel["file"], sel["kind"]) == ("stream1", "p01", "doc.pdf", "pdf")
    assert sel["url"].startswith("media_api.php?action=file&stream=stream1&file=doc.pdf&v=")
    assert s["display"]["poll_ms"] == 300


# ---------------------------------------------------------------- Run / Kill / Blank
def test_run_shows_current_media_with_json_parameters(stack):
    r = post(stack, "media_run")
    assert r.status == 200 and r.json()["ok"] and r.json()["file"] == "doc.pdf"
    s = state(stack)
    assert s["show"] is True and s["run_seq"] == 1
    sh = s["shown"]
    assert (sh["stream"], sh["phase"], sh["file"], sh["kind"], sh["mime"]) == ("stream1", "p01", "doc.pdf", "pdf", "application/pdf")
    assert sh["page"] == 2 and sh["legend"] == "Document de test" and sh["name"] == "doc" and sh["in_phase"] is True
    assert sh["focus"] == {"x": 0, "y": 0, "w": 300, "h": 400}
    assert fetch(stack, "doc.pdf").body == (stack.root / "stream1/medias/doc.pdf").read_bytes()


def test_run_follows_next_and_previous_media_of_existing_system(stack):
    select(stack, "photo.png")
    assert post(stack, "media_run").json()["file"] == "photo.png"
    s = state(stack)
    assert s["shown"]["kind"] == "image" and s["shown"]["page"] == 1 and s["shown"]["legend"] == "Une photo"
    assert api(stack, "media_get_previous").text == "notes.txt"
    assert api(stack, "media_get_previous").text == SPECIAL
    assert post(stack, "media_run").json()["file"] == SPECIAL
    assert state(stack)["shown"]["legend"] == "Nom spécial"


def test_kill_hides_and_forgets(stack):
    post(stack, "media_run")
    r = post(stack, "media_kill")
    assert r.status == 200 and r.json()["show"] is False
    s = state(stack)
    assert s["visible"] is False and s["shown"] is None and s["show"] is False
    assert post(stack, "media_page_next").status == 409            # plus rien d'affiché
    assert post(stack, "media_kill").status == 200                 # Kill répété : sans effet, sans erreur


def test_blank_toggle_on_off(stack):
    post(stack, "media_run")
    rev = state(stack)["revision"]
    assert post(stack, "media_blank").json()["blank"] is True
    s = state(stack)
    assert s["show"] is False and s["visible"] is True and s["shown"]["file"] == "doc.pdf"
    assert post(stack, "media_blank").json()["blank"] is False
    assert state(stack)["show"] is True
    post(stack, "media_blank_on")
    post(stack, "media_blank_on")                                  # idempotent
    assert state(stack)["blank"] is True
    post(stack, "media_blank_off")
    assert state(stack)["show"] is True
    assert state(stack)["revision"] == rev + 4
    post(stack, "media_blank_on")
    post(stack, "media_run")                                       # Run efface Blank
    assert state(stack)["show"] is True


# ---------------------------------------------------------------- pages / zoom / déplacements
def test_page_zoom_and_moves_are_logged_for_the_player(stack):
    post(stack, "media_run")
    for a in ("media_page_next", "media_zoom_in", "media_zoom_in", "media_up", "media_left", "media_down",
              "media_right", "media_zoom_out", "media_view_reset", "media_page_previous"):
        assert post(stack, a).status == 200, a
    s = state(stack)
    assert s["ops"] == ["n", "zi", "zi", "u", "l", "d", "r", "zo", "0", "p"]
    seq = s["ops_seq"]
    post(stack, "media_run")                                       # nouveau Run : départ du JSON
    s = state(stack)
    assert s["ops"] == [] and s["ops_seq"] == seq + 1 and s["run_seq"] == 2


def test_page_commands_refused_for_images_but_zoom_allowed(stack):
    select(stack, "photo.png")
    post(stack, "media_run")
    assert post(stack, "media_page_next").status == 409
    assert post(stack, "media_zoom_in").status == 200
    assert state(stack)["ops"] == ["zi"]


# ---------------------------------------------------------------- vidéo
def test_video_play_pause_resume_stop_restart(stack):
    if not stack.has_video:
        pytest.skip("ffmpeg absent")
    select(stack, "clip.webm")
    post(stack, "media_run")
    s = state(stack)
    assert s["shown"]["kind"] == "video" and s["shown"]["mime"] == "video/webm"
    assert s["video"]["playing"] is True
    t0 = s["video"]["token"]
    time.sleep(0.4)
    assert state(stack)["video"]["position"] >= 0.3
    post(stack, "media_pause")
    p1 = state(stack)["video"]
    time.sleep(0.3)
    p2 = state(stack)["video"]
    assert p1["playing"] is False and p1["position"] == p2["position"] >= 0.3
    post(stack, "media_play")                                      # reprise
    time.sleep(0.3)
    assert state(stack)["video"]["position"] >= p2["position"] + 0.2
    post(stack, "media_play_pause")
    assert state(stack)["video"]["playing"] is False
    post(stack, "media_play_pause")
    assert state(stack)["video"]["playing"] is True
    post(stack, "media_restart")
    v = state(stack)["video"]
    assert v["playing"] is True and v["position"] < 0.2 and v["token"] == t0 + 1
    post(stack, "media_stop")
    v = state(stack)["video"]
    assert v["playing"] is False and v["position"] == 0 and v["token"] == t0 + 2
    assert state(stack)["show"] is True                            # Stop : arrêté, encore visible
    post(stack, "media_play")
    post(stack, "media_blank_on")                                  # Blank met en pause…
    assert state(stack)["video"]["playing"] is False
    post(stack, "media_blank_off")                                 # … et reprend
    assert state(stack)["video"]["playing"] is True
    post(stack, "media_kill")
    v = state(stack)["video"]
    assert v["playing"] is False and v["token"] == t0 + 3


def test_video_forward_backward_seek(stack):
    if not stack.has_video:
        pytest.skip("ffmpeg absent")
    select(stack, "clip.webm")
    post(stack, "media_run")
    assert post(stack, "media_report_duration", run="99", duration="6").status == 409      # ancien Run : ignoré
    assert post(stack, "media_report_duration", run="1", duration="abc").status == 409
    assert post(stack, "media_report_duration", run="1", duration="6.04").status == 200
    assert state(stack)["video"]["duration"] == 6.04
    post(stack, "media_pause")
    t = state(stack)["video"]["token"]
    assert post(stack, "media_seek", position="2").status == 200
    v = state(stack)["video"]
    assert v["position"] == 2 and v["playing"] is False and v["token"] == t + 1
    post(stack, "media_forward", seconds="1.5")
    assert state(stack)["video"]["position"] == 3.5
    post(stack, "media_forward")                                   # pas par défaut (10 s) : borné à la fin
    assert state(stack)["video"]["position"] == 5.99
    post(stack, "media_backward", seconds="3")
    assert state(stack)["video"]["position"] == 2.99
    post(stack, "media_backward")                                  # borné au début
    assert state(stack)["video"]["position"] == 0
    assert post(stack, "media_seek").status == 400
    assert post(stack, "media_seek", position="-5").status == 200 and state(stack)["video"]["position"] == 0
    post(stack, "media_seek", position="5.9")
    post(stack, "media_play")
    time.sleep(0.6)
    assert state(stack)["video"]["position"] == 6.04, "jamais au-delà de la fin"
    post(stack, "media_backward", seconds="2")                     # après la fin : reprend 2 s avant
    v = state(stack)["video"]
    assert v["playing"] is True and 4.0 <= v["position"] < 4.3
    assert text_field(stack, "duration") == "6"
    post(stack, "media_pause")
    post(stack, "media_seek", position="1.2")
    assert text_field(stack, "position") == "1" and text_field(stack, "remaining") == "5"
    post(stack, "media_forward", seconds="9999")                   # valeur hors limites : pas par défaut
    assert state(stack)["video"]["position"] == 5.99


def test_video_commands_refused_without_video(stack):
    post(stack, "media_run")
    for a in ("media_play", "media_pause", "media_play_pause", "media_restart", "media_stop",
              "media_forward", "media_backward", "media_seek"):
        assert post(stack, a).status == 409, a


def test_video_served_with_range_for_seeking(stack):
    if not stack.has_video:
        pytest.skip("ffmpeg absent")
    data = (stack.root / "stream1/medias/clip.webm").read_bytes()
    r = fetch(stack, "clip.webm", headers={"Range": "bytes=1000-"})
    assert r.status == 206 and r.headers["Content-Type"] == "video/webm"
    assert r.headers["Content-Range"] == f"bytes 1000-{len(data)-1}/{len(data)}"
    assert r.body == data[1000:]


# ---------------------------------------------------------------- changements de sélection
def test_media_change_keeps_running_media_until_run(stack):
    post(stack, "media_run")
    assert api(stack, "media_get_next").text == "image.webp"
    s = state(stack)
    assert s["show"] is True and s["shown"]["file"] == "doc.pdf"
    assert s["selection"]["file"] == "image.webp" and s["selection"]["changed"] is True
    assert s["selection"]["kind"] == "image" and s["selection"]["url"]                     # préchargement
    assert text_field(stack, "selection_changed") == "1"
    post(stack, "media_run")
    assert state(stack)["shown"]["file"] == "image.webp"


@pytest.mark.parametrize("mode,expect_show,expect_file", [("follow", True, "image.webp"), ("hide", False, "doc.pdf")])
def test_media_change_other_modes(tmp_path, mode, expect_show, expect_file):
    st = make_stack(tmp_path, f"$CFG['on_selection_change'] = '{mode}';")
    try:
        post(st, "media_run")
        api(st, "media_get_next")
        s = state(st)
        assert s["show"] is expect_show and s["shown"]["file"] == expect_file
    finally:
        problems = st.php_problems()
        st.close()
    assert not problems


def test_phase_change_hides_media_and_never_shows_it_again(stack):
    post(stack, "media_run")
    assert api(stack, "phase_get_next").text == "p02"
    s = state(stack)
    assert s["show"] is False and s["visible"] is False
    assert "phase changée" in s["last_event"]["message"]
    assert api(stack, "phase_get_previous").text == "p01"          # retour à l'ancienne phase
    s = state(stack)
    assert s["show"] is False, "un média d'une ancienne phase ne doit pas réapparaître"
    post(stack, "media_run")
    assert state(stack)["show"] is True


def test_stream_change_hides_media(stack):
    post(stack, "media_run")
    assert api(stack, "stream_get_next").text == "stream2"
    s = state(stack)
    assert s["show"] is False and "stream changé" in s["last_event"]["message"]
    assert s["selection"]["stream"] == "stream2" and s["selection"]["file"] == "autre.png"
    post(stack, "media_run")
    s = state(stack)
    assert s["shown"]["stream"] == "stream2" and s["shown"]["legend"] == "Autre stream"


def test_change_detected_quickly_without_hammering_the_api(stack):
    post(stack, "media_run")
    log_before = len(stack.php_log().splitlines())
    for _ in range(10):
        state(stack)
    api_calls = [l for l in stack.php_log().splitlines()[log_before:] if "/api.php" in l]
    assert len(api_calls) <= 3, "l'API ne doit être relue que si ses fichiers d'état changent"
    api(stack, "media_get_next")
    t0 = time.time()
    assert state(stack)["selection"]["file"] == "image.webp"       # vu dès l'appel suivant
    assert time.time() - t0 < 2


# ---------------------------------------------------------------- fichiers inexistants / non pris en charge
def test_file_deleted_after_run_is_hidden(stack):
    post(stack, "media_run")
    (stack.root / "stream1/medias/doc.pdf").unlink()
    s = state(stack)
    assert s["show"] is False and "fichier supprimé" in s["last_event"]["message"]
    assert fetch(stack, "doc.pdf").status == 404


@pytest.mark.parametrize("file,code", [("notes.txt", 415), ("ancien.avi", 415), ("lien.pdf", 403)])
def test_run_refuses_unsupported_or_unsafe_and_hides(stack, file, code):
    post(stack, "media_run")
    select(stack, file)
    r = post(stack, "media_run")
    assert r.status == code, r.text
    s = state(stack)
    assert s["show"] is False and s["shown"] is None
    assert file in s["last_event"]["message"]


def test_api_unreachable(stack):
    post(stack, "media_run")
    stack.procs[0].terminate()
    stack.procs[0].wait(5)
    r = post(stack, "media_run")
    assert r.status == 503 and "injoignable" in r.json()["message"]
    s = state(stack, _=1)
    assert s["show"] is True, "API injoignable : l'antenne n'est pas coupée"
    assert post(stack, "media_kill").status == 200                 # Kill fonctionne toujours
    assert state(stack)["show"] is False


def test_not_in_phase(stack, tmp_path):
    select(stack, "portrait.jpg")                                  # déclaré seulement en p02
    post(stack, "media_run")
    assert state(stack)["shown"]["in_phase"] is False and state(stack)["show"] is True
    st = make_stack(tmp_path, "$CFG['require_in_phase'] = true;")
    try:
        select(st, "portrait.jpg")
        assert post(st, "media_run").status == 409
        assert state(st)["show"] is False
    finally:
        st.close()


# ---------------------------------------------------------------- service des fichiers
@pytest.mark.parametrize("file,mime", [("doc.pdf", "application/pdf"), ("photo.png", "image/png"),
                                       ("portrait.jpg", "image/jpeg"), ("image.webp", "image/webp")])
def test_mime_types(stack, file, mime):
    r = fetch(stack, file)
    assert r.status == 200 and r.headers["Content-Type"] == mime
    assert r.headers["Accept-Ranges"] == "bytes" and r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.body == (stack.root / "stream1/medias" / file).read_bytes()


def test_special_characters_in_names(stack):
    r = fetch(stack, SPECIAL)
    assert r.status == 200 and r.body == (stack.root / "stream1/medias" / SPECIAL).read_bytes()
    assert "filename*=UTF-8''" + urllib.parse.quote(SPECIAL, safe="") in r.headers["Content-Disposition"]
    unc = "\\\\10.1.1.94\\Stream\\stream1\\medias\\" + SPECIAL
    assert http("GET", m_url(stack, "file", unc=unc)).status == 200
    select(stack, SPECIAL)
    post(stack, "media_run")
    url = state(stack)["shown"]["url"]
    assert http("GET", stack.media_base + url).body.startswith(b"%PDF")


def test_range_requests(stack):
    data = (stack.root / "stream1/medias/photo.png").read_bytes()
    n = len(data)
    cases = {"bytes=0-99": (206, data[:100], f"bytes 0-99/{n}"),
             "bytes=100-": (206, data[100:], f"bytes 100-{n-1}/{n}"),
             "bytes=-50": (206, data[-50:], f"bytes {n-50}-{n-1}/{n}"),
             f"bytes=10-{n+500}": (206, data[10:], f"bytes 10-{n-1}/{n}")}
    for rng, (code, body, cr) in cases.items():
        r = fetch(stack, "photo.png", headers={"Range": rng})
        assert (r.status, r.headers["Content-Range"], int(r.headers["Content-Length"])) == (code, cr, len(body)), rng
        assert r.body == body, rng
    for bad in (f"bytes={n}-", "bytes=500-100", "bytes=abc", "items=0-1"):
        r = fetch(stack, "photo.png", headers={"Range": bad})
        assert r.status == 416 and r.headers["Content-Range"] == f"bytes */{n}", bad
    r = fetch(stack, "photo.png", headers={"Range": "bytes=0-1,5-6"})          # plusieurs plages : fichier entier
    assert r.status == 200 and r.body == data
    etag = fetch(stack, "photo.png").headers["ETag"]
    assert fetch(stack, "photo.png", headers={"If-None-Match": etag}).status == 304
    r = fetch(stack, "photo.png", headers={"Range": "bytes=0-9", "If-Range": '"autre"'})
    assert r.status == 200 and r.body == data
    r = fetch(stack, "photo.png", headers={"Range": "bytes=0-9", "If-Range": etag})
    assert r.status == 206 and r.body == data[:10]
    r = fetch(stack, "photo.png", method="HEAD")
    assert r.status == 200 and r.body == b"" and int(r.headers["Content-Length"]) == n


def test_large_file_streamed_without_loading_it_in_memory(stack):
    big = stack.root / "stream1/medias/big.mp4"
    size = 160 * 1024 * 1024                                       # > memory_limit (32M) du serveur de test
    with open(big, "r+b") as f:
        f.truncate(size)
        f.seek(size - 4)
        f.write(b"FIN!")
    r = fetch(stack, "big.mp4", headers={"Range": f"bytes={size-4}-"})
    assert r.status == 206 and r.body == b"FIN!"
    r = fetch(stack, "big.mp4")
    assert r.status == 200 and len(r.body) == size and r.body[-4:] == b"FIN!"


@pytest.mark.parametrize("params", [
    {"stream": "stream1", "file": "../secret.pdf"},
    {"stream": "stream1", "file": "..\\secret.pdf"},
    {"stream": "stream1", "file": "../phases/p01/cache.pdf"},
    {"stream": "..", "file": "secret.pdf"},
    {"stream": "stream1/..", "file": "secret.pdf"},
    {"stream": "stream1", "file": "/etc/passwd"},
    {"stream": "stream1", "file": "lien.pdf"},
    {"stream": "stream1", "file": "doc.pdf\0.png"},
    {"stream": "stream1", "file": ".hidden.pdf"},
    {"stream": "stream1", "file": ""},
    {"stream": "", "file": "doc.pdf"},
    {"unc": "\\\\10.1.1.94\\Stream\\secret.pdf"},
    {"unc": "\\\\10.1.1.94\\Stream\\stream1\\phases\\p01\\cache.pdf"},
    {"unc": "\\\\10.1.1.94\\Stream\\stream1\\medias\\..\\..\\secret.pdf"},
    {"unc": "\\\\autre-serveur\\Stream\\stream1\\medias\\doc.pdf"},
    {"unc": "C:\\Windows\\win.ini"},
    {"stream": "stream1", "file": "notes.txt"},
])
def test_path_security(stack, params):
    r = http("GET", stack.media_base + "media_api.php?action=file&" + urllib.parse.urlencode(params))
    assert r.status in (400, 403, 404, 415), (params, r.status)
    assert b"secret" not in r.body and b"PDF" not in r.body[:8]


def test_valid_unc_and_windows_paths_are_served(stack):
    for unc in ("\\\\10.1.1.94\\Stream\\stream1\\medias\\doc.pdf", "\\\\10.1.1.94\\stream\\stream1\\medias\\doc.pdf",
                "Z:\\Stream\\stream1\\medias\\doc.pdf"):
        r = http("GET", m_url(stack, "file", unc=unc))
        assert r.status == 200 and r.body.startswith(b"%PDF"), unc


# ---------------------------------------------------------------- sécurité des commandes
def test_commands_require_post_and_same_site(stack):
    assert http("GET", m_url(stack, "media_run")).status == 405
    assert post(stack, "media_run", headers={"Origin": "http://evil.example"}).status == 403
    assert post(stack, "media_run", headers={"Sec-Fetch-Site": "cross-site"}).status == 403
    assert post(stack, "media_inconnu").status == 400
    assert http("POST", m_url(stack, "file", stream="stream1", file="doc.pdf")).status == 405
    assert state(stack)["shown"] is None                           # rien n'a été lancé


def test_token(tmp_path):
    st = make_stack(tmp_path, "$CFG['api_token'] = 'abc';")
    try:
        assert post(st, "media_run").status == 401
        assert post(st, "media_run", headers={"X-Media-Token": "faux"}).status == 401
        assert post(st, "media_run", headers={"X-Media-Token": "abc"}).status == 200
    finally:
        st.close()


def test_concurrent_commands_are_serialised(stack):
    post(stack, "media_run")
    rev = state(stack)["revision"]
    errs = []

    def hit():
        r = post(stack, "media_zoom_in")
        if r.status != 200:
            errs.append(r.status)
    ts = [threading.Thread(target=hit) for _ in range(20)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    s = state(stack)
    assert not errs and s["ops"] == ["zi"] * 20 and s["revision"] == rev + 20
    json.loads((stack.state_dir / "media_state.json").read_text())


def test_corrupt_state_file_is_ignored(stack):
    post(stack, "media_run")
    (stack.state_dir / "media_state.json").write_text("{ incomplet")
    s = state(stack)
    assert s["show"] is False and s["shown"] is None
    assert post(stack, "media_run").status == 200 and state(stack)["show"] is True


def test_text_fields_for_companion(stack):
    post(stack, "media_run")
    assert text_field(stack, "visible") == "1" and text_field(stack, "shown") == "1"
    assert text_field(stack, "file") == "doc.pdf" and text_field(stack, "kind") == "pdf"
    assert text_field(stack, "legend") == "Document de test" and text_field(stack, "phase") == "p01"
    post(stack, "media_blank")
    assert text_field(stack, "shown") == "0" and text_field(stack, "blank") == "1"
    assert http("GET", m_url(stack, "media_get_state", format="text", field="inconnu")).status == 400
    r = post(stack, "media_kill", format="text")
    assert r.status == 200 and r.headers["Content-Type"].startswith("text/plain")


def test_focus_top_ignored_by_default(tmp_path):
    st = make_stack(tmp_path, "")
    try:
        post(st, "media_run")
        sh = state(st)["shown"]
        assert sh["focus"] is None and sh["page"] == 2              # média entier, page du JSON
    finally:
        st.close()


@pytest.mark.parametrize("fmt,expected", [("x1y1x2y2", {"x": 0, "y": 0, "w": 300, "h": 400}), ("off", None)])
def test_focus_top_formats(tmp_path, fmt, expected):
    st = make_stack(tmp_path, f"$CFG['focus_top_format'] = '{fmt}';")
    try:
        post(st, "media_run")
        assert state(st)["shown"]["focus"] == expected
    finally:
        st.close()


# ---------------------------------------------------------------- non-régression
def test_module_never_writes_in_stream_folder_nor_changes_api_answers(stack):
    actions = ["stream_get_current", "phase_get_current", "media_get_current", "media_get_unc", "media_get_command",
               "view_get_current", "view_get_box1_x", "streams"]
    before_answers = {a: api(stack, a).body for a in actions}
    before = tree(stack.root)
    api_before = tree(stack.api_dir)
    for a in ("media_run", "media_page_next", "media_zoom_in", "media_up", "media_blank", "media_blank", "media_kill"):
        post(stack, a)
    for _ in range(5):
        state(stack)
    fetch(stack, "doc.pdf")
    http("GET", m_url(stack, "diagnostic"))
    assert tree(stack.root) == before, "le module ne doit rien écrire dans le dossier Stream"
    assert tree(stack.api_dir) == api_before
    assert {a: api(stack, a).body for a in actions} == before_answers


def test_old_shell_system_still_works(stack):
    r = api(stack, "media_open_current")
    assert r.status == 200 and r.json()["success"] is True
    assert (stack.root / "command.txt").read_text() == "Z:\\Stream\\stream1\\medias\\doc.pdf"
    assert api(stack, "media_get_command").text == "Start-Process -FilePath '\\\\10.1.1.94\\Stream\\stream1\\medias\\doc.pdf'"


def test_state_dir_not_writable(tmp_path):
    st = make_stack(tmp_path, "$CFG['state_dir'] = '/proc/juststream-impossible';")
    try:
        r = post(st, "media_run")
        assert r.status == 500 and "état" in r.json()["error"]
        assert state(st)["show"] is False                           # la lecture reste possible
    finally:
        st.close()
