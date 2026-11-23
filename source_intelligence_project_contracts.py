"""Allowlisted project-level CI, installer and release metadata for Python/JS.

Project-wide evidence is explicitly scoped as shared by coverage consumers.
Secret fields and executable workflow bodies are never copied into observations.
"""
from pathlib import PurePosixPath
import json
import re
import xml.etree.ElementTree as ET

from source_intelligence_electron import config_object
from source_windows_recipe import installer_identity, inno_settings

PROJECT_JSON = {'latest.json', 'update-manifest.json', 'update-policy.json', 'release-config.json'}


def is_project_manifest(path):
    return (path.startswith('.github/workflows/') and path.endswith(('.yml', '.yaml'))
            or PurePosixPath(path).name in PROJECT_JSON or path.endswith(('.nsi', '.wxs')))


def inspect_project_contracts(files, get, add):
    paths = [path for path in sorted(files) if is_project_manifest(path) or path.endswith('.iss')][:64]
    for path in paths:
        raw = get(path)
        if path.startswith('.github/workflows/'):
            document = config_object('workflow.yaml', raw)
            jobs = document.get('jobs')
            if not isinstance(jobs, dict):
                continue
            for key, job in list(jobs.items())[:32]:
                if not isinstance(key, str) or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_-]{0,79}', key) or not isinstance(job, dict):
                    continue
                add('source', 'workflow_job', key, path, 'project.workflow.jobs', 'declared')
                runner = job.get('runs-on')
                if isinstance(runner, str) and re.fullmatch(r'[A-Za-z0-9_.-]{1,80}', runner):
                    add('build', 'ci_runner', runner, path, 'project.workflow.runs-on', 'declared')
                steps = job.get('steps')
                if not isinstance(steps, list):
                    continue
                for step in steps[:64]:
                    if not isinstance(step, dict):
                        continue
                    action = step.get('uses')
                    if isinstance(action, str) and re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_./-]+@[A-Za-z0-9_.-]{1,80}', action):
                        add('source', 'ci_action', action, path, 'project.workflow.uses', 'declared')
                    command = step.get('run')
                    if not isinstance(command, str):
                        continue
                    for tool, pattern in (('pytest', r'(?:python(?:3)?\s+-m\s+)?pytest(?:\s|$)'),
                                          ('npm test', r'npm\s+(?:run\s+)?test(?:\s|$)'),
                                          ('pnpm test', r'pnpm\s+(?:run\s+)?test(?:\s|$)'),
                                          ('yarn test', r'yarn\s+test(?:\s|$)')):
                        if any(re.match(pattern, line.strip()) for line in command.splitlines()[:64]):
                            add('quality', 'ci_test_tool', tool, path, 'project.workflow.test-tool', 'candidate')
        elif path.endswith('.iss'):
            if not isinstance(raw, str):
                continue
            settings = inno_settings(raw)
            identity = installer_identity(raw, settings, environment={})
            for field in ('name', 'version', 'publisher', 'app_id'):
                if identity[field]:
                    add('installer', 'installer_' + field, identity[field], path, 'project.inno.' + field, 'declared')
            for option in ('PrivilegesRequired', 'ArchitecturesAllowed', 'ArchitecturesInstallIn64BitMode'):
                match = re.search(r'(?im)^' + option + r'\s*=\s*([A-Za-z0-9_ -]{1,100})\s*$', settings)
                if match:
                    add('installer', option, match[1], path, 'project.inno.' + option, 'declared')
        elif path.endswith('.nsi'):
            if not isinstance(raw, str):
                continue
            for name in ('Name', 'OutFile'):
                match = re.search(r'(?im)^\s*' + name + r'\s+"([^"\r\n]{1,160})"\s*$', raw)
                if match and not any(token in match[1] for token in ('$', chr(96), '\\')):
                    if name == 'OutFile' and (not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_. /()+-]{0,149}\.exe', match[1], re.I)
                                              or '..' in PurePosixPath(match[1]).parts):
                        continue
                    add('installer', 'nsis_' + name.lower(), match[1], path, 'project.nsis.' + name, 'declared')
        elif path.endswith('.wxs'):
            if not isinstance(raw, str) or '<!DOCTYPE' in raw.upper() or '<!ENTITY' in raw.upper():
                continue
            try:
                document = ET.fromstring(raw)
            except (ET.ParseError, ValueError):
                continue
            if document.tag.rsplit('}', 1)[-1] != 'Wix':
                continue
            for node in list(document.iter())[:128]:
                if node.tag.rsplit('}', 1)[-1] not in ('Product', 'Package'):
                    continue
                for key in ('Name', 'Version', 'Manufacturer', 'UpgradeCode'):
                    value = node.get(key)
                    if isinstance(value, str) and 0 < len(value) <= 160 and not any(token in value for token in ('$', '!', '{', '}')):
                        add('installer', 'wix_' + key.lower(), value, path, 'project.wix.' + key, 'declared')
        else:
            if isinstance(raw, str):
                try:
                    document = json.loads(raw)
                except (ValueError, RecursionError):
                    continue
            else:
                document = raw
            if not isinstance(document, dict):
                continue
            version = document.get('version')
            if isinstance(version, str) and re.fullmatch(r'\d+(?:\.\d+){1,3}(?:[-+][A-Za-z0-9.-]+)?', version):
                add('release', 'manifest_version', version, path, 'project.release.version', 'declared')
            for key in ('sha256', 'key_sha256'):
                value = document.get(key)
                if isinstance(value, str) and re.fullmatch(r'[a-fA-F0-9]{64}', value):
                    add('security', 'declared_' + key, value.lower(), path, 'project.release.' + key, 'declared')
            filename = document.get('name')
            if isinstance(filename, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.()+ -]{0,149}\.(?:exe|msi|zip|whl)', filename, re.I):
                add('release', 'artifact_name', filename, path, 'project.release.name', 'declared')
