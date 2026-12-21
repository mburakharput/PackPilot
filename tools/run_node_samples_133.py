"""Approved local npm examples; never installs a Setup or publishes a package."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from generic_exe import verify_result
from process_tree import run_owned_command
from tools.run_adapter_samples_133 import write


def sample(root, kind, versions):
    root.mkdir()
    name = 'PilotageElectron133' if kind == 'electron' else 'PilotageNext133'
    metadata = dict(owner='mburakharput', version='1.3.3',
                    url='https://github.com/mburakharput/PackPilot',
                    app_id='Pilotage.AdapterSamples.' + kind,
                    description=kind + ' validation sample', license_file='LICENSE.txt')
    package = dict(name=name.lower(), version='1.3.3', private=True,
                   description=metadata['description'], author='mburakharput')
    write(root / 'LICENSE.txt', 'Package Pilotage validation sample. For testing only.\n')
    write(root / 'math.cjs', 'exports.add = (a,b) => a+b;\n')
    if kind == 'electron':
        shutil.copy2(ROOT / 'assets/packpilot.ico', root / 'app.ico')
        package.update(main='main.cjs', devDependencies={p: versions[p] for p in ('electron', 'electron-builder')},
                       scripts={'build': 'electron-builder --win --publish never', 'test': 'node test.cjs'}, build={
                           'appId': metadata['app_id'], 'productName': name, 'executableName': name,
                           'asar': True, 'forceCodeSigning': False,
                           'files': ['main.cjs', 'math.cjs', 'index.html', 'package.json'],
                           'win': {'target': ['dir'], 'icon': 'app.ico'}})
        write(root / 'index.html', '<!doctype html><html><body><h1 id="value">42</h1></body></html>')
        write(root / 'test.cjs', "const a=require('node:assert/strict'); const {add}=require('./math.cjs'); a.equal(add(19,23),42); a.equal(add(-2,2),0); console.log('PROJECT_TESTS=passed');")
        write(root / 'main.cjs', '''const {app,BrowserWindow}=require('electron');
const {add}=require('./math.cjs');
app.whenReady().then(async()=>{
  if(add(19,23)!==42 || add(-2,2)!==0) throw Error('arithmetic');
  const win=new BrowserWindow({show:false,webPreferences:{sandbox:true,contextIsolation:true,nodeIntegration:false}});
  await win.loadFile('index.html');
  if(await win.webContents.executeJavaScript('document.getElementById("value").textContent')!=='42') throw Error('DOM');
  process.stdout.write('ELECTRON_SELF_CHECK=passed\\n',()=>app.exit(0));
}).catch(e=>{console.error(e);app.exit(1)});
''')
        write(root / 'pilotage-launch-check.json', json.dumps({'args': ['--self-check'], 'timeout_seconds': 60, 'expected_exit_code': 0}))
        write(root / 'pilotage-executable-tests.json', json.dumps({'schema': 1, 'cases': [
            {'args': ['--self-check'], 'expected_exit_code': 0, 'stdout_contains': 'ELECTRON_SELF_CHECK=passed'}]}))
    else:
        metadata['web_output'] = 'out'
        package.update(dependencies={p: versions[p] for p in ('next', 'react', 'react-dom')},
                       scripts={'build': 'next build', 'test': 'node test.cjs'})
        write(root / 'next.config.mjs', "export default {output:'export'};\n")
        write(root / 'app/layout.js', 'export default function Layout({children}) {return <html><body>{children}</body></html>;}')
        write(root / 'app/page.js', "import math from '../math.cjs'; export default function Page(){return <h1 id='value'>{math.add(19,23)}</h1>;}")
        write(root / 'public/probe.txt', 'NEXT_PUBLIC_RESOURCE=passed\n')
        write(root / 'test.cjs', '''const a=require('node:assert/strict'),fs=require('node:fs');
a.match(fs.readFileSync('out/index.html','utf8'),/id="value">42/);
a.equal(fs.readFileSync('out/probe.txt','utf8').trim(),'NEXT_PUBLIC_RESOURCE=passed');
a.ok(fs.readdirSync('out/_next/static',{recursive:true}).some(p=>p.endsWith('.js')));
console.log('NEXT_EXPORT_TESTS=passed');
''')
    write(root / 'package.json', json.dumps(package, indent=2))
    write(root / 'pilotage-package.json', json.dumps(metadata, indent=2))
    return name


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--report-dir', type=Path, required=True)
    parser.add_argument('--only', choices=['electron', 'nextjs'], nargs='+', default=['electron', 'nextjs'])
    args = parser.parse_args()
    report = args.report_dir.absolute()
    report.mkdir(parents=True, exist_ok=True)
    (report / 'sources').mkdir()
    env = {**os.environ, 'PYTHONUTF8': '1', 'PYTHONIOENCODING': 'utf-8',
           'NEXT_TELEMETRY_DISABLED': '1', 'CSC_IDENTITY_AUTO_DISCOVERY': 'false'}
    for key in ('CSC_LINK', 'CSC_KEY_PASSWORD', 'WIN_CSC_LINK', 'WIN_CSC_KEY_PASSWORD'):
        env.pop(key, None)
    npm = shutil.which('npm.cmd')
    if not npm:
        raise ValueError('npm.cmd bulunamadı')
    results = []
    for kind in args.only:
        log = report / (kind + '.log')
        result = dict(technology=kind, status='failed', installation_executed=False, log=str(log))
        print('ADAPTER_SAMPLE_STARTED=' + kind, flush=True)
        try:
            with log.open('w', encoding='utf-8') as stream:
                versions = {}
                for pkg in (('electron', 'electron-builder') if kind == 'electron' else ('next', 'react', 'react-dom')):
                    process = run_owned_command([npm, 'view', pkg, 'version', '--json', '--registry=https://registry.npmjs.org'],
                                                cwd=ROOT, env=env, stdout=-1, stderr=stream, timeout=120, check=True)
                    version = json.loads(process.stdout)
                    if not isinstance(version, str) or not re.fullmatch(r'\d+\.\d+\.\d+', version):
                        raise ValueError('Kararlı tam sürüm doğrulanamadı: ' + pkg)
                    versions[pkg] = version
                result['versions'] = versions
                source = report / 'sources' / kind
                name = sample(source, kind, versions)
                run_owned_command([npm, 'install', '--package-lock-only', '--ignore-scripts', '--no-audit', '--no-fund',
                                   '--registry=https://registry.npmjs.org'], cwd=source, env=env,
                                  stdout=stream, stderr=stream, timeout=600, check=True)
                output = report / 'outputs' / kind
                output.mkdir(parents=True)
                process = run_owned_command([sys.executable, str(ROOT / 'src' / 'packaging' / 'generic_exe.py'), '--source', str(source),
                                             '--output', str(output), '--name', name, '--version', '1.3.3',
                                             '--publisher', 'mburakharput', '--package-format',
                                             'setup' if kind == 'electron' else 'auto', '--authorized'],
                                            cwd=ROOT, env=env, stdout=stream, stderr=stream, timeout=2400, check=False)
            result['exit_code'] = process.returncode
            if process.returncode:
                raise ValueError('Adapter returned exit code ' + str(process.returncode))
            final = next(line for line in reversed(log.read_text(encoding='utf-8').splitlines())
                         if line.startswith('FINAL_OUTPUT_VERIFIED='))
            artifact = verify_result(json.loads(final.split('=', 1)[1]))
            if not artifact.absolute().is_relative_to(output):
                raise ValueError('Unexpected artifact path')
            receipt_path = output / '.pilotage-receipts' / (artifact.parent.name + '.json')
            receipt = json.loads(receipt_path.read_bytes())
            if receipt.get('cleanup', {}).get('status') != 'completed' or receipt.get('tests_passed') is not True:
                raise ValueError('Project tests or cleanup not verified')
            if kind == 'electron' and not (receipt.get('runtime_smoke_passed') and receipt.get('compiled_test_evidence', {}).get('passed')):
                raise ValueError('Electron compiled behavior not verified')
            result.update(status='passed', artifact=str(artifact), sha256=hashlib.sha256(artifact.read_bytes()).hexdigest(),
                          receipt=str(receipt_path), runtime_evidence=receipt.get('runtime_payload_evidence'))
        except Exception as exc:
            result['reason'] = str(exc)
        results.append(result)
        write(report / 'sonuclar.json', json.dumps(results, ensure_ascii=False, indent=2))
        print('ADAPTER_SAMPLE_RESULT=' + json.dumps(result, ensure_ascii=True), flush=True)
    return 0 if all(r['status'] == 'passed' for r in results) else 1


if __name__ == '__main__':
    raise SystemExit(main())
