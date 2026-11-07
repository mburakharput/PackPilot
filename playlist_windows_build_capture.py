"""Capture a Playlist Studio Windows build's *observed* facts, without claiming E2E.

The operator still needs to perform installation, upgrade and data checks.
"""
import argparse
import json
import re
from pathlib import Path
from playlist_build_output_review import inspect
from playlist_windows_evidence_template import template


def capture(output_dir, target, *, version='4.3.4', authenticode_status='NotChecked'):
    if authenticode_status not in ('Valid', 'NotSigned', 'UnknownError', 'HashMismatch',
                                    'NotTrusted', 'NotChecked', 'NotTimeValid'):
        raise ValueError('Bilinmeyen Authenticode durumu')
    root = Path(output_dir)
    result = inspect(root, version=version)
    if not result.get('local_output_consistent'):
        raise ValueError('Derleme çıktısı doğrulanamadı: ' + '; '.join(result['issues']))
    proof_path = root / 'build-provenance.json'
    if proof_path.is_symlink():
        raise ValueError('Kaynak kaydı sembolik bağlantı olamaz')
    proof = json.loads(proof_path.read_text(encoding='utf-8-sig'))
    commit = proof.get('commit', '')
    if not isinstance(commit, str) or not re.fullmatch(r'[0-9a-f]{40}', commit):
        raise ValueError('Doğrulanabilir commit gerekli')
    evidence = template(version)
    evidence['installer_sha256'] = result['sha256']
    evidence['source_commit'] = commit
    evidence['authenticode_status'] = authenticode_status
    evidence['capture_kind'] = 'local_build_observation'
    evidence['independent_windows_review_required'] = True
    target = Path(target)
    if target.exists() or target.is_symlink():
        raise FileExistsError('Kanıt dosyası zaten var; üzerine yazılmadı')
    if not target.parent.is_dir():
        raise ValueError('Hedef klasör mevcut olmalı')
    with target.open('x', encoding='utf-8') as f:
        json.dump(evidence, f, indent=2, ensure_ascii=False)
        f.write('\n')
    return evidence


def main(argv=None):
    p = argparse.ArgumentParser(description='Derleme kanıtını salt okunur incele ve yeni kanıt şablonu oluştur')
    p.add_argument('--output-dir', required=True)
    p.add_argument('--target', required=True)
    p.add_argument('--version', default='4.3.4')
    p.add_argument('--authenticode-status', default='NotChecked')
    a = p.parse_args(argv)
    try:
        capture(a.output_dir, a.target, version=a.version, authenticode_status=a.authenticode_status)
    except (ValueError, FileExistsError, OSError, json.JSONDecodeError) as exc:
        p.exit(1, f'HATA: {exc}\n')
    print('Derleme kanıtı kaydedildi; kurulum/yükseltme testleri not_run olarak bırakıldı.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
