"""Explicit jpackage app-image recipe, followed by the shared Inno delivery."""
import json
from pathlib import Path
import shutil
import re

from path_safety import resolve_existing


def settings(source):
    file = (Path(source) / 'packpilot-package.json' if (Path(source) / 'packpilot-package.json').exists() else Path(source) / 'pilotage-package.json')
    config = json.loads(file.read_text(encoding='utf-8-sig')) if file.exists() else {}
    java = config.get('java')
    if java is None:
        return None
    if not isinstance(java, dict) or set(java) - {'main_jar', 'main_class', 'source_dir', 'console'}:
        raise ValueError('Geçersiz Java jpackage tarifi.')
    main = java.get('main_jar')
    if (not isinstance(main, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*\.jar', main)):
        raise ValueError('java.main_jar yalnız bir JAR dosya adı olmalı.')
    main_class = java.get('main_class')
    if 'console' in java and type(java['console']) is not bool:
        raise ValueError('java.console doğru/yanlış olmalı.')
    if main_class is not None and (not isinstance(main_class, str)
                                   or not re.fullmatch(r'[A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)*', main_class)):
        raise ValueError('Geçersiz java.main_class.')
    if java.get('source_dir') is not None:
        directory = java['source_dir']
        if (not isinstance(directory, str) or not directory or Path(directory).anchor
                or '..' in Path(directory).parts or ':' in directory or '\x00' in directory):
            raise ValueError('java.source_dir proje içinde göreli klasör olmalı.')
        if not main_class:
            raise ValueError('Doğrudan JDK derlemesi için java.main_class gerekli.')
    return java


def source_plan(source, work):
    config = settings(source)
    if not config or not config.get('source_dir'):
        return None
    from local_source_prepare import _path_has_link_component
    root = resolve_existing(source)
    directory = root / config['source_dir']
    if _path_has_link_component(directory) or not resolve_existing(directory).is_relative_to(root):
        raise ValueError('Java kaynak yolu proje dışında veya bağlantılı.')
    sources = sorted(directory.rglob('*.java'))
    if not sources or len(sources) > 200:
        raise ValueError('Doğrudan JDK tarifi 1–200 Java kaynak dosyası destekler; büyük projede Maven/Gradle kullanın.')
    if any(_path_has_link_component(p) or not resolve_existing(p).is_relative_to(root) for p in sources):
        raise ValueError('Java kaynaklarında bağlantı veya sınır dışı dosya var.')
    classes = Path(work) / 'java-classes'
    jar = root / 'target' / config['main_jar']
    return [['javac', '-encoding', 'UTF-8', '-d', str(classes), *map(str, sources)],
            ['jar', '--create', '--file', str(jar), '--main-class', config['main_class'], '-C', str(classes), '.']]


def recipe(source, package_format, *, locator=shutil.which):
    java = settings(source)
    if java is None:
        if package_format == 'setup':
            raise ValueError('Java Setup için pilotage-package.json java.main_jar tarifi gerekli.')
        return None
    executable = locator('jpackage')
    if not executable:
        raise ValueError('Java Windows paketi için mevcut JDK jpackage aracı bulunamadı; araç kurulmadı.')
    return {**java, 'tool': executable}


def build_image(config, args, work, source, artifacts, *, runner):
    from generic_windows_setup import choose_icon
    from local_source_prepare import _file_manifest
    from packaging_contract import emit_progress, pe_architecture, verify_pe_metadata
    jar = artifacts / config['main_jar']
    if not jar.is_file() or jar.is_symlink() or not resolve_existing(jar).is_relative_to(resolve_existing(work)):
        raise ValueError('jpackage ana JAR dosyası güvenli çalışma alanında bulunamadı.')
    # Preserve dependency JARs alongside the main application.
    input_dir = work / 'jpackage-input'
    input_dir.mkdir()
    files, _ = _file_manifest(artifacts)
    for name in files:
        if name.lower().endswith('.jar'):
            target = input_dir / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(artifacts / name, target)
    destination = work / 'jpackage-image'
    destination.mkdir()
    command = [config['tool'], '--type', 'app-image', '--input', str(input_dir),
               '--main-jar', config['main_jar'], '--dest', str(destination),
               '--name', args.name, '--app-version', args.version,
               '--vendor', args.publisher, '--icon', str(choose_icon(source, args.icon))]
    if config.get('main_class'):
        command.extend(['--main-class', config['main_class']])
    if config.get('console'):
        command.append('--win-console')
    emit_progress('jpackage-build')
    runner(command, source)
    image = destination / args.name
    executable = image / (args.name + '.exe')
    from native_metadata import ensure_generated_identity
    args.application_metadata = ensure_generated_identity(executable, args.delivery_identity,
                                                             choose_icon(source, args.icon), work_root=work)
    verify_pe_metadata(executable, args.delivery_identity)
    if not (image / 'runtime' / 'release').is_file():
        raise ValueError('jpackage çalışma zamanı image/runtime/release kanıtı eksik.')
    from build_receipt import sha256
    bundled_jar = image / 'app' / config['main_jar']
    if not bundled_jar.is_file() or sha256(bundled_jar) != sha256(jar):
        raise ValueError('jpackage ana JAR çalışma zamanı paketine doğru kopyalanmadı.')
    args.runtime_payload_evidence = {'technology': 'java', 'bundled_runtime': True,
                                     'runtime_release_sha256': sha256(image / 'runtime' / 'release'),
                                     'main_jar_sha256': sha256(bundled_jar), 'installation_tested': False}
    args.delivery_identity['architecture'] = pe_architecture(executable)
    args.build_tools.append({'tool': 'jpackage', 'path': config['tool']})
    return image, executable
