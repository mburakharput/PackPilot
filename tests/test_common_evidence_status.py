import hashlib
import json
import tempfile
from pathlib import Path

from common_job_workspace import create, record
from common_evidence_link import link_review
from common_evidence_status import review_status


def test_no_review_does_not_claim_release_ready(registered_test_apps):
    with tempfile.TemporaryDirectory() as d:
        job = create(Path(d) / 'Jobs', 'mizansen', '1.2.3')
        r = review_status(job)
        assert r['review']['status'] == 'missing'
        assert all(v == 'missing' for v in r['stages'].values())
        assert not r['release_eligible']


def test_review_detects_changes_without_promoting_steps(registered_test_apps):
    with tempfile.TemporaryDirectory() as d:
        base = Path(d)
        job = create(base / 'Jobs', 'mizansen', '1.2.3')
        review = base / 'review'
        review.mkdir()
        name = 'Mizansen-1.2.3-Setup-x64.exe'
        content = b'installer'
        (review / name).write_bytes(content)
        digest = hashlib.sha256(content).hexdigest()
        data = dict(app='mizansen', version='1.2.3', installer=name, installer_sha256=digest,
                    archive_sha256='a'*64, run_id=5, source_commit='b'*40,
                    setup_integrity_verified=True, independent_build_attestation_verified=False)
        index = dict(app='mizansen', version='1.2.3', package_sha256=digest, artifact_sha256='a'*64,
                     run_id=5, source_commit='b'*40, package_integrity_verified=True,
                     source_verified=True, managed_job_evidence_created=False)
        (review / 'setup-review.json').write_text(json.dumps(data))
        (review / 'evidence-index.json').write_text(json.dumps(index))
        link_review(job, review)
        assert review_status(job)['review']['status'] == 'linked'
        assert review_status(job)['stages']['build'] == 'missing'
        assert not review_status(job)['release_eligible']
        (review / name).write_bytes(b'changed')
        assert review_status(job)['review']['status'] == 'invalid'


def test_status_in_gui_and_cli():
    root = Path(__file__).resolve().parents[1]
    gui = (root / 'src/ui/source_tool_controls.py').read_text(encoding='utf-8')
    cli = (root / 'src/publishing/release_job_cli.py').read_text(encoding='utf-8')
    assert "QPushButton('Yayın Adayı Kanıt Durumunu Kontrol Et…')" in gui
    assert 'self.evidence_status_button.clicked.connect(self._inspect_review_evidence_status)' in gui
    assert "'evidence-status'" in cli
