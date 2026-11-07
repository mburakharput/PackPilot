"""Build a source-by-source inventory from the saved conversation, without executing it."""
import argparse
import hashlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPLACEMENTS = {
    'common_job_cleanup.py': 'common_job_workspace.py',
    'common_receipt_sign_cli.py': 'recovery_cli.py',
    'github_release_prepare.py': 'common_release.py',
    'github_release_draft.py': 'common_release_draft.py',
    'github_release_publish.py': 'common_release_final.py',
    'github_release_publish_verify.py': 'release_remote_integrity.py',
    'published_job_cleanup.py': 'common_job_workspace.py',
    'receipt_discovery.py': 'receipt_store.py',
    'release_finalize.py': 'common_release_job.py',
    'rundows_job_workspace.py': 'common_job_workspace.py',
    'rundows_publish_pipeline.py': 'common_release_job.py',
    'rundows_release_assets.py': 'common_release_inventory.py',
    'rundows_remote_verify.py': 'release_remote_integrity.py',
    'rundows_verified_cleanup.py': 'common_job_workspace.py',
    'windows_install_checklist.py': 'windows_install_test_session.py',
    'windows_receipt_sign_cli.py': 'recovery_cli.py',
    'windows_receipt_signing.py': 'common_receipt_signing.py',
}
EXTERNAL = {'build_windows.py', 'kanal_editor_v046.py', 'release_signing.py', 'self_update.py',
            'smoke_windows.py', 'test_updates.py', 'update_config.py', 'cp1254.py'}


def generate(conversation, destination):
    conversation, destination = Path(conversation), Path(destination)
    raw = conversation.read_bytes()
    lines = raw.decode('utf-8-sig').splitlines()
    references = {}
    for index, line in enumerate(lines, 1):
        for name in re.findall(r'\b([a-z][a-z0-9_]*\.py)\b', line):
            references.setdefault(name, []).append(index)
    files = {p.name: p.relative_to(ROOT).as_posix() for p in ROOT.rglob('*.py')
             if not any(x.startswith('.') for x in p.relative_to(ROOT).parts)}
    rows = ['# Sohbetten kaynak envanteri', '',
            'Bu envanter tarihî dosya adlarını ve satır kanıtlarını eşler. Aynı dosya adı konuşmada birden fazla projeyi temsil edebilir. Davranış ayrıntıları RECOVERY_MATRIX.md içindedir.', '',
            f'Sohbet SHA-256: `{hashlib.sha256(raw).hexdigest()}`', '',
            '| Tarihî ad | Kurtarma karşılığı | Sohbet satırları |', '|---|---|---|']
    missing = []
    for name, refs in sorted(references.items()):
        if name in files:
            status = '`' + files[name] + '` — kaynak mevcut'
        elif name in REPLACEMENTS and REPLACEMENTS[name] in files:
            status = '`' + files[REPLACEMENTS[name]] + '` — ortak modülde yeniden uygulandı'
        elif name in EXTERNAL:
            status = 'Harici uygulama veya Python çalışma zamanı dosyası; bu projeye kopyalanmadı'
        else:
            status = 'Açık: karşılık bulunamadı'; missing.append(name)
        rows.append(f'| `{name}` | {status} | ' + ', '.join(map(str, sorted(set(refs)))) + ' |')
    destination.write_text('\n'.join(rows) + '\n', encoding='utf-8')
    return missing


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('conversation', type=Path)
    parser.add_argument('--output', type=Path, default=ROOT / 'docs' / 'SOURCE_INVENTORY.md')
    args = parser.parse_args()
    missing = generate(args.conversation, args.output)
    print('Unmapped source references:', ', '.join(missing) or 'none')
