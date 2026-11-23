import json
import subprocess
import unittest
from unittest.mock import patch
import runner_artifact_select
from runner_artifact_select import select_candidate

SHA = 'a' * 40
class SelectTests(unittest.TestCase):
    def setUp(self):
        self.registry_patch = patch.dict(runner_artifact_select.REPOSITORIES,
                                       {"rundows": "owner/rundows"})
        self.registry_patch.start()
        self.addCleanup(self.registry_patch.stop)
        self.artifacts = [{'id':20, 'name':'RunDows-Windows', 'expired':False, 'size_in_bytes':100}]
        self.runs = [{'id':12,'head_sha':SHA,'event':'workflow_dispatch','status':'completed','conclusion':'success'}]
    def call(self, args, **kwargs):
        endpoint=args[-1]
        response={'artifacts':self.artifacts} if '/artifacts?' in endpoint else {'workflow_runs':self.runs}
        return subprocess.CompletedProcess(args,0,json.dumps(response),'')
    def test_select_valid(self):
        x=select_candidate('rundows',call=self.call)
        self.assertEqual((x['run_id'],x['artifact_id'],x['commit']),(12,20,SHA))
        self.assertFalse(x['signed'])
        self.assertFalse(x['published'])
    def test_bad_commit(self):
        with self.assertRaises(ValueError): select_candidate('rundows',commit='bad',call=self.call)
    def test_multiple_artifacts_rejected(self):
        self.artifacts.append({'id':22,'name':'other','expired':False,'size_in_bytes':100})
        with self.assertRaisesRegex(ValueError,'Birden fazla'): select_candidate('rundows',call=self.call)
    def test_expired_rejected(self):
        self.artifacts[0]['expired']=True
        with self.assertRaises(ValueError):select_candidate('rundows',call=self.call)
    def test_push_rejected(self):
        self.runs[0]['event']='push'
        with self.assertRaises(ValueError):select_candidate('rundows',call=self.call)
    def test_bad_repo(self):
        with self.assertRaises(ValueError):select_candidate('unknown',call=self.call)
