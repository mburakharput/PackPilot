"""Bounded .NET/MSBuild evidence extraction; never evaluate MSBuild expressions.

Only literal XML values are facts. Conditions, imports and property substitutions
are left unevaluated; project declarations never authorize execution/publishing.
"""
from __future__ import annotations

from pathlib import PurePosixPath
import re
import xml.etree.ElementTree as ET

MAX_PROJECTS = 100
MAX_XML = 128 * 1024
MAX_REFERENCES = 100
PROJECT_SUFFIXES = ('.csproj', '.fsproj', '.vbproj', '.vcxproj')
EXTRA_XML = {'Directory.Build.props', 'Directory.Build.targets', 'Directory.Packages.props',
             'NuGet.Config', 'nuget.config', 'global.json', 'packages.config',
             'AppxManifest.xml', 'Package.appxmanifest', 'app.manifest'}
FRAMEWORK_MARKERS = {
    'Microsoft.NET.Sdk.Web': 'ASP.NET Core',
    'Microsoft.NET.Sdk.BlazorWebAssembly': 'Blazor WebAssembly',
    'Microsoft.NET.Sdk.Razor': 'Razor',
    'Microsoft.NET.Sdk.Worker': 'Worker Service',
    'Avalonia': 'Avalonia',
    'Avalonia.Desktop': 'Avalonia',
    'Microsoft.Maui.Controls': '.NET MAUI',
    'Microsoft.AspNetCore.Components.WebAssembly': 'Blazor WebAssembly',
    'Microsoft.AspNetCore.Components': 'Blazor',
    'Microsoft.WindowsAppSDK': 'Windows App SDK',
    'Microsoft.NET.Test.Sdk': '.NET Test SDK',
    'xunit': 'xUnit', 'NUnit': 'NUnit', 'MSTest.TestFramework': 'MSTest',
    'coverlet.collector': 'Coverlet', 'Verify.Xunit': 'Verify',
}
TEST_PACKAGES = {'xunit', 'xunit.runner.visualstudio', 'nunit', 'nunit3testadapter',
                 'mstest.testframework', 'mstest.testadapter', 'microsoft.net.test.sdk',
                 'coverlet.collector', 'fluentassertions', 'verify.xunit'}


def _tag(name):
    return str(name).split('}', 1)[-1]


def _literal(value):
    if not isinstance(value, str):
        return None
    value = value.strip()
    if not value or len(value) > 256 or '$(' in value or '%(' in value or '@(' in value or '${' in value:
        return None
    return value


def _xml(value):
    if not isinstance(value, str) or len(value) > MAX_XML:
        return None
    if re.search(r'<!\s*(?:DOCTYPE|ENTITY)\b', value, re.I):
        return None
    try:
        return ET.fromstring(value)
    except (ET.ParseError, ValueError, RecursionError):
        return None


def _project_family(path):
    low = path.lower()
    if low.endswith('.fsproj'):
        return 'F#'
    if low.endswith('.vbproj'):
        return 'VB.NET'
    if low.endswith('.vcxproj'):
        return 'C++ / MSBuild'
    return 'C#'


def _safe_reference(base, value, files):
    if not isinstance(value, str) or not value or '$(' in value or '\\' in value and value.startswith('\\\\') or ':' in value or '\x00' in value:
        return None
    value = value.replace('\\', '/')
    parts = PurePosixPath(value)
    if parts.is_absolute() or '..' in parts.parts:
        return None
    target = str(PurePosixPath(base, value)) if base else value
    return target if target in files else None


def inspect_dotnet(files, get, add):
    """Append sourced facts to the existing 12-group catalog."""
    candidates = sorted(p for p in files if p.lower().endswith(PROJECT_SUFFIXES)
                        or PurePosixPath(p).name in EXTRA_XML)[:MAX_PROJECTS]
    for path in candidates:
        name = PurePosixPath(path).name
        low = path.lower()
        if name == 'global.json':
            doc = get(path)
            if isinstance(doc, dict):
                sdk = doc.get('sdk')
                if isinstance(sdk, dict):
                    version = _literal(sdk.get('version'))
                    if version:
                        add('dependencies', 'dotnet_sdk', version, path, 'global-json.sdk', 'declared')
                    roll = _literal(sdk.get('rollForward'))
                    if roll:
                        add('dependencies', 'sdk_roll_forward', roll, path, 'global-json.rollForward', 'declared')
            continue
        root = _xml(get(path))
        if root is None:
            continue
        base = str(PurePosixPath(path).parent)
        if base == '.':
            base = ''
        is_project = low.endswith(PROJECT_SUFFIXES)
        if is_project:
            add('architecture', 'technology', '.NET' if not low.endswith('.vcxproj') else 'C / C++',
                path, 'msbuild-project', 'declared')
            add('architecture', 'language', _project_family(path), path, 'project-extension', 'declared')
            add('structure', 'project', path, path, 'msbuild-project', 'declared')
            sdk = root.attrib.get('Sdk')
            if isinstance(sdk, str):
                for part in sdk.split(';')[:10]:
                    sdk_name = part.split('/', 1)[0].strip()
                    if sdk_name:
                        add('build', 'sdk', sdk_name, path, 'project-sdk', 'declared')
                        if sdk_name in FRAMEWORK_MARKERS:
                            add('architecture', 'framework', FRAMEWORK_MARKERS[sdk_name], path, 'project-sdk', 'declared')
        parents = {child: parent for parent in root.iter() for child in parent}
        def conditional(node):
            while node is not None:
                if 'Condition' in node.attrib:
                    return True
                node = parents.get(node)
            return False
        for node in root.iter():
            tag = _tag(node.tag)
            # Conditional declarations are candidates, not unconditional facts.
            if tag in ('PropertyGroup', 'ItemGroup'):
                continue
            if tag in ('TargetFramework', 'TargetFrameworks', 'TargetFrameworkVersion', 'RuntimeIdentifier',
                       'RuntimeIdentifiers', 'LangVersion', 'PlatformTarget', 'OutputType', 'OutputPath',
                       'AssemblyName', 'Product', 'Title', 'Version', 'VersionPrefix', 'Company',
                       'Authors', 'Description', 'PackageId', 'PackageLicenseExpression', 'PackageProjectUrl',
                       'ApplicationId', 'ApplicationIcon', 'ApplicationManifest', 'PackageIcon', 'StartupObject',
                       'UseWPF', 'UseWindowsForms', 'UseMaui', 'IsTestProject', 'IsPackable', 'SelfContained',
                       'PublishSingleFile', 'PublishTrimmed', 'PublishAot', 'WindowsPackageType',
                       'GenerateAppxPackageOnBuild', 'EnableWindowsTargeting'):
                if conditional(node):
                    continue
                value = _literal(node.text)
                if value is None:
                    continue
                if tag in ('UseWPF', 'UseWindowsForms', 'UseMaui') and value.lower() == 'true':
                    framework = {'UseWPF':'WPF', 'UseWindowsForms':'WinForms', 'UseMaui':'.NET MAUI'}[tag]
                    add('architecture', 'framework', framework, path, 'msbuild.' + tag, 'declared')
                    add('architecture', 'target', 'desktop' if tag != 'UseMaui' else 'cross-platform',
                        path, 'msbuild.' + tag, 'declared')
                elif tag == 'StartupObject':
                    if re.fullmatch(r'[A-Za-z_][A-Za-z0-9_.]{0,240}', value):
                        add('build', 'entry_class', value, path, 'msbuild.StartupObject', 'declared')
                elif tag == 'IsTestProject' and value.lower() == 'true':
                    add('quality', 'project_type', 'test', path, 'msbuild.IsTestProject', 'declared')
                elif tag in ('TargetFramework', 'TargetFrameworks', 'TargetFrameworkVersion'):
                    for item in value.split(';')[:12]:
                        if item.strip():
                            add('architecture', 'target_framework', item.strip(), path, 'msbuild.' + tag, 'declared')
                elif tag in ('ApplicationIcon', 'PackageIcon'):
                    dest = _safe_reference(base, value, files)
                    if dest and dest.lower().endswith(('.ico', '.png', '.svg', '.icns')):
                        add('visuals', 'desktop_icon', dest, path, 'msbuild.' + tag, 'declared')
                elif tag in ('ApplicationManifest',):
                    dest = _safe_reference(base, value, files)
                    if dest:
                        add('structure', 'application_manifest', dest, path, 'msbuild.ApplicationManifest', 'declared')
                elif tag in ('AssemblyName', 'Product', 'Title', 'Version', 'VersionPrefix', 'Company',
                             'Authors', 'Description', 'PackageId', 'PackageLicenseExpression',
                             'PackageProjectUrl', 'ApplicationId'):
                    add('architecture', 'declared_' + tag.lower(), value, path, 'msbuild.' + tag, 'declared')
                else:
                    add('build', 'property_' + tag.lower(), value, path, 'msbuild.' + tag, 'declared')
            elif tag in ('PackageReference', 'PackageVersion', 'ProjectReference', 'FrameworkReference',
                         'Reference', 'Analyzer'):
                if conditional(node):
                    continue
                name_ref = _literal(node.attrib.get('Include') or node.attrib.get('Update'))
                version = _literal(node.attrib.get('Version'))
                if not version:
                    version = next((_literal(child.text) for child in node if _tag(child.tag) == 'Version'), None)
                if not name_ref:
                    continue
                if tag == 'ProjectReference':
                    target = _safe_reference(base, name_ref, files)
                    if target:
                        add('structure', 'project_reference', target, path, 'msbuild.ProjectReference', 'declared')
                    continue
                key = {'PackageReference':'nuget_package', 'PackageVersion':'central_nuget_package',
                       'FrameworkReference':'framework_reference', 'Reference':'assembly_reference',
                       'Analyzer':'analyzer'}[tag]
                add('dependencies', key, name_ref + ('@' + version if version else ''), path,
                    'msbuild.' + tag, 'declared')
                if name_ref in FRAMEWORK_MARKERS:
                    framework = FRAMEWORK_MARKERS[name_ref]
                    group = 'quality' if name_ref.lower() in TEST_PACKAGES else 'architecture'
                    add(group, 'tool' if group == 'quality' else 'framework', framework, path,
                        'msbuild.PackageReference', 'declared')
                if name_ref.lower() in TEST_PACKAGES:
                    add('quality', 'tool', name_ref, path, 'nuget-test-package', 'declared')
            elif tag == 'Import':
                imported = _literal(node.attrib.get('Project'))
                if imported:
                    # Import is recorded, never recursively loaded or evaluated.
                    add('structure', 'msbuild_import_candidate', imported, path, 'msbuild.Import', 'candidate')
            elif tag == 'Target':
                target_name = _literal(node.attrib.get('Name'))
                if target_name:
                    add('build', 'target_declared', target_name, path, 'msbuild.Target', 'candidate')
        if name in ('Directory.Packages.props',):
            add('dependencies', 'central_package_management', 'NuGet', path,
                'central-package-management', 'declared')
        if low.endswith('.appxmanifest'):
            add('installer', 'system', 'MSIX / AppX', path, 'appxmanifest', 'declared')
            for elem in root.iter():
                if _tag(elem.tag) == 'Identity':
                    for field in ('Name', 'Publisher', 'Version'):
                        value = _literal(elem.attrib.get(field))
                        if value:
                            add('installer', 'identity_' + field.lower(), value, path,
                                'appxmanifest.Identity', 'declared')
    for path in sorted(files):
        name = PurePosixPath(path).name.lower()
        if name.endswith(('.sln', '.slnx')):
            add('structure', 'solution', path, path, 'dotnet-solution', 'candidate')
        if name in ('nuget.config', 'packages.lock.json', 'project.assets.json'):
            add('dependencies', 'dependency_manifest', path, path, 'nuget-manifest', 'candidate')
        if name in ('appsettings.json', 'appsettings.production.json', 'secrets.json'):
            # Never inspect values in config/secrets files.
            add('structure', 'configuration_file', path, path, 'config-filename', 'candidate')
        if name in ('azure-pipelines.yml', 'azure-pipelines.yaml'):
            add('structure', 'ci_workflow', path, path, 'azure-pipelines', 'candidate')
