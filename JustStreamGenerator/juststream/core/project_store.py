"""Création, ouverture, import, enregistrement et duplication de streams."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from . import constants as C
from . import jsonio
from .exporter import ExportOptions, ExportReport, write_stream_tree
from .model import Media, Phase, Scene, StreamProject
from .paths import media_unc_path, natural_key
from .validation import INFO, WARNING, Issue


def resource_path(*parts: str) -> Path:
    """Chemin d'une ressource (compatible PyInstaller)."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    if getattr(sys, "_MEIPASS", None):
        base = base / "juststream"
    return base.joinpath("resources", *parts)


def reference_phase_dict() -> dict:
    return jsonio.load_file(resource_path("reference_phase.json")).data


# ---------------------------------------------------------------------------
# Création
# ---------------------------------------------------------------------------
def new_phase() -> Phase:
    """Nouvelle phase basée sur le fichier de référence (vues, thèmes, intv1).

    Les médias et scènes de la référence ne sont pas repris ; une scène
    initiale sans média est créée pour obtenir directement un JSON valide.
    """
    ref = reference_phase_dict()
    ref["media"] = []
    ref["scenes"] = []
    phase = Phase.from_dict(ref)
    phase.source_version = phase.version            # nouvelle phase : déjà au format V2
    phase.migration_notes = []
    first_view = next(iter(phase.views), "")
    phase.scenes.append(Scene(id="scene_01", name="scène 1", view=first_view, media="",
                              theme=(phase.themes[0] if phase.themes else ""),
                              prompteur=""))
    return phase


def new_project(name: str) -> StreamProject:
    return StreamProject(name=name, phases=[new_phase()])


def duplicate_project(project: StreamProject, new_name: str) -> StreamProject:
    dup = StreamProject(name=new_name,
                        phases=[p.clone() for p in project.phases],
                        media_sources=dict(project.media_sources),
                        prompteurs=dict(project.prompteurs))
    return dup


# ---------------------------------------------------------------------------
# Import
# ---------------------------------------------------------------------------
def _notes_from_load(res: jsonio.LoadResult, where: str) -> list[Issue]:
    notes = []
    if res.had_bom:
        notes.append(Issue(WARNING, where, "le fichier d'origine contenait un BOM UTF-8 : "
                                           "json_decode() de PHP l'aurait refusé. Il sera "
                                           "réécrit sans BOM."))
    for _, key in res.duplicate_keys:
        notes.append(Issue(WARNING, where, f"clé « {key} » en double dans le JSON d'origine : "
                                           "seule la dernière valeur est conservée (comme PHP)."))
    return notes


def phase_from_file(path: str | os.PathLike) -> tuple[Phase, list[Issue]]:
    res = jsonio.load_file(path)
    if not isinstance(res.data, dict):
        raise jsonio.JsonLoadError("Le fichier ne contient pas un objet JSON de phase.")
    return Phase.from_dict(res.data), _notes_from_load(res, Path(path).name)


def guess_stream_name(phase: Phase) -> str | None:
    r"""Déduit le stream depuis un chemin \\hote\partage\<stream>\medias\fichier."""
    for m in phase.media:
        if isinstance(m.path, str):
            parts = [p for p in m.path.replace("/", "\\").split("\\") if p]
            if len(parts) >= 3 and parts[-2].lower() == C.MEDIAS_DIRNAME:
                return parts[-3]
    return None


def _flag_auto_paths(project: StreamProject, host: str, share: str) -> None:
    for phase in project.phases:
        for m in phase.media:
            m.auto_path = bool(m.file_name) and m.path == media_unc_path(
                host, share, project.name, m.file_name)


def import_stream_folder(folder: str | os.PathLike, host: str = C.DEFAULT_HOST,
                         share: str = C.DEFAULT_SHARE_NAME,
                         prompteur_dirname: str = C.DEFAULT_PROMPTEUR_DIRNAME
                         ) -> StreamProject:
    """Importe un dossier de stream en reproduisant la détection de getPhases()."""
    folder = Path(folder)
    if not folder.is_dir():
        raise FileNotFoundError(f"Dossier introuvable : {folder}")
    project = StreamProject(name=folder.name)
    notes: list[Issue] = []

    phases_dir = folder / C.PHASES_DIRNAME
    found: list[tuple[str, Phase]] = []
    if phases_dir.is_dir():
        for entry in sorted(os.listdir(phases_dir)):            # scandir() trie
            pdir = phases_dir / entry
            if not pdir.is_dir() or entry.startswith("."):
                continue
            files = sorted(os.listdir(pdir))
            json_name = next((f for f in files if C.PHASE_FILE_REGEX.match(f)), None)
            if json_name is None and C.LEGACY_PHASE_FILENAME in files:
                json_name = C.LEGACY_PHASE_FILENAME
                notes.append(Issue(WARNING, entry, "seul phase.json est présent : getPhases() "
                                                   "ne détecte pas cette phase. Elle sera "
                                                   "réexportée en phase_N.json."))
            if json_name is None:
                continue
            others = [f for f in files if C.PHASE_FILE_REGEX.match(f) and f != json_name]
            if others:
                notes.append(Issue(WARNING, entry, f"plusieurs fichiers de phase ; "
                                                   f"{json_name} est utilisé (comme getPhases)."))
            try:
                phase, n = phase_from_file(pdir / json_name)
            except jsonio.JsonLoadError as exc:
                notes.append(Issue(WARNING, entry, f"phase ignorée : {exc}"))
                continue
            notes.extend(n)
            found.append((entry, phase))
    found.sort(key=lambda t: natural_key(t[0]))                 # usort strnatcasecmp
    for i, (entry, phase) in enumerate(found):
        expected = f"p{i + 1:02d}"
        if entry != expected:
            notes.append(Issue(INFO, entry, f"sera renumérotée « {expected} »."))
        project.phases.append(phase)

    medias_dir = folder / C.MEDIAS_DIRNAME
    if medias_dir.is_dir():
        for name in os.listdir(medias_dir):
            if (medias_dir / name).is_file() and not name.startswith(".jsg_"):
                project.media_sources[name] = str((medias_dir / name).resolve())

    for d in (folder / prompteur_dirname,):
        if d.is_dir():
            for name in os.listdir(d):
                if name.lower().endswith(".txt") and (d / name).is_file():
                    project.prompteurs[name] = _read_text(d / name)
    # Fichiers de prompteur référencés mais rangés ailleurs (racine / phase)
    for i, (entry, phase) in enumerate(found):
        for s in phase.scenes:
            p = s.prompteur
            if isinstance(p, str) and p and p not in project.prompteurs:
                for cand in (phases_dir / entry / p, folder / p):
                    if cand.is_file():
                        project.prompteurs[p] = _read_text(cand)
                        break

    meta_path = folder / C.PROJECT_META_DIRNAME / C.PROJECT_META_FILENAME
    if meta_path.is_file():
        try:
            meta = jsonio.load_file(meta_path).data
            for fname, src in (meta.get("media_sources") or {}).items():
                if fname not in project.media_sources and isinstance(src, str):
                    project.media_sources[fname] = src
            if isinstance(meta.get("stream"), str) and meta["stream"]:
                project.name = meta["stream"]
        except (jsonio.JsonLoadError, AttributeError):
            pass

    _flag_auto_paths(project, host, share)
    project.import_notes = notes
    return project


def import_phase_json(path: str | os.PathLike, host: str = C.DEFAULT_HOST,
                      share: str = C.DEFAULT_SHARE_NAME) -> StreamProject:
    """Crée un projet à partir d'un fichier phase_*.json isolé."""
    phase, notes = phase_from_file(path)
    name = guess_stream_name(phase) or "stream1"
    project = StreamProject(name=name, phases=[phase], import_notes=notes)
    # Cherche les médias à côté du JSON (./, ../medias, ../../medias)
    base = Path(path).resolve().parent
    for m in phase.media:
        fname = m.file_name
        for cand in (base / fname, base.parent / C.MEDIAS_DIRNAME / fname,
                     base.parent.parent / C.MEDIAS_DIRNAME / fname):
            if fname and cand.is_file():
                project.media_sources[fname] = str(cand)
                break
        else:
            if isinstance(m.path, str) and _exists_quick(m.path):
                project.media_sources[fname] = m.path
    # Textes du prompteur référencés par les scènes (./, ../../prompteur, ../prompteur)
    for sc in phase.scenes:
        p = sc.prompteur
        if not isinstance(p, str) or not p or p in project.prompteurs or "/" in p or "\\" in p:
            continue
        for cand in (base / p, base.parent.parent / C.DEFAULT_PROMPTEUR_DIRNAME / p,
                     base.parent / C.DEFAULT_PROMPTEUR_DIRNAME / p):
            if cand.is_file():
                project.prompteurs[p] = _read_text(cand)
                break
    _flag_auto_paths(project, host, share)
    return project


def _exists_quick(path: str) -> bool:
    try:
        return os.path.isfile(path)
    except OSError:
        return False


def _read_text(path: Path) -> str:
    data = path.read_bytes()
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


read_text_file = _read_text


# ---------------------------------------------------------------------------
# Enregistrement local
# ---------------------------------------------------------------------------
def default_project_dir(workspace: str, name: str) -> Path:
    return Path(workspace) / name


def save_project(project: StreamProject, settings, target_dir: str | None = None
                 ) -> ExportReport:
    """Enregistre le projet localement (même arborescence que sur le partage).

    Les médias sont copiés dans le dossier medias/ du projet afin qu'il soit
    autonome ; les sauvegardes vont dans .juststream/backups/.
    """
    folder = Path(target_dir or project.local_dir
                  or default_project_dir(settings.workspace_dir, project.name))
    folder.mkdir(parents=True, exist_ok=True)
    opts = ExportOptions(
        prompteur_dirname=settings.prompteur_dirname,
        write_legacy_phase_json=False,
        disable_orphan_phases=True,
        copy_medias=True,
        backup_subdir=f"{C.PROJECT_META_DIRNAME}/backups",
        backup_keep=settings.backup_keep,
        write_meta=True,
        host=settings.host, share_name=settings.share_name,
    )
    # Les sources doivent pointer vers les copies locales après l'enregistrement.
    sources_before = dict(project.media_sources)
    report = write_stream_tree(project, folder, opts)
    for fname in project.all_media_files():
        local = folder / C.MEDIAS_DIRNAME / fname
        if local.is_file():
            project.media_sources[fname] = str(local.resolve())
    # Prompteurs supprimés du projet : retirés du dossier local (avec sauvegarde)
    pdir = folder / settings.prompteur_dirname
    if pdir.is_dir():
        from .exporter import _Writer  # réutilise la logique de sauvegarde
        w = _Writer(folder, opts, report)
        for name in os.listdir(pdir):
            if name.lower().endswith(".txt") and name not in project.prompteurs:
                w.remove(pdir / name)
    if project.media_sources != sources_before:
        # Réécrit les métadonnées avec les chemins locaux
        meta_path = folder / C.PROJECT_META_DIRNAME / C.PROJECT_META_FILENAME
        meta = jsonio.load_file(meta_path).data
        meta["media_sources"] = project.media_sources
        jsonio.write_json(meta_path, meta)
    project.local_dir = str(folder)
    project.import_notes = []
    return report


def open_project(folder: str | os.PathLike, settings) -> StreamProject:
    project = import_stream_folder(folder, settings.host, settings.share_name,
                                   settings.prompteur_dirname)
    project.local_dir = str(Path(folder).resolve())
    return project


def list_workspace(workspace: str) -> list[Path]:
    root = Path(workspace)
    if not root.is_dir():
        return []
    out = [d for d in root.iterdir()
           if d.is_dir() and (d / C.PROJECT_META_DIRNAME / C.PROJECT_META_FILENAME).is_file()]
    return sorted(out, key=lambda d: natural_key(d.name))


def add_media_file(project: StreamProject, phase: Phase, source: str,
                   settings) -> Media:
    """Ajoute un fichier comme média de la phase (nom de fichier sûr et unique)."""
    from .paths import sanitize_file_name, unique_name
    src = Path(source)
    if not src.is_file():
        raise FileNotFoundError(f"Fichier introuvable : {src}")
    ext = src.suffix.lower().lstrip(".")
    if ext not in C.ALLOWED_MEDIA_EXTENSIONS:
        raise ValueError(f"Le format « .{ext} » n'est pas accepté par l'API "
                         f"(formats autorisés : {', '.join(C.ALLOWED_MEDIA_EXTENSIONS)}).")
    fname = sanitize_file_name(src.name)
    # Même nom de fichier déjà utilisé par une autre source -> renomme
    existing = project.media_sources.get(fname)
    if existing and Path(existing).resolve() != src.resolve():
        stem, dot, e = fname.rpartition(".")
        taken = set(project.media_sources)
        i = 2
        while f"{stem}_{i}.{e}" in taken:
            i += 1
        fname = f"{stem}_{i}.{e}"
    project.media_sources[fname] = str(src.resolve())
    logical = unique_name(fname.rsplit(".", 1)[0], phase.media_names())
    media = Media(name=logical,
                  path=media_unc_path(settings.host, settings.share_name, project.name, fname),
                  legend="", page=1, focus_top=[0, 0, 0, 0])
    media.auto_path = True
    phase.media.append(media)
    return media


def refresh_media_paths(project: StreamProject, settings) -> None:
    for phase in project.phases:
        for m in phase.media:
            if m.auto_path and m.file_name:
                m.path = media_unc_path(settings.host, settings.share_name, project.name,
                                        m.file_name)


__all__ = [
    "new_phase", "new_project", "duplicate_project", "import_stream_folder",
    "import_phase_json", "save_project", "open_project", "add_media_file",
    "refresh_media_paths", "reference_phase_dict", "list_workspace",
]
