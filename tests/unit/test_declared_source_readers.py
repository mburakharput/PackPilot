"""r242: only actual, bounded, same-module declarations count as evidence."""
import json
import pytest
from source_intelligence_catalog import catalogue

ANDROID = '''<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="com.example.one"><application android:label="@string/app_name" android:icon="@mipmap/launcher"/></manifest>'''
ROOT = 'apps/one/src/main/'

def facts(result, group, field):
    return [r for r in result['groups'][group] if r['field'] == field]


def test_android_explicit_name_resolves_from_same_module_only():
    paths = {ROOT + 'AndroidManifest.xml', ROOT + 'res/values/strings.xml',
             'apps/two/src/main/res/values/strings.xml'}
    values = {ROOT+'AndroidManifest.xml': ANDROID,
              ROOT+'res/values/strings.xml': '<resources><string name="app_name">One App</string></resources>',
              'apps/two/src/main/res/values/strings.xml': '<resources><string name="app_name">Wrong App</string></resources>'}
    result = catalogue(paths, values.get)
    assert [x['value'] for x in facts(result,'identity','app_display_name')] == ['One App']
    assert facts(result,'visuals','app_icon_reference')[0]['value'] == '@mipmap/launcher'
    assert result['execution_authorized'] is False


@pytest.mark.parametrize('bad', [
    '<!DOCTYPE resources [<!ENTITY x SYSTEM "file:///etc/passwd">]><resources><string name="app_name">&x;</string></resources>',
    '<resources><string name="app_name">One</string><string name="app_name">Two</string></resources>',
    '<resources><string name="app_name"><b>Complex</b></string></resources>',
    '<resources><string name="app_name">@string/recursive</string></resources>',
    '<resources',
])
def test_android_bad_or_ambiguous_resources_are_not_identity(bad):
    values = {ROOT+'AndroidManifest.xml': ANDROID, ROOT+'res/values/strings.xml': bad}
    result = catalogue(set(values), values.get)
    assert not facts(result, 'identity', 'app_display_name')


def test_android_missing_local_strings_must_not_read_sibling():
    values = {ROOT+'AndroidManifest.xml': ANDROID,
              'apps/two/src/main/res/values/strings.xml': '<resources><string name="app_name">Wrong</string></resources>'}
    result = catalogue(set(values), values.get)
    assert not facts(result, 'identity', 'app_display_name')


def test_pwa_identity_is_classified_as_identity_not_build_proof():
    values = {'manifest.webmanifest': json.dumps({'name':'Browser App','short_name':'BA','id':'/application','start_url':'/start'})}
    result = catalogue(set(values), values.get)
    assert {x['field'] for x in result['groups']['identity']} >= {'pwa_name','pwa_short_name','pwa_id'}
    assert facts(result,'architecture','pwa_start_url')
    assert not facts(result,'architecture','pwa_name')
    assert result['execution_authorized'] is False


def test_ruby_lockfile_dependencies_are_only_declarations():
    text = 'GEM\n  remote: https://rubygems.org/\n  specs:\n    rack (3.1.0)\n      base64 (>= 0.1)\n    puma (6.4.2)\n\nPLATFORMS\n  ruby\nDEPENDENCIES\n  rack\n'
    values = {'Gemfile': 'source "https://rubygems.org"', 'Gemfile.lock': text}
    result = catalogue(set(values), values.get)
    deps = {x['value'] for x in facts(result,'dependencies','bundler_locked_gem')}
    assert deps == {'rack: 3.1.0','puma: 6.4.2'}
    assert result['execution_authorized'] is False
    assert result['publish_authorized'] is False


def test_ruby_lockfile_bounded_and_unknown_ruby_text_ignored():
    values = {'Gemfile': 'source "https://rubygems.org"', 'Gemfile.lock': 'GEM\n  specs:\n    rack (3.1.0)\n'*30000}
    result = catalogue(set(values), values.get)
    assert not facts(result,'dependencies','bundler_locked_gem')
