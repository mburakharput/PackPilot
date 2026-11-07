"""Read-only Playlist Studio Windows evidence verification; never authorizes release."""
import argparse
import json
import re
from pathlib import Path
from playlist_build_output_review import inspect

TESTS = ('clean_install', 'upgrade', 'uninstall', 'shortcut', 'user_data')


def review(output_dir, evidence_file, version='4.3.4'):
    build = inspect(output_dir, version=version)
    result = {'app': 'PlaylistStudio', 'version': version,
              'issues': list(build.get('issues', [])), 'manual_results': {},
              'release_authorized': False, 'windows_e2e_verified': False}
    path = Path(evidence_file)
    if build.get('issues'):
        result['issues'].append('Derleme paketi bütünlüğü doğrulanamadı')
    if path.is_symlink() or not path.is_file():
        result['issues'].append('Windows kanıtı bulunamadı veya sembolik bağlantı')
        return result
    if path.stat().st_size > 1024 * 1024:
        result['issues'].append('Kanıt dosyası çok büyük')
        return result
    try:
        evidence = json.loads(path.read_text(encoding='utf-8-sig'))
        proof = json.loads((Path(output_dir) / 'build-provenance.json').read_text(encoding='utf-8-sig'))
    except (OSError, ValueError, UnicodeError):
        result['issues'].append('Kanıt veya derleme kaydı okunamadı')
        return result
    if not isinstance(evidence, dict) or not isinstance(proof, dict):
        result['issues'].append('Kanıt yapısı geçersiz')
        return result
    if evidence.get('schema') != 1 or evidence.get('app') != 'PlaylistStudio' or evidence.get('version') != version:
        result['issues'].append('Kanıt uygulama/sürüm eşleşmiyor')
    sha = evidence.get('installer_sha256')
    if not isinstance(sha, str) or not re.fullmatch('[0-9a-f]{64}', sha) or sha != build.get('sha256'):
        result['issues'].append('Setup SHA-256 eşleşmiyor')
    commit = evidence.get('source_commit')
    if not isinstance(commit, str) or not re.fullmatch('[0-9a-f]{40}', commit) or commit != proof.get('commit'):
        result['issues'].append('Kaynak commit eşleşmiyor')
    tests = evidence.get('tests')
    if not isinstance(tests, dict):
        result['issues'].append('Test sonuçları eksik')
    else:
        for name in TESTS:
            entry = tests.get(name)
            if (not isinstance(entry, dict) or entry.get('status') not in ('pass', 'fail', 'not_run')
                    or not isinstance(entry.get('notes'), str) or not entry['notes'].strip()):
                result['issues'].append(f'{name}: eksik/geçersiz kanıt')
            else:
                result['manual_results'][name] = entry['status']
                if entry['status'] != 'pass':
                    result['issues'].append(f'{name}: başarılı değil')
    if evidence.get('authenticode_status') != 'Valid':
        result['issues'].append('Authenticode doğrulanmadı')
    result['manual_evidence_consistent'] = not result['issues']
    result['independent_windows_review_required'] = True
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description='Salt okunur Windows kanıt denetimi')
    parser.add_argument('--output', required=True)
    parser.add_argument('--evidence', required=True)
    parser.add_argument('--version', default='4.3.4')
    args = parser.parse_args(argv)
    report = review(args.output, args.evidence, args.version)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report.get('manual_evidence_consistent') else 1


if __name__ == '__main__':
    raise SystemExit(main())
