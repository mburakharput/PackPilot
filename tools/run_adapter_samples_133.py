"""Small real adapter builds. Executes sample self-checks, never installers."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from generic_exe import verify_result
from packaging_contract import verify_pe_metadata
from process_tree import run_owned_command


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding='utf-8')


def sample(root, kind):
    names = {'dotnet': 'PilotageDotNet133', 'cpp': 'PilotageCpp133', 'java': 'PilotageJava133'}
    name = names[kind]
    root.mkdir()
    shutil.copy2(ROOT / 'assets' / 'packpilot.ico', root / 'app.ico')
    metadata = {'owner': 'mburakharput', 'version': '1.3.3',
                'url': 'https://github.com/mburakharput/PackPilot',
                'app_id': 'Pilotage.AdapterSamples.' + kind,
                'description': kind + ' adapter validation sample', 'license_file': 'LICENSE.txt'}
    write(root / 'VERSION.txt', '1.3.3\n')
    write(root / 'LICENSE.txt', 'Package Pilotage validation sample. For testing only.\n')
    write(root / 'pilotage-launch-check.json', json.dumps(
        {'args': ['--self-check'], 'timeout_seconds': 45, 'expected_exit_code': 0}))
    write(root / 'pilotage-executable-tests.json', json.dumps({'schema': 1, 'cases': [
        {'args': ['--self-check'], 'expected_exit_code': 0, 'stdout_contains': kind.upper() + '_SELF_CHECK=passed'}]}))
    if kind == 'dotnet':
        write(root / (name + '.csproj'), '''<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup>
<OutputType>Exe</OutputType><TargetFramework>net10.0</TargetFramework><UseAppHost>true</UseAppHost>
<SelfContained>false</SelfContained><Version>1.3.3</Version><Company>mburakharput</Company>
<AssemblyName>PilotageDotNet133</AssemblyName><ApplicationIcon>app.ico</ApplicationIcon>
</PropertyGroup></Project>''')
        write(root / 'Program.cs', '''using System;
class App {
  static int Add(int a, int b) => checked(a + b);
  static int Main(string[] args) {
    if (Add(19,23) != 42 || Add(-2,2) != 0) return 1;
    Console.WriteLine("DOTNET_SELF_CHECK=passed"); return 0;
  }
}
''')
    elif kind == 'cpp':
        write(root / 'CMakeLists.txt', '''cmake_minimum_required(VERSION 3.20)
project(PilotageCpp133 VERSION 1.3.3 LANGUAGES CXX RC)
set(APP_ICON "${CMAKE_CURRENT_SOURCE_DIR}/app.ico")
configure_file(app.rc.in "${CMAKE_CURRENT_BINARY_DIR}/app.rc" @ONLY)
add_executable(PilotageCpp133 main.cpp "${CMAKE_CURRENT_BINARY_DIR}/app.rc")
set_property(TARGET PilotageCpp133 PROPERTY MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
''')
        write(root / 'main.cpp', '''#include <cstdio>
int add(int a, int b) { return a + b; }
int main() {
  if (add(19,23) != 42 || add(-2,2) != 0) return 1;
  std::puts("CPP_SELF_CHECK=passed"); return 0;
}
''')
        write(root / 'app.rc.in', '''#include <windows.h>
1 ICON "@APP_ICON@"
1 VERSIONINFO
FILEVERSION 1,3,3,0
PRODUCTVERSION 1,3,3,0
FILEOS VOS_NT_WINDOWS32
FILETYPE VFT_APP
BEGIN
 BLOCK "StringFileInfo"
 BEGIN
  BLOCK "040904B0"
  BEGIN
   VALUE "CompanyName", "mburakharput\\0"
   VALUE "FileDescription", "C++ adapter validation sample\\0"
   VALUE "FileVersion", "1.3.3\\0"
   VALUE "ProductName", "PilotageCpp133\\0"
   VALUE "ProductVersion", "1.3.3\\0"
  END
 END
 BLOCK "VarFileInfo"
 BEGIN
  VALUE "Translation", 0x409, 1200
 END
END
''')
    else:
        metadata['java'] = {'source_dir': 'src', 'main_jar': 'App.jar', 'main_class': 'demo.App', 'console': True}
        write(root / 'src/demo/App.java', '''package demo;
public class App {
  static int add(int a, int b) { return Math.addExact(a,b); }
  public static void main(String[] args) {
    if (add(19,23) != 42 || add(-2,2) != 0) throw new IllegalStateException("self-check failed");
    System.out.println("JAVA_SELF_CHECK=passed");
  }
}
''')
    write(root / 'pilotage-package.json', json.dumps(metadata, indent=2))
    return name


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--report-dir', type=Path, required=True)
    parser.add_argument('--only', choices=('dotnet', 'cpp', 'java'), nargs='+', default=['dotnet', 'cpp', 'java'])
    args = parser.parse_args()
    report = args.report_dir.absolute()
    report.mkdir(parents=True, exist_ok=True)
    sources = report / 'sources'
    sources.mkdir()
    env = {**os.environ, 'PYTHONUTF8': '1', 'PYTHONIOENCODING': 'utf-8',
           'DOTNET_CLI_TELEMETRY_OPTOUT': '1', 'DOTNET_NOLOGO': '1'}
    results = []
    for kind in args.only:
        source = sources / kind
        name = sample(source, kind)
        output = report / 'outputs' / kind
        output.mkdir(parents=True)
        log = report / (kind + '.log')
        result = {'technology': kind, 'status': 'failed', 'log': str(log), 'installation_executed': False}
        print('ADAPTER_SAMPLE_STARTED=' + kind, flush=True)
        try:
            with log.open('w', encoding='utf-8') as stream:
                process = run_owned_command([
                    sys.executable, str(ROOT / 'src' / 'packaging' / 'generic_exe.py'), '--source', str(source),
                    '--output', str(output), '--name', name, '--version', '1.3.3',
                    '--publisher', 'mburakharput', '--package-format', 'setup', '--authorized',
                ], cwd=ROOT, env=env, stdout=stream, stderr=stream, timeout=1200, check=False)
            result['exit_code'] = process.returncode
            if process.returncode != 0:
                raise ValueError('Adapter returned exit code ' + str(process.returncode))
            lines = log.read_text(encoding='utf-8', errors='replace').splitlines()
            final = next(line for line in reversed(lines) if line.startswith('FINAL_OUTPUT_VERIFIED='))
            final = json.loads(final.split('=', 1)[1])
            artifact = verify_result(final)
            if not artifact.absolute().is_relative_to(output):
                raise ValueError('Unexpected artifact path')
            receipt_path = output / '.pilotage-receipts' / (artifact.parent.name + '.json')
            receipt = json.loads(receipt_path.read_bytes())
            verify_pe_metadata(artifact, receipt['delivery'])
            if (receipt.get('runtime_smoke_passed') is not True or receipt.get('cleanup', {}).get('status') != 'completed'
                    or receipt.get('tests_passed') is not True
                    or not receipt.get('compiled_test_evidence', {}).get('passed')):
                raise ValueError('Sample self-check or cleanup not verified')
            if receipt['delivery']['format'] != 'setup' or receipt['delivery']['architecture'] != 'x64':
                raise ValueError('Unexpected delivery format or target architecture')
            result.update(status='passed', artifact=str(artifact), sha256=hashlib.sha256(artifact.read_bytes()).hexdigest(),
                          receipt=str(receipt_path), runtime_evidence=receipt.get('runtime_payload_evidence'),
                          project_tests=receipt.get('tests_passed'), compiled_self_check_passed=True,
                          license_sha256=receipt['delivery'].get('license_sha256'))
        except (OSError, ValueError, StopIteration, KeyError, subprocess.SubprocessError) as exc:
            result['reason'] = str(exc)
        results.append(result)
        write(report / 'sonuclar.json', json.dumps(results, ensure_ascii=False, indent=2))
        print('ADAPTER_SAMPLE_RESULT=' + json.dumps(result, ensure_ascii=True), flush=True)
    return 0 if all(item['status'] == 'passed' for item in results) else 1


if __name__ == '__main__':
    raise SystemExit(main())
