"""Static ecosystem contract evidence with strictly limited interpretations.

A manifest's presence is a candidate configuration, not proof that a security
scan, dependency resolution or release has succeeded. Does not execute scripts.
"""
from pathlib import PurePosixPath

CONTRACTS = {
    'dotnet': {
        'security.ruleset': ('security', 'analyzer_security_rules', 'dotnet.security.ruleset', 'candidate'),
        'CodeAnalysisRuleSet.ruleset': ('security', 'analyzer_rules', 'dotnet.analyzer.rules', 'candidate'),
        '.config/dotnet-tools.json': ('source', 'tool_manifest', 'dotnet.tools', 'candidate'),
        'changelog.md': ('release', 'change_log', 'dotnet.changelog', 'candidate'),
        'release.yml': ('release', 'release_workflow', 'dotnet.release_workflow', 'candidate'),
        'NuGet.Config': ('source', 'nuget_config', 'nuget.config', 'candidate'),
        'nuget.config': ('source', 'nuget_config', 'nuget.config', 'candidate'),
        'packages.lock.json': ('dependencies', 'lockfile', 'nuget.lockfile', 'candidate'),
    },
    'cpp': {
        '.clang-tidy': ('quality', 'clang_tidy', 'cpp.clang_tidy', 'candidate'),
        '.clang-format': ('rules', 'clang_format', 'cpp.clang_format', 'candidate'),
        'CodeQL.yml': ('security', 'security_config', 'cpp.codeql', 'candidate'),
        'CPackConfig.cmake': ('release', 'cpack_config', 'cpp.cpack', 'candidate'),
        'CPackSourceConfig.cmake': ('release', 'cpack_source_config', 'cpp.cpack_source', 'candidate'),
        'vcpkg-configuration.json': ('source', 'registry_config', 'vcpkg.registries', 'candidate'),
        'vcpkg.json': ('dependencies', 'package_manifest', 'vcpkg.manifest', 'candidate'),
        'conan.lock': ('dependencies', 'lockfile', 'conan.lockfile', 'candidate'),
    },
    'rust': {
        'config.toml': ('source', 'cargo_config_candidate', 'rust.cargo_config', 'candidate'),
        'config': ('source', 'cargo_legacy_config_candidate', 'rust.cargo_legacy_config', 'candidate'),
        'deny.toml': ('security', 'policy_config', 'cargo.deny', 'candidate'),
        'audit.toml': ('security', 'audit_config', 'cargo.audit', 'candidate'),
        'dist-workspace.toml': ('release', 'dist_config', 'cargo.dist', 'candidate'),
    },
    'jvm': {
        'app.icns': ('visuals', 'desktop_icon_candidate', 'jvm.icon_file', 'candidate'),
        'icon.ico': ('visuals', 'desktop_icon_candidate', 'jvm.icon_file', 'candidate'),
        'jpackage.properties': ('release', 'jpackage_config', 'jvm.jpackage', 'candidate'),
        'jib.gradle': ('release', 'jib_config', 'jvm.jib', 'candidate'),
        'verification-metadata.xml': ('security', 'dependency_verification_config', 'gradle.verification', 'candidate'),
        'gradle-wrapper.properties': ('source', 'gradle_distribution', 'gradle.wrapper', 'candidate'),
        'maven-wrapper.properties': ('source', 'maven_distribution', 'maven.wrapper', 'candidate'),
    },
    'flutter': {
        'flutter_launcher_icons.yaml': ('visuals', 'launcher_icons', 'flutter.launcher_icons', 'candidate'),
        'flutter_native_splash.yaml': ('visuals', 'splash_config', 'flutter.splash', 'candidate'),
        'AndroidManifest.xml': ('installer', 'android_package_config', 'flutter.android_package', 'candidate'),
        'appinstaller.msix': ('installer', 'msix_manifest', 'flutter.msix', 'candidate'),
        'key.properties': ('security', 'signing_config_candidate', 'flutter.signing', 'candidate'),
        'pubspec_overrides.yaml': ('source', 'dependency_override_config', 'flutter.overrides', 'candidate'),
        'pubspec.overrides.yaml': ('source', 'dependency_override_config', 'flutter.overrides', 'candidate'),
        'fastlane/Appfile': ('release', 'fastlane_appfile', 'flutter.fastlane', 'candidate'),
        'Fastfile': ('release', 'fastlane_config', 'flutter.fastlane', 'candidate'),
        'analysis_options.yaml': ('quality', 'analysis_config', 'dart.analyzer', 'candidate'),
        'dart_test.yaml': ('quality', 'test_config', 'dart.test', 'candidate'),
        'pubspec.lock': ('dependencies', 'lockfile', 'dart.lockfile', 'candidate'),
        'l10n.yaml': ('structure', 'localization_config', 'flutter.l10n', 'candidate'),
    },
    'mobile': {
        'strings.xml': ('identity', 'android_string_resources', 'mobile.android_strings', 'candidate'),
        'Info.plist': ('identity', 'ios_app_metadata', 'mobile.ios_metadata', 'candidate'),
        'ic_launcher.png': ('visuals', 'android_launcher_icon', 'mobile.launcher', 'candidate'),
        'Contents.json': ('visuals', 'asset_catalog_candidate', 'mobile.assets', 'candidate'),
        'settings.gradle': ('structure', 'gradle_module_layout', 'mobile.gradle_settings', 'candidate'),
        'settings.gradle.kts': ('structure', 'gradle_module_layout', 'mobile.gradle_settings', 'candidate'),
        'Podfile': ('dependencies', 'cocoapods_declaration', 'mobile.podfile', 'candidate'),
        'gradle.lockfile': ('dependencies', 'gradle_lockfile', 'mobile.gradle_lock', 'candidate'),
        'lint.xml': ('quality', 'android_lint_config', 'mobile.lint', 'candidate'),
        'detekt.yml': ('quality', 'kotlin_static_analysis', 'mobile.detekt', 'candidate'),
        'build.gradle': ('installer', 'android_package_build_config', 'mobile.gradle_package', 'candidate'),
        'build.gradle.kts': ('installer', 'android_package_build_config', 'mobile.gradle_package', 'candidate'),
        'network_security_config.xml': ('security', 'android_network_security', 'mobile.network_security', 'candidate'),
        'proguard-rules.pro': ('security', 'android_shrinker_rules', 'mobile.proguard', 'candidate'),
        'gradle-wrapper.properties': ('source', 'gradle_distribution', 'mobile.gradle_wrapper', 'candidate'),
        'ExportOptions.plist': ('release', 'ios_export_options', 'mobile.ios_export', 'candidate'),
        'Fastfile': ('release', 'fastlane_config', 'mobile.fastlane', 'candidate'),
        'gradle.properties': ('rules', 'gradle_project_properties', 'mobile.gradle_properties', 'candidate'),
        'AndroidManifest.xml': ('architecture', 'android_manifest', 'android.manifest', 'candidate'),
        'capacitor.config.json': ('build', 'capacitor_config', 'capacitor.config', 'candidate'),
        'capacitor.config.ts': ('build', 'capacitor_config', 'capacitor.config', 'candidate'),
        'capacitor.config.js': ('build', 'capacitor_config', 'capacitor.config', 'candidate'),
    },
    'web': {
        'package.json': ('dependencies', 'node_package_manifest', 'web.package', 'candidate'),
        'index.html': ('identity', 'web_entry_html', 'web.index', 'candidate'),
        'manifest.json': ('identity', 'web_manifest_candidate', 'web.manifest', 'candidate'),
        'routes.ts': ('structure', 'route_definition', 'web.routes', 'candidate'),
        'routes.js': ('structure', 'route_definition', 'web.routes', 'candidate'),
        'eslint.config.js': ('quality', 'eslint_config', 'web.eslint', 'candidate'),
        'lighthouserc.json': ('quality', 'lighthouse_config', 'web.lighthouse', 'candidate'),
        'vite.config.ts': ('build', 'bundler_config', 'web.vite', 'candidate'),
        'next.config.js': ('build', 'ssr_config', 'web.next', 'candidate'),
        'next.config.mjs': ('build', 'ssr_config', 'web.next', 'candidate'),
        'nginx.conf': ('installer', 'web_server_deploy_config', 'web.nginx', 'candidate'),
        'vercel.json': ('installer', 'hosting_deploy_config', 'web.vercel', 'candidate'),
        'headers': ('security', 'http_headers_candidate', 'web.headers', 'candidate'),
        '_headers': ('security', 'http_headers_candidate', 'web.headers', 'candidate'),
        'robots.txt': ('source', 'crawler_policy', 'web.robots', 'candidate'),
        'sitemap.xml': ('source', 'sitemap_candidate', 'web.sitemap', 'candidate'),
        'netlify.toml': ('release', 'hosting_release_config', 'web.netlify', 'candidate'),
        'wrangler.toml': ('release', 'cloudflare_deploy_config', 'web.wrangler', 'candidate'),
        'tsconfig.json': ('rules', 'ts_compiler_rules', 'web.tsconfig', 'candidate'),
        'manifest.webmanifest': ('visuals', 'web_app_manifest', 'pwa.manifest', 'candidate'),
        'site.webmanifest': ('visuals', 'web_app_manifest', 'pwa.manifest', 'candidate'),
        'service-worker.js': ('architecture', 'service_worker', 'pwa.service_worker', 'candidate'),
        'service-worker.ts': ('architecture', 'service_worker', 'pwa.service_worker', 'candidate'),
        'sw.js': ('architecture', 'service_worker', 'pwa.service_worker', 'candidate'),
        'sw.ts': ('architecture', 'service_worker', 'pwa.service_worker', 'candidate'),
    },
    'extensions': {
        'package.json': ('dependencies', 'extension_tooling_manifest', 'extension.package', 'candidate'),
        'background.js': ('structure', 'background_entry_candidate', 'extension.background', 'candidate'),
        'background.ts': ('structure', 'background_entry_candidate', 'extension.background', 'candidate'),
        'vitest.config.ts': ('quality', 'test_config', 'extension.vitest', 'candidate'),
        'playwright.config.ts': ('quality', 'browser_test_config', 'extension.playwright', 'candidate'),
        'web-ext.config.js': ('source', 'webext_config', 'extension.webext_source', 'candidate'),
        'web-ext.config.mjs': ('source', 'webext_config', 'extension.webext_source', 'candidate'),
        'web-ext.config.cjs': ('source', 'webext_config', 'extension.webext_source', 'candidate'),
        'updates.xml': ('installer', 'extension_update_manifest', 'extension.updates', 'candidate'),
        'web-ext.config.js': ('build', 'webext_config', 'extension.webext', 'candidate'),
        'web-ext.config.mjs': ('build', 'webext_config', 'extension.webext', 'candidate'),
        'manifest.chrome.json': ('architecture', 'browser_manifest', 'extension.manifest', 'candidate'),
        'manifest.firefox.json': ('architecture', 'browser_manifest', 'extension.manifest', 'candidate'),
    },
    'other': {
        'composer.json': ('identity', 'php_package_identity_candidate', 'other.composer_identity', 'candidate'),
        'mix.exs': ('identity', 'elixir_app_identity_candidate', 'other.mix_identity', 'candidate'),
        'logo.png': ('visuals', 'generic_logo_candidate', 'other.logo', 'candidate'),
        'icon.ico': ('visuals', 'generic_icon_candidate', 'other.icon', 'candidate'),
        'config.ru': ('architecture', 'ruby_rack_entry', 'other.rack', 'candidate'),
        'artisan': ('architecture', 'laravel_entry', 'other.laravel', 'candidate'),
        'lib': ('structure', 'generic_lib_directory', 'other.lib', 'candidate'),
        'Gemfile.lock': ('structure', 'ruby_lock_manifest', 'other.gemfile_lock', 'candidate'),
        '.rubocop.yml': ('quality', 'ruby_lint_config', 'other.rubocop', 'candidate'),
        'phpunit.xml': ('quality', 'php_test_config', 'other.phpunit', 'candidate'),
        'phpunit.xml.dist': ('quality', 'php_test_config', 'other.phpunit', 'candidate'),
        'Dockerfile': ('installer', 'container_recipe_candidate', 'other.dockerfile', 'candidate'),
        'Procfile': ('installer', 'process_config_candidate', 'other.procfile', 'candidate'),
        'security-checker.yml': ('security', 'security_policy_config', 'other.security_checker', 'candidate'),
        'bundler-audit.yml': ('security', 'bundler_audit_config', 'other.bundler_audit', 'candidate'),
        '.bundle/config': ('source', 'bundler_source_config', 'other.bundle_source', 'candidate'),
        'auth.json': ('source', 'composer_auth_config', 'other.composer_auth', 'candidate'),
        '.ruby-version': ('rules', 'ruby_version_pin', 'other.ruby_version', 'candidate'),
        '.tool-versions': ('rules', 'tool_version_pin', 'other.tool_versions', 'candidate'),
        'CHANGELOG.md': ('release', 'changelog_candidate', 'other.changelog', 'candidate'),
        'composer.json': ('dependencies', 'php_manifest', 'php.composer', 'candidate'),
        'Gemfile': ('dependencies', 'ruby_manifest', 'ruby.bundler', 'candidate'),
        'mix.exs': ('build', 'elixir_build', 'elixir.mix', 'candidate'),
        'build.zig': ('build', 'zig_build', 'zig.build', 'candidate'),
    },
    'apple': {
        'project.yml': ('structure', 'xcodegen_project_config', 'apple.xcodegen', 'candidate'),
        'ExportOptions.plist': ('installer', 'export_signing_options', 'apple.export_options_install', 'candidate'),
        'Podfile': ('source', 'cocoapods_source_manifest', 'apple.podfile', 'candidate'),
        'Podfile.lock': ('dependencies', 'cocoapods_lockfile', 'apple.pods.lock', 'candidate'),
        'Package.resolved': ('dependencies', 'swift_package_lockfile', 'apple.swiftpm.lock', 'candidate'),
        'ExportOptions.plist': ('release', 'export_options', 'apple.export_options', 'candidate'),
    },
    'games': {
        'scene.tscn': ('structure', 'godot_scene_candidate', 'games.scene', 'candidate'),
        'DefaultEngine.ini': ('installer', 'unreal_packaging_candidate', 'games.unreal_packaging', 'candidate'),
        'packages-lock.json': ('source', 'unity_package_lock', 'games.unity_lock', 'candidate'),
        'export_presets.cfg': ('release', 'godot_export_config', 'godot.export', 'candidate'),
        'ProjectVersion.txt': ('source', 'unity_version_file', 'unity.version', 'candidate'),
    },
    'go': {
        'osv-scanner.toml': ('security', 'osv_scanner_config', 'go.osv_scanner', 'candidate'),
        'govulncheck.json': ('security', 'vulnerability_report_candidate', 'go.govulncheck', 'candidate'),
        'go.work': ('source', 'workspace_manifest', 'go.workspace', 'candidate'),
        'modules.txt': ('source', 'vendor_modules_manifest', 'go.vendor', 'candidate'),
        'go.sum': ('dependencies', 'module_checksum_manifest', 'go.sum', 'candidate'),
        '.goreleaser.yaml': ('release', 'release_config', 'goreleaser.config', 'candidate'),
        '.goreleaser.yml': ('release', 'release_config', 'goreleaser.config', 'candidate'),
        '.goreleaser.json': ('release', 'release_config', 'goreleaser.config', 'candidate'),
    },
}


def inspect_family_contracts(files, active, add):
    """Use inventory filenames only; no network or source-code execution."""
    if len(files) > 20000:
        return
    counts = {}
    for name in sorted(files):
        base = PurePosixPath(name).name
        lower = base.casefold()
        for family in sorted(active.intersection(CONTRACTS)):
            rule = next((value for key, value in CONTRACTS[family].items()
                         if key.casefold() == lower or '/' in key and (name.casefold() == key.casefold() or name.casefold().endswith('/' + key.casefold()))), None)
            if rule is None or counts.get(family, 0) >= 100:
                continue
            group, field, tag, confidence = rule
            add(group, field, name, name, tag, confidence)
            if family == 'apple' and base.casefold() == 'exportoptions.plist':
                add('installer', 'export_signing_options', name, name,
                    'apple.export_options_install', 'candidate')
            if family == 'games' and base.casefold() == 'export_presets.cfg':
                add('installer', 'godot_export_candidate', name, name,
                    'games.export_preset', 'candidate')
            counts[family] = counts.get(family, 0) + 1
