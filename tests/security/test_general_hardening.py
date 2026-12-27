"""New cross-platform synthetic cases for the engineering hardening batch."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest

from tests.fixtures.pe_structure_fixture import structured_pe


@pytest.mark.parametrize('machine,expected', [(0x14c,'x86'), (0x8664,'x64'), (0xaa64,'arm64')])
def test_structural_pe_accepts_expected_machine(tmp_path, machine, expected):
    from windows_pe_structure import validate_pe_structure
    artifact = tmp_path/'setup.exe'
    artifact.write_bytes(structured_pe(machine))
    assert validate_pe_structure(artifact) == expected


@pytest.mark.parametrize('payload', [b'MZ', structured_pe()[:200], structured_pe()[:600],
                                     structured_pe(0xffff), structured_pe(dll=True)])
def test_structural_pe_rejects_truncated_wrong_kind_and_arch(tmp_path, payload):
    from windows_pe_structure import validate_pe_structure
    artifact = tmp_path/'setup.exe'
    artifact.write_bytes(payload)
    with pytest.raises(ValueError):
        validate_pe_structure(artifact)


def test_queue_concurrent_writers_preserve_all_jobs(tmp_path):
    from common_operation_queue import OperationQueue
    path = tmp_path/'queue.json'
    code = ('import sys; from pathlib import Path; '
            'sys.path.insert(0, str(Path.cwd() / "packpilot_core" / "modules")); '
            'from common_operation_queue import OperationQueue; '
            'q=OperationQueue(sys.argv[1]); '
            '[q.submit("app", "build", ["source"]) for _ in range(20)]')
    root = Path(__file__).resolve().parents[2]
    processes = [subprocess.Popen([sys.executable, '-c', code, str(path)], cwd=root) for _ in range(4)]
    try:
        assert all(p.wait(timeout=40) == 0 for p in processes)
        jobs = OperationQueue(path).list()
        assert len(jobs) == len({j['id'] for j in jobs}) == 80
    finally:
        for p in processes:
            if p.poll() is None:
                p.kill(); p.wait()


def test_key_creation_collision_does_not_delete_existing_key(tmp_path, monkeypatch):
    import signing_manager as sm
    dest = tmp_path/'release.key'
    pub = dest.with_suffix('.pub.pem')
    original = sm.os.open
    def collision(path, flags, *args, **kwargs):
        if Path(path) == pub:
            pub.write_bytes(b'other process public key')
            raise FileExistsError(str(path))
        return original(path, flags, *args, **kwargs)
    monkeypatch.setattr(sm.os, 'open', collision)
    with pytest.raises(FileExistsError):
        sm.generate_unique_key(tmp_path/'config.json', 'example', dest)
    assert not dest.exists()
    assert pub.read_bytes() == b'other process public key'


def test_download_streams_in_bounded_chunks_and_removes_failed_stage(tmp_path, monkeypatch):
    import secure_update as update
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    k = Ed25519PrivateKey.generate()
    p = k.public_key()
    (tmp_path/'publisher.pem').write_bytes(p.public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
    policy = {'schema':1,'app':'PackPilot','repository':'owner/releases','public_key':'publisher.pem',
              'key_sha256':hashlib.sha256(p.public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)).hexdigest()}
    path = tmp_path/'policy.json'; path.write_text(json.dumps(policy))
    payload = b'abc' * 800000
    data = {'schema':1,'app':'PackPilot','version':'2.0.0','tag':'PackPilot-v2.0.0',
            'name':'Setup.exe','size':len(payload),'sha256':hashlib.sha256(payload).hexdigest()}
    raw = json.dumps(data).encode(); candidate = {'raw':raw,'signature':k.sign(raw).hex().encode()}
    from io import BytesIO
    calls = []
    class Response(BytesIO):
        def read(self,n):
            calls.append(n)
            assert 0 < n <= 1024 * 1024
            return super().read(n)
    monkeypatch.setattr(update,'build_opener',lambda *args: SimpleNamespace(open=lambda *a,**kw:Response(payload)))
    directory = update.stage(path,'1.0.0',tmp_path/'downloads',candidate)
    assert update.verify_staged(path,'1.0.0',directory).read_bytes() == payload
    assert len(calls) >= 4
    monkeypatch.setattr(update,'build_opener',lambda *args:SimpleNamespace(open=lambda *a,**kw:Response(payload+b'!')))
    with pytest.raises(ValueError,match='boyut sınırı'):
        update.stage(path,'1.0.0',tmp_path/'failed',candidate)
    assert not (tmp_path/'failed').exists()


def test_workspace_targets_not_mistaken_for_independent_snapshots(tmp_path):
    from source_profile_core import resolve_card_profile
    from rust_windows_adapter import plan
    from tests.packaging.test_rust_packaging_adapter import write
    root=tmp_path/'src'
    write(root,'Cargo.toml','[workspace]\nmembers=["apps/*"]\n')
    write(root,'Cargo.lock','version=3')
    for name in ('one','two'):
        write(root,f'apps/{name}/Cargo.toml',f'[package]\nname="{name}"\nversion="1.0.0"\n')
        write(root,f'apps/{name}/src/main.rs','fn main(){}')
    names={p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}
    profile=resolve_card_profile(names,lambda n:(root/n).read_bytes())
    assert profile['_application_components']==[]
    assert profile['_rust_recipe_choices']==['apps/one/Cargo.toml#one','apps/two/Cargo.toml#two']
    assert plan(root,tmp_path/'out')['selection_required']
    result=plan(root,tmp_path/'out','apps/two/Cargo.toml#two')
    assert not result['issues']
    assert str(root/'apps/two/Cargo.toml') in result['steps'][0]


def test_version_probe_is_explicit_and_shell_free(tmp_path):
    from tool_check import probe_versions
    rustc = tmp_path/'rustc.exe'; rustc.touch()
    calls=[]
    def run(args,**kw):
        calls.append((args,kw))
        return SimpleNamespace(returncode=0, stdout='rustc 1.90.0\nhost: x86_64-pc-windows-msvc\n',stderr='')
    data=probe_versions({'rustc':{'installed':True,'path':str(rustc)}},run=run)
    assert data['rustc']['version']=='1.90.0'
    assert data['rustc']['host_target']=='x86_64-pc-windows-msvc'
    assert calls[0][0]==[str(rustc),'-vV'] and calls[0][1]['shell'] is False
