"""Validation d'une phase / d'un stream avant export.

Chaque problème a une gravité :
* ERROR   : l'export est bloqué (incompatibilité certaine avec l'API) ;
* WARNING : export possible mais comportement douteux ;
* INFO    : remarque (champ inconnu conservé, valeur non vérifiée...).
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path

from . import constants as C
from . import supersource as SS
from .model import Phase, StreamProject, phase_id
from .paths import is_safe_name, media_unc_path

ERROR = "error"
WARNING = "warning"
INFO = "info"

HEX_COLOR = re.compile(r"^[0-9A-Fa-f]{6}$")


@dataclass
class Issue:
    severity: str
    location: str
    message: str

    def __str__(self) -> str:
        label = {ERROR: "ERREUR", WARNING: "AVERTISSEMENT", INFO: "INFO"}[self.severity]
        return f"[{label}] {self.location} : {self.message}"


def _is_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


class _Collector:
    def __init__(self):
        self.issues: list[Issue] = []

    def add(self, sev, loc, msg):
        self.issues.append(Issue(sev, loc, msg))


# ---------------------------------------------------------------------------
def validate_phase(phase: Phase, pid: str = "phase", stream_name: str | None = None,
                   settings=None, prompteurs: dict | None = None,
                   media_sources: dict | None = None,
                   check_files: bool = True) -> list[Issue]:
    c = _Collector()
    loc = pid

    # --- champs bruts au mauvais type
    for key, value in phase.raw.items():
        expected = "un objet { }" if key == "views" else "une liste [ ]"
        c.add(ERROR, f"{loc} › {key}",
              f"doit être {expected} (trouvé : {type(value).__name__}).")

    # --- template
    if not isinstance(phase.template, str) or not phase.template.strip():
        c.add(ERROR, f"{loc} › template", "doit être une chaîne non vide.")
    elif phase.template != C.DEFAULT_TEMPLATE:
        c.add(INFO, f"{loc} › template",
              f"« {phase.template} » diffère du template de référence "
              f"« {C.DEFAULT_TEMPLATE} ».")

    # --- version / migration
    if str(phase.source_version) != C.FORMAT_VERSION:
        c.add(INFO, f"{loc} › version",
              f"fichier V{phase.source_version} migré automatiquement en V{C.FORMAT_VERSION}"
              + (f" ({'; '.join(phase.migration_notes)})" if phase.migration_notes else "") + ".")

    # --- intervenant(s)
    if "intv1" not in phase.speakers:
        c.add(ERROR, f"{loc} › intv1", "intervenant principal absent.")
    for key, sp in phase.speakers.items():
        sl = f"{loc} › {key}"
        if not isinstance(sp.name, str) or not sp.name.strip():
            c.add(WARNING, sl, "le nom de l'intervenant est vide.")
        if not isinstance(sp.function, str):
            c.add(ERROR, sl, "function doit être une chaîne.")
        if not isinstance(sp.bgccolor, str) or not HEX_COLOR.match(sp.bgccolor):
            c.add(ERROR, sl, f"bgccolor « {sp.bgccolor} » doit contenir 6 caractères "
                             "hexadécimaux sans « # » (ex. 336699).")
        if not _is_int(sp.box) or not 1 <= sp.box <= C.BOX_COUNT:
            c.add(ERROR, sl, f"box doit être un entier de 1 à {C.BOX_COUNT}.")
        for k in sp.extras:
            c.add(INFO, sl, f"champ inconnu « {k} » conservé.")

    # --- thèmes
    theme_names = []
    if not phase.themes:
        c.add(ERROR, f"{loc} › themes", "aucun thème défini.")
    for i, t in enumerate(phase.themes):
        if not isinstance(t, str) or not t.strip():
            c.add(ERROR, f"{loc} › themes[{i}]", "un thème doit être une chaîne non vide.")
            continue
        if t in theme_names:
            c.add(ERROR, f"{loc} › themes", f"thème « {t} » en double.")
        theme_names.append(t)

    # --- vues
    if not phase.views and "views" not in phase.raw:
        c.add(ERROR, f"{loc} › views",
              "aucune vue : l'API répondrait « Aucune vue disponible. »")
    for vname, view in phase.views.items():
        vl = f"{loc} › vue « {vname} »"
        if not vname.strip():
            c.add(ERROR, vl, "nom de vue vide.")
        if not _is_int(view.transition_rate_ms) or view.transition_rate_ms < 0:
            c.add(ERROR, vl, "transition_rate_ms doit être un entier positif (ms).")
        if not isinstance(view.transition_easing, str):
            c.add(ERROR, vl, "transition_easing doit être une chaîne.")
        elif view.transition_easing not in C.VERIFIED_EASINGS:
            c.add(WARNING, vl, f"transition « {view.transition_easing} » non vérifiée "
                               f"(valeurs vérifiées : {', '.join(C.VERIFIED_EASINGS)}).")
        if view.raw_boxes is not None:
            c.add(ERROR, vl, "boxes doit être une liste.")
            continue
        if len(view.boxes) != C.BOX_COUNT:
            c.add(ERROR, vl, f"{len(view.boxes)} box(es) au lieu de {C.BOX_COUNT} : l'API "
                             "accède aux boxes par indice (0 à 3).")
        for idx, b in enumerate(view.boxes):
            bl = f"{vl} › box {idx + 1}"
            if b.box != idx + 1:
                c.add(ERROR, bl, f"l'élément n°{idx + 1} porte box={b.box!r} : l'ordre doit "
                                 "être 1, 2, 3, 4.")
            for f in ("on_air", "crop_enable"):
                if not isinstance(getattr(b, f), bool):
                    c.add(ERROR, bl, f"{f} doit être true ou false.")
            if not isinstance(b.source, str):
                c.add(ERROR, bl, f"source doit être une chaîne (ex. \"3\"), "
                                 f"trouvé {type(b.source).__name__}.")
            elif not b.source.strip():
                c.add(ERROR, bl, "source vide.")
            for f in ("size", "x", "y", "crop_top", "crop_bottom", "crop_left", "crop_right"):
                v = getattr(b, f)
                if not _is_number(v):
                    c.add(ERROR, bl, f"{f} doit être un nombre (valeur : {v!r}).")
            if _is_number(b.size):
                if b.size <= 0:
                    c.add(ERROR, bl, "size doit être strictement positif.")
                elif not SS.USUAL_SIZE_RANGE[0] <= b.size <= SS.USUAL_SIZE_RANGE[1]:
                    c.add(WARNING, bl, f"size={b.size} hors de la plage ATEM usuelle "
                                       f"{SS.USUAL_SIZE_RANGE} (non vérifiée).")
            if _is_number(b.x) and not SS.USUAL_X_RANGE[0] <= b.x <= SS.USUAL_X_RANGE[1]:
                c.add(WARNING, bl, f"x={b.x} hors plage ATEM usuelle (non vérifiée).")
            if _is_number(b.y) and not SS.USUAL_Y_RANGE[0] <= b.y <= SS.USUAL_Y_RANGE[1]:
                c.add(WARNING, bl, f"y={b.y} hors plage ATEM usuelle (non vérifiée).")
            for f, mx in (("crop_top", SS.USUAL_CROP_TB_MAX), ("crop_bottom", SS.USUAL_CROP_TB_MAX),
                          ("crop_left", SS.USUAL_CROP_LR_MAX), ("crop_right", SS.USUAL_CROP_LR_MAX)):
                v = getattr(b, f)
                if _is_number(v) and (v < 0 or v > mx):
                    c.add(WARNING, bl, f"{f}={v} hors plage usuelle 0–{mx:g} (non vérifiée).")
            if b.filled:
                c.add(INFO, bl, f"propriété(s) absente(s) complétée(s) par défaut : {', '.join(b.filled)} "
                                "(les 4 boxes doivent être complètes pour Companion et l'ATEM).")
            for k in b.extras:
                c.add(INFO, bl, f"champ inconnu « {k} » conservé.")

    # --- médias
    media_names: list[str] = []
    file_names: dict[str, str] = {}
    for i, m in enumerate(phase.media):
        ml = f"{loc} › média « {m.name or i + 1} »"
        if not isinstance(m.name, str) or not m.name.strip():
            c.add(ERROR, ml, "nom logique (name) vide.")
        elif m.name in media_names:
            c.add(ERROR, ml, "nom logique en double (les scènes y font référence par nom).")
        else:
            media_names.append(m.name)
        if not isinstance(m.path, str) or not m.path:
            c.add(ERROR, ml, "chemin (path) vide.")
        else:
            fname = m.file_name
            ext = m.extension
            if ext not in C.ALLOWED_MEDIA_EXTENSIONS:
                c.add(ERROR, ml, f"extension « .{ext} » refusée par l'API "
                                 f"(autorisées : {', '.join(C.ALLOWED_MEDIA_EXTENSIONS)}).")
            if "'" in fname:
                c.add(ERROR, ml, "le nom de fichier contient une apostrophe : la commande "
                                 "PowerShell de media_get_command serait cassée.")
            if fname in file_names and file_names[fname] != m.name:
                c.add(INFO, ml, f"même fichier que le média « {file_names[fname]} ».")
            file_names.setdefault(fname, m.name)
            if settings is not None and stream_name:
                expected = media_unc_path(settings.host, settings.share_name, stream_name, fname)
                if m.path != expected:
                    c.add(WARNING, ml, f"le chemin ne correspond pas au stream exporté "
                                       f"(attendu : {expected}).")
            if check_files and media_sources is not None:
                src = media_sources.get(fname)
                if not src:
                    c.add(WARNING, ml, f"fichier source de « {fname} » inconnu : il ne sera "
                                       "pas copié lors de l'export.")
                elif not Path(src).is_file():
                    c.add(ERROR, ml, f"fichier introuvable : {src}")
        if not _is_int(m.page) or m.page < 1:
            c.add(ERROR, ml, "page doit être un entier ≥ 1.")
        if (not isinstance(m.focus_top, list) or len(m.focus_top) != 4
                or not all(_is_number(v) for v in m.focus_top)):
            c.add(ERROR, ml, "focus_top doit contenir exactement 4 nombres.")
        if not isinstance(m.legend, str):
            c.add(ERROR, ml, "legend doit être une chaîne.")
        for k in m.extras:
            c.add(INFO, ml, f"champ inconnu « {k} » conservé.")

    # --- scènes
    scene_names: list[str] = []
    scene_ids: list[str] = []
    if not phase.scenes and "scenes" not in phase.raw:
        c.add(ERROR, f"{loc} › scenes", "aucune scène définie (V2 : la scène pilote vue, média, "
                                        "overlays et prompteur).")
    for i, s in enumerate(phase.scenes):
        sl = f"{loc} › scène « {s.name or i + 1} »"
        for f in ("id", "name", "view", "media", "theme", "prompteur"):
            if not isinstance(getattr(s, f), str):
                c.add(ERROR, sl, f"{f} doit être une chaîne.")
        if isinstance(s.id, str):
            if not C.SCENE_ID_REGEX.match(s.id):
                c.add(ERROR, sl, f"identifiant « {s.id} » invalide (lettres, chiffres, « _ » et « - », "
                                 "64 caractères max) : il est utilisé dans les appels Companion.")
            elif s.id in scene_ids:
                c.add(ERROR, sl, f"identifiant « {s.id} » en double.")
            scene_ids.append(s.id)
        if not isinstance(s.overlays, dict):
            c.add(ERROR, sl, "overlays doit être un objet { }.")
        else:
            for k in C.OVERLAY_KEYS:
                if not isinstance(s.overlays.get(k), bool):
                    c.add(ERROR, sl, f"overlays.{k} doit être true ou false.")
            for k in s.overlays:
                if k not in C.OVERLAY_KEYS:
                    c.add(WARNING, sl, f"overlay inconnu « {k} » (ignoré par les overlays).")
            if s.overlays.get("media") is True and isinstance(s.media, str) and not s.media:
                c.add(WARNING, sl, "le bandeau média est activé mais la scène n'a pas de média.")
        if isinstance(s.name, str):
            if not s.name.strip():
                c.add(ERROR, sl, "nom de scène vide.")
            elif s.name in scene_names:
                c.add(WARNING, sl, "nom de scène en double (l'identifiant reste unique).")
            scene_names.append(s.name)
        if isinstance(s.view, str) and s.view not in phase.views:
            c.add(ERROR, sl, f"la vue « {s.view} » n'existe pas.")
        if isinstance(s.media, str) and s.media and s.media not in media_names:
            c.add(ERROR, sl, f"le média « {s.media} » n'existe pas.")
        if isinstance(s.theme, str) and s.theme not in theme_names:
            c.add(ERROR, sl, f"le thème « {s.theme} » n'existe pas.")
        if isinstance(s.prompteur, str) and s.prompteur:
            if not s.prompteur.lower().endswith(".txt"):
                c.add(WARNING, sl, "le fichier de prompteur devrait être un .txt.")
            if prompteurs is not None and s.prompteur not in prompteurs:
                c.add(ERROR, sl, f"fichier de prompteur « {s.prompteur} » absent du projet.")
        if isinstance(s.view, str) and isinstance(s.media, str) and s.view in phase.views:
            if s.media and "media" not in s.view and s.view.endswith("_only"):
                c.add(INFO, sl, f"un média est associé mais la vue « {s.view} » semble "
                                "ne pas en afficher.")
        for k in s.extras:
            c.add(INFO, sl, f"champ inconnu « {k} » conservé.")

    for k in phase.extras:
        if k == "name":                      # titre de la phase (V2, facultatif)
            if not isinstance(phase.extras[k], str):
                c.add(ERROR, loc, "name doit être une chaîne.")
            continue
        c.add(INFO, loc, f"champ inconnu « {k} » conservé.")
    return c.issues


def validate_project(project: StreamProject, settings=None,
                     check_files: bool = True) -> list[Issue]:
    c = _Collector()
    name = project.name
    if not is_safe_name(name):
        c.add(ERROR, "stream", f"le nom « {name} » doit contenir uniquement lettres, chiffres, "
                               "« _ » et « - » (contrôle de l'action API « phase »).")
    if name.lower() in C.PROTECTED_STATE_FILES or name.startswith("."):
        c.add(ERROR, "stream", "nom de stream réservé.")
    if not project.phases:
        c.add(ERROR, "stream", "aucune phase : l'API répondrait « Aucune phase disponible. »")

    # Un nom de fichier = une source (media_sources est indexé par nom de
    # fichier ; les conflits sont résolus à l'import en renommant).
    for fname in project.all_media_files():
        if fname.lower() in C.PROTECTED_STATE_FILES:
            c.add(ERROR, "médias", f"« {fname} » est un nom de fichier d'état réservé.")

    for fname in project.prompteurs:
        if not fname.lower().endswith(".txt") or "/" in fname or "\\" in fname:
            c.add(ERROR, "prompteur", f"nom de fichier invalide : « {fname} ».")

    for i, phase in enumerate(project.phases):
        c.issues.extend(validate_phase(
            phase, phase_id(i), stream_name=name, settings=settings,
            prompteurs=project.prompteurs, media_sources=project.media_sources,
            check_files=check_files))
    for note in project.import_notes:
        c.issues.append(note)
    return c.issues


def has_errors(issues: list[Issue]) -> bool:
    return any(i.severity == ERROR for i in issues)


def count(issues: list[Issue]) -> dict[str, int]:
    out = {ERROR: 0, WARNING: 0, INFO: 0}
    for i in issues:
        out[i.severity] += 1
    return out
