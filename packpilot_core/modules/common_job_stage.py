"""Copy reviewed release files to a fresh job, without inventing source/test proof."""
import shutil
from pathlib import Path
from common_job_workspace import create, validate
from common_release import recheck
from recovery_storage import write
from build_receipt import sha256


def stage(jobs, release_plan):
    recheck(release_plan)
    path = create(jobs, release_plan['app'], release_plan['version'])
    try:
        for item in release_plan['files']:
            target = path / 'output' / item['name']
            with Path(item['path']).open('rb') as incoming, target.open('xb') as outgoing:
                shutil.copyfileobj(incoming, outgoing)
            if sha256(target) != item['sha256'] or sha256(item['path']) != item['sha256']:
                raise ValueError('İş klasörüne aktarım sırasında dosya değişti')
        write(path / 'staged-files.json', {'plan': release_plan, 'source_tests_verified': False}, exclusive=True)
    except Exception:
        # This path was created in this invocation, and contains only our copies.
        checked, _ = validate(path, release_plan['app'], release_plan['version'])
        if checked.parent != Path(jobs).absolute():
            raise ValueError('Geçici iş silme sınırı uyuşmuyor')
        shutil.rmtree(checked)
        raise
    return path
