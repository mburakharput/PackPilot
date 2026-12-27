"""C/C++ declarative discovery: multi-build-system, safety and ZIP parity."""
import json
from pathlib import Path
from zipfile import ZipFile
from source_intelligence_catalog import catalogue
from source_intelligence import inspect_local_identity, inspect_zip_identity


def scan(mapping):
    return catalogue(mapping, lambda name: mapping[name])


def vals(data, group, field):
    return [x['value'] for x in data['groups'][group] if x['field'] == field]


def test_cmake_qt_wx_target_dependency_test_install():
    d = scan({'CMakeLists.txt': '''project("Media Studio" VERSION 2.4.1 DESCRIPTION "Desktop editor" LANGUAGES CXX)
find_package(Qt6 REQUIRED COMPONENTS Widgets)
find_package(wxWidgets REQUIRED)
add_executable(media_app main.cpp)
add_library(core STATIC core.cpp)
enable_testing()
add_test(NAME smoke COMMAND media_app)
install(TARGETS media_app)
''', 'src/main.cpp': None})
    assert 'Media Studio' in vals(d,'architecture','declared_name')
    assert '2.4.1' in vals(d,'architecture','version')
    assert 'Qt' in vals(d,'architecture','framework')
    assert 'wxWidgets' in vals(d,'architecture','framework')
    assert 'media_app' in vals(d,'build','target_executable')
    assert 'core' in vals(d,'build','target_library')
    assert 'CTest' in vals(d,'quality','test_system')
    assert 'CMake install rules' in vals(d,'installer','configuration')
    assert not d['execution_authorized']


def test_meson_qmake_vcpkg_conan_and_presets():
    d = scan({'client/meson.build': "project('Desktop client', 'cpp')\ndependency('gtk4')\ntest('smoke', runner)",
              'gui/app.pro': 'TARGET = MyQtApp\nQT += widgets network\nVERSION = 1.5.0\nRC_ICONS = assets/app.ico',
              'vcpkg.json': json.dumps({'name':'native-ui','version-string':'3.0','dependencies':['fmt', {'name':'zlib', 'platform':'windows'}]}),
              'conanfile.txt': '[requires]\nopenssl/3.0.0\n[tool_requires]\ncmake/3.29',
              'CMakePresets.json': json.dumps({'configurePresets':[{'name':'dev', 'generator':'Ninja'}]})})
    assert 'Desktop client' in vals(d,'architecture','declared_name')
    assert 'gtk4' in vals(d,'dependencies','meson_dependency')
    assert 'MyQtApp' in vals(d,'architecture','declared_name')
    assert 'widgets' in vals(d,'dependencies','qt_module')
    assert 'assets/app.ico' in vals(d,'visuals','declared_icon')
    assert 'fmt' in vals(d,'dependencies','vcpkg')
    assert 'zlib' in vals(d,'dependencies','vcpkg')
    assert 'openssl/3.0.0' in vals(d,'dependencies','conan_requires')
    assert 'Ninja' in vals(d,'build','generator')


def test_visual_cpp_unconditional_and_conditioned():
    xml='''<Project xmlns="http://schemas.microsoft.com/developer/msbuild/2003">
<PropertyGroup><ProjectName>Native Client</ProjectName><TargetName>native</TargetName><WindowsTargetPlatformVersion>10.0</WindowsTargetPlatformVersion></PropertyGroup>
<PropertyGroup Condition="'$(Configuration)'=='Release'"><ProjectName>Wrong Name</ProjectName><TargetName>wrong</TargetName></PropertyGroup>
</Project>'''
    d=scan({'Native.vcxproj':xml})
    assert 'Native Client' in vals(d,'architecture','declared_name')
    assert 'native' in vals(d,'build','targetname')
    assert 'wrong' not in vals(d,'build','targetname')
    assert '10.0' in vals(d,'dependencies','windows_sdk')


def test_untrusted_scripts_not_evaluated():
    d=scan({'CMakeLists.txt': 'project(${SECRET})\nexecute_process(COMMAND curl secret)\nadd_executable($<TARGET> main.cpp)\nfind_package(${SECRET})',
            'meson.build': "project(get_option('secret'))", 'conanfile.py':'raise RuntimeError("executed")',
            'Bad.vcxproj': '<!DOCTYPE Project [<!ENTITY x SYSTEM "file:///etc/passwd">]><Project>&x;</Project>',
            'Makefile':'$(shell curl secret)'})
    assert not vals(d,'architecture','declared_name')
    assert not vals(d,'build','target_executable')
    assert not any('secret' in str(entry).lower() for items in d['groups'].values() for entry in items)
    assert 'Conan (Python recipe, not executed)' in vals(d,'dependencies','package_manager')
    assert not d['execution_authorized'] and not d['publish_authorized']


def test_local_zip_parity(tmp_path: Path):
    root=tmp_path/'repo'; (root/'gui').mkdir(parents=True)
    (root/'CMakeLists.txt').write_text('project(Sample VERSION 1.2)\nadd_executable(sample main.cpp)', encoding='utf-8')
    (root/'gui'/'app.pro').write_text('TARGET = QtSample\nQT += core gui',encoding='utf-8')
    archive=tmp_path/'source.zip'
    with ZipFile(archive,'w') as out:
        for path in root.rglob('*'):
            if path.is_file(): out.write(path,path.relative_to(root).as_posix())
    a=inspect_local_identity(root)['capabilities']
    b=inspect_zip_identity(archive)['capabilities']
    assert a==b
    assert 'sample' in vals(a,'build','target_executable')


def test_cpp_identity_provenance_not_build_permission(tmp_path: Path):
    root = tmp_path/'native'; root.mkdir()
    (root/'CMakeLists.txt').write_text('project("Friendly Native" VERSION 1.7.2 DESCRIPTION "Qt desktop")', encoding='utf-8')
    result = inspect_local_identity(root)
    assert any(x['field'] == 'name' and x['value'] == 'Friendly Native' and x['rule'] == 'cmake.project'
               for x in result['evidence'])
    assert any(x['field'] == 'version' and x['value'] == '1.7.2' for x in result['evidence'])
    assert result['execution_authorized'] is False
