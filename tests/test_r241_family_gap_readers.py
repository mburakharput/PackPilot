"""r241: absence is not verified coverage; evidence is candidate or declared only."""
import json
import pytest
from source_intelligence_catalog import catalogue


@pytest.mark.parametrize('family,marker,extra,group,rule', [
    ('mobile','AndroidManifest.xml','strings.xml','identity','mobile.android_strings'),
    ('mobile','AndroidManifest.xml','lint.xml','quality','mobile.lint'),
    ('mobile','AndroidManifest.xml','network_security_config.xml','security','mobile.network_security'),
    ('mobile','AndroidManifest.xml','ExportOptions.plist','release','mobile.ios_export'),
    ('web','manifest.webmanifest','eslint.config.js','quality','web.eslint'),
    ('web','manifest.webmanifest','nginx.conf','installer','web.nginx'),
    ('web','manifest.webmanifest','_headers','security','web.headers'),
    ('web','manifest.webmanifest','wrangler.toml','release','web.wrangler'),
    ('extensions','extension/manifest.json','playwright.config.ts','quality','extension.playwright'),
    ('extensions','extension/manifest.json','updates.xml','installer','extension.updates'),
    ('games','project.godot','export_presets.cfg','installer','games.export_preset'),
    ('other','composer.json','phpunit.xml','quality','other.phpunit'),
    ('other','composer.json','Dockerfile','installer','other.dockerfile'),
    ('dotnet','app.csproj','security.ruleset','security','dotnet.security.ruleset'),
    ('cpp','CMakeLists.txt','CPackConfig.cmake','release','cpp.cpack'),
    ('rust','Cargo.toml','.cargo/config.toml','source','rust.cargo_config'),
    ('jvm','pom.xml','jpackage.properties','release','jvm.jpackage'),
    ('go','go.mod','.goreleaser.yml','release','goreleaser.config'),
    ('flutter','pubspec.yaml','key.properties','security','flutter.signing'),
    ('apple','Info.plist','ExportOptions.plist','release','apple.export_options'),
])
def test_family_gap_static_evidence(family,marker,extra,group,rule):
    source = {marker,extra}
    result=catalogue(source,lambda _:None)
    assert family in result['family_coverage']['families']
    assert any(x['rule']==rule for x in result['groups'][group])
    assert result['execution_authorized'] is False
    assert result['publish_authorized'] is False
    assert result['family_coverage']['families'][family]['groups'][group]['runtime_verified'] is False


def test_android_manifest_explicit_refs_not_resolved_as_paths():
    manifest='''<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="com.example.app" android:versionName="1.2.3"><application android:label="@string/app_name" android:icon="@mipmap/ic_launcher"/></manifest>'''
    result=catalogue({'AndroidManifest.xml'}, lambda _:manifest)
    identity=result['groups']['identity']; visuals=result['groups']['visuals']
    assert any(x['field']=='package_name' and x['value']=='com.example.app' for x in identity)
    assert any(x['field']=='version_name' and x['value']=='1.2.3' for x in identity)
    assert any(x['value']=='@mipmap/ic_launcher' and x['field']=='app_icon_reference' for x in visuals)


@pytest.mark.parametrize('xml', ['<!DOCTYPE manifest [<!ENTITY x SYSTEM "file:///etc/passwd">]><manifest/>', '<manifest', '<root package="oops"/>'])
def test_android_unsafe_or_invalid_xml_does_not_claim_identity(xml):
    result=catalogue({'AndroidManifest.xml'},lambda _:xml)
    assert not any(x['rule'].startswith('mobile.android_manifest.') for x in result['groups']['identity'])


def test_composer_identity_and_dependencies_are_declarations_not_execution():
    doc={'name':'company/app','version':'1.2.3','require':{'php':'^8.3','vendor/lib':'^2'},'scripts':{'post-install-cmd':'rm -rf /'}}
    result=catalogue({'composer.json'},lambda _:json.dumps(doc))
    assert any(x['field']=='composer_name' and x['value']=='company/app' for x in result['groups']['identity'])
    assert any(x['field']=='composer_dependency' for x in result['groups']['dependencies'])
    assert result['execution_authorized'] is False
    assert not any(x['field']=='scripts' for group in result['groups'].values() for x in group)

@pytest.mark.parametrize('family,marker', [
    ('dotnet','app.csproj'),('cpp','CMakeLists.txt'),('rust','Cargo.toml'),
    ('jvm','pom.xml'),('go','go.mod'),('flutter','pubspec.yaml'),
    ('apple','Info.plist'),('mobile','AndroidManifest.xml'),
    ('web','manifest.webmanifest'),('extensions','extension/manifest.json'),
    ('games','project.godot'),('other','composer.json'),
])
def test_all_declared_family_contract_groups_can_be_observed(family,marker):
    from source_intelligence_family_contracts import CONTRACTS
    entries = set(CONTRACTS[family])
    source = entries | {marker}
    result = catalogue(source,lambda _:None)
    expected = {rule[0] for rule in CONTRACTS[family].values()}
    # In this synthetic source many unrelated family markers overlap. Validate
    # each family's contract dispatcher in isolation; the shared catalogue has
    # a per-group evidence cap and is not required to emit every overlapping
    # filename in a synthetic mixed-ecosystem mega-project.
    from source_intelligence_family_contracts import inspect_family_contracts
    found = set()
    inspect_family_contracts(source, {family}, lambda group, *args: found.add(group))
    assert expected <= found, (family, expected-found)
    assert result['execution_authorized'] is False
