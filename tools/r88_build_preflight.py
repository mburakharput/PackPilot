"""Offline PackPilot r88 source/bundling preflight. No install, signing or publish."""
import argparse
import ast
import hashlib
import json
import re
from pathlib import Path
import sys
import tempfile

ROOT_MODULES = (
    'src/packaging/config_persistence.py', 'src/ui/theme_tokens.py', 'src/ui/journal_presentation.py',
    'src/ui/responsive_layout_rules.py', 'src/packaging/navigation_controller.py',
    'src/release/workflow_label_rules.py', 'src/ui/theme_stylesheet.py',
)


def validate(source: Path, output: Path) -> dict:
    source, output = source.resolve(), output.resolve()
    if output == source or source in output.parents:
        raise ValueError('Test cikti klasoru kaynak klasoru disinda olmali')
    info_path = source / 'metadata' / 'PACKAGE_INFO.json'
    if not info_path.is_file():
        info_path = source / 'PACKAGE_INFO.json'
    metadata = json.loads(info_path.read_text(encoding='utf-8'))
    vp = source / 'metadata' / 'VERSION.txt'
    version = (vp if vp.is_file() else source / 'VERSION.txt').read_text(encoding='utf-8').strip()
    revision = metadata.get('source_patch_revision')
    if (not re.fullmatch(r'r[1-9][0-9]*(?:-[a-z0-9]+(?:-[a-z0-9]+)*)?', str(revision or ''))
            or metadata.get('name') != 'PackPilot'
            or metadata.get('version') != version
            or not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+', version)):
        raise ValueError('PackPilot kaynak kimligi veya surumu uyusmuyor')
    main = (source / 'main.py').read_text(encoding='utf-8')
    owners = ['main.py', 'packpilot_core/ui/settings_github_mixin.py',
              'packpilot_core/ui/journal_progress_mixin.py']
    tree = ast.Module(body=[stmt for name in owners for stmt in
                           ast.parse((source / name).read_text(encoding='utf-8'), filename=name).body],
                      type_ignores=[])
    names = {item.module for item in ast.walk(tree) if isinstance(item, ast.ImportFrom)}
    imported = {alias.name for item in ast.walk(tree) if isinstance(item, ast.Import) for alias in item.names}
    required_imports = {'config_persistence', 'theme_tokens', 'journal_presentation',
                        'responsive_layout_rules', 'navigation_controller',
                        'workflow_label_rules', 'theme_stylesheet'}
    missing_imports = required_imports - names - imported
    if missing_imports:
        raise ValueError('main.py import eksigi: ' + ', '.join(sorted(missing_imports)))
    for name in ROOT_MODULES:
        text = (source / name).read_text(encoding='utf-8')
        ast.parse(text, filename=name)
    builder = (source / 'packpilot_core/adapters/python_builder.py').read_text(encoding='utf-8')
    for required in ("for path in source.glob('*.py')", 'shutil.copy2(path, payload / path.name)',
                     "'--add-data'", "'--pilotage-smoke-test'", "'--exclude-module'"):
        if required not in builder:
            raise ValueError('Derleme payload/smoke kurali eksik: ' + required)
    output.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(source))
    try:
        from packpilot_package import package, verify_archive, archive_name
        package(source, output, version)
        archive = output / archive_name(version)
        verify_archive(archive, version)
        import zipfile
        with zipfile.ZipFile(archive) as z:
            missing = set(ROOT_MODULES) - set(z.namelist())
            if missing:
                raise ValueError('Kaynak ZIP modul eksigi: ' + ', '.join(sorted(missing)))
            from_hashes = {f: hashlib.sha256((source / f).read_bytes()).hexdigest() for f in ROOT_MODULES}
            to_hashes = {f: hashlib.sha256(z.read(f)).hexdigest() for f in ROOT_MODULES}
            if from_hashes != to_hashes:
                raise ValueError('Yeni modul kaynak/ZIP SHA-256 uyusmazligi')
    finally:
        sys.path.remove(str(source))
    report = {'version': version, 'revision': revision, 'modules_verified': list(ROOT_MODULES),
              'source_archive': archive.name, 'archive_sha256': hashlib.sha256(archive.read_bytes()).hexdigest(),
              'verified': True, 'exe_or_setup_built': False}
    (output / 'r88-preflight-report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    return report


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument('--source', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    print(json.dumps(validate(args.source, args.output), indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
