"""Explicit behavioral tests against a compiled executable; never an installer."""
import hashlib
import json
from pathlib import Path

from build_receipt import sha256
from path_safety import resolve_existing


def read_contract(source):
    path = Path(source) / 'pilotage-executable-tests.json'
    if not path.exists():
        return None
    from local_source_prepare import _path_has_link_component
    if _path_has_link_component(path) or path.stat().st_size > 64 * 1024:
        raise ValueError('Çalıştırılabilir test sözleşmesi güvenli değil.')
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    if (not isinstance(data, dict) or set(data) != {'schema', 'cases'}
            or type(data['schema']) is not int or data['schema'] != 1):
        raise ValueError('Çalıştırılabilir test sözleşmesi şeması geçersiz.')
    if not isinstance(data['cases'], list) or not 1 <= len(data['cases']) <= 32:
        raise ValueError('Çalıştırılabilir test sayısı 1–32 olmalı.')
    for case in data['cases']:
        if not isinstance(case, dict) or set(case) != {'args', 'expected_exit_code', 'stdout_contains'}:
            raise ValueError('Çalıştırılabilir test alanları geçersiz.')
        args = case['args']
        if (not isinstance(args, list) or not args or len(args) > 32
                or any(not isinstance(arg, str) or len(arg) > 1024 or '\x00' in arg for arg in args)
                or type(case['expected_exit_code']) is not int or not 0 <= case['expected_exit_code'] <= 255
                or not isinstance(case['stdout_contains'], str) or not case['stdout_contains']
                or len(case['stdout_contains']) > 4096):
            raise ValueError('Çalıştırılabilir test beklentisi geçersiz.')
    return data


def run_contract(source, executable, work, env, *, cancelled=None, expected_contract_sha256=None):
    contract = read_contract(source)
    if contract is None:
        return None
    from process_tree import run_owned_command
    from packaging_contract import emit_progress
    executable = resolve_existing(executable)
    if executable.suffix.lower() != '.exe' or not executable.is_relative_to(resolve_existing(work)):
        raise ValueError('Test yalnız bu çalışmada üretilen uygulama EXE’sinde çalışabilir.')
    contract_file = Path(source) / 'pilotage-executable-tests.json'
    fingerprint = sha256(contract_file)
    if expected_contract_sha256 is not None and fingerprint != expected_contract_sha256:
        raise ValueError('Derleme sırasında davranış testi sözleşmesi değişti.')
    binary_digest = sha256(executable)
    observations = []
    for index, case in enumerate(contract['cases'], 1):
        result = run_owned_command([str(executable), *case['args']], cwd=work, env=env,
                                   timeout=45, check=False, capture_output=True,
                                   text=True, encoding='utf-8', errors='replace', cancelled=cancelled)
        if result.returncode != case['expected_exit_code'] or case['stdout_contains'] not in result.stdout:
            raise ValueError(f'Çalıştırılabilir davranış testi {index} başarısız; çıkış veya çıktı beklentisi uyuşmuyor.')
        observations.append({'case': index, 'exit_code': result.returncode,
                             'stdout_sha256': hashlib.sha256(result.stdout.encode()).hexdigest()})
        emit_progress('compiled-behavior-tests', index, len(contract['cases']), 'tests')
    if sha256(contract_file) != fingerprint or sha256(executable) != binary_digest:
        raise ValueError('Davranış testi sırasında test sözleşmesi veya EXE değişti.')
    return {'mode': 'compiled-behavior-tests', 'passed': True, 'case_count': len(observations),
            'contract_sha256': fingerprint, 'application_sha256': binary_digest, 'observations': observations}


def has_conventional_tests(source):
    source = Path(source)
    if any((source / name).exists() for name in (
            'tests', 'update_tests', 'src/test', 'CMakePresets.json', 'pom.xml',
            'build.gradle', 'build.gradle.kts', 'package.json', '.github/workflows')):
        return True
    for project in source.rglob('*.csproj'):
        relative = project.relative_to(source)
        if any(part in {'bin', 'obj', '.git'} for part in relative.parts):
            continue
        if 'test' in project.stem.casefold() or any(p.casefold() in {'test', 'tests'} for p in relative.parts[:-1]):
            return True
    cmake = source / 'CMakeLists.txt'
    if cmake.is_file():
        import re
        return bool(re.search(r'\b(?:enable_testing|add_test)\s*\(', cmake.read_text(encoding='utf-8-sig'), re.I))
    return False
