"""Tests réseau NON intrusifs.

* Aucune action de navigation de l'API n'est appelée (stream_get_next,
  phase_get_next, view_next... modifient l'état de la régie).
* Seule l'action « streams » (lecture seule : getStreams()) peut être
  interrogée, et uniquement si une URL d'API est renseignée.
* Toutes les opérations ont un délai maximum : un partage UNC indisponible
  peut bloquer Windows plusieurs dizaines de secondes.
"""

from __future__ import annotations

import concurrent.futures as cf
import json
import os
import socket
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass
from pathlib import Path

SMB_PORT = 445
READ_ONLY_API_ACTIONS = ("streams", "imports")

_pool = cf.ThreadPoolExecutor(max_workers=4, thread_name_prefix="jsg-net")


@dataclass
class CheckResult:
    ok: bool
    message: str
    detail: str = ""


def _with_timeout(fn, timeout: float, *args):
    fut = _pool.submit(fn, *args)
    try:
        return fut.result(timeout=timeout)
    except cf.TimeoutError:
        return CheckResult(False, "Délai dépassé", f"Aucune réponse après {timeout:.0f} s.")


def check_host(host: str, timeout: float = 2.0) -> CheckResult:
    """Teste l'ouverture du port SMB (445) du Raspberry Pi."""
    try:
        with socket.create_connection((host, SMB_PORT), timeout=timeout):
            return CheckResult(True, f"{host} joignable (SMB {SMB_PORT}).")
    except OSError as exc:
        return CheckResult(False, f"{host} injoignable",
                           f"Connexion au port {SMB_PORT} impossible : {exc}")


def _dir_check(path: str) -> CheckResult:
    try:
        p = Path(path)
        if not str(path).strip():
            return CheckResult(False, "Aucun dossier configuré")
        if p.is_dir():
            n = sum(1 for e in os.scandir(p) if e.is_dir())
            return CheckResult(True, "Dossier accessible", f"{n} dossier(s) de stream.")
        if p.exists():
            return CheckResult(False, "Ce chemin n'est pas un dossier", str(p))
        return CheckResult(False, "Dossier inaccessible",
                           f"{p} n'existe pas ou le partage n'est pas monté.")
    except OSError as exc:
        return CheckResult(False, "Erreur d'accès", str(exc))


def check_path(path: str, timeout: float = 5.0) -> CheckResult:
    return _with_timeout(_dir_check, timeout, path)


def _write_check(path: str) -> CheckResult:
    p = Path(path)
    if not p.is_dir():
        return CheckResult(False, "Dossier inaccessible", str(p))
    # Fichier temporaire à la racine : getStreams() n'énumère que les
    # dossiers, ce fichier est donc invisible pour l'API ; il est supprimé.
    probe = p / f".jsg_write_test_{uuid.uuid4().hex[:8]}.tmp"
    try:
        probe.write_text("test", encoding="utf-8")
        ok = probe.read_text(encoding="utf-8") == "test"
    except OSError as exc:
        return CheckResult(False, "Écriture refusée", f"{exc.strerror or exc}")
    finally:
        try:
            probe.unlink()
        except OSError:
            pass
    return CheckResult(ok, "Écriture autorisée" if ok else "Écriture incohérente")


def check_write(path: str, timeout: float = 8.0) -> CheckResult:
    return _with_timeout(_write_check, timeout, path)


def _api_check(url: str, action: str) -> CheckResult:
    if action not in READ_ONLY_API_ACTIONS:
        return CheckResult(False, "Action refusée",
                           "Seules les actions en lecture seule sont autorisées.")
    sep = "&" if "?" in url else "?"
    full = f"{url}{sep}{urllib.parse.urlencode({'action': action})}"
    try:
        with urllib.request.urlopen(full, timeout=4) as resp:   # noqa: S310
            body = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        return CheckResult(False, f"API : erreur HTTP {exc.code}", body[:300])
    except (urllib.error.URLError, OSError) as exc:
        return CheckResult(False, "API injoignable", str(exc))
    try:
        data = json.loads(body)
    except json.JSONDecodeError:
        return CheckResult(False, "Réponse API non JSON", body[:300])
    if isinstance(data, dict) and data.get("success"):
        names = [s.get("name") for s in data.get("streams", []) if isinstance(s, dict)]
        return CheckResult(True, f"API OK ({data.get('count', len(names))} stream(s))",
                           ", ".join(str(n) for n in names))
    return CheckResult(False, "API : réponse en échec", body[:300])


def check_api(url: str, timeout: float = 6.0) -> CheckResult:
    if not url.strip():
        return CheckResult(False, "URL de l'API non renseignée")
    return _with_timeout(_api_check, timeout, url.strip(), "streams")
