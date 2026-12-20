"""Create an editable draft from commit subjects at a pinned GitHub checkout."""
from path_safety import resolve_existing
import re
import subprocess
from pathlib import Path

COMMIT = re.compile(r'[0-9a-f]{40}\Z')
MAX_COMMITS = 20


def suggest_from_git(source, commit, *, base_commit=None, runner=subprocess.run):
    if not isinstance(commit, str) or not COMMIT.fullmatch(commit):
        raise ValueError('Sürüm notu için geçerli kaynak commit kimliği gerekli')
    source = resolve_existing(Path(source).expanduser())
    if not source.is_dir():
        raise ValueError('Kaynak çalışma kopyası bulunamadı')

    resolved = runner(['git', 'rev-parse', '--verify', f'{commit}^{{commit}}'],
                      cwd=str(source), capture_output=True, text=True,
                      encoding='utf-8', errors='replace', check=False)
    if resolved.returncode or resolved.stdout.strip().lower() != commit:
        raise ValueError('Kaynak commit çalışma kopyasında doğrulanamadı')
    revision_range = commit
    if base_commit is not None:
        if not isinstance(base_commit, str) or not COMMIT.fullmatch(base_commit) or base_commit == commit:
            raise ValueError('Önceki sürüm commit kimliği geçersiz')
        baseline = runner(['git', 'rev-parse', '--verify', f'{base_commit}^{{commit}}'],
                          cwd=str(source), capture_output=True, text=True,
                          encoding='utf-8', errors='replace', check=False)
        if baseline.returncode or baseline.stdout.strip().lower() != base_commit:
            raise ValueError('Önceki sürüm commit kimliği doğrulanamadı')
        ancestor = runner(['git', 'merge-base', '--is-ancestor', base_commit, commit],
                          cwd=str(source), capture_output=True, text=True,
                          encoding='utf-8', errors='replace', check=False)
        if ancestor.returncode:
            raise ValueError('Önceki sürüm seçili commit geçmişinde değil')
        revision_range = f'{base_commit}..{commit}'
    history = runner(['git', 'log', '--no-merges', f'--max-count={MAX_COMMITS}',
                      '--format=%s', revision_range], cwd=str(source), capture_output=True,
                     text=True, encoding='utf-8', errors='replace', check=False)
    if history.returncode:
        raise ValueError('GitHub değişiklik başlıkları okunamadı')

    subjects = []
    for line in history.stdout.splitlines():
        subject = ' '.join(line.split()).strip()
        if subject and subject not in subjects:
            subjects.append(subject[:240])
    if not subjects:
        raise ValueError('Bu commit için sürüm notu önerisi bulunamadı')

    notes = ['Bu sürümdeki değişiklikler (GitHub commit başlıklarından taslak):', '']
    notes.extend(f'- {subject}' for subject in subjects)
    if base_commit is not None:
        notes.extend(('', f'Önceki sürüm commit: {base_commit}'))
    if len(history.stdout.splitlines()) >= MAX_COMMITS:
        notes.extend(('', f'Not: En fazla {MAX_COMMITS} commit başlığı gösterilir.'))
    notes.extend(('', f'Kaynak commit: {commit}'))
    return '\n'.join(notes)