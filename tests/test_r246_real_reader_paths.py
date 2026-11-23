import json
from zipfile import ZipFile
import pytest
from source_intelligence import inspect_local_identity, inspect_zip_identity


CASES = [
 ('android/app/src/main/AndroidManifest.xml', '<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="org.example.app"><uses-sdk android:minSdkVersion="26"/><application android:label="Android Product" android:debuggable="false"/></manifest>', 'mobile.android.literal-label'),
 ('capacitor.config.json', '{"appName":"Cap Product","appId":"org.example.cap","webDir":"dist","server":{"cleartext":false}}', 'capacitor.config.appName'),
 ('public/manifest.webmanifest', '{"name":"PWA Product","start_url":"/","display":"standalone"}', 'pwa.manifest.name'),
 ('composer.json', '{"name":"studio/product","version":"1.2.3","require":{"php":"^8.2"},"require-dev":{"phpunit/phpunit":"^11"}}', 'other.composer.name'),
 ('sample.gemspec', 'Gem::Specification.new do |spec|\n spec.name = "RubyProduct"\n spec.version = "1.2.3"\nend', 'other.gemspec.name'),
 ('mix.exs', 'defmodule Product.MixProject do\n def project do\n [\n app: :product,\n version: "1.2.3",\n elixir: "~> 1.16"\n ]\n end\nend', 'other.mix.version'),
 ('build.zig.zon', '.{\n .name = .product,\n .version = "1.2.3",\n .minimum_zig_version = "0.14.0",\n}', 'other.zon.version'),
 ('product.cabal', 'name: sample-product\nversion: 1.2.3\nexecutable sample-product\n', 'other.cabal.name'),
 ('product.dproj', '<Project><PropertyGroup><ProductName>Delphi Product</ProductName><ProductVersion>1.2.3</ProductVersion></PropertyGroup></Project>', 'other.delphi.ProductName'),
 ('product.lpi', '<CONFIG><ProjectOptions><General><Title Value="Lazarus Product"/></General></ProjectOptions></CONFIG>', 'other.lazarus.Title'),
 ('product.rockspec', 'package = "LuaProduct"\nversion = "1.2.3-1"\n', 'other.rockspec.package'),
]


@pytest.mark.parametrize('name,body,rule', CASES)
def test_actual_folder_and_zip_adapters_reach_reader(tmp_path, name, body, rule):
    root = tmp_path / 'source'
    (root / name).parent.mkdir(parents=True)
    (root / name).write_text(body, encoding='utf-8')
    archive = tmp_path / 'source.zip'
    with ZipFile(archive, 'w') as output:
        output.writestr(name, body)
    local, zipped = inspect_local_identity(root), inspect_zip_identity(archive)
    rules = lambda report: {claim['rule'] for rows in report['capabilities']['groups'].values() for claim in rows}
    assert rule in rules(local)
    assert rule in rules(zipped)
    assert local['execution_authorized'] is False


def test_dynamic_and_secret_metadata_never_become_facts(tmp_path):
    (tmp_path / 'pyproject.toml').write_text('[project]\nname="Product"\ndependencies=["PySide6"]\n')
    (tmp_path / 'main.py').write_text('APP_VERSION = discover_version()\n__url__ = "https://u:PRIVATE_TOKEN@example.com/x"\nraise RuntimeError("MUST_NOT_EXECUTE")\n')
    result = inspect_local_identity(tmp_path)
    assert 'PRIVATE_TOKEN' not in str(result)
    assert 'MUST_NOT_EXECUTE' not in str(result)
    assert result['identity'].get('version') is None


def test_native_structured_policy_is_read_without_credentials(tmp_path):
    (tmp_path / 'App.csproj').write_text('<Project Sdk="Microsoft.NET.Sdk"/>')
    (tmp_path / 'NuGet.Config').write_text('<configuration><packageSources><add key="Company" value="https://u:PRIVATE_TOKEN@example.com"/></packageSources></configuration>')
    result = inspect_local_identity(tmp_path)
    assert any(claim['rule'] == 'nuget.source.name' for claim in result['capabilities']['groups']['source'])
    assert 'PRIVATE_TOKEN' not in str(result)


def test_qt_technology_label_matches_folder_and_archive(tmp_path):
    from expert_project_profile import inspect_profile
    root = tmp_path / 'product'
    root.mkdir()
    declarations = {'requirements.txt': 'PySide6>=6.7\n',
                    'main.py': 'APP_NAME = "Product"\n',
                    'pyproject.toml': '[project]\nname="Product"\nversion="1.2.3"\n'}
    archive = tmp_path / 'product.zip'
    with ZipFile(archive, 'w') as output:
        for name, body in declarations.items():
            (root / name).write_text(body, encoding='utf-8')
            output.writestr(name, body)
    folder = inspect_profile(root)
    zipped = inspect_profile(archive)
    assert folder['technology'] == zipped['technology'] == 'Python + PySide6'
    assert folder['_source_intelligence']['technology'] == zipped['_source_intelligence']['technology']
