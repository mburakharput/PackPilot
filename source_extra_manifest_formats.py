"""Explicit non-executable formats for cross-family metadata adapters."""
from pathlib import PurePosixPath

JSON_NAMES = {'composer.json', 'capacitor.config.json', 'manifest.webmanifest', 'site.webmanifest',
              'dotnet-tools.json', 'vcpkg-configuration.json', 'Package.resolved',
              'govulncheck.json', 'packages-lock.json', 'jest.config.json', '.eslintrc.json'}
TOML_NAMES = {'dist-workspace.toml', 'netlify.toml', 'wrangler.toml', 'osv-scanner.toml'}
TEXT_NAMES = {'Gemfile', 'Gemfile.lock', '.ruby-version', '.tool-versions', 'mix.exs', 'build.zig.zon',
              'NuGet.Config', 'nuget.config',
              'phpunit.xml', 'phpunit.xml.dist', 'AndroidManifest.xml', 'strings.xml', 'lint.xml',
              'network_security_config.xml', 'ExportOptions.plist', 'Podfile.lock',
              '.clang-tidy', '.clang-format', 'CPackConfig.cmake', 'CPackSourceConfig.cmake',
              'jpackage.properties', 'maven-wrapper.properties', 'verification-metadata.xml',
              'flutter_launcher_icons.yaml', 'flutter_native_splash.yaml', 'pubspec_overrides.yaml',
              'pubspec.overrides.yaml', 'l10n.yaml', '.rubocop.yml', 'package.yaml'}
TEXT_SUFFIXES = ('.gemspec', '.ruleset', '.dproj', '.lpi', '.cabal', '.rockspec', '.appinstaller', '.entitlements')


def extra_format(path):
    base = PurePosixPath(path).name
    if base in TOML_NAMES:
        return 'toml'
    if base in JSON_NAMES:
        return 'json'
    if base in TEXT_NAMES or base.endswith(TEXT_SUFFIXES):
        return 'text'
    return None
