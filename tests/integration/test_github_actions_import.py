import hashlib
import io
import json
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile
from pathlib import Path
from github_actions_import import import_candidate
from github_sync import REPOSITORIES

COMMIT = 'a' * 40
RUN = 41358832252
ART = 13104008784

def archive_bytes():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr('Mizansen-2026.11.02.1-Setup-x64.exe', b'MZ demo only')
        z.writestr('build-provenance.json', json.dumps({'commit': COMMIT, 'app': 'Mizansen'}))
    return buf.getvalue()

class Process:
    def __init__(self, body):
        self.stdout = io.BytesIO(body)
    def wait(self): return 0
    def kill(self): pass
    def poll(self): return 0

class ImportTest(unittest.TestCase):
    def setUp(self):
        # The production registry is intentionally empty. Tests supply one
        # explicit local identity; no network registration is performed.
        registration = patch.dict(REPOSITORIES, {'mizansen': 'test-owner/Mizansen'})
        registration.start()
        self.addCleanup(registration.stop)
        self.payload = archive_bytes()
        self.digest = hashlib.sha256(self.payload).hexdigest()
        self.run = {'id': RUN, 'event':'pull_request', 'status':'completed', 'conclusion':'success','head_sha':COMMIT}
        self.artifact = {'id': ART, 'name':'Mizansen-windows-candidate','expired':False,
                         'digest':'sha256:'+self.digest,'workflow_run':{'id':RUN}}
        self.stream_count = 0
    def api(self, args, **kwargs):
        payload = {'artifacts':[self.artifact]} if '/artifacts?' in args[-1] else self.run
        return subprocess.CompletedProcess(args,0,json.dumps(payload),'')
    def stream(self, args):
        self.stream_count += 1
        return Process(self.payload)
    def execute(self, directory):
        return import_candidate('mizansen', RUN, directory, call=self.api, stream_factory=self.stream)
    def test_valid_pr_candidate_persisted_but_not_release_ready(self):
        with tempfile.TemporaryDirectory() as folder:
            result=self.execute(folder)
            self.assertTrue(Path(result['archive_path']).is_file())
            self.assertTrue(Path(result['report_path']).is_file())
            self.assertEqual(result['artifact_sha256'],self.digest)
            self.assertFalse(result['signed'])
            self.assertFalse(result['release_eligible'])
            self.assertFalse(result['independent_digest_verified'])
    def test_prevents_unsafe_repeat_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            self.execute(folder)
            with self.assertRaises(FileExistsError):self.execute(folder)
    def test_failed_run_rejected_without_download(self):
        self.run['conclusion']='failure'
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(ValueError):self.execute(folder)
            self.assertEqual(self.stream_count,0)
    def test_digest_mismatch_leaves_no_zip(self):
        self.artifact['digest']='sha256:'+'0'*64
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(ValueError):self.execute(folder)
            self.assertEqual(list(Path(folder).glob('*.zip')),[])
    def test_wrong_artifact_rejected(self):
        self.artifact['name']='another-app-windows-candidate'
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(ValueError):self.execute(folder)
            self.assertEqual(self.stream_count,0)
    def test_non_pr_nonmanual_event_rejected(self):
        self.run['event']='push'
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(ValueError):self.execute(folder)
            self.assertEqual(self.stream_count,0)

if __name__=='__main__': unittest.main()

class DiscoveryTest(unittest.TestCase):
    def test_select_recent_successful_pr(self):
        registration = patch.dict(REPOSITORIES, {'mizansen': 'test-owner/Mizansen'})
        registration.start()
        self.addCleanup(registration.stop)
        from github_actions_import import select_recent_run
        def call(args, **kwargs):
            endpoint = args[-1]
            if 'runs?per_page' in endpoint:
                data = {'workflow_runs':[{'id':99,'event':'push','conclusion':'success'},
                                        {'id':RUN,'event':'pull_request','conclusion':'success'}]}
            else:
                data = {'artifacts':[{'id': ART,'name':'Mizansen-windows-candidate','expired':False}]}
            return subprocess.CompletedProcess(args,0,json.dumps(data),'')
        self.assertEqual(select_recent_run('mizansen',call=call),RUN)

class LocalZipImportTest(ImportTest):
    def test_local_zip_is_selected_directly_without_downloading(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'already-downloaded.zip'
            source.write_bytes(self.payload)
            result = import_candidate('mizansen', RUN, Path(folder) / 'out', call=self.api,
                                      stream_factory=self.stream, local_zip=source)
            self.assertEqual(Path(result['archive_path']).read_bytes(), self.payload)
            self.assertEqual(self.stream_count, 0)
    def test_local_zip_digest_mismatch_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'tampered.zip'
            source.write_bytes(self.payload + b'x')
            with self.assertRaises(ValueError):
                import_candidate('mizansen', RUN, Path(folder) / 'out', call=self.api, local_zip=source)
            self.assertFalse(list((Path(folder) / 'out').glob('*.zip')))
    def test_nonzip_local_file_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'candidate.exe'
            source.write_bytes(self.payload)
            with self.assertRaises(ValueError):
                import_candidate('mizansen', RUN, Path(folder) / 'out', call=self.api, local_zip=source)

class PullRequestMergeProvenanceTest(ImportTest):
    def test_pr_merge_relation_is_reported_but_never_release_eligible(self):
        alternate = 'b' * 40
        self.payload = io.BytesIO()
        with zipfile.ZipFile(self.payload, 'w') as z:
            z.writestr('Mizansen-2026.11.02.1-Setup-x64.exe', b'MZ demo only')
            z.writestr('build-provenance.json', json.dumps({'commit':alternate,'app':'Mizansen'}))
        self.payload = self.payload.getvalue()
        self.digest = hashlib.sha256(self.payload).hexdigest()
        self.artifact['digest'] = 'sha256:' + self.digest
        old_api = self.api
        def api(args, **kwargs):
            if '/compare/' in args[-1]:
                return subprocess.CompletedProcess(args, 0, json.dumps({
                    'status':'ahead','ahead_by':1,'behind_by':0,'files':[],
                    'merge_base_commit':{'sha':COMMIT}}),'')
            if args[-1].endswith('/commits/'+alternate):
                return subprocess.CompletedProcess(args, 0, json.dumps({'sha':alternate,'parents':[{'sha':COMMIT},{'sha':'c'*40}], 'commit':{'tree':{'sha':'d'*40}}}),'')
            if args[-1].endswith('/commits/'+COMMIT):
                return subprocess.CompletedProcess(args, 0, json.dumps({'sha':COMMIT,'commit':{'tree':{'sha':'d'*40}}}),'')
            return old_api(args, **kwargs)
        with tempfile.TemporaryDirectory() as folder:
            result = import_candidate('mizansen', RUN, folder, call=api, stream_factory=self.stream)
            self.assertEqual(result['provenance_commit_relation'],'verified_pr_merge')
            self.assertTrue(result['trusted_source_verified'])
            self.assertFalse(result['release_eligible'])

    def test_one_commit_ahead_without_parent_proof_is_rejected(self):
        alternate = 'b' * 40
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as z:
            z.writestr('build-provenance.json',json.dumps({'commit': alternate,'app':'Mizansen'}))
        self.payload = buf.getvalue()
        self.artifact['digest'] = 'sha256:' + hashlib.sha256(self.payload).hexdigest()
        old_api = self.api
        def api(args, **kwargs):
            if '/compare/' in args[-1]:
                return subprocess.CompletedProcess(args,0,json.dumps({'status':'ahead','ahead_by':1,'behind_by':0,'files':[], 'merge_base_commit':{'sha':COMMIT}}),'')
            return old_api(args, **kwargs)
        with tempfile.TemporaryDirectory() as folder:
            result=import_candidate('mizansen',RUN,folder,call=api,stream_factory=self.stream)
            self.assertFalse(result['trusted_source_verified'])
            self.assertFalse(result['release_eligible'])

    def test_unrelated_commit_is_not_accepted_as_pr_merge(self):
        self.payload = io.BytesIO()
        with zipfile.ZipFile(self.payload, 'w') as z:
            z.writestr('build-provenance.json',json.dumps({'commit':'b'*40,'app':'Mizansen'}))
        self.payload = self.payload.getvalue()
        self.artifact['digest'] = 'sha256:' + hashlib.sha256(self.payload).hexdigest()
        old_api=self.api
        def api(args,**kwargs):
            if '/compare/' in args[-1]:
                return subprocess.CompletedProcess(args,0,json.dumps({'status':'diverged','ahead_by':1,'behind_by':1,'files':[],'merge_base_commit':{'sha':'c'*40}}),'')
            return old_api(args,**kwargs)
        with tempfile.TemporaryDirectory() as folder:
            result=import_candidate('mizansen',RUN,folder,call=api,stream_factory=self.stream)
            self.assertEqual(result['provenance_commit_relation'],'unverified')
            self.assertFalse(result['release_eligible'])
