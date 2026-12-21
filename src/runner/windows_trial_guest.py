"""Run an administrator-reviewed test plan inside a disposable Windows guest."""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import http.client
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from build_receipt import sha256, verify_receipt
from generic_exe import is_reserved, workspace
from local_source_prepare import _path_has_link_component
from path_safety import resolve_existing
from recovery_storage import write
from windows_install_test_gate import CHECKS
from windows_test_executor import execute
from windows_test_workspace import load_receipt

TOOL_LIMIT = 512 * 1024 * 1024


def copy_limited(reader, target):
    size = 0
    with target.open('xb') as output:
        while chunk := reader.read(1024 * 1024):
            size += len(chunk)
            if size > TOOL_LIMIT:
                raise ValueError('Test aracı boyut sınırını aşıyor.')
            output.write(chunk)


def stage_tools(tools, destination):
    if not isinstance(tools, dict) or len(tools) > 16:
        raise ValueError('Test araçları listesi geçersiz.')
    if len(set(name.casefold() for name in tools)) != len(tools):
        raise ValueError('Test aracı adları yineleniyor.')
    destination.mkdir()
    for name, spec in tools.items():
        if (not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,95}\.exe', name)
                or is_reserved(name) or not isinstance(spec, dict)
                or not re.fullmatch(r'[a-f0-9]{64}', str(spec.get('sha256', '')))
                or not ('path' in spec or 'url' in spec)):
            raise ValueError('Test aracı adı, kaynağı veya SHA-256 değeri geçersiz.')
        target = destination / name
        path = None
        if 'path' in spec:
            path = Path(spec['path'])
            if not path.is_absolute() or _path_has_link_component(path) or (path.exists() and not path.is_file()):
                raise ValueError('Yerel test aracı normal bir dosya olmalı.')
        if path is not None and path.is_file():
            with path.open('rb') as reader:
                copy_limited(reader, target)
        else:
            if 'url' not in spec:
                raise ValueError('Yerel test aracı bulunamadı: ' + name)
            endpoint = urlsplit(spec['url'])
            if (endpoint.scheme != 'https' or not endpoint.hostname or endpoint.username
                    or endpoint.password or endpoint.fragment or endpoint.query or not endpoint.path):
                raise ValueError('Test aracı sabit bir HTTPS adresinden indirilmeli.')
            connection = http.client.HTTPSConnection(endpoint.hostname, endpoint.port, timeout=60)
            try:
                connection.request('GET', endpoint.path)
                with connection.getresponse() as response:
                    if response.status != 200:
                        raise ValueError(f'Test aracı indirilemedi (HTTP {response.status}).')
                    copy_limited(response, target)
            finally:
                connection.close()
        if sha256(target) != spec['sha256']:
            raise ValueError('Test aracı SHA-256 doğrulamasını geçmedi: ' + name)


def run(artifact, receipt_path, plan_path, *, confirmed_guest=False):
    if not confirmed_guest or sys.platform != 'win32':
        raise ValueError('Bu test tarifi yalnız ayrılmış Windows misafir ortamında çalıştırılmalı.')
    if _path_has_link_component(artifact) or _path_has_link_component(receipt_path):
        raise ValueError('Setup ve paket kaydı bağlantı içeremez.')
    receipt = load_receipt(receipt_path, artifact)
    verify_receipt(artifact, receipt)
    if _path_has_link_component(plan_path) or plan_path.stat().st_size > 128 * 1024:
        raise ValueError('Misafir test tarifi güvenli biçimde okunamadı.')
    plan = json.loads(plan_path.read_text(encoding='utf-8-sig'))
    if plan.get('schema') != 1 or plan.get('app') != receipt['app']:
        raise ValueError('Test tarifi Setup uygulamasıyla eşleşmiyor.')
    steps = plan.get('steps', [])
    if [step.get('check') for step in steps] != list(CHECKS) or any(not step.get('assertions') for step in steps):
        raise ValueError('Altı Windows testi ve her test için bir gözlem gerekli.')
    status = {}
    with workspace(resolve_existing(tempfile.gettempdir()), status=status) as work:
        setup = work / Path(artifact).name
        shutil.copyfile(artifact, setup)
        verify_receipt(setup, receipt)
        tools = work / 'tools'
        stage_tools(plan.get('tools', {}), tools)

        def expand(value):
            return value.replace('{setup}', str(setup)).replace('{work}', str(work)).replace('{tools}', str(tools))

        clean_steps = [{**step, 'command': [expand(arg) for arg in step['command']],
                        'assertions': [{**item, 'path': expand(item['path'])} for item in step['assertions']]}
                       for step in steps]
        from process_tree import run_owned_command

        def run_command(command, **options):
            return run_owned_command(command, cwd=work, **options)

        result = execute(setup, receipt, clean_steps, work / 'observations.json',
                         confirmed=True, runner=run_command)
    result['cleanup'] = status.get('status')
    result['passed'] = (result['cleanup'] == 'completed' and list(result['checks']) == list(CHECKS)
                        and all(check['status'] == 'observations_passed' for check in result['checks'].values()))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('artifact', 'receipt', 'plan', 'output'):
        parser.add_argument('--' + name, required=True, type=Path)
    parser.add_argument('--disposable-guest', action='store_true')
    args = parser.parse_args()
    output = args.output.absolute()
    if _path_has_link_component(output) or output.exists():
        raise ValueError('Yeni ve bağlantısız test sonuç dosyası gerekli.')
    result = run(args.artifact, args.receipt, args.plan, confirmed_guest=args.disposable_guest)
    write(output, result, exclusive=True)
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
