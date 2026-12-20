from types import SimpleNamespace as NS

from packpilot_core.services import sdk_requirements as sr


def test_requirements_detected_from_project_files(tmp_path):
    (tmp_path / 'go.mod').write_text('module x\n\ngo 1.22.1\n')
    (tmp_path / 'Cargo.toml').write_text('[package]\nname="a"\nrust-version = "1.75"\n')
    (tmp_path / '.nvmrc').write_text('v20.11.0\n')
    (tmp_path / 'global.json').write_text('{"sdk":{"version":"8.0.100"}}')
    req = sr.detect_requirements(tmp_path)
    assert req['go']['minimum'] == '1.22.1' and req['rustc']['minimum'] == '1.75'
    assert req['node']['minimum'] == '20.11.0' and req['dotnet']['minimum'] == '8.0.100'


def test_evaluation_uses_real_probe_results(tmp_path):
    (tmp_path / 'go.mod').write_text('go 1.22\n')
    (tmp_path / '.nvmrc').write_text('20\n')
    (tmp_path / 'global.json').write_text('{"sdk":{"version":"8.0.100"}}')
    (tmp_path / '.python-version').write_text('3.12\n')
    probes = {
        'go': NS(installed=True, healthy=True, version='1.21.0', path='g'),
        'node': NS(installed=True, healthy=True, version='22.1.0', path='n'),
        'dotnet': NS(installed=False, healthy=False, version=None, path=None),
        'python': NS(installed=True, healthy=False, version='3.12.1', path='p'),
    }
    status = {r['tool']: r['status'] for r in sr.evaluate_requirements(tmp_path, probe=probes.get)}
    assert status == {'go': 'version_mismatch', 'node': 'version_mismatch', 'dotnet': 'missing', 'python': 'unverified'}


def test_no_requirements_means_empty_not_compatible(tmp_path):
    assert sr.evaluate_requirements(tmp_path) == []


def test_select_candidate_prefers_lowest_compatible_and_rejects_none():
    cands = [{'path': 'a', 'version': '1.21.0'}, {'path': 'b', 'version': '1.23.1'}, {'path': 'c', 'version': '1.22.4'}]
    assert sr.select_candidate('1.22', cands)['path'] == 'c'
    assert sr.select_candidate('1.24', cands) is None
    assert sr.select_candidate('x', cands) is None


def test_installed_candidates_runs_real_python():
    found = sr.installed_candidates('python')
    assert found and all(c['version'] for c in found)
    assert sr.installed_candidates('unknown-tool') == []


def test_java_probe_compiles_or_reports_unverified():
    import shutil
    from packpilot_core.services.toolchain_center import check_architecture_compatibility
    result = check_architecture_compatibility('javac', 'x64')
    if shutil.which('javac'):
        assert result['verified'] is True and result['compatible'] is True
    else:
        assert result['compatible'] is False and result['verified'] is False
