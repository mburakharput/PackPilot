import copy
import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from build_contracts import DELIVERABLES, resolve_contract
from common_operation_queue import OperationQueue
from contract_queue_bridge import enqueue_contract, execute_queued_contract
from contract_delta_draft import (prepare_delta_draft_plan, recheck_delta_draft_plan,
                                  stage_delta_draft, draft_approval_text)

REPO = 'trusted/release-repo'
RID = 123456


class FakeGitHub:
    def __init__(self):
        self.data = None
        self.files = {}
        self.calls = []

    def __call__(self, *args):
        self.calls.append(args)
        if args[0] == 'api':
            if self.data is None:
                raise subprocess.CalledProcessError(1, 'gh', stderr='HTTP 404 Not Found')
            return json.dumps(self.data)
        if args[:2] == ('release', 'create'):
            assert '--draft' in args
            self.data = {'tag_name': args[2], 'draft': True, 'prerelease': False, 'assets': []}
        elif args[:2] == ('release', 'upload'):
            for raw in args[3:args.index('--repo')]:
                path = Path(raw)
                self.files[path.name] = path.read_bytes()
            self.data['assets'] = [{'name': n} for n in self.files]
        elif args[:2] == ('release', 'download'):
            folder = Path(args[args.index('--dir') + 1])
            for name, data in self.files.items():
                (folder / name).write_bytes(data)
        else:
            raise AssertionError(args)
        return ''


def ctx(tmp_path):
    q = OperationQueue(tmp_path/'queue.json')
    c = resolve_contract('delta', {'full': True, 'delta': True, 'patch_exe': False},
                         app_id='tr.example', base_version='1.0.0', target_version='1.0.1')
    job = enqueue_contract(q, c)
    output = tmp_path/'out'
    output.mkdir()
    def produce(contract):
        items = {}
        names = ['tr.example-1.0.1-delta.zip', 'tr.example-1.0.1-delta.json',
                 'tr.example-1.0.1-delta.json.sig']
        for role, name in zip(DELIVERABLES['delta'], names):
            f = output/name
            f.write_bytes((role+' signed example').encode())
            items[role] = f
        return items
    def verify(contract, assets):
        return contract.app_id == 'tr.example' and all(Path(v).is_file() for v in assets.values())
    execute_queued_contract(q, tmp_path/'receipts', producers={'delta': produce}, verifiers={'delta': verify})
    kwargs = {'verifiers': {'delta': verify}, 'repository_id': RID,
              'release_layout': lambda app, version: SimpleNamespace(release_repository=REPO, tag=app+'-v'+version),
              'repository_resolver': lambda x: {'id': x, 'repository': REPO}}
    plan = prepare_delta_draft_plan(q, tmp_path/'receipts', job, **kwargs)
    return q, tmp_path/'receipts', plan, kwargs


def stage(q, receipts, plan, kwargs, fake, approval=None):
    return stage_delta_draft(plan, q, receipts, **{k:v for k,v in kwargs.items() if k != "repository_id"}, api=fake,
                             approval=approval if approval is not None else draft_approval_text(plan))


def test_delta_only_explicit_draft_and_remote_hashes(tmp_path):
    q, receipts, plan, kw = ctx(tmp_path)
    fake = FakeGitHub()
    assert len(plan['files']) == 3
    assert all('setup' not in x['role'] for x in plan['files'])
    result = stage(q, receipts, plan, kw, fake)
    assert result['draft_verified'] is True and result['published'] is False
    assert any(c[:2] == ('release', 'create') and '--draft' in c for c in fake.calls)
    assert not any('publish' in c or 'edit' in c for c in fake.calls)
    assert stage(q, receipts, plan, kw, fake)['draft_verified']
    assert len([c for c in fake.calls if c[:2] == ('release', 'upload')]) == 1


def test_no_draft_without_exact_approval(tmp_path):
    q, receipts, plan, kw = ctx(tmp_path)
    fake = FakeGitHub()
    with pytest.raises(ValueError, match='onayı'):
        stage(q, receipts, plan, kw, fake, approval='EVET')
    assert fake.calls == []


def test_tampered_plan_rejected_before_remote_calls(tmp_path):
    q, receipts, plan, kw = ctx(tmp_path)
    bad = copy.deepcopy(plan)
    bad['tag'] = 'other-v1.0.1'
    fake = FakeGitHub()
    with pytest.raises(ValueError):
        stage(q, receipts, bad, kw, fake)
    assert fake.calls == []


def test_modified_files_rejected_before_remote_calls(tmp_path):
    q, receipts, plan, kw = ctx(tmp_path)
    Path(plan['files'][0]['path']).write_bytes(b'modified')
    fake = FakeGitHub()
    with pytest.raises(ValueError):
        stage(q, receipts, plan, kw, fake)
    assert fake.calls == []


def test_wrong_repository_id_rejected(tmp_path):
    q, receipts, plan, kw = ctx(tmp_path)
    with pytest.raises(ValueError, match='deposuyla'):
        prepare_delta_draft_plan(q, receipts, plan['job_id'], verifiers=kw['verifiers'],
            repository_id=RID,
            release_layout=kw['release_layout'],
            repository_resolver=lambda x: {'id': x, 'repository': 'evil/repo'})


def test_published_or_prerelease_rejected(tmp_path):
    q, receipts, plan, kw = ctx(tmp_path)
    for draft, prerelease in [(False, False), (True, True)]:
        fake = FakeGitHub()
        fake.data = {'tag_name': plan['tag'], 'draft': draft,
                     'prerelease': prerelease, 'assets': []}
        with pytest.raises(ValueError):
            stage(q, receipts, plan, kw, fake)
        assert not any(c[:2] in [('release','create'),('release','upload')] for c in fake.calls)


def test_wrong_remote_content_rejected(tmp_path):
    q, receipts, plan, kw = ctx(tmp_path)
    fake = FakeGitHub()
    fake.data = {'tag_name': plan['tag'], 'draft': True, 'prerelease': False,
                 'assets': [{'name': item['name']} for item in plan['files']]}
    fake.files = {item['name']: b'wrong' for item in plan['files']}
    with pytest.raises(ValueError, match='bütünlüğü'):
        stage(q, receipts, plan, kw, fake)
    assert not any(c[:2] == ('release','upload') for c in fake.calls)


def test_partial_draft_is_not_overwritten(tmp_path):
    q, receipts, plan, kw = ctx(tmp_path)
    fake = FakeGitHub()
    fake.data = {'tag_name':plan['tag'], 'draft': True, 'prerelease':False,
                 'assets':[{'name':plan['files'][0]['name']}]}
    fake.files = {plan['files'][0]['name']:b'data'}
    with pytest.raises(ValueError, match='listesi'):
        stage(q, receipts, plan, kw, fake)
    assert not any(c[:2] == ('release','upload') for c in fake.calls)


def test_wrong_contract_rejected(tmp_path):
    q, receipts, plan, kw = ctx(tmp_path)
    bad = copy.deepcopy(plan)
    bad['contract']['effective'] = 'FULL_SETUP'
    with pytest.raises(ValueError):
        recheck_delta_draft_plan(bad, q, receipts, **{k:v for k,v in kw.items() if k != "repository_id"})


def test_cli_rejects_unpinned_public_key(tmp_path):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization
    from contract_delta_draft_cli import delta_verifier
    private = Ed25519PrivateKey.generate()
    public = tmp_path/'pub.pem'
    public.write_bytes(private.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
    capability = tmp_path/'cap.json'
    capability.write_bytes(b'{}')
    signature = tmp_path/'cap.sig'
    signature.write_bytes(private.sign(b'{}'))
    with pytest.raises(ValueError, match='parmak izi'):
        delta_verifier(capability, signature, public, tmp_path/'updater.exe',
                       expected_fingerprint='0'*64)


def test_cli_requires_existing_registered_trust_profile(tmp_path, monkeypatch):
    from contract_delta_draft_cli import main
    queue, receipts, plan, _ = ctx(tmp_path)
    config = tmp_path/'profile.json'
    config.write_text(json.dumps({'schema': 1, 'applications': {}}))
    inputs = [
        '--queue-file', str(queue.path), '--receipt-dir', str(receipts),
        '--job-id', plan['job_id'], '--repository-id', str(RID),
        '--capability', str(config), '--capability-signature', str(config),
        '--public-key', str(config), '--installed-updater', str(config),
        '--trust-profile', str(config)]
    assert main(inputs) == 1
