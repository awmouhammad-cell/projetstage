"""Chemins et conventions de nommage (Linux / Windows / UNC)."""

from __future__ import annotations

import ntpath
import re
import unicodedata

from . import constants as C


def unc_root(host: str, share: str) -> str:
    r"""("10.1.1.94", "Stream") -> \\10.1.1.94\Stream"""
    host = host.strip().strip("\\/")
    share = share.strip().strip("\\/")
    return "\\\\" + host + "\\" + share


def media_unc_path(host: str, share: str, stream: str, file_name: str) -> str:
    r"""-> \\10.1.1.94\Stream\stream1\medias\pdf.pdf (format de api.txt)."""
    return ntpath.join(unc_root(host, share), stream, C.MEDIAS_DIRNAME, file_name)


def media_linux_path(raspberry_root: str, stream: str, file_name: str) -> str:
    return "/".join([raspberry_root.rstrip("/"), stream, C.MEDIAS_DIRNAME, file_name])


def linux_to_windows(path: str, linux_prefix: str, windows_prefix: str) -> str:
    """Reproduit media_open_current : str_replace(LINUX, WINDOWS) puis / -> \\."""
    return path.replace(linux_prefix, windows_prefix).replace("/", "\\")


def is_safe_name(name: str) -> bool:
    """Nom accepté par l'action API "phase" : /^[a-zA-Z0-9_-]+$/."""
    return bool(name) and bool(C.SAFE_NAME_REGEX.match(name))


def _strip_accents(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text)
                   if not unicodedata.combining(c))


def sanitize_name(text: str, fallback: str = "stream") -> str:
    """Propose un nom compatible : 'Mon Stream été' -> 'Mon_Stream_ete'."""
    text = _strip_accents(text.strip())
    text = re.sub(r"\s+", "_", text)
    text = re.sub(r"[^A-Za-z0-9_-]", "", text)
    return text or fallback


def sanitize_file_name(file_name: str) -> str:
    """Nom de fichier sûr pour medias/ et prompteur/.

    Évite notamment l'apostrophe, qui casserait la commande PowerShell
    générée par media_get_command : Start-Process -FilePath '...'.
    """
    base, dot, ext = file_name.rpartition(".")
    if not dot:
        base, ext = file_name, ""
    base = _strip_accents(base.strip())
    base = re.sub(r"\s+", "_", base)
    base = re.sub(r"[^A-Za-z0-9_.-]", "", base).strip(".") or "fichier"
    ext = re.sub(r"[^A-Za-z0-9]", "", ext).lower()
    return f"{base}.{ext}" if ext else base


def natural_key(text: str):
    """Clé de tri proche de strnatcasecmp() de PHP (p2 < p10)."""
    parts = re.split(r"(\d+)", text.lower())
    return [(0, int(p), "") if p.isdigit() else (1, 0, p) for p in parts if p != ""]


def unique_name(base: str, existing, sep: str = "_") -> str:
    existing = set(existing)
    if base not in existing:
        return base
    i = 2
    while f"{base}{sep}{i}" in existing:
        i += 1
    return f"{base}{sep}{i}"


def media_kind(extension: str) -> str:
    ext = extension.lower().lstrip(".")
    if ext in C.IMAGE_EXTENSIONS:
        return "image"
    if ext in C.VIDEO_EXTENSIONS:
        return "video"
    if ext in C.PDF_EXTENSIONS:
        return "pdf"
    if ext in C.TEXT_EXTENSIONS:
        return "text"
    if ext in C.OFFICE_EXTENSIONS:
        return "office"
    return "unknown"
