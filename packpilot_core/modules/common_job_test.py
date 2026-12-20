"""Run the selected source-bound test recipe; retain no stale success on failure."""
import subprocess
import xml.etree.ElementTree as ET
from common_job_source import recheck
from common_job_workspace import record, state, invalidate
from build_receipt import sha256
from test_recipes import describe
from core_workflow_evidence import process_succeeded
from path_safety import reject_reparse_path


def execute(path, *, authorized=False, runner=None):
    if not authorized:
        raise ValueError('Yerel test yürütme yetkisi gerekli')
    from operation_control import checkpoint
    checkpoint('test')
    from job_lock import operation_scope
    with operation_scope(path, operation='test'):
        return _execute(path, runner=runner)


def _execute(path, *, runner=None):
    path, owner = recheck(path)
    invalidate(path, 'test')
    source, report = path / 'source', path / 'tests.xml'
    recipe = describe(source, owner['app'], owner['version'])
    report.unlink(missing_ok=True)
    suite = ET.Element('testsuite', tests=str(len(recipe['commands'])), failures='0', errors='0')
    for index, original in enumerate(recipe['commands']):
        command = list(original)
        if recipe['mode'] == 'pytest':
            command += ['--junitxml=' + str(report)]
        result = (runner or subprocess.run)(command, cwd=str(source), check=False)
        if not process_succeeded(result.returncode):
            raise RuntimeError('Yerel test komutu başarısız; derleme engellendi')
        ET.SubElement(suite, 'testcase', name=f'command-check-{index}')
    if recipe['mode'] != 'pytest':
        # A command-exit check is distinct from an underlying framework's test count.
        reject_reparse_path(report, allow_missing=True)
        # A child must not pre-create the report or redirect the parent write.
        with report.open('xb') as stream:
            ET.ElementTree(suite).write(stream, encoding='utf-8', xml_declaration=True)
    from managed_job_evidence import regular_child
    report = regular_child(path, report.name)
    cases = list(ET.parse(report).getroot().iter('testcase'))
    if not cases or any(list(case.iter(tag)) for case in cases for tag in ('failure', 'error', 'skipped')):
        raise ValueError('Eksik veya başarısız JUnit test kanıtı')
    recheck(path)
    if describe(source, owner['app'], owner['version']) != recipe:
        raise ValueError('Test sırasında tarif değişti; başarı kaydedilmedi')
    evidence = {'commit': state(path)['steps']['source']['commit'], 'report': report.name,
                'sha256': sha256(report), 'tests': len(cases), 'recipe': recipe,
                'report_kind': 'framework-junit' if recipe['mode'] == 'pytest' else 'command-exit-checks'}
    record(path, 'test', evidence)
    return evidence
