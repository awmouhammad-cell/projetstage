"""Pile de test : API principale existante + module media, sur deux serveurs `php -S`.

Tout est dans un dossier temporaire ; aucun fichier de production n'est utilisé.

    python3 stack.py serve <dossier>   démarre la pile, affiche {"api":…, "media":…, "root":…}
                                       sur une ligne, puis attend la fermeture de stdin.

Variables d'environnement :
    JUSTSTREAM_PHP        commande PHP (ex. « php -n » : sans extension)
    MEDIA_TEST_MAIN_API   dossier d'une autre API principale à tester (api.php + functions.php
                          + config_original.php ou config.php) ; par défaut : copie de l'API d'origine
"""
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
MODULE = REPO / "media"
PHP = os.environ.get("JUSTSTREAM_PHP", "php").split()
sys.path.insert(0, str(HERE))
import fixtures  # noqa: E402


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class Stack:
    def __init__(self, base: Path, overrides: str = ""):
        self.base = Path(base)
        self.root = fixtures.build(self.base)
        self.has_video = (self.root / ".has_video").read_text() == "1"
        (self.root / ".has_video").unlink()
        self.procs = []
        self.logs = []
        # --- API principale (copie, config pointant vers le dossier temporaire)
        src = Path(os.environ.get("MEDIA_TEST_MAIN_API") or HERE / "api_origine")
        self.api_dir = self.base / "api"
        shutil.copytree(src, self.api_dir)
        cfg = self.api_dir / "config_original.php"
        if not cfg.is_file():
            cfg = self.api_dir / "config.php"
        text = cfg.read_text(encoding="utf-8").replace("'/home/juststream/Stream'", repr(str(self.root)))
        (self.api_dir / "config.php").write_text(text, encoding="utf-8")
        (self.api_dir / "data").mkdir(exist_ok=True)
        # --- module media (copie, réglages de test via le marqueur @@OVERRIDES@@)
        self.web = self.base / "web"
        shutil.copytree(MODULE, self.web / "media", ignore=shutil.ignore_patterns("data"))
        api = self.web / "media" / "media_api.php"
        api.write_text(api.read_text(encoding="utf-8").replace("// @@OVERRIDES@@", overrides), encoding="utf-8")
        self.state_dir = self.base / "media_state"
        self.api_port = free_port()
        self.media_port = free_port()
        self.api_url = f"http://127.0.0.1:{self.api_port}/api.php"
        self.media_base = f"http://127.0.0.1:{self.media_port}/media/"
        env = dict(os.environ, JUSTSTREAM_MEDIA_ROOT=str(self.root), JUSTSTREAM_MEDIA_API=self.api_url,
                   JUSTSTREAM_MEDIA_STATE_DIR=str(self.state_dir), PHP_CLI_SERVER_WORKERS="6",
                   no_proxy="*", NO_PROXY="*")
        for k in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY"):
            env.pop(k, None)
        self._start(self.api_port, self.api_dir, env, "api")
        self._start(self.media_port, self.web, env, "media")

    def _start(self, port, docroot, env, name):
        log = open(self.base / f"php_{name}.log", "w+")
        p = subprocess.Popen(PHP + ["-d", "display_errors=1", "-d", "error_reporting=-1", "-d", "memory_limit=32M",
                                    "-S", f"127.0.0.1:{port}", "-t", str(docroot)],
                             stdout=log, stderr=subprocess.STDOUT, env=env)
        self.procs.append(p)
        self.logs.append(log)
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", port), 0.2).close()
                return
            except OSError:
                time.sleep(0.05)
        raise RuntimeError(f"php -S {name} ne démarre pas")

    def php_log(self) -> str:
        out = []
        for log in self.logs:
            if not log.closed:
                log.flush()
                log.seek(0)
                out.append(log.read())
        return "\n".join(out)

    def php_problems(self):
        return [l for l in self.php_log().splitlines()
                if re.search(r"(Warning|Notice|Deprecated|Fatal error|Parse error|Uncaught)", l)]

    def close(self):
        for p in self.procs:
            p.terminate()
        for p in self.procs:
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                p.kill()
        for log in self.logs:
            log.close()


# ---------------------------------------------------------------- client HTTP minimal
class Resp:
    def __init__(self, status, headers, body):
        self.status, self.headers, self.body = status, headers, body

    @property
    def text(self):
        return self.body.decode("utf-8")

    def json(self):
        return json.loads(self.body)


_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def http(method, url, headers=None, data=None) -> Resp:
    req = urllib.request.Request(url, method=method, headers=headers or {}, data=data)
    try:
        with _opener.open(req, timeout=20) as r:
            return Resp(r.status, r.headers, r.read())
    except urllib.error.HTTPError as e:
        return Resp(e.code, e.headers, e.read())


if __name__ == "__main__" and len(sys.argv) >= 3 and sys.argv[1] == "serve":
    st = Stack(Path(sys.argv[2]), sys.argv[3] if len(sys.argv) > 3 else "$CFG['focus_top_format'] = 'xywh';")
    print(json.dumps({"api": st.api_url, "media": st.media_base, "root": str(st.root),
                      "state_dir": str(st.state_dir), "has_video": st.has_video}), flush=True)
    try:
        sys.stdin.read()
    finally:
        problems = st.php_problems()
        st.close()
        if problems:
            print("PHP:" + json.dumps(problems), flush=True)
