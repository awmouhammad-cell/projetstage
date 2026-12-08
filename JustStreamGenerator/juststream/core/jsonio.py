"""Lecture / écriture JSON compatible PHP (json_decode / json_encode).

* Écriture en UTF-8 SANS BOM (json_decode échoue avec un BOM).
* Indentation de 2 espaces + saut de ligne final, comme phase_1.json.
* Les antislashs des chemins UNC sont échappés par la bibliothèque json
  ("\\\\10.1.1.94\\..."), jamais à la main.
* Écriture atomique (fichier temporaire puis remplacement).
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import constants as C


class JsonLoadError(Exception):
    """Erreur de lecture d'un JSON, avec un message compréhensible."""


@dataclass
class LoadResult:
    data: Any
    duplicate_keys: list = field(default_factory=list)   # [(chemin, clé)]
    had_bom: bool = False


def dumps(data: Any) -> str:
    return json.dumps(data, indent=C.JSON_INDENT, ensure_ascii=False,
                      allow_nan=False) + "\n"


def loads(text: str) -> LoadResult:
    had_bom = text.startswith("﻿")
    if had_bom:
        text = text[1:]
    duplicates: list[tuple[str, str]] = []

    def hook(pairs):
        seen = set()
        for key, _ in pairs:
            if key in seen:
                duplicates.append(("objet", key))
            seen.add(key)
        return dict(pairs)

    try:
        data = json.loads(text, object_pairs_hook=hook)
    except json.JSONDecodeError as exc:
        raise JsonLoadError(
            f"JSON invalide à la ligne {exc.lineno}, colonne {exc.colno} : {_fr(exc.msg)}"
        ) from exc
    return LoadResult(data=data, duplicate_keys=duplicates, had_bom=had_bom)


def load_file(path: str | os.PathLike) -> LoadResult:
    p = Path(path)
    try:
        raw = p.read_bytes()
    except FileNotFoundError as exc:
        raise JsonLoadError(f"Fichier introuvable : {p}") from exc
    except OSError as exc:
        raise JsonLoadError(f"Impossible de lire {p} : {exc.strerror or exc}") from exc
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise JsonLoadError(
            f"{p.name} n'est pas encodé en UTF-8 (octet invalide en position {exc.start})."
        ) from exc
    return loads(text)


def write_text_atomic(path: str | os.PathLike, text: str) -> None:
    """Écrit un fichier texte UTF-8 (sans BOM, fins de ligne LF) de façon atomique."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".jsg_", suffix=".tmp", dir=str(p.parent))
    try:
        with os.fdopen(fd, "w", encoding=C.JSON_ENCODING, newline="\n") as fh:
            fh.write(text)
        os.replace(tmp, p)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def write_json(path: str | os.PathLike, data: Any) -> None:
    write_text_atomic(path, dumps(data))


_TRANSLATIONS = {
    "Expecting value": "valeur attendue",
    "Expecting ',' delimiter": "virgule attendue",
    "Expecting ':' delimiter": "deux-points attendus",
    "Expecting property name enclosed in double quotes":
        "nom de propriété entre guillemets doubles attendu",
    "Unterminated string starting at": "chaîne non terminée",
    "Extra data": "données en trop après la fin du JSON",
    "Invalid control character at": "caractère de contrôle invalide",
    "Invalid \\escape": "séquence d'échappement invalide (antislash non doublé ?)",
}


def _fr(msg: str) -> str:
    for en, fr in _TRANSLATIONS.items():
        if msg.startswith(en):
            return fr
    return msg
