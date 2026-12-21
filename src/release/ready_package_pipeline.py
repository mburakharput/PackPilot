"""Bind an existing package to freshly rechecked job evidence; never invent stages."""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import json
from pathlib import Path
import subprocess

from build_receipt import sha256
from common_job_workspace import validate, state
from managed_job_evidence import regular_child, require_candidate


def candidate_for_package(artifact, jobs, *, app, trusted_key, expected_version=None, job=None):
    from local_source_prepare import _path_has_link_component
    from common_updater_compatibility import required_assets
    artifact = Path(artifact).expanduser().absolute()
    artifact = regular_child(artifact.parent, artifact.name)
    jobs = Path(jobs).expanduser().absolute()
    if jobs.name != 'Jobs' or _path_has_link_component(jobs) or not jobs.is_dir():
        raise ValueError('Kaynak/test kanıtlarını taşıyan yönetilen Jobs klasörü gerekli')
    from signed_package_import import MAX_PACKAGE_SIZE
    size = artifact.stat().st_size
    if not 0 < size <= MAX_PACKAGE_SIZE:
        raise ValueError('Hazır paket boyutu izin verilen sınırda değil')
    digest = sha256(artifact)
    matches = []
    choices = [Path(job).expanduser().absolute()] if job else sorted(jobs.glob('job-*'))
    for selected in choices:
        try:
            if selected.parent != jobs:
                raise ValueError('İş seçilen Jobs klasörüne ait değil')
            path, owner = validate(selected, app=app, version=expected_version)
            expected = required_assets(app, owner['version'])[0]
            if artifact.name != expected:
                continue
            checked = require_candidate(path, app=app, trusted_key=trusted_key)
            steps = state(path)['steps']
            if steps.get('publish') or steps.get('remote_verify'):
                continue  # Published jobs are never rewritten as new drafts.
            if steps.get('sign') and 'sign' not in checked['verified_steps']:
                continue
            build = steps['build']
            original = regular_child(path / 'output', build['artifact'])
            if (original.name != artifact.name or original.stat().st_size != size
                    or build['receipt'].get('sha256') != digest or sha256(original) != digest):
                continue
            matches.append({'schema': 1, 'app': app, 'version': owner['version'],
                            'artifact': str(artifact), 'sha256': digest, 'size': size,
                            'job': str(path), 'verified_steps': checked['verified_steps'],
                            'next': 'verify-draft' if steps.get('draft') else
                                    'draft' if 'sign' in checked['verified_steps'] else 'sign',
                            'published': False, 'release_eligible': False})
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
            # No legacy history flag or partial review may substitute for proof.
            continue
    if artifact.stat().st_size != size or sha256(artifact) != digest:
        raise ValueError('Hazır paket inceleme sırasında değişti')
    if not matches:
        raise ValueError('Bu pakete ait doğrulanmış kaynak, test ve derleme kanıtları bulunamadı; '
                         'yeni başarı kaydı veya yayın işi oluşturulmadı')
    if len(matches) != 1:
        raise ValueError('Birden fazla doğrulanmış iş aynı pakete ait; iş klasörünü açıkça seçin')
    return matches[0]


def resume(artifact, jobs, config, trusted_key, *, app, expected_version=None,
           job=None, authorized=False):
    if not authorized:
        raise ValueError('Hazır paketten imzalama/GitHub taslağına devam için açık onay gerekli')
    selected = candidate_for_package(artifact, jobs, app=app, trusted_key=trusted_key,
                                     expected_version=expected_version, job=job)
    if selected['next'] == 'sign' and config is None:
        raise ValueError('İmzalama için mevcut anahtar yapılandırması gerekli')
    from job_lock import locked
    from automatic_draft_pipeline import prepare
    with locked(selected['job'], operation='ready-package-draft'):
        # Recheck after acquiring the same job lock used by expert operations.
        confirmed = candidate_for_package(artifact, jobs, app=app, trusted_key=trusted_key,
                                          expected_version=selected['version'], job=selected['job'])
        if confirmed != selected:
            raise ValueError('Hazır paket veya iş kanıtları değişti; devam engellendi')
        result = prepare(jobs, app, selected['version'], config, trusted_key,
                         job=selected['job'], authorized=True)
    if result.get('draft') is not True or result.get('published') is not False or result.get('remote_verified') is not True:
        raise ValueError('Hazır paketin taslak doğrulaması tamamlanmadı')
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--artifact', required=True, type=Path)
    parser.add_argument('--app', required=True)
    parser.add_argument('--trusted-key', required=True, type=Path)
    parser.add_argument('--config', type=Path)
    parser.add_argument('--jobs', type=Path, default=Path(__file__).resolve().parents[2] / 'Jobs')
    parser.add_argument('--expected-version')
    parser.add_argument('--job', type=Path)
    parser.add_argument('--approve-draft', action='store_true')
    parser.add_argument('--cancel-file', type=Path)
    args = parser.parse_args(argv)
    from operation_control import cancellation
    try:
        with cancellation(args.cancel_file):
            if args.approve_draft:
                result = resume(args.artifact, args.jobs, args.config, args.trusted_key,
                    app=args.app, expected_version=args.expected_version, job=args.job, authorized=True)
            else:
                result = candidate_for_package(args.artifact, args.jobs, app=args.app,
                    trusted_key=args.trusted_key, expected_version=args.expected_version, job=args.job)
        print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
        return 0
    except InterruptedError as exc:
        print('HAZIR PAKET AKIŞI İPTAL EDİLDİ: ' + str(exc), flush=True)
        return 130
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as exc:
        print('HAZIR PAKET AKIŞI DURDURULDU: ' + str(exc), flush=True)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
