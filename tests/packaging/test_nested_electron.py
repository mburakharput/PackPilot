import json
from pathlib import Path
import zipfile
import pytest

from project_roots import resolve_project_root, zip_project_entries
from generic_exe import preview_project_type, suggest_package_name, unpack_project
from package_form_metadata import preview_fields
from generic_build_plan import plan_candidate
from generic_windows_setup import resolve_version
from project_build_inputs import required_public_settings
from next_electron_adapter import build


def project(root):
    root.mkdir(parents=True)
    files = {
        'package.json':json.dumps({'name':'sample-web','version':'0.1.0','scripts':{'build':'next build'},'dependencies':{'next':'16.0.0'}}),
        'package-lock.json':'{}',
        'desktop/electron/package.json':json.dumps({'name':'sample-desktop','version':'1.0.1','author':'Project Owner','main':'main.cjs'}),
        'desktop/electron/main.cjs':"require('electron');",
        'desktop/electron-builder.yml':'appId: org.example.desktop\nproductName: SampleDesktop\ndirectories:\n  app: desktop/electron\n  output: release-electron\nextraResources:\n  - from: .next/standalone\n    to: server\n  - from: desktop/electron/node.exe\n    to: node.exe\n',
        'README.md':'Source: https://github.com/example/sample-desktop\n',
        '.github/workflows/check.yml':'''jobs:
  check:
    steps:
      - run: npm install --no-save electron@35 electron-builder@26
      - run: node --test desktop/tests/check.cjs
      - run: npx --yes tsx --test test.ts
        env:
          NEXT_PUBLIC_SERVICE_URL: ${{ vars.SERVICE_URL }}
          NEXT_PUBLIC_APP_VERSION: '1.0.1'
          NEXT_PUBLIC_PRIVATE_KEY: ${{ secrets.PRIVATE_KEY }}
''',
        'desktop/tests/check.cjs':"require('node:assert/strict').equal(2+2,4);",
        'test.ts':'import assert from "node:assert/strict"; assert.equal(1,1);',
    }
    for name,text in files.items():
        path=root/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(text,encoding='utf-8')
    return files


def test_checksum_sidecar_does_not_hide_unique_wrapped_project(tmp_path):
    outer=tmp_path/'wrapper'
    inner=outer/'project'
    project(inner)
    (outer/'KAYNAK-SHA256-MANIFEST.json').write_text('{}')
    assert resolve_project_root(outer)==inner
    assert preview_project_type(outer)=='electron'
    assert resolve_version(inner,'')=='1.0.1'
    fields=preview_fields(str(outer))
    assert fields['version']=='1.0.1'
    assert fields['app_id']=='org.example.desktop'
    plan=plan_candidate(outer,tmp_path/'work')
    assert plan['engine']=='Next.js + Electron' and not plan['issues']
    assert plan['temporary_tools']=={'electron':'35','electron-builder':'26','tsx':'latest'}


def test_archive_preview_matches_folder_without_running_or_extracting(tmp_path):
    root=tmp_path/'original'
    files=project(root)
    archive=tmp_path/'source.zip'
    with zipfile.ZipFile(archive,'w') as z:
        z.writestr('KAYNAK-SHA256-MANIFEST.json','{}')
        for name,text in files.items(): z.writestr('project/'+name,text)
    assert preview_project_type(archive)=='electron'
    assert suggest_package_name(archive)=='SampleDesktop'
    fields=preview_fields(str(archive))
    assert fields['version']=='1.0.1'
    assert fields['publisher']=='example'
    assert fields['url']=='https://github.com/example/sample-desktop'
    assert fields['app_id']=='org.example.desktop'
    assert not (tmp_path/'archive').exists()
    work=tmp_path/'work'
    work.mkdir()
    extracted=unpack_project(archive,work)
    assert extracted==work/'archive/project'
    assert (work/'archive/KAYNAK-SHA256-MANIFEST.json').is_file()


def test_unrelated_files_or_two_projects_are_not_silently_discarded(tmp_path):
    project(tmp_path/'one')
    project(tmp_path/'two')
    assert resolve_project_root(tmp_path)==tmp_path
    (tmp_path/'personal.txt').write_text('preserve')
    assert resolve_project_root(tmp_path)==tmp_path


def test_workflow_public_inputs_do_not_include_private_or_version_fields(tmp_path):
    project(tmp_path/'app')
    assert required_public_settings(tmp_path/'app','electron')==('.env.local',('NEXT_PUBLIC_SERVICE_URL',))


def test_no_dependency_command_runs_without_download_authorization(tmp_path):
    from types import SimpleNamespace
    source=tmp_path/'app'
    project(source)
    with pytest.raises(ValueError,match='indirme izni'):
        build(SimpleNamespace(allow_build_tool_downloads=False),tmp_path/'work',source,{},
              runner=lambda *a,**k:pytest.fail('command must not run'))


def test_declared_electron_path_cannot_escape_project(tmp_path):
    root=tmp_path/'app'
    project(root)
    (root/'desktop/electron-builder.yml').write_text('directories:\n  app: ../outside\n')
    with pytest.raises(ValueError,match='dışına'):
        preview_project_type(root)


def test_zip_with_documentation_sidecar_resolves_single_wrapped_electron_project(tmp_path):
    root = tmp_path / 'teacher'
    files = project(root)
    files['desktop/electron-builder.yml'] = (
        'appId: tr.ogretmenasistani.desktop\nproductName: OgretmenAsistani\n'
        'directories:\n  app: desktop/electron\n  output: release-electron\n'
        'win:\n  icon: desktop/assets/app.ico\n'
    )
    files['desktop/electron/package.json'] = json.dumps({
        'name': 'ogretmen-asistani-desktop', 'version': '1.0.3',
        'author': 'mburakharput', 'main': 'main.cjs'
    })
    files['desktop/assets/app.ico'] = 'ICO-PREVIEW-BYTES'
    archive = tmp_path / 'Ogretmen_Asistani_1.0.3_PDF_TS2339_Duzeltilmis_Kaynak.zip'
    with zipfile.ZipFile(archive, 'w') as z:
        z.writestr('PDF-TS2339-DUZELTME-NOTU.txt', 'Release notes')
        for name, content in files.items():
            z.writestr('Ogretmen-Asistani-1.0.3-Kaynak/' + name, content)
    with zipfile.ZipFile(archive) as z:
        prefix, entries = zip_project_entries(z)
    assert str(prefix) == 'Ogretmen-Asistani-1.0.3-Kaynak'
    assert 'package.json' in {str(name) for name in entries}
    assert preview_project_type(archive) == 'electron'
    assert suggest_package_name(archive) == 'OgretmenAsistani'
    data = preview_fields(str(archive))
    assert data['version'] == '1.0.3'
    assert data['engine'] == 'Next.js + Electron'
    assert data['icon'] == 'desktop/assets/app.ico'
    assert data['app_id'] == 'tr.ogretmenasistani.desktop'
    work = tmp_path / 'work'
    work.mkdir()
    extracted = unpack_project(archive, work)
    assert extracted.name == 'Ogretmen-Asistani-1.0.3-Kaynak'
    assert (work / 'archive' / 'PDF-TS2339-DUZELTME-NOTU.txt').read_text() == 'Release notes'


def test_arbitrary_sidecar_does_not_silently_hide_content(tmp_path):
    root = tmp_path / 'one'
    project(root)
    (tmp_path / 'unrecognized-user-file.txt').write_text('keep')
    assert resolve_project_root(tmp_path) == tmp_path
    archive = tmp_path / 'source.zip'
    with zipfile.ZipFile(archive, 'w') as z:
        z.writestr('unrecognized-user-file.txt', 'keep')
        z.writestr('one/package.json', '{}')
    with zipfile.ZipFile(archive) as z:
        prefix, _ = zip_project_entries(z)
    assert str(prefix) == '.'


def test_packaging_metadata_uses_copy_and_preserves_managed_source(tmp_path):
    from next_electron_adapter import stage_desktop_app
    from local_source_prepare import _file_manifest
    import generic_job_evidence as evidence
    root = tmp_path / 'teacher'
    project(root)
    original = (root / 'desktop/electron/package.json').read_bytes()
    before = _file_manifest(root)[0]
    context = evidence.begin(tmp_path / 'Jobs', root, '1.0.3', 'electron',
                             {'app_id': 'org.example.teacher', 'name': 'Teacher'}, emit=lambda _: None)
    staged = stage_desktop_app(root, 'desktop/electron', '1.0.3', 'New Publisher')
    package = json.loads((staged / 'package.json').read_bytes())
    assert package['version'] == '1.0.3' and package['author'] == {'name': 'New Publisher'}
    assert (root / 'desktop/electron/package.json').read_bytes() == original
    assert (staged / 'main.cjs').read_bytes() == (root / 'desktop/electron/main.cjs').read_bytes()
    # Generated runtime files live in the packaging copy, never tested source.
    (staged / 'node.exe').write_bytes(b'generated-node')
    (staged / 'server-runtime.json').write_text('{"NEXT_PUBLIC_URL":"https://example.invalid"}')
    assert not (root / 'desktop/electron/node.exe').exists()
    assert not (root / 'desktop/electron/server-runtime.json').exists()
    assert _file_manifest(root)[0] == before
    evidence.recheck_inputs(context)
    # Genuine source edits remain rejected; this is no allowlist exemption.
    (root / 'desktop/electron/main.cjs').write_text('changed')
    with pytest.raises(ValueError, match='girdisi'):
        evidence.recheck_inputs(context)
