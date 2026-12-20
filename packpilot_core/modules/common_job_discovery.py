"""Select a unique managed job by app/version; never guess the latest by time."""
from pathlib import Path
from common_job_workspace import validate


def discover(jobs, app, version):
    matches = []
    for path in Path(jobs).glob('job-*'):
        if path.is_dir():
            _, data = validate(path)
            if (data['app'], data['version']) == (app, version):
                from common_job_workspace import state
                from common_artifact_receipt import verify
                built = state(path)['steps'].get('build')
                if built:
                    if data['app'] == 'generic-project':
                        from generic_job_evidence import inspect_job
                        if 'build' not in inspect_job(path)['verified_steps']:
                            raise ValueError('Genel aday paketin kanıtı doğrulanamadı')
                    else:
                        verify(path / 'output' / built['artifact'], built['receipt'])
                matches.append(path)
    if len(matches) != 1:
        raise ValueError('Tek iş bulunamadı; iş kimliğini seçin')
    return matches[0]
