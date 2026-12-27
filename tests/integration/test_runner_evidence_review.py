import unittest
from runner_evidence_review import review_run


class ReviewTests(unittest.TestCase):
    def data(self, **overrides):
        base = {'app':'rundows','repository':'mburakharput/RunDows','run_id':19,
                'commit':'a'*40,'observed_success':True,'job_metadata':[{'job_id':2}],
                'trusted_attestation':False,'signing_allowed':False}
        base.update(overrides)
        return base

    def test_success_still_blocks_signing(self):
        result=review_run('rundows',19,'A'*40,inspect=lambda *a:self.data())
        self.assertFalse(result['signing_allowed'])
        self.assertFalse(result['release_eligible'])
        self.assertFalse(result['trusted_attestation'])

    def test_wrong_app(self):
        with self.assertRaises(ValueError):
            review_run('rundows',19,'a'*40,inspect=lambda *a:self.data(app='izrota'))

    def test_wrong_run(self):
        with self.assertRaises(ValueError):
            review_run('rundows',19,'a'*40,inspect=lambda *a:self.data(run_id=20))

    def test_wrong_commit(self):
        with self.assertRaises(ValueError):
            review_run('rundows',19,'a'*40,inspect=lambda *a:self.data(commit='b'*40))

    def test_failed_status(self):
        with self.assertRaises(ValueError):
            review_run('rundows',19,'a'*40,inspect=lambda *a:self.data(observed_success=False))

if __name__ == '__main__': unittest.main()
