"""Bounded, non-executing JVM/Java/Kotlin evidence reader.

Reads literal Maven POM declarations and simple Gradle declarations only. Does
not resolve Maven parents, XML entities, Gradle plugins, substitutions, or run
project scripts. Findings are observations, never a build authorization.
"""
from __future__ import annotations

from pathlib import PurePosixPath
import re
import xml.etree.ElementTree as ET

MAX_PROJECTS = 120
MAX_TEXT = 128 * 1024
MAX_DEPENDENCIES = 80
MAVEN_FILES = {'pom.xml'}
GRADLE_FILES = {'build.gradle', 'build.gradle.kts', 'settings.gradle',
                'settings.gradle.kts', 'gradle.properties', 'libs.versions.toml',
                'gradle-wrapper.properties'}
VALID_LITERAL = re.compile(r'^[^\r\n\x00$`{}<>]{1,256}$')
COORD = re.compile(r'^[A-Za-z0-9_.-]{1,120}$')


def _literal(value):
    if not isinstance(value, str):
        return None
    value = value.strip()
    if not VALID_LITERAL.fullmatch(value) or '$' in value or 'project(' in value:
        return None
    return value


def _xml(text):
    if not isinstance(text, str) or len(text) > MAX_TEXT:
        return None
    if re.search(r'<!\s*(?:DOCTYPE|ENTITY)\b', text, re.I):
        return None
    try:
        return ET.fromstring(text)
    except (ValueError, ET.ParseError, RecursionError):
        return None


def _tag(element):
    return element.tag.split('}', 1)[-1] if isinstance(element.tag, str) else ''


def _child(parent, tag):
    return next((x for x in parent if _tag(x) == tag), None) if parent is not None else None


def _text(parent, tag):
    item = _child(parent, tag)
    return _literal(item.text) if item is not None else None


def _maven(path, doc, add):
    root = _xml(doc)
    if root is None or _tag(root) != 'project':
        return
    add('architecture', 'technology', 'Java / JVM', path, 'maven.project', 'declared')
    add('build', 'system', 'Maven', path, 'maven.project', 'declared')
    add('structure', 'project_manifest', path, path, 'maven.project', 'declared')
    for tag, field in [('name','declared_name'), ('artifactId','artifact_id'),
                       ('groupId','group_id'), ('version','version'),
                       ('description','description'), ('url','homepage'),
                       ('packaging','packaging')]:
        val = _text(root, tag)
        if val:
            add('architecture', field, val, path, 'maven.' + tag, 'declared')
    for tag in ('modules',):
        section = _child(root, tag)
        if section is not None:
            for node in list(section)[:MAX_DEPENDENCIES]:
                module = _literal(node.text)
                if _tag(node) == 'module' and module and '..' not in PurePosixPath(module).parts and not module.startswith('/'):
                    add('structure', 'module', module, path, 'maven.modules', 'declared')
    props = _child(root, 'properties')
    if props is not None:
        for node in list(props)[:MAX_DEPENDENCIES]:
            key = _tag(node)
            value = _literal(node.text)
            if value and key in ('maven.compiler.release', 'maven.compiler.source',
                                 'maven.compiler.target', 'java.version', 'kotlin.version'):
                add('dependencies', 'toolchain_' + key, value, path, 'maven.properties', 'declared')
    dependencies = _child(root, 'dependencies')
    if dependencies is not None:
        for entry in list(dependencies)[:MAX_DEPENDENCIES]:
            if _tag(entry) != 'dependency':
                continue
            group, artifact = _text(entry, 'groupId'), _text(entry, 'artifactId')
            if not group or not artifact or not COORD.fullmatch(group) or not COORD.fullmatch(artifact):
                continue
            value = group + ':' + artifact
            version = _text(entry, 'version')
            if version:
                value += ':' + version
            add('dependencies', 'maven', value, path, 'maven.dependency', 'declared')
            _framework(group, artifact, path, 'maven.dependency', add)
    build = _child(root, 'build')
    plugins = _child(build, 'plugins')
    if plugins is not None:
        for entry in list(plugins)[:MAX_DEPENDENCIES]:
            artifact = _text(entry, 'artifactId')
            if _tag(entry) == 'plugin' and artifact and COORD.fullmatch(artifact):
                add('build', 'plugin', artifact, path, 'maven.plugin', 'declared')
                if artifact in ('maven-surefire-plugin', 'maven-failsafe-plugin'):
                    add('quality', 'test_system', artifact, path, 'maven.plugin', 'declared')
                if artifact == 'javafx-maven-plugin':
                    add('architecture', 'framework', 'JavaFX', path, 'maven.plugin', 'declared')
                if artifact in ('jpackage-maven-plugin', 'javapackager'):
                    add('installer', 'system', 'jpackage', path, 'maven.plugin', 'declared')
                configuration = _child(entry, 'configuration')
                if configuration is not None:
                    for item in configuration.iter():
                        if _tag(item) == 'mainClass' and isinstance(item.text, str):
                            main = item.text.strip()
                            if re.fullmatch(r'[A-Za-z_][A-Za-z0-9_.$]{0,240}', main) and '${' not in main:
                                add('build', 'entry_class', main, path, 'maven.plugin.mainClass', 'declared')
    profiles = _child(root, 'profiles')
    for node in list(profiles)[:MAX_DEPENDENCIES] if profiles is not None else []:
        if _tag(node) == 'profile':
            name = _text(node, 'id')
            if name:
                add('build', 'conditional_profile', name, path, 'maven.profile', 'candidate')


def _framework(group, artifact, path, rule, add):
    key = (group + ':' + artifact).lower()
    markers = [
        ('org.springframework.boot:', 'Spring Boot'),
        ('org.openjfx:', 'JavaFX'),
        ('org.jetbrains.compose:', 'Compose Multiplatform'),
        ('org.jetbrains.kotlin:', 'Kotlin'),
        ('org.junit:', 'JUnit'),
        ('org.junit.', 'JUnit'),
        ('junit:junit', 'JUnit'),
        ('org.testng:', 'TestNG'),
        ('org.mockito:', 'Mockito'),
        ('com.android.tools.build:', 'Android Gradle Plugin'),
    ]
    for prefix, label in markers:
        if key.startswith(prefix):
            group_name = 'quality' if label in ('JUnit', 'TestNG', 'Mockito') else 'architecture'
            add(group_name, 'test_system' if group_name == 'quality' else 'framework',
                label, path, rule, 'declared')


def _gradle(path, doc, add):
    if not isinstance(doc, str) or len(doc) > MAX_TEXT:
        return
    add('build', 'system', 'Gradle', path, 'gradle.build-script', 'declared')
    add('architecture', 'technology', 'Java / JVM', path, 'gradle.build-script', 'detected')
    # Strip line comments; only look for direct quoted literals, never invoke Groovy/Kotlin.
    lines = [line.split('//', 1)[0] for line in doc.splitlines()[:2500]]
    direct = '\n'.join(lines)
    for key, field in (('group', 'group_id'), ('version', 'version'), ('archivesBaseName', 'artifact_id')):
        pat = rf'(?m)^\s*(?:{key}\s*=\s*|{key}\s+)([\'\"])([^\'\"\r\n]+)\1\s*$'
        for match in list(re.finditer(pat, direct))[:5]:
            value = _literal(match.group(2))
            if value:
                add('architecture', field, value, path, 'gradle.literal-' + key, 'declared')
    for match in list(re.finditer(r'(?m)^\s*(?:id\s*\(?\s*|id\s*=\s*)([\'\"])([\w.-]+)\1', direct))[:MAX_DEPENDENCIES]:
        plugin = match.group(2)
        add('build', 'plugin', plugin, path, 'gradle.plugin-id', 'declared')
        for marker, label in (('org.jetbrains.kotlin', 'Kotlin'), ('org.jetbrains.compose', 'Compose Multiplatform'),
                              ('org.springframework.boot', 'Spring Boot'), ('org.openjfx.javafxplugin', 'JavaFX'),
                              ('com.android.', 'Android'), ('application', 'Java application')):
            if plugin.startswith(marker):
                add('architecture', 'framework', label, path, 'gradle.plugin-id', 'declared')
    # Basic literal coordinate syntax only; version catalogs and interpolations remain unresolved.
    for match in list(re.finditer(r'(?m)^\s*(implementation|api|runtimeOnly|compileOnly|testImplementation|testRuntimeOnly|kapt|ksp)\s*(?:\(\s*)?([\'\"])([A-Za-z0-9_.-]+):([A-Za-z0-9_.-]+)(?::([A-Za-z0-9_.+\-]+))?\2', direct))[:MAX_DEPENDENCIES]:
        scope, group, artifact, version = match.group(1), match.group(3), match.group(4), match.group(5)
        val = f'{group}:{artifact}' + (':' + version if version else '')
        add('dependencies', 'gradle_' + scope, val, path, 'gradle.literal-dependency', 'declared')
        _framework(group, artifact, path, 'gradle.literal-dependency', add)
    if re.search(r'(?m)^\s*(?:test\s*\{|useJUnitPlatform\s*\(|tasks\.test\b)', direct):
        add('quality', 'test_system', 'Gradle test', path, 'gradle.test-config', 'candidate')
    if re.search(r'\bjpackage\s*\{', direct):
        add('installer', 'system', 'jpackage', path, 'gradle.jpackage', 'candidate')


def _settings(path, doc, add):
    if not isinstance(doc, str) or len(doc) > MAX_TEXT:
        return
    for match in list(re.finditer(r'(?m)^\s*rootProject\.name\s*=\s*([\'\"])([^\'\"\r\n]+)\1', doc))[:5]:
        value = _literal(match.group(2))
        if value:
            add('architecture', 'declared_name', value, path, 'gradle.settings.root-name', 'declared')
    for match in list(re.finditer(r'(?m)^\s*include\s*(?:\(\s*)?([\'\"])(:[A-Za-z0-9_:.-]+)\1', doc))[:MAX_DEPENDENCIES]:
        add('structure', 'module', match.group(2), path, 'gradle.settings.module', 'declared')


def _properties(path, doc, add):
    if isinstance(doc, dict):
        props = doc
    elif isinstance(doc, str) and len(doc) <= MAX_TEXT:
        props = dict(line.split('=', 1) for line in doc.splitlines() if '=' in line and not line.lstrip().startswith(('#', '!')))
    else:
        return
    for key, field, group in (('group', 'group_id', 'architecture'), ('version','version','architecture'),
                               ('org.gradle.java.home','java_home_declared','dependencies'),
                               ('kotlin.version','kotlin_version','dependencies')):
        value = _literal(props.get(key))
        if value:
            add(group, field, value, path, 'gradle.properties.' + key, 'declared')


def inspect_jvm(files, get, add):
    """Append source-backed JVM observations; never build, resolve or run projects."""
    candidates = sorted(p for p in files if PurePosixPath(p).name in MAVEN_FILES | GRADLE_FILES)
    for path in candidates[:MAX_PROJECTS]:
        name = PurePosixPath(path).name
        doc = get(path)
        if name == 'pom.xml':
            _maven(path, doc, add)
        elif name in ('build.gradle', 'build.gradle.kts'):
            _gradle(path, doc, add)
        elif name in ('settings.gradle', 'settings.gradle.kts'):
            _settings(path, doc, add)
        elif name == 'gradle.properties':
            _properties(path, doc, add)
        elif name == 'libs.versions.toml':
            if isinstance(doc, dict):
                for alias in list((doc.get('libraries') or {}))[:MAX_DEPENDENCIES] if isinstance(doc.get('libraries'), dict) else []:
                    add('dependencies', 'version_catalog_alias', alias, path, 'gradle.version-catalog', 'candidate')
        elif name == 'gradle-wrapper.properties':
            props = doc if isinstance(doc, dict) else {}
            url = _literal(props.get('distributionUrl'))
            if url and 'gradle-' in url.lower():
                version = re.search(r'gradle-([0-9][0-9a-zA-Z.\-]*)-(?:bin|all)\.zip', url)
                if version:
                    add('dependencies', 'gradle_version', version.group(1), path, 'gradle.wrapper', 'declared')
