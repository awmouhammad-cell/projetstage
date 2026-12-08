"""Modèle de données d'un stream / d'une phase.

Principes :
* chaque objet conserve les champs inconnus (``extras``) et l'ordre
  d'origine des clés (``key_order``) afin qu'un import suivi d'un export
  ne perde aucune donnée ;
* les valeurs sont conservées telles qu'elles ont été lues (y compris un
  type inattendu) : c'est le module ``validation`` qui signale les écarts,
  jamais le modèle qui « corrige » silencieusement ;
* l'architecture accepte plusieurs intervenants (``intv1``, ``intv2``...)
  même si l'interface V1 n'édite que ``intv1``.
"""

from __future__ import annotations

import copy
import ntpath
import re
from dataclasses import dataclass, field
from typing import Any

from . import constants as C

SPEAKER_KEY_REGEX = re.compile(r"^intv(\d+)$")


# ---------------------------------------------------------------------------
# Outils de fusion « champs connus + champs inconnus » en respectant l'ordre
# ---------------------------------------------------------------------------
def _split(data: dict, known: tuple[str, ...]) -> tuple[dict, list[str]]:
    extras = {k: copy.deepcopy(v) for k, v in data.items() if k not in known}
    return extras, list(data.keys())


def _merge(order: list[str], known_values: dict, extras: dict) -> dict:
    out: dict[str, Any] = {}
    for key in order:
        if key in known_values:
            out[key] = known_values[key]
        elif key in extras:
            out[key] = copy.deepcopy(extras[key])
    for key, value in known_values.items():
        if key not in out:
            out[key] = value
    for key, value in extras.items():
        if key not in out:
            out[key] = copy.deepcopy(value)
    return out


def clean_number(value: Any) -> Any:
    """Convertit 16.0 -> 16 (comme dans le fichier de référence)."""
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


# ---------------------------------------------------------------------------
# SuperSource
# ---------------------------------------------------------------------------
@dataclass
class Box:
    box: Any = 1
    on_air: Any = False
    source: Any = "1"
    size: Any = 1
    x: Any = 0
    y: Any = 0
    crop_enable: Any = False
    crop_top: Any = 0
    crop_bottom: Any = 0
    crop_left: Any = 0
    crop_right: Any = 0
    extras: dict = field(default_factory=dict)
    key_order: list = field(default_factory=list)
    # hors JSON : propriétés absentes à l'import, complétées par défaut
    filled: list = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict) -> "Box":
        if not isinstance(data, dict):
            data = {}
        extras, order = _split(data, C.BOX_FIELDS)
        kwargs = {k: copy.deepcopy(data[k]) for k in C.BOX_FIELDS if k in data}
        filled = [k for k in C.BOX_FIELDS if k not in data] if data else []
        return cls(**kwargs, extras=extras, key_order=order, filled=filled)

    def to_dict(self) -> dict:
        known = {k: getattr(self, k) for k in C.BOX_FIELDS}
        return _merge(self.key_order, known, self.extras)

    def reset_transform(self) -> None:
        self.size = 1
        self.x = 0
        self.y = 0
        self.crop_enable = False
        self.crop_top = self.crop_bottom = self.crop_left = self.crop_right = 0


@dataclass
class View:
    transition_rate_ms: Any = C.DEFAULT_TRANSITION_RATE_MS
    transition_easing: Any = "Linear"
    boxes: list = field(default_factory=list)
    extras: dict = field(default_factory=dict)
    key_order: list = field(default_factory=list)
    # boxes au format brut lorsque "boxes" n'était pas une liste
    raw_boxes: Any = None

    @classmethod
    def from_dict(cls, data: dict) -> "View":
        if not isinstance(data, dict):
            data = {}
        extras, order = _split(data, C.VIEW_FIELDS)
        raw = data.get("boxes", [])
        boxes: list[Box] = []
        raw_boxes = None
        if isinstance(raw, list):
            boxes = [Box.from_dict(b) for b in raw]
            for i, b in enumerate(boxes):                  # numéro absent : sa position
                if "box" in b.filled:
                    b.box = i + 1
        else:
            raw_boxes = copy.deepcopy(raw)
        view = cls(
            transition_rate_ms=copy.deepcopy(
                data.get("transition_rate_ms", C.DEFAULT_TRANSITION_RATE_MS)),
            transition_easing=copy.deepcopy(data.get("transition_easing", "Linear")),
            boxes=boxes, extras=extras, key_order=order, raw_boxes=raw_boxes,
        )
        if "transition_rate_ms" not in data:
            view.key_order.append("transition_rate_ms")
        return view

    @classmethod
    def default(cls) -> "View":
        return cls(boxes=[Box(box=i + 1, on_air=(i == 0), source="1")
                          for i in range(C.BOX_COUNT)])

    def to_dict(self) -> dict:
        boxes = self.raw_boxes if self.raw_boxes is not None else [
            b.to_dict() for b in self.boxes]
        known = {
            "transition_rate_ms": self.transition_rate_ms,
            "transition_easing": self.transition_easing,
            "boxes": boxes,
        }
        return _merge(self.key_order, known, self.extras)

    def ensure_four_boxes(self) -> None:
        """Complète la vue pour avoir exactement les boxes 1 à 4 (indices 0-3)."""
        if self.raw_boxes is not None:
            self.raw_boxes = None
        by_number = {}
        for b in self.boxes:
            if isinstance(b.box, int) and 1 <= b.box <= C.BOX_COUNT and b.box not in by_number:
                by_number[b.box] = b
        self.boxes = [by_number.get(i + 1) or Box(box=i + 1, on_air=False)
                      for i in range(C.BOX_COUNT)]


# ---------------------------------------------------------------------------
# Intervenant / médias / scènes
# ---------------------------------------------------------------------------
SPEAKER_FIELDS = ("name", "function", "bgccolor", "box")
MEDIA_FIELDS = ("name", "path", "legend", "page", "focus_top")
SCENE_FIELDS = ("id", "name", "view", "media", "theme", "prompteur", "overlays")


def default_overlays(media: Any = "") -> dict:
    """Overlays d'une scène sans bloc "overlays" (fichier V1) : tous visibles,
    sauf le bandeau média si la scène n'a pas de média. Même règle que l'API."""
    out = {k: True for k in C.OVERLAY_KEYS}
    out["media"] = bool(media)
    return out


def _insert_after(order: list, key: str, after: str) -> None:
    if key in order:
        return
    order.insert(order.index(after) + 1 if after in order else 0, key)


@dataclass
class Speaker:
    name: Any = ""
    function: Any = ""
    bgccolor: Any = "336699"
    box: Any = 1
    extras: dict = field(default_factory=dict)
    key_order: list = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict) -> "Speaker":
        if not isinstance(data, dict):
            data = {}
        extras, order = _split(data, SPEAKER_FIELDS)
        kwargs = {k: copy.deepcopy(data[k]) for k in SPEAKER_FIELDS if k in data}
        _insert_after(order, "function", "name")          # V1 -> V2
        return cls(**kwargs, extras=extras, key_order=order)

    def to_dict(self) -> dict:
        return _merge(self.key_order, {k: getattr(self, k) for k in SPEAKER_FIELDS},
                      self.extras)


@dataclass
class Media:
    name: Any = ""
    path: Any = ""
    legend: Any = ""
    page: Any = 1
    focus_top: Any = field(default_factory=lambda: [0, 0, 0, 0])
    extras: dict = field(default_factory=dict)
    key_order: list = field(default_factory=list)
    # --- hors JSON ---
    # Si vrai, "path" est recalculé (chemin UNC) à partir du stream et du
    # nom de fichier. Faux si le chemin importé ne suit pas la convention.
    auto_path: bool = True

    @classmethod
    def from_dict(cls, data: dict) -> "Media":
        if not isinstance(data, dict):
            data = {}
        extras, order = _split(data, MEDIA_FIELDS)
        kwargs = {k: copy.deepcopy(data[k]) for k in MEDIA_FIELDS if k in data}
        return cls(**kwargs, extras=extras, key_order=order)

    def to_dict(self) -> dict:
        return _merge(self.key_order, {k: getattr(self, k) for k in MEDIA_FIELDS},
                      self.extras)

    @property
    def file_name(self) -> str:
        """Nom du fichier dans le dossier medias (dernier segment du chemin)."""
        if not isinstance(self.path, str) or not self.path:
            return ""
        return ntpath.basename(self.path.replace("/", "\\"))

    @property
    def extension(self) -> str:
        name = self.file_name
        return name.rsplit(".", 1)[-1].lower() if "." in name else ""


@dataclass
class Scene:
    id: Any = ""
    name: Any = ""
    view: Any = ""
    media: Any = ""
    theme: Any = ""
    prompteur: Any = ""
    overlays: Any = field(default_factory=default_overlays)
    extras: dict = field(default_factory=dict)
    key_order: list = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict) -> "Scene":
        if not isinstance(data, dict):
            data = {}
        extras, order = _split(data, SCENE_FIELDS)
        kwargs = {k: copy.deepcopy(data[k]) for k in SCENE_FIELDS if k in data}
        if "overlays" not in data:                         # V1 -> V2
            kwargs["overlays"] = default_overlays(data.get("media", ""))
            order.append("overlays")
        elif isinstance(kwargs["overlays"], dict) and any(k not in kwargs["overlays"]
                                                          for k in C.OVERLAY_KEYS):
            # complète les clés manquantes sans toucher aux valeurs présentes
            kwargs["overlays"] = {**default_overlays(data.get("media", "")), **kwargs["overlays"]}
        if "id" not in data:
            order.insert(0, "id")
        return cls(**kwargs, extras=extras, key_order=order)

    def to_dict(self) -> dict:
        return _merge(self.key_order, {k: getattr(self, k) for k in SCENE_FIELDS},
                      self.extras)


# ---------------------------------------------------------------------------
# Phase
# ---------------------------------------------------------------------------
PHASE_KNOWN = ("version", "template", "media", "scenes", "views", "themes")


def unique_scene_id(wanted: str, taken) -> str:
    """Identifiant de scène valide et unique (scene_01, scene_02...)."""
    base = re.sub(r"[^A-Za-z0-9_-]+", "_", str(wanted or "")).strip("_")[:56] or "scene"
    cand, n = base, 2
    while cand in taken:
        cand = f"{base}_{n}"
        n += 1
    return cand


@dataclass
class Phase:
    version: Any = C.FORMAT_VERSION
    template: Any = C.DEFAULT_TEMPLATE
    speakers: dict = field(default_factory=dict)      # "intv1" -> Speaker
    media: list = field(default_factory=list)          # list[Media]
    scenes: list = field(default_factory=list)         # list[Scene]
    views: dict = field(default_factory=dict)          # nom -> View
    themes: Any = field(default_factory=list)          # list[str]
    extras: dict = field(default_factory=dict)
    key_order: list = field(default_factory=list)
    # Valeurs brutes conservées quand le type n'est pas celui attendu
    raw: dict = field(default_factory=dict)
    # --- hors JSON : version lue à l'import et notes de migration V1 -> V2
    source_version: Any = C.FORMAT_VERSION
    migration_notes: list = field(default_factory=list)

    # -------------------------------------------------------------- import
    @classmethod
    def from_dict(cls, data: dict) -> "Phase":
        if not isinstance(data, dict):
            raise ValueError("Le JSON d'une phase doit être un objet { ... }.")
        speaker_keys = tuple(k for k in data if SPEAKER_KEY_REGEX.match(k))
        extras, order = _split(data, PHASE_KNOWN + speaker_keys)
        phase = cls(extras=extras, key_order=order)
        phase.template = copy.deepcopy(data.get("template", C.DEFAULT_TEMPLATE))
        if "template" not in data:
            phase.key_order.insert(0, "template")
        # Version : un fichier sans "version" est V1 et sera exporté en V2.
        phase.source_version = data.get("version", "1")
        phase.version = C.FORMAT_VERSION
        if "version" not in data:
            phase.key_order.insert(0, "version")
        for key in speaker_keys:
            phase.speakers[key] = Speaker.from_dict(data[key])

        for key, target, builder in (("media", "media", Media.from_dict),
                                     ("scenes", "scenes", Scene.from_dict)):
            value = data.get(key, [])
            if isinstance(value, list):
                setattr(phase, target, [builder(item) for item in value])
            else:
                phase.raw[key] = copy.deepcopy(value)

        views = data.get("views", {})
        if isinstance(views, dict):
            phase.views = {name: View.from_dict(v) for name, v in views.items()}
        else:
            phase.raw["views"] = copy.deepcopy(views)

        themes = data.get("themes", [])
        phase.themes = copy.deepcopy(themes) if isinstance(themes, list) else []
        if not isinstance(themes, list):
            phase.raw["themes"] = copy.deepcopy(themes)
        phase.migration_notes = phase.ensure_scene_ids()
        return phase

    def ensure_scene_ids(self) -> list[str]:
        """Migration V1 -> V2 : donne à chaque scène un identifiant unique.
        Même règle que l'API (scene_01, scene_02... d'après la position) pour
        que Companion garde les mêmes identifiants avant et après migration."""
        notes = []
        valid = [s.id for s in self.scenes if isinstance(s.id, str) and C.SCENE_ID_REGEX.match(s.id)]
        taken: set[str] = set()
        for i, s in enumerate(self.scenes):
            if isinstance(s.id, str) and C.SCENE_ID_REGEX.match(s.id) and valid.count(s.id) == 1:
                taken.add(s.id)
                continue
            new = unique_scene_id(f"scene_{i + 1:02d}", taken | set(valid))
            notes.append(f"scène {i + 1} : identifiant « {new} » attribué")
            s.id = new
            taken.add(new)
        return notes

    def new_scene_id(self) -> str:
        return unique_scene_id(f"scene_{len(self.scenes) + 1:02d}", {s.id for s in self.scenes})

    # -------------------------------------------------------------- export
    def to_dict(self) -> dict:
        known: dict[str, Any] = {"version": self.version, "template": self.template}
        for key, speaker in self.speakers.items():
            known[key] = speaker.to_dict()
        known["media"] = self.raw.get("media", [m.to_dict() for m in self.media])
        known["scenes"] = self.raw.get("scenes", [s.to_dict() for s in self.scenes])
        known["views"] = self.raw.get(
            "views", {name: v.to_dict() for name, v in self.views.items()})
        known["themes"] = self.raw.get("themes", copy.deepcopy(self.themes))
        # Respecte l'ordre d'origine ; un nouvel intervenant se place après
        # le dernier intervenant existant.
        order = list(self.key_order)
        for key in self.speakers:
            if key not in order:
                anchor = max((i for i, k in enumerate(order) if SPEAKER_KEY_REGEX.match(k)),
                             default=order.index("template") if "template" in order else -1)
                order.insert(anchor + 1, key)
        order = [k for k in order if not (SPEAKER_KEY_REGEX.match(k) and k not in self.speakers
                                          and k not in self.extras)]
        return _merge(order, known, self.extras)

    # ------------------------------------------------------------- helpers
    @property
    def primary_speaker(self) -> Speaker:
        if "intv1" not in self.speakers:
            self.speakers["intv1"] = Speaker()
        return self.speakers["intv1"]

    def media_names(self) -> list[str]:
        return [m.name for m in self.media if isinstance(m.name, str)]

    def view_names(self) -> list[str]:
        return list(self.views.keys())

    def theme_names(self) -> list[str]:
        return [t for t in self.themes if isinstance(t, str)]

    def find_media(self, name: str) -> Media | None:
        return next((m for m in self.media if m.name == name), None)

    # Opérations de renommage avec mise à jour des références --------------
    def rename_view(self, old: str, new: str) -> int:
        if old not in self.views or not new or new in self.views:
            raise ValueError("Renommage de vue impossible.")
        self.views = {(new if k == old else k): v for k, v in self.views.items()}
        count = 0
        for scene in self.scenes:
            if scene.view == old:
                scene.view = new
                count += 1
        return count

    def rename_media(self, old: str, new: str) -> int:
        count = 0
        for m in self.media:
            if m.name == old:
                m.name = new
        for scene in self.scenes:
            if scene.media == old:
                scene.media = new
                count += 1
        return count

    def rename_theme(self, old: str, new: str) -> int:
        self.themes = [new if t == old else t for t in self.themes]
        count = 0
        for scene in self.scenes:
            if scene.theme == old:
                scene.theme = new
                count += 1
        return count

    def clone(self) -> "Phase":
        return copy.deepcopy(self)


# ---------------------------------------------------------------------------
# Stream (projet)
# ---------------------------------------------------------------------------
@dataclass
class StreamProject:
    name: str = "stream1"
    phases: list = field(default_factory=list)                 # list[Phase]
    # nom de fichier dans medias/ -> chemin absolu du fichier source local
    media_sources: dict = field(default_factory=dict)
    # nom de fichier du prompteur -> contenu texte
    prompteurs: dict = field(default_factory=dict)
    # dossier local du projet (None tant que non enregistré)
    local_dir: str | None = None
    # Avertissements produits lors de l'import (doublons JSON, BOM...)
    import_notes: list = field(default_factory=list)

    def phase_ids(self) -> list[str]:
        return [phase_id(i) for i in range(len(self.phases))]

    def all_media_files(self) -> dict[str, list[tuple[str, Media]]]:
        """nom de fichier -> [(id de phase, média)] pour tout le stream."""
        files: dict[str, list[tuple[str, Media]]] = {}
        for pid, phase in zip(self.phase_ids(), self.phases):
            for m in phase.media:
                if m.file_name:
                    files.setdefault(m.file_name, []).append((pid, m))
        return files

    # Instantané complet pour annuler/rétablir --------------------------------
    def snapshot(self) -> dict:
        return {
            "name": self.name,
            "phases": [copy.deepcopy(p) for p in self.phases],
            "media_sources": dict(self.media_sources),
            "prompteurs": dict(self.prompteurs),
        }

    def restore(self, snap: dict) -> None:
        self.name = snap["name"]
        self.phases = [copy.deepcopy(p) for p in snap["phases"]]
        self.media_sources = dict(snap["media_sources"])
        self.prompteurs = dict(snap["prompteurs"])


def phase_id(index: int) -> str:
    """Index 0 -> "p01" (convention du système existant)."""
    return f"{C.PHASE_ID_PREFIX}{index + 1:02d}"


def phase_filename(index: int) -> str:
    """Index 0 -> "phase_1.json" (doit respecter /^phase_.*\\.json$/i)."""
    return f"phase_{index + 1}.json"
