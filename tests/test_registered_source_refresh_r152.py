"""Regression guards for nonblocking registered GitHub source refresh."""
import ast
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

from github_logo_cache import github_logo
from source_inspection_worker import inspection_failure

ROOT = Path(__file__).resolve().parents[1]


def test_github_tree_head_unavailable_uses_default_branch(tmp_path):
    calls = []
    def fake_run(command, **kwargs):
        target = command[-1]
        calls.append(target)
        if 'trees/HEAD' in target:
            raise subprocess.CalledProcessError(1, command)
        if target == 'repos/owner/demo':
            return SimpleNamespace(stdout=json.dumps({'default_branch': 'release/v2'}).encode())
        if 'trees/release%2Fv2' in target:
            return SimpleNamespace(stdout=json.dumps({'tree': [{'type': 'blob', 'path': 'assets/app.ico'}]}).encode())
        return SimpleNamespace(stdout=b'\x00\x00\x01\x00' + b'12345678')
    icon = github_logo('owner/demo', 'gh-owner-demo', runner=fake_run, cache_root=tmp_path)
    assert Path(icon).is_file()
    assert 'repos/owner/demo/git/trees/release%2Fv2?recursive=1' in calls


def test_github_icon_raw_rejected_falls_back_to_bounded_base64(tmp_path):
    from base64 import b64encode
    image = b'\x89PNG\r\n\x1a\n12345'
    def fake_run(command, **kwargs):
        if 'trees/HEAD' in command[-1]:
            return SimpleNamespace(stdout=b'{"tree":[{"type":"blob","path":"assets/icon.png"}]}')
        if '-H' in command:
            return SimpleNamespace(stdout=b'{"message":"not raw"}')
        return SimpleNamespace(stdout=json.dumps({'type': 'file', 'encoding': 'base64', 'size': len(image), 'content': b64encode(image).decode()}).encode())
    icon = github_logo('owner/demo', 'gh-owner-demo', runner=fake_run, cache_root=tmp_path)
    assert Path(icon).read_bytes() == image


def test_untrusted_icon_payload_with_wrong_size_is_rejected(tmp_path):
    def fake_run(command, **kwargs):
        if 'trees/HEAD' in command[-1]:
            return SimpleNamespace(stdout=b'{"tree":[{"type":"blob","path":"assets/icon.png"}]}')
        if '-H' in command:
            return SimpleNamespace(stdout=b'broken')
        return SimpleNamespace(stdout=b'{"type":"file","encoding":"base64","size":999,"content":"aGVsbG8="}')
    assert github_logo('owner/demo', 'gh-owner-demo', runner=fake_run, cache_root=tmp_path) is None


def test_github_inspection_errors_have_safe_actionable_status():
    # Generic failures have stable diagnostics and must not expose CLI details.
    assert 'GitHub' in inspection_failure('github', ValueError('error'))
    assert 'dosya ağacı' in inspection_failure('github', ValueError('Depo ağacı eksik veya çok büyük'))
    assert 'zaman aşımı' in inspection_failure('github', TimeoutError('timeout'))
    assert 'PRIVATE_TOKEN' not in inspection_failure('github', ValueError('PRIVATE_TOKEN'))


def test_registered_project_refresh_is_async_and_keeps_repository_identity():
    source = (ROOT / 'src/ui/recovery_panel.py').read_text(encoding='utf-8')
    tree = ast.parse(source)
    classes = {n.name: n for n in tree.body if isinstance(n, ast.ClassDef)}
    worker = classes['RegisteredSourceRefreshWorker']
    assert any(isinstance(base, ast.Name) and base.id == 'QThread' for base in worker.bases)
    methods = {n.name: n for n in classes['RecoveryPanel'].body if isinstance(n, ast.FunctionDef)}
    assert {'_fetch_source_facts', '_source_facts_ready', 'refresh_selected_source'} <= methods.keys()
    result_code = ast.get_source_segment(source, methods['_source_facts_ready'])
    assert "project.get('repository') != repository" in result_code
    assert "source_facts" in result_code
    assert "save_project" in result_code
    assert 'self._fetch_source_facts(record)' in source
    assert "QPushButton('Kaynak bilgisini yenile')" in source
