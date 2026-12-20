"""Short-lived, source-bound project test results shared between expert stages.

Only test-only execution writes a passing receipt.  Build-stage checks must match
both the exact prepared source and the discovered test recipe before reusing it.
This is an operational cache, not a cryptographic signature for publication.
"""
import hashlib
from importlib.metadata import distributions
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from local_source_prepare import _file_manifest, _source_fingerprint, _path_has_link_component
from test_recipes import describe, NoTestRecipe

MAX_AGE_SECONDS = 24 * 60 * 60
SCHEMA = 1


def storage():
    base = Path.home() / '.package-pilotage' / 'local-state' / 'project-test-receipts'
    if _path_has_link_component(base):
        raise ValueError('Test kanıtı saklama yolu bağlantı içeremez.')
    base.mkdir(parents=True, exist_ok=True)
    return base


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True,
                                    separators=(',', ':')).encode('utf-8')).hexdigest()


def _test_runtime(recipe):
    """Pin the interpreter and resolved executables, not transient env secrets."""
    commands = recipe.get('commands', [])
    executables = []
    for command in commands:
        if not command:
            continue
        name = str(command[0])
        path = shutil.which(name) or name
        try:
            from path_safety import resolve_existing
            resolved = resolve_existing(path)
            if _path_has_link_component(resolved):
                raise ValueError('Test aracı bağlantılı yol içeremez.')
            stat = resolved.stat()
            details = [str(resolved), stat.st_size, stat.st_mtime_ns]
        except (OSError, ValueError):
            details = [name, None, None]
        executables.append(details)
    installed = sorted((name.casefold(), item.version) for item in distributions()
                       if (name := (item.metadata.get('Name') or '').strip()))
    runtime = {'python': sys.version, 'executable': str(Path(sys.executable).resolve()),
            'platform': platform.platform(), 'commands': executables,
            'installed_distributions_sha256': _digest(installed)}
    uses_python = any(command and os.path.normcase(command[0]) == os.path.normcase(sys.executable)
                      for command in commands)
    if uses_python and (getattr(sys, 'frozen', False) or os.environ.get('PILOTAGE_BUILD_PYTHON')):
        from generic_exe import builder_python
        probe = ("import json, os, sys; from importlib.metadata import distributions; "
                 "print(json.dumps([sys.version, os.path.realpath(sys.executable), "
                 "sorted((d.metadata.get('Name','').casefold(),d.version) for d in distributions())]))")
        try:
            observed = subprocess.run([*builder_python(), '-c', probe], check=True,
                                      capture_output=True, timeout=20, encoding='utf-8')
            version, executable, installed = json.loads(observed.stdout)
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            raise ValueError('Derleme için seçilen Python’un test ortamı doğrulanamadı.') from exc
        runtime.update(python=version, executable=executable,
                       installed_distributions_sha256=_digest(installed))
    return runtime


def describe_inputs(source):
    from path_safety import resolve_existing
    source = resolve_existing(source)
    manifest, _ = _file_manifest(source)
    try:
        recipe = describe(source, 'generic-project', '')
    except NoTestRecipe:
        return None
    return {'schema': SCHEMA, 'source_sha256': _source_fingerprint(manifest),
            'recipe_sha256': _digest(recipe), 'runtime_sha256': _digest(_test_runtime(recipe))}


def _path(inputs, directory=None):
    directory = Path(directory) if directory is not None else storage()
    return directory / (_digest(inputs) + '.json')


def record_success(source, *, directory=None, now=None, baseline_inputs=None,
                   baseline_files=None):
    # A test run may create coverage reports or other non-source outputs inside
    # its private workspace. Bind the proof to the exact source BEFORE testing,
    # not the modified workspace. Never allow edits/deletions of original files
    # or a changed test recipe to inherit a successful proof.
    inputs = describe_inputs(source)
    if baseline_inputs is not None:
        if baseline_files is None or not isinstance(baseline_files, dict):
            raise ValueError('Test öncesi kaynak dosya kanıtı eksik.')
        manifest, _ = _file_manifest(source)
        changed = [name for name, value in baseline_files.items()
                   if manifest.get(name) != value]
        if changed:
            raise ValueError('Test sırasında özgün kaynak değişti; yeniden test gerekli: '
                             + ', '.join(changed[:5]))
        if inputs is None or any(inputs[key] != baseline_inputs[key]
                                 for key in ('schema', 'recipe_sha256', 'runtime_sha256')):
            raise ValueError('Test sırasında test tarifi veya test ortamı değişti.')
        if baseline_inputs.get('source_sha256') != _source_fingerprint(baseline_files):
            raise ValueError('Test başlangıcı kaynak özeti uyuşmuyor.')
        inputs = baseline_inputs
    if inputs is None:
        raise ValueError('Test tarifi bulunamadı; başarı kanıtı oluşturulmadı.')
    directory = Path(directory) if directory is not None else storage()
    directory.mkdir(parents=True, exist_ok=True)
    path = _path(inputs, directory)
    if _path_has_link_component(path):
        raise ValueError('Test kanıtı yolu bağlantı içeremez.')
    document = {'inputs': inputs, 'passed': True,
                'created_at': time.time() if now is None else now}
    document['checksum_sha256'] = _digest(document)
    fd, name = tempfile.mkstemp(prefix='.test-', suffix='.tmp', dir=directory)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(document, stream, sort_keys=True)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)
    return path


def verified_receipt(source, *, directory=None, now=None):
    inputs = describe_inputs(source)
    if inputs is None:
        return None, 'Bu kaynak için tanımlı test bulunamadı.'
    directory = Path(directory) if directory is not None else storage()
    path = _path(inputs, directory)
    if _path_has_link_component(path) or not path.is_file():
        return None, 'Bu kaynak ve test tarifi için başarılı test kanıtı yok.'
    try:
        if path.stat().st_size > 8192:
            raise ValueError('Kanıt boyutu geçersiz.')
        document = json.loads(path.read_text(encoding='utf-8'))
        checksum = document.pop('checksum_sha256')
        if (checksum != _digest(document) or document['inputs'] != inputs
                or document['passed'] is not True):
            raise ValueError('Kanıt içeriği uyuşmuyor.')
        age = (time.time() if now is None else now) - document['created_at']
        if not 0 <= age <= MAX_AGE_SECONDS:
            raise ValueError('Test kanıtının süresi doldu.')
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError):
        return None, 'Test kanıtı geçersiz veya süresi dolmuş.'
    document['checksum_sha256'] = checksum
    return document, 'Aynı kaynak, test tarifi ve test ortamı için doğrulanmış sonuç.'


def reuse_status(source, *, directory=None, now=None):
    receipt, reason = verified_receipt(source, directory=directory, now=now)
    return receipt is not None, reason
