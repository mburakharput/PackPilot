"""Read-only .NET family evidence with 12-group catalogue and local/ZIP parity."""
import json
from pathlib import Path
from zipfile import ZipFile
from source_intelligence_catalog import catalogue
from source_intelligence import inspect_local_identity, inspect_zip_identity


def scan(d):
    return catalogue(d, lambda p: d[p])


def vals(report, group, field):
    return [x['value'] for x in report['groups'][group] if x['field'] == field]


def test_sdk_wpf_identity_nuget_test_and_icon():
    d = {'src/Desktop/Desktop.csproj': '''<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup>
        <TargetFramework>net8.0-windows</TargetFramework><UseWPF>true</UseWPF>
        <Product>Lovely App</Product><Version>1.2.3</Version><Company>Publisher</Company>
        <ApplicationIcon>Assets\\desktop.ico</ApplicationIcon><PublishSingleFile>true</PublishSingleFile>
        </PropertyGroup><ItemGroup><PackageReference Include="Avalonia" Version="11.0"/>
        <ProjectReference Include="..\\Other\\Other.csproj" />
        </ItemGroup></Project>''',
        'src/Desktop/Assets/desktop.ico': None,
        'src/Other/Other.csproj': '<Project Sdk="Microsoft.NET.Sdk"/>',
        'tests/Desktop.Tests/Desktop.Tests.csproj': '''<Project Sdk="Microsoft.NET.Sdk">
          <PropertyGroup><IsTestProject>true</IsTestProject></PropertyGroup>
          <ItemGroup><PackageReference Include="xunit" Version="2.6"/></ItemGroup></Project>'''}
    r = scan(d)
    assert 'WPF' in vals(r, 'architecture', 'framework')
    assert 'Avalonia' in vals(r, 'architecture', 'framework')
    assert 'src/Desktop/Assets/desktop.ico' in vals(r, 'visuals', 'desktop_icon')
    assert 'Lovely App' in vals(r, 'architecture', 'declared_product')
    assert 'net8.0-windows' in vals(r, 'architecture', 'target_framework')
    assert 'xunit@2.6' in vals(r, 'dependencies', 'nuget_package')
    assert 'src/Other/Other.csproj' not in vals(r, 'structure', 'project_reference')  # parent traversal denied
    assert 'test' in vals(r, 'quality', 'project_type')
    assert r['execution_authorized'] is False


def test_maui_blazor_central_packages_and_global_json():
    r = scan({
        'global.json': {'sdk': {'version': '9.0.100', 'rollForward': 'latestPatch'}},
        'Directory.Packages.props': '<Project><ItemGroup><PackageVersion Include="Microsoft.Maui.Controls" Version="9.0.0"/></ItemGroup></Project>',
        'app/App.csproj': '<Project Sdk="Microsoft.NET.Sdk.Web"><PropertyGroup><UseMaui>true</UseMaui><TargetFrameworks>net9.0-android;net9.0-ios</TargetFrameworks></PropertyGroup></Project>'})
    assert '9.0.100' in vals(r, 'dependencies', 'dotnet_sdk')
    assert 'Microsoft.Maui.Controls@9.0.0' in vals(r, 'dependencies', 'central_nuget_package')
    assert '.NET MAUI' in vals(r, 'architecture', 'framework')
    assert 'ASP.NET Core' in vals(r, 'architecture', 'framework')
    assert 'net9.0-android' in vals(r, 'architecture', 'target_framework')


def test_untrusted_xml_is_not_evaluated():
    malicious = '''<!DOCTYPE foo [ <!ENTITY xxe SYSTEM "file:///etc/passwd"> ]><Project><Product>&xxe;</Product></Project>'''
    bad = scan({'App.csproj': malicious, 'Other.csproj': '''<Project><PropertyGroup><Product>$(Malicious)</Product>
      <ApplicationIcon>../outside.ico</ApplicationIcon></PropertyGroup>
      <Target Name="BeforeBuild"><Exec Command="curl example.org" /></Target></Project>''',
      'outside.ico': None})
    assert not vals(bad, 'architecture', 'declared_product')
    assert not vals(bad, 'visuals', 'desktop_icon')
    assert not any('curl' in str(x) or '/etc/passwd' in str(x)
                   for group in bad['groups'].values() for x in group)
    assert 'BeforeBuild' in vals(bad, 'build', 'target_declared')


def test_fsharp_vb_msix_and_solution():
    d = {'apps/F/Library.fsproj': '<Project Sdk="Microsoft.NET.Sdk"/>',
         'apps/V/App.vbproj': '<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><UseWindowsForms>true</UseWindowsForms></PropertyGroup></Project>',
         'App.slnx': '',
         'apps/V/Package.appxmanifest': '<Package><Identity Name="Example" Publisher="CN=Example" Version="1.0.0.0"/></Package>'}
    r = scan(d)
    assert 'F#' in vals(r,'architecture','language')
    assert 'VB.NET' in vals(r,'architecture','language')
    assert 'WinForms' in vals(r,'architecture','framework')
    assert 'MSIX / AppX' in vals(r,'installer','system')
    assert 'CN=Example' in vals(r,'installer','identity_publisher')
    assert vals(r,'structure','solution') == ['App.slnx']


def test_local_zip_parity_dotnet(tmp_path: Path):
    root = tmp_path/'src'; (root/'apps'/'Desktop'/'Assets').mkdir(parents=True)
    (root/'apps'/'Desktop'/'Desktop.csproj').write_text('''<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup>
    <Product>Desktop Product</Product><Version>3.2.1</Version><UseWPF>true</UseWPF>
    <ApplicationIcon>Assets\\app.ico</ApplicationIcon></PropertyGroup></Project>''')
    (root/'apps'/'Desktop'/'Assets'/'app.ico').write_bytes(b'ico')
    (root/'global.json').write_text(json.dumps({'sdk': {'version':'8.0.100'}}))
    archive = tmp_path/'source.zip'
    with ZipFile(archive,'w') as z:
        for p in root.rglob('*'):
            if p.is_file(): z.write(p, p.relative_to(root).as_posix())
    l = inspect_local_identity(root)
    z = inspect_zip_identity(archive)
    assert l['capabilities'] == z['capabilities']
    assert 'apps/Desktop/Assets/app.ico' in vals(l['capabilities'],'visuals','desktop_icon')


def test_dotnet_identity_evidence_has_source(tmp_path: Path):
    root = tmp_path/'project'; root.mkdir()
    (root/'Gui.csproj').write_text('''<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup>
      <Product>My GUI</Product><Version>4.5.6</Version><Company>Sample Company</Company>
      </PropertyGroup></Project>''')
    data = inspect_local_identity(root)
    assert data['identity'].get('name') == 'My GUI'
    assert data['identity'].get('version') == '4.5.6'
    assert any(e['field'] == 'name' and e['value'] == 'My GUI' and e['source'] == 'Gui.csproj'
               for e in data['evidence'])


def test_conditional_msbuild_declarations_not_unconditional_facts():
    r = scan({'App.csproj': '''<Project Sdk="Microsoft.NET.Sdk">
      <PropertyGroup Condition="'$(Configuration)' == 'Release'">
        <Product>Release-Only</Product><UseWPF>true</UseWPF></PropertyGroup>
      <ItemGroup Condition="'$(Configuration)' == 'Debug'">
        <PackageReference Include="Uncertain.Dependency" Version="1"/></ItemGroup>
      <PropertyGroup><Product>Normal Name</Product></PropertyGroup></Project>'''})
    assert vals(r, 'architecture', 'declared_product') == ['Normal Name']
    assert 'WPF' not in vals(r, 'architecture', 'framework')
    assert not vals(r, 'dependencies', 'nuget_package')
