"""Vérification de compatibilité : simule ce que l'API PHP lira.

Portage en lecture seule de getStreams(), getPhases(), getPhaseFilePath(),
getAllViews(), getViewDetails() et getAllMedias() (function.txt).
Aucune de ces fonctions n'écrit de fichier d'état ici.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from . import constants as C
from . import jsonio
from .paths import natural_key
from .validation import ERROR, INFO, WARNING, Issue


def php_get_phases(stream_path: Path) -> list[dict]:
    phases_path = stream_path / C.PHASES_DIRNAME
    if not phases_path.is_dir():
        return []
    phases = []
    for entry in sorted(os.listdir(phases_path)):
        phase_dir = phases_path / entry
        if not phase_dir.is_dir():
            continue
        json_path = None
        for f in sorted(os.listdir(phase_dir)):
            if C.PHASE_FILE_REGEX.match(f):
                json_path = phase_dir / f
                break
        if json_path is None or not json_path.is_file():
            continue
        try:
            data = jsonio.loads(json_path.read_bytes().decode("utf-8")).data
            if json_path.read_bytes().startswith(b"\xef\xbb\xbf"):
                raise ValueError("BOM")
            valid, err = isinstance(data, (dict, list)), None
        except Exception as exc:  # noqa: BLE001 - reproduit json_decode() === null
            data, valid, err = None, False, str(exc)
        phases.append({"id": entry, "file": json_path, "valid": valid,
                       "data": data if valid else {}, "error": err})
    phases.sort(key=lambda p: natural_key(p["id"]))
    return phases


def php_get_phase_file_path(stream_path: Path, phase_id: str) -> Path | None:
    phase_dir = stream_path / C.PHASES_DIRNAME / phase_id
    if not phase_dir.is_dir():
        return None
    legacy = phase_dir / C.LEGACY_PHASE_FILENAME
    if legacy.is_file():
        return legacy
    for f in sorted(os.listdir(phase_dir)):
        if C.PHASE_FILE_REGEX.match(f):
            return phase_dir / f
    return None


def php_get_all_views(stream_path: Path, phase_id: str) -> list[str]:
    p = php_get_phase_file_path(stream_path, phase_id)
    if p is None:
        return []
    try:
        data = jsonio.load_file(p).data
    except jsonio.JsonLoadError:
        return []
    if not isinstance(data, dict) or "views" not in data:
        return []
    views = data["views"]
    if isinstance(views, list):
        return views
    if isinstance(views, dict):
        return list(views.keys())
    return []


def php_get_view_details(stream_path: Path, phase_id: str, view: str):
    p = php_get_phase_file_path(stream_path, phase_id)
    if p is None:
        return None
    data = jsonio.load_file(p).data
    views = data.get("views") if isinstance(data, dict) else None
    if not isinstance(views, dict):
        return None
    return views.get(view)


def php_get_all_medias(stream_path: Path) -> list[str]:
    d = stream_path / C.MEDIAS_DIRNAME
    if not d.is_dir():
        return []
    return sorted((n for n in os.listdir(d) if (d / n).is_file()), key=natural_key)


@dataclass
class CompatReport:
    stream: str
    phases: list = field(default_factory=list)
    medias: list = field(default_factory=list)
    issues: list = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not any(i.severity == ERROR for i in self.issues)

    def text(self) -> str:
        lines = [f"Stream « {self.stream} » vu par l'API :",
                 f"  phases détectées : {', '.join(self.phases) or 'aucune'}",
                 f"  médias (medias/) : {', '.join(self.medias) or 'aucun'}"]
        lines += [f"  {i}" for i in self.issues]
        lines.append("  => COMPATIBLE" if self.ok else "  => PROBLÈMES DÉTECTÉS")
        return "\n".join(lines)


def check_stream(stream_root: str | os.PathLike, stream_name: str) -> CompatReport:
    root = Path(stream_root)
    rep = CompatReport(stream=stream_name)
    sp = root / stream_name
    if stream_name == "state.json" or not sp.is_dir():
        rep.issues.append(Issue(ERROR, stream_name, "dossier du stream introuvable "
                                                    "(getStreams ne le verra pas)."))
        return rep
    phases = php_get_phases(sp)
    rep.phases = [p["id"] for p in phases]
    rep.medias = php_get_all_medias(sp)
    if not phases:
        rep.issues.append(Issue(ERROR, stream_name, "aucune phase détectée par getPhases()."))
    for p in phases:
        pid = p["id"]
        if not p["valid"]:
            rep.issues.append(Issue(ERROR, pid, f"JSON invalide pour PHP : {p['error']}"))
            continue
        used = php_get_phase_file_path(sp, pid)
        if used is not None and used != p["file"]:
            same = used.read_bytes() == p["file"].read_bytes()
            rep.issues.append(Issue(INFO if same else WARNING, pid,
                                    f"getPhaseFilePath() lit {used.name} alors que getPhases() "
                                    f"détecte {p['file'].name}"
                                    + (" (contenus identiques)." if same else
                                       " : CONTENUS DIFFÉRENTS.")))
        if not (sp / C.PHASES_DIRNAME / pid / C.LEGACY_PHASE_FILENAME).is_file():
            rep.issues.append(Issue(INFO, pid, "pas de phase.json : l'action API « phase » "
                                               "répondra 404 (les autres actions fonctionnent)."))
        views = php_get_all_views(sp, pid)
        if not views:
            rep.issues.append(Issue(ERROR, pid, "aucune vue lisible par getAllViews()."))
        for v in views if isinstance(views, list) else []:
            if not isinstance(v, str):
                continue
            det = php_get_view_details(sp, pid, v)
            if det is None:
                rep.issues.append(Issue(ERROR, f"{pid} › {v}", "getViewDetails() renvoie null."))
                continue
            boxes = det.get("boxes") if isinstance(det, dict) else None
            if not isinstance(boxes, list) or len(boxes) < C.BOX_COUNT:
                rep.issues.append(Issue(ERROR, f"{pid} › {v}",
                                        "boxes[0..3] inaccessibles : « Box N introuvable. »"))
                continue
            for i in range(C.BOX_COUNT):
                b = boxes[i]
                if not isinstance(b, dict) or b.get("box") != i + 1:
                    rep.issues.append(Issue(ERROR, f"{pid} › {v}",
                                            f"boxes[{i}] n'est pas la box {i + 1}."))
                    continue
                missing = [f for f in C.BOX_FIELDS if f not in b]
                if missing:
                    rep.issues.append(Issue(WARNING, f"{pid} › {v} › box {i + 1}",
                                            f"champs absents (l'API renverra '') : "
                                            f"{', '.join(missing)}"))
        data = p["data"]
        for m in data.get("media", []) if isinstance(data, dict) else []:
            path = m.get("path", "") if isinstance(m, dict) else ""
            fname = path.replace("/", "\\").rsplit("\\", 1)[-1] if isinstance(path, str) else ""
            if fname and fname not in rep.medias:
                rep.issues.append(Issue(WARNING, pid, f"le média « {fname} » est absent de "
                                                      "medias/."))
    for f in C.PROTECTED_STATE_FILES:
        if (sp / f).exists():
            rep.issues.append(Issue(INFO, stream_name, f"{f} présent (non modifié)."))
    return rep
