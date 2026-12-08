"""Écriture d'un stream sur disque (enregistrement local ET export réseau).

Garanties :
* les fichiers d'état (state.json, state_media.json, state_view.json,
  command.txt) ne sont JAMAIS écrits, déplacés ni supprimés ;
* tout fichier remplacé ou retiré est d'abord copié dans un dossier de
  sauvegarde horodaté ;
* rien n'est créé à la racine du partage, à part le dossier du stream ;
* la racine de destination doit déjà exister (un partage non monté n'est
  jamais « créé » par erreur sur le disque local) ;
* mode simulation (dry_run) : calcule le plan sans rien toucher.
"""

from __future__ import annotations

import filecmp
import hashlib
import os
import shutil
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from . import constants as C
from . import jsonio
from .model import StreamProject, phase_filename, phase_id
from .paths import media_unc_path, natural_key
from .validation import ERROR, has_errors, validate_project


class ProtectedFileError(RuntimeError):
    pass


class ExportError(RuntimeError):
    pass


@dataclass
class ExportOptions:
    prompteur_dirname: str = C.DEFAULT_PROMPTEUR_DIRNAME
    write_legacy_phase_json: bool = False
    disable_orphan_phases: bool = True
    copy_medias: bool = True
    dry_run: bool = False
    # Dossier de sauvegarde, relatif au dossier du stream.
    backup_subdir: str = C.BACKUP_DIRNAME
    backup_keep: int = 30
    # Écrit les métadonnées locales (.juststream/project.json) : local seulement
    write_meta: bool = False
    # Recalcule les chemins UNC des médias (host/share)
    host: str = C.DEFAULT_HOST
    share_name: str = C.DEFAULT_SHARE_NAME
    update_media_paths: bool = True
    # Autorise l'export malgré des erreurs de validation (déconseillé)
    force: bool = False


@dataclass
class ExportReport:
    target_dir: str = ""
    dry_run: bool = False
    written: list = field(default_factory=list)
    unchanged: list = field(default_factory=list)
    backed_up: list = field(default_factory=list)
    removed: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    backup_dir: str = ""

    def summary(self) -> str:
        verb = "seraient" if self.dry_run else "ont été"
        lines = [f"Destination : {self.target_dir}",
                 f"{len(self.written)} fichier(s) {verb} écrit(s), "
                 f"{len(self.unchanged)} inchangé(s), "
                 f"{len(self.backed_up)} sauvegardé(s), {len(self.removed)} retiré(s)."]
        if self.backup_dir and self.backed_up:
            lines.append(f"Sauvegarde : {self.backup_dir}")
        lines += [f"⚠ {w}" for w in self.warnings]
        return "\n".join(lines)


def is_protected(path: Path) -> bool:
    return path.name.lower() in C.PROTECTED_STATE_FILES


def _guard(path: Path) -> None:
    if is_protected(path):
        raise ProtectedFileError(
            f"Opération refusée : {path.name} est un fichier d'état utilisé par la régie.")


def _same_file(a: Path, b: Path) -> bool:
    try:
        sa, sb = a.stat(), b.stat()
    except OSError:
        return False
    if sa.st_size != sb.st_size:
        return False
    if int(sa.st_mtime) == int(sb.st_mtime):
        return True
    return filecmp.cmp(a, b, shallow=False)


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class _Writer:
    def __init__(self, stream_dir: Path, opts: ExportOptions, report: ExportReport):
        self.root = stream_dir
        self.opts = opts
        self.report = report
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.backup_dir = stream_dir / opts.backup_subdir / stamp
        report.backup_dir = str(self.backup_dir)

    def rel(self, p: Path) -> str:
        try:
            return p.relative_to(self.root).as_posix()
        except ValueError:
            return str(p)

    def backup(self, path: Path) -> None:
        _guard(path)
        if not path.exists():
            return
        dest = self.backup_dir / self.rel(path)
        self.report.backed_up.append(self.rel(path))
        if self.opts.dry_run:
            return
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, dest)

    def write_text(self, path: Path, text: str) -> None:
        _guard(path)
        if path.is_file():
            try:
                if path.read_bytes() == text.encode("utf-8"):
                    self.report.unchanged.append(self.rel(path))
                    return
            except OSError:
                pass
            self.backup(path)
        self.report.written.append(self.rel(path))
        if not self.opts.dry_run:
            jsonio.write_text_atomic(path, text)

    def copy_file(self, src: Path, dest: Path) -> None:
        _guard(dest)
        if dest.exists() and src.resolve() == dest.resolve():
            self.report.unchanged.append(self.rel(dest))   # même fichier
            return
        if dest.is_file():
            if _same_file(src, dest):
                self.report.unchanged.append(self.rel(dest))
                return
            self.backup(dest)
        self.report.written.append(self.rel(dest))
        if self.opts.dry_run:
            return
        dest.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".jsg_", suffix=".tmp", dir=str(dest.parent))
        os.close(fd)
        try:
            shutil.copy2(src, tmp)
            os.replace(tmp, dest)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    def remove(self, path: Path) -> None:
        _guard(path)
        if not path.is_file():
            return
        self.backup(path)
        self.report.removed.append(self.rel(path))
        if not self.opts.dry_run:
            path.unlink()

    def prune_backups(self) -> None:
        if self.opts.dry_run or self.opts.backup_keep <= 0:
            return
        base = self.root / self.opts.backup_subdir
        if not base.is_dir():
            return
        dirs = sorted((d for d in base.iterdir() if d.is_dir()), key=lambda d: d.name)
        for old in dirs[:-self.opts.backup_keep]:
            # Ne contient que des copies : aucun fichier d'état « vivant ».
            shutil.rmtree(old, ignore_errors=True)


def _phase_json_files(phase_dir: Path) -> list[Path]:
    if not phase_dir.is_dir():
        return []
    return [phase_dir / n for n in sorted(os.listdir(phase_dir))
            if (C.PHASE_FILE_REGEX.match(n) or n.lower() == C.LEGACY_PHASE_FILENAME)
            and (phase_dir / n).is_file()]


def write_stream_tree(project: StreamProject, stream_dir: Path,
                      opts: ExportOptions) -> ExportReport:
    """Écrit (ou simule) l'arborescence complète d'un stream dans stream_dir."""
    report = ExportReport(target_dir=str(stream_dir), dry_run=opts.dry_run)
    w = _Writer(stream_dir, opts, report)

    if opts.update_media_paths:
        for phase in project.phases:
            for m in phase.media:
                if m.auto_path and m.file_name:
                    m.path = media_unc_path(opts.host, opts.share_name, project.name,
                                            m.file_name)

    if not opts.dry_run:
        (stream_dir / C.PHASES_DIRNAME).mkdir(parents=True, exist_ok=True)
        (stream_dir / C.MEDIAS_DIRNAME).mkdir(parents=True, exist_ok=True)

    # ---------------------------------------------------------------- phases
    phases_dir = stream_dir / C.PHASES_DIRNAME
    wanted_ids = set()
    for i, phase in enumerate(project.phases):
        pid = phase_id(i)
        wanted_ids.add(pid)
        pdir = phases_dir / pid
        fname = phase_filename(i)
        text = jsonio.dumps(phase.to_dict())
        w.write_text(pdir / fname, text)
        keep = {fname.lower()}
        if opts.write_legacy_phase_json:
            w.write_text(pdir / C.LEGACY_PHASE_FILENAME, text)
            keep.add(C.LEGACY_PHASE_FILENAME)
        # Autres phase_*.json : getPhases() prendrait le 1er par ordre
        # alphabétique -> ambiguïté. On les sauvegarde puis on les retire.
        for other in _phase_json_files(pdir):
            if other.name.lower() not in keep:
                w.remove(other)

    # Phases présentes sur la destination mais plus dans le projet
    if phases_dir.is_dir():
        for entry in sorted(os.listdir(phases_dir), key=natural_key):
            pdir = phases_dir / entry
            if not pdir.is_dir() or entry in wanted_ids:
                continue
            files = _phase_json_files(pdir)
            if not files:
                continue
            if opts.disable_orphan_phases:
                for f in files:
                    w.remove(f)
                report.warnings.append(
                    f"Phase « {entry} » absente du projet : son JSON a été sauvegardé puis "
                    "retiré (le dossier et state_view.json sont conservés).")
            else:
                report.warnings.append(
                    f"Phase « {entry} » absente du projet mais toujours présente sur la "
                    "destination : elle restera visible par l'API.")

    # ---------------------------------------------------------------- médias
    if opts.copy_medias:
        for fname in sorted(project.all_media_files()):
            src = project.media_sources.get(fname)
            dest = stream_dir / C.MEDIAS_DIRNAME / fname
            if not src or not Path(src).is_file():
                if dest.is_file():
                    report.unchanged.append(w.rel(dest))
                else:
                    report.warnings.append(f"Média « {fname} » : fichier source introuvable, "
                                           "non copié.")
                continue
            w.copy_file(Path(src), dest)
        medias_dir = stream_dir / C.MEDIAS_DIRNAME
        if medias_dir.is_dir():
            referenced = set(project.all_media_files())
            extra = [n for n in sorted(os.listdir(medias_dir))
                     if (medias_dir / n).is_file() and n not in referenced
                     and not n.startswith(".jsg_")]
            if extra:
                report.warnings.append(
                    "Fichiers présents dans medias/ mais non référencés (ils restent "
                    "accessibles via media_get_next) : " + ", ".join(extra))

    # ------------------------------------------------------------- prompteur
    if project.prompteurs:
        pdir = stream_dir / opts.prompteur_dirname
        for fname, text in sorted(project.prompteurs.items()):
            w.write_text(pdir / fname, text)

    # ------------------------------------------------------ métadonnées locales
    if opts.write_meta:
        meta = {
            "app": C.APP_NAME,
            "version": C.APP_VERSION,
            "stream": project.name,
            "media_sources": project.media_sources,
            "saved_at": datetime.now().isoformat(timespec="seconds"),
        }
        meta_path = stream_dir / C.PROJECT_META_DIRNAME / C.PROJECT_META_FILENAME
        if not opts.dry_run:
            jsonio.write_json(meta_path, meta)

    w.prune_backups()
    return report


def export_project(project: StreamProject, target_root: str | os.PathLike,
                   opts: ExportOptions, settings=None) -> ExportReport:
    """Exporte le stream dans <target_root>/<nom du stream>/.

    target_root doit exister (partage monté / accessible).
    """
    root = Path(target_root)
    if not str(target_root).strip():
        raise ExportError("Aucun dossier de destination n'est configuré.")
    try:
        root_ok = root.is_dir()
    except OSError as exc:
        raise ExportError(f"Destination inaccessible : {exc}") from exc
    if not root_ok:
        raise ExportError(
            f"Le dossier de destination « {root} » est inaccessible.\n"
            "Vérifiez que le Raspberry Pi est allumé, que le partage Samba est "
            "disponible et, si vous utilisez un lecteur réseau, qu'il est bien monté.")

    work = project
    if opts.update_media_paths:
        # Les chemins sont recalculés sur une copie : le projet n'est modifié
        # qu'à l'export réel (pour refléter ce qui a été écrit).
        import copy as _copy
        work = _copy.deepcopy(project) if opts.dry_run else project

    issues = validate_project(work, settings=None, check_files=True)
    if has_errors(issues) and not opts.force:
        errors = [str(i) for i in issues if i.severity == ERROR]
        raise ExportError("Export annulé : le projet contient des erreurs.\n"
                          + "\n".join(errors[:15]))

    stream_dir = root / project.name
    _guard(stream_dir)
    return write_stream_tree(work, stream_dir, opts)
