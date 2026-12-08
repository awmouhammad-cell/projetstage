"""Cas de migration V1 -> V2 : sortie du générateur Windows (référence).

Utilisé par test_generateur_browser.js pour vérifier que le générateur web
produit exactement les mêmes fichiers (octet pour octet).
Sortie : JSON {nom: {"input": texte, "expected": texte}} sur stdout.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "JustStreamGenerator"))
from juststream.core import jsonio  # noqa: E402
from juststream.core.model import Phase  # noqa: E402

FILES = {
    "exemple_p01_v1": "JustStreamGenerator/examples/Stream/stream1/phases/p01/phase_1.json",
    "exemple_p02_v1": "JustStreamGenerator/examples/Stream/stream1/phases/p02/phase_2.json",
    "reference_v1": "integration_extras/tests/phase_1_reference.json",
    "exemple_v2_stream1": "integration_extras/exemple_v2/Stream/stream1/phases/p01/phase_1.json",
    "exemple_v2_stream2": "integration_extras/exemple_v2/Stream/stream2/phases/p01/phase_1.json",
}
TRICKY = {
    "version": "2.0",
    "template": "run_2people_1media",
    "intv1": {"name": "Momo", "bgccolor": "336699", "box": 1},
    "intv2": {"name": "Alex", "bgccolor": "aa0000", "box": 2, "extra": 1},
    "media": [{"name": "m", "path": "\\\\h\\Stream\\s\\medias\\a.png", "legend": "", "page": 1,
               "focus_top": [0, 0, 0, 0]}],
    "scenes": [
        {"id": "dup", "name": "A", "view": "v", "media": "m", "theme": "red", "prompteur": "",
         "overlays": {"media": False}},
        {"id": "dup", "name": "B", "view": "v", "media": "", "theme": "red", "prompteur": ""},
        {"name": "C", "view": "v", "media": "", "theme": "red", "prompteur": "", "id": "a b"},
        {"id": "scene_04", "name": "D", "view": "v", "media": "m", "theme": "red", "prompteur": "",
         "overlays": {"logo": False, "intervenant": True, "sujet": True, "media": True,
                      "direct": True, "horloge": False}},
        {"name": "E", "view": "v", "media": "", "theme": "red", "prompteur": "", "note": "x"},
    ],
    "views": {"v": {"transition_rate_ms": 500, "transition_easing": "Linear", "boxes": [
        {"box": 1, "on_air": True, "source": "3", "size": 0.5, "x": 16, "y": 0, "crop_enable": False,
         "crop_top": 0, "crop_bottom": 0, "crop_left": 0, "crop_right": 0},
        {"box": 2, "on_air": False},
        {"on_air": False, "x": 4},
        {"box": 4, "on_air": False, "source": "7"},
    ]}},
    "themes": ["red"],
}

out = {}
for name, rel in FILES.items():
    p = ROOT / rel
    if p.is_file():
        out[name] = p.read_text(encoding="utf-8").lstrip("﻿")
out["cas_limites"] = json.dumps(TRICKY, ensure_ascii=False)
cases = {}
for name, text in out.items():
    phase = Phase.from_dict(json.loads(text))
    cases[name] = {"input": text, "expected": jsonio.dumps(phase.to_dict())}
json.dump(cases, sys.stdout, ensure_ascii=False)
