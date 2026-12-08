"""Constantes de compatibilité avec l'infrastructure existante (API PHP / Companion).

Toutes les valeurs ci-dessous sont déduites des fichiers fournis
(function.txt, config.txt, api.txt, phase_1.json). Ne pas les modifier
sans vérifier le code PHP correspondant.
"""

from __future__ import annotations

import re

APP_NAME = "JustStream Generator"
APP_VERSION = "1.0.0"
ORG_NAME = "JustStream"

# --- Format JSON -----------------------------------------------------------
# Le fichier de référence est en UTF-8 sans BOM, indenté sur 2 espaces,
# avec un saut de ligne final. json_decode() de PHP échoue avec un BOM.
JSON_INDENT = 2
JSON_ENCODING = "utf-8"

DEFAULT_TEMPLATE = "run_1people_1media"

# --- Arborescence (function.txt) -----------------------------------------
PHASES_DIRNAME = "phases"          # getPhases(): $streamPath . '/phases'
MEDIAS_DIRNAME = "medias"          # getAllMedias(): '/medias'
# Le dossier du prompteur n'est PAS défini par le code PHP : convention
# propre au générateur, modifiable dans les paramètres.
DEFAULT_PROMPTEUR_DIRNAME = "prompteur"
# Dossier de sauvegardes placé DANS le dossier du stream (jamais à la racine
# de Stream/, sinon getStreams() le prendrait pour un stream).
BACKUP_DIRNAME = "_backups"
# Métadonnées locales du générateur (non exportées vers le partage).
PROJECT_META_DIRNAME = ".juststream"
PROJECT_META_FILENAME = "project.json"

# getPhases() : preg_match('/^phase_.*\.json$/i', $file)
PHASE_FILE_REGEX = re.compile(r"^phase_.*\.json$", re.IGNORECASE)
# PHASE_FILENAME de config.php, lu en priorité par getPhaseFilePath()
# et EXCLUSIVEMENT par l'action API "phase".
LEGACY_PHASE_FILENAME = "phase.json"

PHASE_ID_PREFIX = "p"
PHASE_ID_REGEX = re.compile(r"^p(\d+)$")

# Action API "phase" : preg_match('/^[a-zA-Z0-9_-]+$/', ...)
SAFE_NAME_REGEX = re.compile(r"^[A-Za-z0-9_-]+$")

# --- Fichiers d'état : JAMAIS modifiés par un export ---------------------
PROTECTED_STATE_FILES = frozenset(
    {"state.json", "state_media.json", "state_view.json", "command.txt"}
)

# --- Médias (api.txt : $allowedExtensions) -------------------------------
ALLOWED_MEDIA_EXTENSIONS = (
    "mp4", "avi", "mov", "mkv", "wmv", "flv", "webm",
    "jpg", "jpeg", "png", "gif", "bmp", "webp",
    "pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "txt",
)
IMAGE_EXTENSIONS = ("jpg", "jpeg", "png", "gif", "bmp", "webp")
VIDEO_EXTENSIONS = ("mp4", "avi", "mov", "mkv", "wmv", "flv", "webm")
PDF_EXTENSIONS = ("pdf",)
TEXT_EXTENSIONS = ("txt",)
OFFICE_EXTENSIONS = ("doc", "docx", "xls", "xlsx", "ppt", "pptx")

# --- Réseau (config.txt / api.txt) ----------------------------------------
DEFAULT_RASPBERRY_ROOT = "/home/juststream/Stream"   # STREAM_ROOT
DEFAULT_HOST = "10.1.1.94"                            # codé en dur dans api.txt
DEFAULT_SHARE_NAME = "Stream"                         # \\10.1.1.94\Stream
DEFAULT_WINDOWS_PATH = r"Z:\Stream"                   # WINDOWS_PATH_PREFIX

# --- SuperSource ------------------------------------------------------------
BOX_COUNT = 4
BOX_FIELDS = (
    "box", "on_air", "source", "size", "x", "y",
    "crop_enable", "crop_top", "crop_bottom", "crop_left", "crop_right",
)
VIEW_FIELDS = ("transition_rate_ms", "transition_easing", "boxes")
DEFAULT_TRANSITION_RATE_MS = 600
# Seule valeur vérifiée dans le fichier de référence. On n'en propose pas
# d'autres tant qu'elles ne sont pas confirmées côté Companion/ATEM.
VERIFIED_EASINGS = ("Linear",)

DEFAULT_THEMES = ("red", "blue")
