import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace
import pytest
from next_runtime_checks import verify_next_resolution


def runtime(tmp_path):
    server=tmp_path/'server'
    server.mkdir()
    (server/'server.js').write_text('// entry')
    for module in ('next','react','react-dom'):
        folder=server/'node_modules'/module
        folder.mkdir(parents=True)
        (folder/'package.json').write_text(json.dumps({'name':module,'main':'index.js'}))
        (folder/'index.js').write_text('throw new Error("module must not execute");')
    internal=server/'node_modules/next/dist/server/lib'
    internal.mkdir(parents=True)
    (internal/'start-server.js').write_text('throw new Error("must not execute");')
    return server


def run(command, cwd, **options):
    return subprocess.run(command,cwd=cwd,check=True,capture_output=True,**options)


def test_actual_node_resolves_delivered_modules_without_executing_them(tmp_path):
    node=shutil.which('node.exe') or shutil.which('node')
    if not node: pytest.skip('Node unavailable')
    evidence=verify_next_resolution(node,runtime(tmp_path),runner=run,cwd=tmp_path,env=None)
    assert evidence['dependency_resolution_verified'] is True
    assert evidence['launch_tested'] is False


def test_package_metadata_alone_does_not_prove_next_runtime(tmp_path):
    node=shutil.which('node.exe') or shutil.which('node')
    if not node: pytest.skip('Node unavailable')
    server=runtime(tmp_path)
    (server/'node_modules/next/dist/server/lib/start-server.js').unlink()
    with pytest.raises(subprocess.CalledProcessError):
        verify_next_resolution(node,server,runner=run,cwd=tmp_path,env=None)


def test_source_tests_do_not_bypass_required_compiled_behavior(tmp_path):
    from generic_exe import completed_project_checks
    args=SimpleNamespace(compiled_test_contract_sha256='required',preverified_project_recipe={},compiled_test_evidence=None)
    with pytest.raises(ValueError,match='davranış testleri'):
        completed_project_checks(args,tmp_path,{})
