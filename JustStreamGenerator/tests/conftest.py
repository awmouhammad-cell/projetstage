import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
FIXTURES = Path(__file__).resolve().parent / "php_fixture"
REFERENCE = FIXTURES / "phase_1_reference.json"
REFERENCE_V2 = REFERENCE.parent / "phase_1_v2.json"


def strip_v2(data: dict) -> dict:
    """Retire les ajouts de la migration V1 -> V2 (version, function, id, overlays)."""
    import copy
    d = copy.deepcopy(data)
    d.pop("version", None)
    for k, v in d.items():
        if k.startswith("intv") and isinstance(v, dict) and v.get("function") == "":
            v.pop("function")
    for sc in d.get("scenes", []):
        sc.pop("id", None)
        sc.pop("overlays", None)
    return d

# Les tests n'utilisent jamais le dossier de configuration réel.
os.environ.setdefault("JUSTSTREAM_CONFIG_DIR", str(ROOT / ".pytest_config"))


@pytest.fixture
def settings(tmp_path):
    from juststream.core.settings import Settings
    s = Settings()
    s.workspace_dir = str(tmp_path / "workspace")
    return s


@pytest.fixture
def stream_root(tmp_path):
    """Dossier « Stream/ » temporaire simulant le partage Samba."""
    root = tmp_path / "Stream"
    root.mkdir()
    return root


class PhpApi:
    """Exécute le VRAI api.php fourni, avec STREAM_ROOT pointant sur un dossier temporaire."""

    def __init__(self, workdir: Path, stream_root: Path):
        self.dir = workdir
        workdir.mkdir(parents=True, exist_ok=True)
        cfg = (FIXTURES / "config_original.php").read_text(encoding="utf-8")
        cfg = cfg.replace("'/home/juststream/Stream'", repr(str(stream_root)).replace('"', "'"))
        (workdir / "config.php").write_text(cfg, encoding="utf-8")
        shutil.copy(FIXTURES / "functions.php", workdir / "functions.php")
        shutil.copy(FIXTURES / "api.php", workdir / "api.php")

    def call(self, **params) -> str:
        code = ("$_GET = json_decode($argv[1], true); "
                f"include {json.dumps(str(self.dir / 'api.php'))};")
        out = subprocess.run(["php", "-r", code, json.dumps(params)],
                             capture_output=True, text=True, timeout=30)
        return out.stdout

    def call_json(self, **params):
        return json.loads(self.call(**params))


@pytest.fixture
def php(tmp_path, stream_root):
    if shutil.which("php") is None:
        pytest.skip("PHP non installé : tests d'intégration PHP ignorés.")
    return PhpApi(tmp_path / "php", stream_root)
