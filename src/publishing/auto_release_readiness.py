"""Read-only, fail-closed publication readiness for Auto Mode candidates."""
import json
import hashlib
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from build_receipt import sha256, verify_receipt
from common_release_layout import layout
from github_sync import REPOSITORIES, verify_source_receipt

HEX40 = re.compile(r'[0-9a-f]{40}\Z')


def _git(source, *args):
    result = subprocess.run(['git', *args], cwd=str(source), check=True,
                            capture_output=True, text=True, encoding='utf-8')
    return result.stdout.strip()


def _read_only_remote(app, version, plan, api, artifact=None, artifact_sha256=None):
    from common_release_draft import _missing_assets, _read_remote_object
    from release_version_guard import require_newer

    target = layout(app, version)
    result = {'repository': target.release_repository, 'tag': target.tag,
              'target_verified': False,
              'tag_status': 'unknown', 'version_status': 'unknown',
              'partial_draft_verified': False, 'existing_setup_match': 'unknown',
              'reasons': []}
    if (target.source_repository.casefold() != REPOSITORIES[app].casefold()
            or target.release_repository.casefold() == target.source_repository.casefold()
            or (plan is not None and
                (plan.get('repository', '').casefold() != target.release_repository.casefold()
                 or plan.get('tag') != target.tag))):
        result['reasons'].append('Kaynak/yayın deposu uygulama profiliyle uyuşmuyor')
        return result
    try:
        repository = _read_remote_object(api, f'repos/{target.release_repository}')
        from release_repository_check import SHARED_ALIASES, SHARED_ID
        observed = str(repository.get('full_name', '')).casefold() if repository else ''
        expected = target.release_repository.casefold()
        shared_redirect = (repository and expected in SHARED_ALIASES and observed in SHARED_ALIASES
                           and repository.get('id') == SHARED_ID)
        result['target_verified'] = (
            repository is not None
            and (observed == expected or shared_redirect)
            and repository.get('archived') is not True
            and repository.get('private') is not True)
        if not result['target_verified']:
            raise ValueError('GitHub yayın deposu kayıtlı hedefle uyuşmuyor veya arşivlenmiş')
        endpoint = f'repos/{target.release_repository}/releases/tags/{target.tag}'
        release = _read_remote_object(api, endpoint)
        if release is not None:
            if artifact is not None and artifact_sha256:
                try:
                    from artifact_guard import WINDOWS_OUTPUTS
                    expected_name = WINDOWS_OUTPUTS[app][1].format(version=version)
                    matches = [item for item in release.get('assets', [])
                               if isinstance(item, dict) and item.get('name') == expected_name]
                    if len(matches) != 1:
                        raise ValueError('Yayımdaki Setup asseti tekil olarak bulunamadı')
                    remote_asset = matches[0]
                    remote_digest = remote_asset.get('digest')
                    if isinstance(remote_digest, str) and remote_digest.startswith('sha256:'):
                        remote_digest = remote_digest[len('sha256:'):].lower()
                    else:
                        with tempfile.TemporaryDirectory(prefix='auto-release-remote-asset-') as temporary:
                            api('release', 'download', target.tag, '--repo', target.release_repository,
                                '--pattern', expected_name, '--dir', temporary)
                            downloaded = Path(temporary) / expected_name
                            if downloaded.is_symlink() or not downloaded.is_file():
                                raise ValueError('Uzak Setup asseti salt okunur indirilemedi')
                            remote_digest = sha256(downloaded)
                    size_matches = (not isinstance(remote_asset.get('size'), int)
                                    or remote_asset['size'] == Path(artifact).stat().st_size)
                    result['existing_setup_match'] = (
                        'same' if remote_digest == artifact_sha256 and size_matches else 'different')
                    if result['existing_setup_match'] == 'different':
                        result['reasons'].append(
                            'Mevcut etiketteki Setup farklı içeriğe işaret ediyor; üzerine yazma engellendi')
                except Exception as exc:
                    result['reasons'].append('Uzak Setup hash karşılaştırması yapılamadı: ' + str(exc))
            if (release.get('tag_name') != target.tag or release.get('draft') is not True
                    or release.get('prerelease') is True):
                result['tag_status'] = 'collision'
                result['reasons'].append('Beklenen etiket zaten taslak olmayan bir yayında kullanılıyor')
            else:
                owner = release.get('author')
                account = json.loads(api('api', 'user'))
                owned = (isinstance(owner, dict) and isinstance(account, dict)
                         and isinstance(owner.get('login'), str)
                         and owner.get('login') == account.get('login'))
                if not owned or plan is None:
                    result['tag_status'] = 'unowned-draft'
                    result['reasons'].append('Mevcut taslağın sahipliği veya karşılaştırma planı doğrulanamadı')
                else:
                    if not release.get('assets'):
                        raise ValueError('Boş taslakta hash ile doğrulanmış sahip olunan dosya yok')
                    _missing_assets(plan, release, api)
                    result['tag_status'] = 'verified-draft'
                    result['partial_draft_verified'] = True
        else:
            ref = _read_remote_object(
                api, f'repos/{target.release_repository}/git/ref/tags/{target.tag}')
            if ref is not None:
                result['tag_status'] = 'collision'
                result['reasons'].append('Beklenen Git etiketi zaten mevcut')
            else:
                result['tag_status'] = 'available'
        require_newer(app, version, api=api)
        result['version_status'] = 'newer'
    except Exception as exc:
        if result['tag_status'] == 'unknown':
            result['tag_status'] = 'unverified'
        if 'ileri olmalı' in str(exc):
            result['version_status'] = 'downgrade'
        result['reasons'].append('GitHub etiket/sürüm durumu salt okunur doğrulanamadı: ' + str(exc))
    return result


def assess_candidate(app, source, output_evidence, source_evidence, *, build_command,
                     test_runs=(), signing_evidence=None, windows_test=None, api=None,
                     local_source=False):
    """Independently recheck an Auto candidate; never create a draft or publish."""
    from catalog import APPLICATIONS

    display = next((name for name, slug in APPLICATIONS.items() if slug == app), app)
    checks = []
    reasons = []

    def add(key, label, passed, detail, failure=None):
        checks.append({'key': key, 'label': label,
                       'status': 'verified' if passed else 'missing', 'detail': detail})
        if not passed and failure:
            reasons.append(failure)

    source = Path(source).resolve()
    version = output_evidence.get('version') if isinstance(output_evidence, dict) else None
    artifact = Path(output_evidence.get('artifact', '')) if isinstance(output_evidence, dict) else Path()
    artifact_sha = output_evidence.get('sha256') if isinstance(output_evidence, dict) else None
    try:
        if app not in REPOSITORIES:
            raise ValueError('Uygulama için kayıtlı kaynak deposu yok')
        actual_version = __import__('windows_artifact_check').release_version(source, app)
        identity_ok = (output_evidence.get('app') == app and actual_version == version
                       and output_evidence.get('signed') is (signing_evidence is not None))
        add('identity', 'Uygulama ve sürüm', identity_ok,
            f'{display} {version or "sürüm yok"}', 'Uygulama kimliği veya sürüm uyuşmuyor')
    except Exception as exc:
        version = version or ''
        add('identity', 'Uygulama ve sürüm', False, str(exc),
            'Uygulama kimliği veya sürüm doğrulanamadı')

    source_ok = False
    source_commit = None
    source_branch = None
    source_repo = None
    tree_sha = None
    source_detail = 'GitHub commit kanıtı yok'
    try:
        if local_source:
            raise ValueError('Yerel proje kopyası doğrulanabilir temiz GitHub checkout değildir')
        verified = verify_source_receipt(app, source)
        source_commit = verified['commit_sha']
        source_branch = verified['branch']
        source_repo = verified['repository']
        actual_commit = _git(source, 'rev-parse', 'HEAD').lower()
        actual_branch = _git(source, 'branch', '--show-current')
        status = _git(source, 'status', '--porcelain', '--untracked-files=all')
        tree_sha = _git(source, 'rev-parse', 'HEAD^{tree}')
        source_ok = (source_evidence == verified and not status
                     and verified.get('app') == app
                     and verified['repository'] == REPOSITORIES[app]
                     and bool(source_branch) and bool(HEX40.fullmatch(source_commit))
                     and actual_commit == source_commit and actual_branch == source_branch)
        source_detail = (f'{source_repo} · {source_branch} · {source_commit} · Git tree {tree_sha}'
                         if source_ok else 'Kaynak commit veya temiz içerik uyuşmuyor')
        if status:
            source_detail += ' · çalışma ağacında geçici/değişmiş dosya var'
    except Exception as exc:
        source_detail = str(exc)
    add('source', 'Kaynak depo, dal, commit ve içerik', source_ok, source_detail,
        'Kaynak commit ile gerçek derleme girdisi eşleşmiyor veya çalışma ağacı temiz değil')

    test_matches = [item for item in test_runs if isinstance(item, dict)
                    and item.get('status') == 'passed'
                    and item.get('source_commit') == source_commit]
    tests_ok = bool(test_matches and source_ok)
    test_detail = ('Başarılı test: ' + ', '.join(
        f"{item['name']} @ {item['source_commit']}" for item in test_matches)
                   if test_matches else 'Bu işlemde doğrulanmış, commit ile eşleşen test sonucu yok')
    add('tests', 'Test sonucu ve kaynak sürümü', tests_ok, test_detail,
        'Bağımsız test kanıtı eksik veya testler bu kaynak commit üzerinde çalışmamış')

    build_name = Path(build_command[1]).name if len(build_command) > 1 else 'bilinmiyor'
    expected_builder = ('profile_build_cli.py' if app == 'ogretmen-asistani' else
                        'playlist_standard_build.py' if app in
                        {'playlist-studio', 'kanalizasyon', 'mizansen', 'mediasist', 'rundows'} else
                        'paketleyici.py')
    source_argument = None
    if '--source' in build_command:
        source_argument = build_command[build_command.index('--source') + 1]
    builder_path = Path(build_command[1]).resolve() if len(build_command) > 1 else Path()
    expected_builder_path = Path(__file__).resolve().parents[2] / 'src' / 'packaging' / expected_builder
    build_ok = (build_name == expected_builder
                and builder_path == expected_builder_path.resolve()
                and build_command[0] == sys.executable
                and source_argument is not None
                and Path(source_argument).resolve() == source and bool(output_evidence))
    recipe_digest = hashlib.sha256(json.dumps(build_command, ensure_ascii=True,
                                               separators=(',', ':')).encode()).hexdigest()
    builder_sha = sha256(builder_path) if build_ok else 'unverified'
    toolchain = ('Node.js/npm + Inno Setup' if app == 'ogretmen-asistani' else
                 'PowerShell + Inno Setup' if app == 'rundows' else
                 'Python builder + Inno Setup' if app in
                 {'playlist-studio', 'kanalizasyon', 'mizansen', 'mediasist'} else
                 'profiled package builder')
    build_detail = (f'{build_name} · {toolchain} · Python {sys.version.split()[0]} · '
                    f'builder SHA-256 {builder_sha} · command SHA-256 {recipe_digest}'
                    if build_ok else f'Beklenen tarif {expected_builder}; görülen {build_name}')
    add('build', 'Derleme yöntemi ve araç', build_ok, build_detail,
        'Derleme tarifi veya kullanılan araç doğrulanamadı')

    output_ok = False
    receipt = None
    try:
        output_root = Path(output_evidence.get('output_root', artifact.parent)).resolve()
        if (artifact.is_symlink() or not artifact.is_file()
            or not artifact.resolve().is_relative_to(output_root)):
            raise ValueError('Kurulum dosyası güvenli değil')
        from recovery_storage import read
        receipt_path = artifact.with_name(artifact.name + '.receipt.json')
        if receipt_path.is_symlink():
            raise ValueError('Paket makbuzu bağlantı olamaz')
        receipt = read(receipt_path)
        verify_receipt(artifact, receipt)
        output_ok = (receipt.get('app') == app and receipt.get('version') == version
                     and receipt.get('sha256') == artifact_sha == sha256(artifact))
        if not output_ok:
            raise ValueError('Paket makbuzu veya SHA-256 uyuşmuyor')
    except Exception as exc:
        receipt = None
        output_ok = False
        output_detail = str(exc)
    else:
        output_detail = f'{artifact.name} · SHA-256 {artifact_sha}'
    add('artifact', 'Kurulum dosyası ve makbuz', output_ok, output_detail,
        'Kurulum çıktısı, uygulama makbuzu veya SHA-256 uyuşmuyor')

    plan = None
    signatures_ok = False
    manifest_ok = False
    signature_detail = 'Uygulamaya uygun imza kanıtı yok'
    try:
        if not source_ok or not output_ok or not source_commit:
            raise ValueError('Kaynak ve paket aynı doğrulanmış commit ile bağlanamadı')
        if (not isinstance(signing_evidence, dict) or signing_evidence.get('app') != app
                or signing_evidence.get('status') != 'verified'
                or signing_evidence.get('version') != version
            or signing_evidence.get('artifact_sha256') != artifact_sha
            or signing_evidence.get('package_signature_verified') is not True
            or signing_evidence.get('manifest_signature_verified') is not True
            or signing_evidence.get('signed_receipt_signature_verified') is not True):
            raise ValueError('İmza kanıtı uygulama, sürüm veya paketle uyuşmuyor')
        from common_artifact_receipt import create
        from common_release import plan as make_plan
        from automatic_signing import trusted_updater_public_pem
        signed_receipt = create(artifact, app, version, commit=source_commit)
        evidence_files = [Path(path) for path in signing_evidence.get('evidence_files', [])]
        output_root = Path(output_evidence.get('output_root', artifact.parent)).resolve()
        if any(path.is_symlink() or not path.is_file()
               or not path.resolve().is_relative_to(output_root) for path in evidence_files):
            raise ValueError('İmza kanıt dosyaları çıktı klasörünün dışında veya bağlantı')
        plan = make_plan(artifact, signed_receipt, evidence_files)
        trusted = trusted_updater_public_pem(app)
        with tempfile.TemporaryDirectory(prefix='auto-release-trust-') as temporary:
            trusted_path = Path(temporary) / 'trusted-updater.pem'
            trusted_path.write_bytes(trusted)
            from common_release_signature_review import review as review_signatures
            signature_result = review_signatures(plan, trusted_path)
            signatures_ok = bool(signature_result)
            manifest_ok = True
        signature_detail = 'Paket, commit receipt ve updater manifesti bağımsız doğrulandı'
    except Exception as exc:
        signature_detail = str(exc)
    add('signature', 'Uygulama imzası ve commit receipt', signatures_ok,
        signature_detail, 'Uygulamaya uygun imza veya kaynak commit imzalı receipt doğrulanamadı')
    add('manifest', 'Updater manifesti ve imzası', manifest_ok,
        'Uygulamanın kayıtlı updater sözleşmesine göre doğrulandı' if manifest_ok else signature_detail,
        'Updater manifesti/imzası eksik, hatalı veya uygulama sözleşmesi desteklenmiyor')

    windows_ok = False
    windows_detail = 'Bağımsız imzalı Windows kurulum/güncelleme kanıtı eksik'
    if windows_test and plan is not None:
        try:
            from release_readiness import review as review_readiness
            with tempfile.TemporaryDirectory(prefix='auto-release-trust-') as temporary:
                trusted_path = Path(temporary) / 'trusted-updater.pem'
                from automatic_signing import trusted_updater_public_pem
                trusted_path.write_bytes(trusted_updater_public_pem(app))
                result = review_readiness(plan, trusted_path,
                                          test_evidence=windows_test['evidence'],
                                          test_signature=windows_test['signature'],
                                          trusted_test_key=windows_test['trusted_key'])
            windows_ok = result.get('ready_to_publish') is True
            windows_detail = '; '.join(result.get('reasons', [])) or 'Bağımsız Windows kanıtı doğrulandı'
        except Exception as exc:
            windows_detail = str(exc)
    add('windows-test', 'Windows kurulum kabul testleri', windows_ok, windows_detail,
        'Windows kurulum/güncelleme kabul kanıtı eksik veya paketle uyuşmuyor')

    remote = {'repository': '', 'tag': '', 'target_verified': False,
              'tag_status': 'unknown', 'version_status': 'unknown',
              'partial_draft_verified': False, 'reasons': []}
    try:
        from release_remote_integrity import gh
        remote_plan = plan if signatures_ok and manifest_ok else None
        remote = _read_only_remote(app, version, remote_plan, api or gh,
                       artifact if output_ok else None,
                       artifact_sha if output_ok else None)
    except Exception as exc:
        remote['reasons'].append('Yayın hedefi doğrulanamadı: ' + str(exc))
    remote_ok = (remote.get('target_verified') is True
                 and remote.get('tag_status') in {'available', 'verified-draft'}
                 and remote.get('version_status') == 'newer'
                 and not remote.get('reasons'))
    add('target', 'GitHub deposu, etiket ve sürüm', remote_ok,
        f"{remote.get('repository') or 'hedef yok'} · {remote.get('tag') or 'etiket yok'} · "
        f"etiket: {remote.get('tag_status')} · sürüm: {remote.get('version_status')} · "
        f"mevcut Setup içeriği: {remote.get('existing_setup_match', 'unknown')}",
        'Yanlış/çakışan GitHub hedefi, etiket veya sürüm düşürme riski')
    reasons.extend(remote.get('reasons', []))

    ready = not reasons and all(item['status'] == 'verified' for item in checks)
    return {'schema': 1, 'app': app, 'application_name': display, 'version': version,
            'source_repository': source_repo, 'source_branch': source_branch,
            'source_commit': source_commit, 'source_tree_sha': tree_sha,
            'artifact': str(artifact), 'artifact_sha256': artifact_sha,
            'release_repository': remote.get('repository'), 'tag': remote.get('tag'),
            'checks': checks, 'reasons': reasons, 'ready_for_approval': ready,
            'publication_authorized': False, 'published': False,
            'next_steps': ([] if ready else reasons),
            'remote': remote}


def format_report(report):
    lines = [f"{report['application_name']} — Yayın Öncesi Kontrol"]
    for item in report.get('checks', []):
        state = 'Doğrulandı' if item.get('status') == 'verified' else 'Eksik / doğrulanamadı'
        lines.append(f"- {item['label']}: {state} — {item['detail']}")
    lines.append('Yayın durumu: ' +
                 ('Açık onay için hazır' if report.get('ready_for_approval') else 'Onay için hazır değil'))
    lines.append('Yayın yetkisi: verilmedi; bu kontrol yayın oluşturmaz')
    if report.get('reasons'):
        lines.append('Tamamlanması gerekenler:')
        lines.extend('- ' + reason for reason in report['reasons'])
    return '\n'.join(lines)


def blocked_report(app, version, reason):
    from catalog import APPLICATIONS

    display = next((name for name, slug in APPLICATIONS.items() if slug == app), app)
    labels = ('Uygulama ve sürüm', 'Kaynak depo, dal, commit ve içerik',
              'Test sonucu ve kaynak sürümü', 'Derleme yöntemi ve araç',
              'Kurulum dosyası ve makbuz', 'Uygulama imzası ve commit receipt',
              'Updater manifesti ve imzası', 'Windows kurulum kabul testleri',
              'GitHub deposu, etiket ve sürüm')
    return {'schema': 1, 'app': app, 'application_name': display, 'version': version,
            'checks': [{'key': str(index), 'label': label, 'status': 'missing',
                        'detail': reason} for index, label in enumerate(labels)],
            'reasons': [reason], 'ready_for_approval': False,
            'publication_authorized': False, 'published': False,
            'next_steps': [reason],
            'remote': {'target_verified': False, 'tag_status': 'unknown',
                       'version_status': 'unknown', 'partial_draft_verified': False,
                       'existing_setup_match': 'unknown'}}
