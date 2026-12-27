import json

from tools.run_node_samples_133 import sample


def test_electron_sample_uses_common_installer_and_compiled_checks(tmp_path):
    source = tmp_path / 'electron'
    name = sample(source, 'electron', {'electron': '40.0.0', 'electron-builder': '27.0.0'})
    package = json.loads((source / 'package.json').read_text())
    assert package['build']['win']['target'] == ['dir']
    assert package['build']['executableName'] == name
    assert package['private'] is True
    assert (source / 'pilotage-executable-tests.json').is_file()
    assert 'sandbox:true' in (source / 'main.cjs').read_text()
    from generic_build_plan import plan_candidate
    (source / 'package-lock.json').write_text('{}')
    plan = plan_candidate(source, tmp_path / 'output')
    assert not plan['issues']
    assert plan['engine'] == 'electron-builder'


def test_next_sample_selects_export_and_tests_resources(tmp_path):
    source = tmp_path / 'next'
    sample(source, 'nextjs', {'next': '16.0.0', 'react': '19.0.0', 'react-dom': '19.0.0'})
    metadata = json.loads((source / 'pilotage-package.json').read_text())
    assert metadata['web_output'] == 'out'
    assert "output:'export'" in (source / 'next.config.mjs').read_text()
    assert 'out/_next/static' in (source / 'test.cjs').read_text()
    assert not (source / 'node_modules').exists()
