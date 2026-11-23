import hashlib
import io
import json
import subprocess
import unittest
from unittest.mock import patch
from github_sync import REPOSITORIES
import zipfile
from runner_artifact_download import download_candidate

COMMIT = 'a' * 40
RUN = 42
ART = 52

def make_zip():
    output = io.BytesIO()
    with zipfile.ZipFile(output, 'w') as z:
        z.writestr('setup.exe', b'test')
    return output.getvalue()

class FakeProc:
    def __init__(self, data, exitcode=0):
        self.stdout = io.BytesIO(data)
        self.exitcode = exitcode
    def wait(self): return self.exitcode
    def kill(self): pass

class DownloadTests(unittest.TestCase):
    def setUp(self):
        registry = patch.dict(REPOSITORIES, {'rundows': 'test-owner/rundows'})
        registry.start()
        self.addCleanup(registry.stop)
        self.data = make_zip()
        self.digest = hashlib.sha256(self.data).hexdigest()
        self.run = {'id': RUN, 'event': 'workflow_dispatch', 'status': 'completed', 'conclusion': 'success', 'head_sha': COMMIT}
        self.artifact = {'id': ART, 'expired': False, 'workflow_run': {'id': RUN}, 'digest': 'sha256:' + self.digest}
        self.stream_calls = []
    def call(self, args, **kwargs):
        if '/artifacts?' in args[-1]:
            obj = {'artifacts': [self.artifact]}
        else:
            obj = self.run
        return subprocess.CompletedProcess(args, 0, json.dumps(obj), '')
    def stream(self, args):
        self.stream_calls.append(args)
        return FakeProc(self.data)
    def do(self, **kwargs):
        return download_candidate('rundows', RUN, ART, COMMIT, call=self.call, stream_factory=self.stream, **kwargs)
    def test_valid_download_not_trusted_or_publishable(self):
        result = self.do()
        self.assertTrue(result['downloaded'])
        self.assertFalse(result['release_eligible'])
        self.assertFalse(result['independent_digest_verified'])
        self.assertTrue(result['temporary_sources_deleted'])
        self.assertEqual(len(self.stream_calls), 1)
    def test_independent_digest(self):
        self.assertTrue(self.do(independent_sha256=self.digest)['independent_digest_verified'])
    def test_conflicting_independent_digest_prevents_download(self):
        with self.assertRaisesRegex(ValueError, 'çelişiyor'):
            self.do(independent_sha256='f'*64)
        self.assertFalse(self.stream_calls)

    def test_bad_commit_prevents_download(self):
        self.run['head_sha'] = 'b'*40
        with self.assertRaisesRegex(ValueError, 'commit'): self.do()
        self.assertFalse(self.stream_calls)
    def test_wrong_artifact_prevents_download(self):
        self.artifact['id'] = 55
        with self.assertRaisesRegex(ValueError, 'Artifact'): self.do()
        self.assertFalse(self.stream_calls)
    def test_expired_prevents_download(self):
        self.artifact['expired'] = True
        with self.assertRaises(ValueError): self.do()
    def test_digest_mismatch(self):
        self.artifact['digest'] = 'sha256:' + '0'*64
        with self.assertRaisesRegex(ValueError, 'SHA-256'): self.do()
    def test_nonmanual_run_rejected(self):
        self.run['event'] = 'push'
        with self.assertRaises(ValueError): self.do()
    def test_invalid_id(self):
        with self.assertRaises(ValueError):
            download_candidate('rundows', 0, ART, COMMIT)

if __name__ == '__main__': unittest.main()
