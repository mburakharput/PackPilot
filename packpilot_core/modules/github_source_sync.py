"""Fail-closed, read-only comparison for explicit source-to-repository sync PRs.

Only git-tracked files are deletion candidates. Protected repository assets
survive a source replacement even if absent from the selected source.
"""
from pathlib import Path, PurePosixPath
import time
from source_limits import validate_source_size

PROTECTED_EXACT = frozenset({
    '.gitignore', '.gitattributes', '.gitmodules', 'LICENSE', 'LICENSE.md',
    'CODEOWNERS', 'SECURITY.md', 'CONTRIBUTING.md',
})
PROTECTED_EXACT = frozenset(name.casefold() for name in PROTECTED_EXACT)
PROTECTED_PREFIXES = ('.github/', '.git/', 'assets/release-trust/', 'docs/security/')
PROTECTED_SUFFIXES = ('.pem', '.pub', '.pfx', '.p12', '.key')


def protected(name):
    name = str(name).replace('\\', '/').casefold()
    path = PurePosixPath(name)
    return (name in PROTECTED_EXACT or any(name.startswith(p) for p in PROTECTED_PREFIXES)
            or path.suffix.lower() in PROTECTED_SUFFIXES)


def workflow_path(name):
    """Only GitHub Actions YAML definitions, not arbitrary .github controls."""
    normalized = str(name).replace('\\', '/')
    return (normalized.startswith('.github/workflows/') and
            normalized.lower().endswith(('.yml', '.yaml')) and
            len(PurePosixPath(normalized).parts) == 3)


def plan(snapshot, clone, tracked_names, *, reject_link, allow_workflows=False, progress=None, trace=None):
    """Return added/modified/deleted/retained-protected paths without side effects."""
    snapshot, clone = Path(snapshot), Path(clone)
    from build_receipt import sha256
    selected = {}
    count_bytes = 0
    for candidate in sorted(snapshot.rglob('*')):
        if not candidate.is_file() and not candidate.is_symlink():
            continue
        rel = candidate.relative_to(snapshot)
        reject_link(snapshot, rel)
        key = rel.as_posix()
        count_bytes += candidate.stat().st_size
        selected[key] = candidate
    if not selected:
        raise ValueError('Boş kaynakla depo eşitleme engellendi.')
    warn_near_limit = validate_source_size(len(selected), count_bytes)
    if warn_near_limit and trace is not None:
        trace(0, len(selected), 'UYARI: Kaynak gönderim sınırına yaklaşıyor; dosya listesini dikkatle inceleyin.')

    tracked = set()
    for item in tracked_names:
        if not item or '\x00' in item or '\\' in item or item.startswith('/') or '..' in PurePosixPath(item).parts:
            raise ValueError('Depo izlenen dosya yolu güvenli değil.')
        tracked.add(item)
    added, modified, deleted, retained = [], [], [], []
    obsolete = tracked - selected.keys()
    deletable = {name for name in obsolete if not protected(name) or (allow_workflows and workflow_path(name))}

    def checked_shape_change(name, destination):
        """Allow file/directory transitions only when all blockers are approved tracked deletions."""
        if destination.is_dir():
            # Cannot replace a directory containing protected or untracked contents.
            blockers = [p.relative_to(clone).as_posix() for p in destination.rglob('*')
                        if p.is_file() or p.is_symlink()]
            if not blockers or any(path not in deletable for path in blockers):
                raise ValueError('Dosya/klasör çakışması (korunan veya izlenmeyen içerik): ' + name)
            return
        for ancestor in destination.parents:
            if ancestor == clone:
                return
            if ancestor.is_file() and ancestor.relative_to(clone).as_posix() not in deletable:
                raise ValueError('Dosya/klasör çakışması (korunan veya izlenmeyen dosya): ' + name)
            if ancestor == clone.parent:
                return
    next_progress = 0.0
    for index, (name, file) in enumerate(selected.items(), 1):
        if progress is not None:
            now = time.monotonic()
            if now >= next_progress or index == len(selected):
                progress(index, len(selected))
                next_progress = now + 0.5
        if trace is not None:
            trace(index, len(selected), name)
        # Trust/config files in the destination must never be replaced by a
        # sync operation. Show them as protected, even when the incoming copy
        # differs, rather than failing a large otherwise-valid replacement.
        if protected(name) and not (allow_workflows and workflow_path(name)):
            retained.append(name)
            continue
        relative = Path(name)
        # The child of an ordinary file cannot be lstat'ed (ENOTDIR on
        # Linux, differing Windows error codes). Validate each existing prefix
        # first; permit the shape change only for an explicitly deletable file.
        blocked_by_file = False
        for parent in reversed(relative.parents):
            if parent == Path('.'):
                continue
            prefix = reject_link(clone, parent)
            if prefix.is_file():
                if parent.as_posix() not in deletable:
                    raise ValueError('Dosya/klasör çakışması (korunan veya izlenmeyen dosya): ' + name)
                blocked_by_file = True
                break
        if blocked_by_file:
            added.append(name)
            continue
        destination = reject_link(clone, relative)
        checked_shape_change(name, destination)
        if destination.is_dir() or not destination.exists():
            added.append(name)
        elif sha256(file) != sha256(destination):
            modified.append(name)
    for name in sorted(tracked - selected.keys()):
        destination = reject_link(clone, Path(name))
        if not destination.is_file():
            raise ValueError('Depodaki izlenen dosya kayıp veya güvenli değil: ' + name)
        if protected(name) and not (allow_workflows and workflow_path(name)):
            retained.append(name)
        else:
            deleted.append(name)
    workflow_changes = sorted(name for name in added + modified + deleted if workflow_path(name))
    result = {'added': sorted(added), 'modified': sorted(modified),
              'deleted': deleted, 'protected': sorted(set(retained))}
    if allow_workflows:
        result['workflow_changes'] = workflow_changes
    return result
