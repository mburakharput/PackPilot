from pathlib import Path
from types import SimpleNamespace
import json
import pytest


def test_stage_catalog_shared():
    import core_workflow_evidence as core
    import expert_stage_gate as gate
    import expert_stage_status as status
    import workflow_substep_journal as journal
    assert core.ROUTES is gate.ORDER is status.ROUTES is journal.ROUTES
    assert len(core.ROUTES) == len(journal.TITLES) == 8
    assert set(core.ROUTES) == set(journal.ACTIVITIES)
    assert status.progress_status({core.ROUTES[0]: True}) == (True,) + (False,) * 7


def _file(p):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b'fixture')


def test_windows_toolchain_inventory_checks_arch_and_headers(tmp_path):
    from windows_toolchain_inventory import inspect_windows_toolchain
    vc = tmp_path / 'Microsoft Visual Studio/2022/BuildTools/VC/Tools/MSVC/14.40.1'
    sdk = tmp_path / 'Windows Kits/10'
    for rel in ('bin/Hostx64/x64/cl.exe', 'bin/Hostx64/x64/link.exe', 'include/vector', 'lib/x64/libcmt.lib'):
        _file(vc / rel)
    for rel in ('Include/10.0.12345.0/um/Windows.h', 'Include/10.0.12345.0/ucrt/stdio.h',
                'Include/10.0.12345.0/shared/sdkddkver.h', 'Lib/10.0.12345.0/um/x64/kernel32.lib',
                'Lib/10.0.12345.0/ucrt/x64/ucrt.lib'):
        _file(sdk / rel)
    env = {'ProgramFiles(x86)': str(tmp_path)}
    result = inspect_windows_toolchain('x64', env=env)
    assert result['file_inventory_complete']
    assert result['msvc_candidates'][0]['version'] == '14.40.1'
    assert result['sdk_candidates'][0]['version'] == '10.0.12345.0'
    assert not result['compile_verified'] and not result['execution_authorized']
    assert not inspect_windows_toolchain('arm64', env=env)['file_inventory_complete']
    (vc / 'bin/Hostx64/x64/link.exe').unlink()
    assert not inspect_windows_toolchain('x64', env=env)['file_inventory_complete']
    with pytest.raises(ValueError):
        inspect_windows_toolchain('unknown', env=env)


@pytest.mark.parametrize('increment, expected', [('major', '2.0.0'), ('minor', '1.3.0'), ('patch', '1.2.4')])
@pytest.mark.usefixtures("registered_test_apps")
def test_version_increments_keep_stable_history(increment, expected):
    from version_suggestion import suggest
    entries = [{'tag_name': 'RunDows-v1.2.3'}, {'tag_name': 'RunDows-v9.0.0', 'draft': True},
               {'tag_name': 'RunDows-v3.0.0-rc1'}, {'tag_name': 'Mizansen-v8.0.0'}]
    assert suggest('rundows', api=lambda *args: json.dumps(entries), increment=increment) == expected


def test_release_notes_use_verified_range(tmp_path):
    from release_notes import suggest_from_git
    base, end = 'a' * 40, 'b' * 40
    commands = []
    def run(argv, **kwargs):
        commands.append(argv)
        if argv[1] == 'rev-parse':
            return SimpleNamespace(returncode=0, stdout=argv[-1].split('^')[0])
        if argv[1] == 'merge-base':
            return SimpleNamespace(returncode=0)
        return SimpleNamespace(returncode=0, stdout='fix: yeni düzeltme\n')
    result = suggest_from_git(tmp_path, end, base_commit=base, runner=run)
    assert commands[-1][-1] == f'{base}..{end}'
    assert commands[-2] == ['git', 'merge-base', '--is-ancestor', base, end]
    assert base in result and end in result
    def divergent(argv, **kwargs):
        return SimpleNamespace(returncode=1) if argv[1] == 'merge-base' else run(argv, **kwargs)
    with pytest.raises(ValueError, match='geçmişinde değil'):
        suggest_from_git(tmp_path, end, base_commit=base, runner=divergent)


def test_static_module_inventory_does_not_execute_or_delete(tmp_path):
    from tools.audit_module_dependencies import inspect_modules
    (tmp_path / 'a.py').write_text('import b\nimport importlib\nimportlib.import_module("c")\nraise RuntimeError("do not run")\n')
    (tmp_path / 'b.py').write_text('from a import something\n')
    (tmp_path / 'c.py').write_text('pass\n')
    report = inspect_modules(tmp_path)
    assert report['modules']['a']['local_imports'] == ['b']
    assert report['modules']['a']['imported_by'] == ['b']
    assert report['modules']['a']['dynamic_import_calls'] == 1
    assert report['no_incoming_static_import'] == ['c']
    assert report['deletion_authorized'] is False
    assert (tmp_path / 'c.py').exists()
    (tmp_path / 'broken.py').write_text('def\n')
    assert inspect_modules(tmp_path)['errors'] == [{'module': 'broken.py', 'error': 'SyntaxError'}]
