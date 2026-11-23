import pytest
import json
import unittest
from types import SimpleNamespace
from github_sync import REPOSITORIES
from runner_monitor import inspect_runs

APP, REPO = 'gh-test-owner-test-app', 'test-owner/test-app'
SHA = 'a'*40

class MonitorTests(unittest.TestCase):
    def test_read_only_and_artifact_not_verified(self):
        calls=[]
        def call(cmd, **kw):
            calls.append(cmd)
            if '/artifacts?' in cmd[-1]:
                obj={'artifacts':[{'name':'setup','size_in_bytes':200,'expired':False,'id':10}, {'name':'old','expired':True,'id':11}]}
            else:
                obj={'workflow_runs':[{'id':12,'event':'workflow_dispatch','head_sha':SHA,'status':'completed','conclusion':'success','html_url':'https://github.com/example'}]}
            return SimpleNamespace(returncode=0,stdout=json.dumps(obj))
        result=inspect_runs(APP,commit=SHA,call=call)
        self.assertEqual(len(result['runs'][0]['artifacts']),1)
        self.assertFalse(result['runs'][0]['verified'])
        self.assertTrue(all(c[2:4]==['--method','GET'] for c in calls))
        self.assertFalse(result['dispatched'])
    def test_bad_commit(self):
        with self.assertRaises(ValueError): inspect_runs(APP,commit='bad')
    def test_bad_app(self):
        with self.assertRaises(ValueError): inspect_runs('INVALID')
    def test_error_redaction(self):
        def bad(cmd,**kw): return SimpleNamespace(returncode=1,stdout='secret',stderr='token')
        with self.assertRaisesRegex(RuntimeError,'erişilemiyor') as cm: inspect_runs(APP,call=bad)
        self.assertNotIn('secret',str(cm.exception))
    def test_skip_non_manual(self):
        def call(cmd,**kw): return SimpleNamespace(returncode=0,stdout=json.dumps({'workflow_runs':[{'id':1,'event':'push','head_sha':SHA}]}))
        self.assertEqual(inspect_runs(APP,call=call)['runs'],[])
    def test_invalid_json(self):
        def call(cmd,**kw): return SimpleNamespace(returncode=0,stdout='no')
        with self.assertRaises(RuntimeError): inspect_runs(APP,call=call)

if __name__=='__main__': unittest.main()


@pytest.fixture(autouse=True)
def example_repository(monkeypatch):
    monkeypatch.setitem(REPOSITORIES, APP, 'test-owner/test-app')
