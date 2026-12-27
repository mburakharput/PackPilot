"""Product names are display-only and faithful to source, across adapters."""
import json
from zipfile import ZipFile

from source_intelligence import inspect_identity, inspect_local_identity, inspect_zip_identity
from source_manifest_readers import decode_manifest, local_profile
from tests.helpers.legacy_card_expectations import legacy_card
from project_display_names import sourced_name


def readfiles(files):
    return lambda name: decode_manifest(name, files[name].encode('utf-8'))


def test_exact_authored_turkish_product_name_beats_technical_slug():
    files = {'package.json': json.dumps({'name': 'ogretmen-asistani',
            'build': {'productName': 'Öğretmen Asistanı'}}, ensure_ascii=False)}
    report = inspect_identity(files, readfiles(files))
    assert report['identity']['name'] == 'Öğretmen Asistanı'
    assert report['provenance']['name']['rule'] == 'productName'
    assert report['conflicts']['name'] == ['ogretmen-asistani', 'Öğretmen Asistanı']
    assert report['execution_authorized'] is False
    github = legacy_card('owner/ogretmen-asistani', set(files), readfiles(files))
    assert github['name'] == 'Öğretmen Asistanı'


def test_authored_case_and_spacing_not_titlecased():
    files = {'package.json': json.dumps({'name': 'technical_slug',
            'build': {'productName': 'iOS için e-İmza Pro'}}, ensure_ascii=False)}
    assert inspect_identity(files, readfiles(files))['identity']['name'] == 'iOS için e-İmza Pro'


def test_multi_project_equal_claims_do_not_choose_arbitrarily():
    files = {'a.csproj': '<Project><PropertyGroup><Product>Birinci</Product></PropertyGroup></Project>',
             'b.csproj': '<Project><PropertyGroup><Product>İkinci</Product></PropertyGroup></Project>'}
    # Lower-level project discovery and conditional MSBuild reader may reject
    # incomplete samples; test the shared policy directly with evidence.
    from source_intelligence import IdentityEvidence, select_display_name
    candidates = [IdentityEvidence('name', 'Birinci', 'a.csproj', 'msbuild', 85),
                  IdentityEvidence('name', 'İkinci', 'b.csproj', 'msbuild', 85)]
    assert select_display_name(candidates, 'Birinci') == ('', None, True)


def test_manual_override_is_never_replaced():
    project = {'repository': 'owner/ogretmen-asistani', 'name': 'Benim Adım',
               'name_customized': True}
    assert sourced_name(project, {'name': 'Öğretmen Asistanı'}) is None


def test_local_zip_and_local_profile_share_product_name(tmp_path):
    contents = json.dumps({'name': 'video-rip-studio',
          'build': {'productName': 'Video Rip Studio'}}, ensure_ascii=False)
    (tmp_path / 'package.json').write_text(contents, encoding='utf-8')
    archive = tmp_path / 'source.zip'
    with ZipFile(archive, 'w') as z:
        z.writestr('package.json', contents)
    assert inspect_local_identity(tmp_path)['identity']['name'] == 'Video Rip Studio'
    assert inspect_zip_identity(archive)['identity']['name'] == 'Video Rip Studio'
    assert local_profile(tmp_path, {'package.json'})['name'] == 'Video Rip Studio'


def test_technical_name_remains_technical_when_no_product_name():
    files = {'package.json': json.dumps({'name': 'my-app-cli'})}
    result = inspect_identity(files, readfiles(files))
    assert result['identity']['name'] == 'my-app-cli'
    assert result['provenance']['name']['rule'] == 'name'
