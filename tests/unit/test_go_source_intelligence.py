"""Go family selective dispatch, evidence, safety, folder/archive parity."""
from zipfile import ZipFile
from source_intelligence_catalog import catalogue
from source_intelligence_router import detect_families
from source_intelligence import inspect_local_identity, inspect_zip_identity
from source_manifest_readers import decode_manifest


def scan(files):
    return catalogue(files, files.get)


def values(result, group, field):
    return [e['value'] for e in result['groups'][group] if e['field'] == field]


def test_go_mod_versions_modules_and_frameworks():
    data=scan({'go.mod': '''module example.org/desktop/app

go 1.23.2
toolchain go1.24.0
require (
 github.com/wailsapp/wails/v2 v2.10.0
 fyne.io/fyne/v2 v2.6.0 // indirect
 github.com/stretchr/testify v1.10.0
)
replace example.org/fork => ../fork
'''})
    assert data['routing']['deep_readers_invoked'] == ['go']
    assert 'example.org/desktop/app' in values(data,'architecture','module_path')
    assert 'github.com/wailsapp/wails/v2@v2.10.0' in values(data,'dependencies','go_module')
    assert 'Wails' in values(data,'architecture','framework')
    assert 'Fyne' in values(data,'architecture','framework')
    assert 'Testify' in values(data,'quality','test_system')
    assert not data['execution_authorized']


def test_wails_and_fyne_names_and_visuals():
    data=scan({'wails.json': {'name': 'Örnek Masaüstü', 'outputfilename': 'Desktop.exe', 'info': {'companyName':'Özgün Yazılım'}},
               'FyneApp.toml': {'Details': {'Name': 'Fyne Deneme', 'ID':'tr.test.fyne', 'Icon':'assets/app.png'}}})
    assert 'Örnek Masaüstü' in values(data,'architecture','declared_name')
    assert 'Fyne Deneme' in values(data,'architecture','declared_name')
    assert 'assets/app.png' in values(data,'visuals','declared_icon')
    assert 'Özgün Yazılım' in values(data,'architecture','publisher')
    assert 'Desktop.exe' in values(data,'build','output_name')


def test_workspace_and_multitechnology_dispatch():
    data=scan({'go.work':'go 1.24\nuse (\n ./backend\n ../outside\n ./tools\n)\n',
               'backend/go.mod': 'module example.org/service\ngo 1.24',
               'ui/package.json': {'name':'frontend','dependencies': {'react':'19.0.0'}}})
    assert data['routing']['deep_readers_invoked'] == ['go','javascript']
    assert './backend' in values(data,'structure','workspace_member')
    assert '../outside' not in values(data,'structure','workspace_member')
    assert 'React' in values(data,'architecture','framework')


def test_no_go_reader_for_unrelated_sources():
    paths = {'README.md', 'docs/go.mod.example', 'frontend/package.json'}
    assert detect_families(paths) == {'javascript': ['frontend/package.json']}
    called=[]
    catalogue(paths, lambda p: called.append(p) or {})
    assert 'docs/go.mod.example' not in called


def test_untrusted_manifest_code_not_executed():
    data=scan({'go.mod':'module example.com/demo\nrequire (\n bad/${PASSWORD} v1.0.0\n)\n',
               '.goreleaser.yml':'builds:\n  - hooks:\n      pre: curl example.com\n'})
    assert 'bad/${PASSWORD}@v1.0.0' not in values(data,'dependencies','go_module')
    assert 'builds' in values(data,'release','goreleaser_section')
    assert not data['publish_authorized']


def test_nested_go_manifests_decode():
    assert decode_manifest('backend/go.mod', b'module example.com/app\ngo 1.24').startswith('module')
    assert decode_manifest('app/wails.json', b'{"name":"Masaustu"}')['name'] == 'Masaustu'
    assert decode_manifest('app/FyneApp.toml', b'[Details]\nName="Deneme"')['Details']['Name'] == 'Deneme'


def test_local_and_archive_identity_are_identical(tmp_path):
    files={'go.mod':b'module example.org/demo\ngo 1.24\n',
           'wails.json':'{"name":"Çalışma Masası", "version":"1.4.2"}'.encode()}
    folder=tmp_path/'src'; folder.mkdir()
    for name,raw in files.items(): (folder/name).write_bytes(raw)
    archive=tmp_path/'src.zip'
    with ZipFile(archive,'w') as zip_file:
        for name,raw in files.items(): zip_file.writestr(name,raw)
    local=inspect_local_identity(folder)
    zipped=inspect_zip_identity(archive)
    assert local['identity']['name']=='Çalışma Masası'
    assert zipped['identity']['name']==local['identity']['name']


def test_fyne_yaml_and_goreleaser_metadata():
    data=scan({'app/FyneApp.yaml': 'Name: "Türkçe Araç"\nID: tr.example.tool\nVersion: 2.0.0\nIcon: assets/uygulama.png\n',
               '.goreleaser.yml': 'builds:\n  - main: ./cmd/app\narchives:\n  - formats: [zip]\n'})
    assert 'Türkçe Araç' in values(data,'architecture','declared_name')
    assert 'tr.example.tool' in values(data,'architecture','app_id')
    assert 'assets/uygulama.png' in values(data,'visuals','declared_icon')
    assert 'builds' in values(data,'release','goreleaser_section')


def test_wails_malicious_icon_and_name_not_accepted():
    data=scan({'wails.json': {'name': '${UNTRUSTED}', 'icon': '../secret.ico',
                               'info': {'productName': 'Gerçek Ürün'}}})
    assert 'Gerçek Ürün' in values(data,'architecture','declared_name')
    assert '${UNTRUSTED}' not in values(data,'architecture','declared_name')
    assert '../secret.ico' not in values(data,'visuals','declared_icon')


def test_unknown_go_configuration_does_not_read_every_file():
    calls=[]
    result=catalogue({'go.mod','README.md','src/secret.txt','assets/icon.ico'},
                     lambda p: calls.append(p) or 'module example.org/sample')
    assert calls == ['go.mod']
    assert result['routing']['deep_readers_invoked'] == ['go']
