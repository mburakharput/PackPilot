import json
from zipfile import ZipFile

from source_intelligence import inspect_local_identity, inspect_zip_identity
from source_intelligence_catalog import catalogue


def test_framework_configurations_provide_actual_config_evidence(tmp_path):
    files = {
        'next.config.mjs': "export default { output: 'standalone', distDir: 'release' };",
        'vite.config.ts': "import { defineConfig } from 'vite';\nexport default defineConfig({build:{outDir:'out'}});",
        'vue.config.cjs': "module.exports = {outputDir: 'vue-out'};",
        'webpack.config.js': "module.exports = {entry: './source.js', output: {filename: 'bundle.js'}};",
        'angular.json': json.dumps({'projects': {'example': {'architect': {'build': {
            'builder': '@angular/build:application', 'options': {'outputPath': {'base': 'angular-out'}}}}}}}),
        'package.json': json.dumps({'dependencies': {'react': '19', 'react-scripts': '5'},
                                    'scripts': {'build': 'react-scripts build'}}),
        'src/main.jsx': 'throw new Error("do not run")',
        'tsconfig.json': '{// comment\n"compilerOptions": {"outDir": "typed", "strict": true,},}',
        'package-lock.json': '{"lockfileVersion":3,"packages":{}}',
        'pnpm-lock.yaml': "lockfileVersion: '9.0'\nimporters: {}",
        'pnpm-workspace.yaml': 'packages: [apps/*]',
        'yarn.lock': '# yarn lockfile v1\n',
    }
    project = tmp_path / 'project'
    project.mkdir()
    archive = tmp_path / 'source.zip'
    with ZipFile(archive, 'w') as zipped:
        for path, data in files.items():
            local = project / path
            local.parent.mkdir(exist_ok=True, parents=True)
            local.write_text(data, encoding='utf-8')
            zipped.writestr(path, data)
    local = inspect_local_identity(project)
    zipped = inspect_zip_identity(archive)
    coverage = local['capabilities']['javascript_subtechnology_coverage']
    assert coverage == zipped['capabilities']['javascript_subtechnology_coverage']
    expected = {'Next.js': ('build', 'standalone'), 'Vue': ('build', 'vue-out'),
                'Vite': ('build', 'out'), 'Webpack': ('build', 'bundle.js'),
                'Angular': ('build', 'angular-out'), 'React': ('build', 'build'),
                'TypeScript': ('build', 'typed'), 'npm': ('dependencies', '3'),
                'pnpm': ('dependencies', '9.0'), 'Yarn': ('dependencies', 'Yarn lockfile')}
    for name, (group, value) in expected.items():
        cell = coverage[name]['groups'][group]
        assert any(item['value'] == value and item['confidence'] == 'declared' for item in cell['evidence']), name
        assert cell['runtime_verified'] is False
    assert coverage['React']['groups']['installer']['evidence'] == []


def test_dynamic_values_are_never_evaluated_and_extension_paths_are_scoped():
    files = {'vite.config.js': 'export default defineConfig({build: getSettings()})',
             'extension/manifest.json': {'manifest_version': 2, 'background': {'scripts': ['worker.js', '../escape.js']},
                                         'browser_action': {'default_popup': 'popup.html'}},
             'extension/worker.js': '', 'extension/popup.html': '', 'escape.js': ''}
    result = catalogue(files, files.__getitem__)['javascript_subtechnology_coverage']
    claims = result['Vite']['groups']['build']['evidence']
    assert all(claim['confidence'] == 'candidate' for claim in claims)
    entries = result['Chrome/Edge eklentileri']['groups']['architecture']['evidence']
    assert {item['value'] for item in entries if item['field'] == 'extension_entry'} == {
        'extension/worker.js', 'extension/popup.html'}
