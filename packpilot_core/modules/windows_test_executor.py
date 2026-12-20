"""Opt-in Windows test command executor; observations are not signed test evidence.

All commands come from a reviewed local plan; no shell, no automatic release rights.
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from build_receipt import verify_receipt
from windows_install_test_gate import CHECKS
from windows_test_assertions import validate_assertions, snapshot, evaluate, fingerprint


def validate_plan(artifact, receipt, steps):
    verify_receipt(artifact, receipt)
    if receipt.get('kind') != 'windows':
        raise ValueError('Windows paketi gerekli')
    if not isinstance(steps, list) or not steps:
        raise ValueError('En az bir test adımı gerekli')
    seen = set()
    clean = []
    expected_outputs = {Path(artifact).absolute(): receipt['sha256']}
    for step in steps:
        if not isinstance(step, dict):
            raise ValueError('Geçersiz adım')
        key = step.get('check')
        if key not in CHECKS or key in seen:
            raise ValueError('Bilinmeyen veya tekrar eden test adımı')
        seen.add(key)
        command = step.get('command')
        if not isinstance(command, list) or not command or any(not isinstance(x, str) or not x or '\x00' in x for x in command):
            raise ValueError('Komut argüman listesi gerekli')
        executable = Path(command[0])
        expected_hash = expected_outputs.get(executable)
        if (not executable.is_absolute() or executable.suffix.lower() != '.exe'
                or executable.is_symlink() or (not executable.is_file() and not expected_hash)):
            raise ValueError('Mevcut EXE veya önceki adımda SHA-256 ile doğrulanacak EXE gerekli')
        timeout = step.get('timeout_seconds', 120)
        if not isinstance(timeout, int) or isinstance(timeout, bool) or not 1 <= timeout <= 1800:
            raise ValueError('Geçersiz zaman aşımı')
        assertions = validate_assertions(step.get('assertions'))
        clean.append({'check': key, 'command': command, 'timeout_seconds': timeout,
                      'assertions': assertions})
        if expected_hash:
            clean[-1]['executable_sha256'] = expected_hash
        for assertion in assertions:
            path = Path(assertion['path'])
            if assertion['kind'] == 'sha256':
                expected_outputs[path] = assertion['value']
            elif assertion['kind'] == 'absent':
                expected_outputs.pop(path, None)
    return clean


def execute(artifact, receipt, steps, log_path, *, confirmed=False, runner=None, platform=None):
    """Run *only* after explicit confirmation on Windows; persist non-authorizing logs."""
    if not confirmed:
        raise PermissionError('Windows üzerinde işlem için açık kullanıcı onayı gerekli')
    if (platform or sys.platform) != 'win32':
        raise OSError('Test yürütücüsü yalnızca Windows üzerinde çalışır')
    plan = validate_plan(artifact, receipt, steps)
    output = Path(log_path)
    if output.exists():
        raise FileExistsError('Mevcut test kaydı üzerine yazılamaz')
    if not output.parent.is_dir():
        raise ValueError('Kayıt klasörü mevcut olmalı')
    run = runner or subprocess.run
    record = {'schema': 1, 'kind': 'windows_test_execution_log', 'app': receipt['app'],
              'version': receipt['version'], 'artifact_sha256': receipt['sha256'],
              'checks': {}, 'independently_verified': False, 'publish_allowed': False}
    # Reserve output before side-effecting commands; failing to store a log blocks execution.
    with output.open('x', encoding='utf-8') as f:
        json.dump(record, f, ensure_ascii=False, indent=2)
    for step in plan:
        key = step['check']
        started = time.time()
        try:
            before = snapshot(step['assertions'])
            command = step['command']
            expected_hash = step.get('executable_sha256')
            if expected_hash:
                observed = fingerprint(command[0])
                if observed is None or observed['sha256'] != expected_hash:
                    raise ValueError('Test EXE dosyası çalıştırmadan önce SHA-256 doğrulamasını geçmedi')
            # PowerShell scripts require an explicit interpreter, never shell=True.
            if Path(command[0]).suffix.lower() == '.ps1':
                raise ValueError('PowerShell betiği için açıkça powershell.exe komutu kullanılmalı')
            result = run(command, shell=False, capture_output=True, text=True,
                         timeout=step['timeout_seconds'], check=False)
            code = result.returncode
            result_status = 'command_succeeded' if code == 0 else 'command_failed'
            details = {'status': result_status, 'returncode': code,
                       'stdout_tail': (result.stdout or '')[-4000:],
                       'stderr_tail': (result.stderr or '')[-4000:]}
        except Exception as exc:
            details = {'status': 'command_failed', 'error': str(exc)}
        if details['status'] == 'command_succeeded' and step['assertions']:
            try:
                observations = evaluate(step['assertions'], before)
                details['observations'] = observations
                details['status'] = ('observations_passed' if all(o['passed'] for o in observations)
                                     else 'observations_failed')
            except Exception as exc:
                details['status'] = 'observations_failed'
                details['observation_error'] = str(exc)
        details['duration_seconds'] = round(time.time() - started, 3)
        record['checks'][key] = details
        with output.open('w', encoding='utf-8') as f:
            json.dump(record, f, ensure_ascii=False, indent=2)
        if details['status'] not in ('command_succeeded', 'observations_passed'):
            break
    return record
