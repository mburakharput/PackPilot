"""Read-only verification receipts for queue history; never signs or publishes."""
from path_safety import resolve_existing
from pathlib import Path
from operation_history import OperationHistory, _LOCK, _utc
from signature_verify import verify_release_artifact
from release_remote_integrity import verify as verify_remote_release


class VerifiedEvidence:
    def __init__(self, queue_path):
        self.history = OperationHistory(queue_path)

    def _completed_and_hashed(self, job_id, artifact):
        job = next((j for j in self.history.jobs() if j['id'] == job_id), None)
        if job is None or job['status'] != 'completed':
            raise ValueError('Yalnızca tamamlanan işleme kanıt bağlanabilir')
        path = resolve_existing(Path(artifact))
        matching = [e for e in self.history.evidence(job_id)
                    if e.get('scope') == 'sha256-only-not-signature-or-publication'
                    and Path(e['file']) == path and self.history.verify_file(e)]
        if not matching:
            raise ValueError('Önce aynı dosyanın geçerli SHA-256 kanıtı kaydedilmeli')
        return job, path, matching[-1]

    def _append(self, item):
        with _LOCK:
            data = self.history._read()
            if any(e.get('job_id') == item['job_id'] and e.get('scope') == item['scope']
                   and e.get('sha256') == item['sha256'] for e in data['items']):
                raise ValueError('Bu doğrulama zaten kaydedilmiş')
            data['items'].append(item)
            self.history._write(data)
        return dict(item)

    def record_signature(self, job_id, artifact, signature, trusted_public_key_pem):
        job, path, evidence = self._completed_and_hashed(job_id, artifact)
        result = verify_release_artifact(path, signature, trusted_public_key_pem, evidence['sha256'])
        if result.get('verified') is not True or result.get('sha256') != evidence['sha256']:
            raise ValueError('İmza doğrulanamadı')
        return self._append({'job_id': job_id, 'app': job['app'], 'operation': job['operation'],
                             'attempt': job['attempt'], 'file': str(path), 'sha256': evidence['sha256'],
                             'scope': 'verified-ed25519-signature', 'algorithm': 'Ed25519',
                             'recorded_at': _utc(), 'publication_verified': False})

    def record_publication(self, job_id, artifact, release_data, *, draft, api=None):
        job, path, evidence = self._completed_and_hashed(job_id, artifact)
        if release_data.get('app') != job['app']:
            raise ValueError('Yayın başka uygulamaya ait')
        matching = [f for f in release_data.get('files', []) if f.get('name') == path.name
                    and f.get('sha256') == evidence['sha256']]
        if len(matching) != 1:
            raise ValueError('Yayın envanteri yerel dosya kanıtıyla eşleşmiyor')
        result = (verify_remote_release(release_data, draft=draft, api=api)
                  if api is not None else verify_remote_release(release_data, draft=draft))
        if result.get('verified') is not True or result.get('app') != job['app'] or result.get('files', {}).get(path.name) != evidence['sha256']:
            raise ValueError('Uzak yayın doğrulaması uyuşmuyor')
        return self._append({'job_id': job_id, 'app': job['app'], 'operation': job['operation'],
                             'attempt': job['attempt'], 'file': str(path), 'sha256': evidence['sha256'],
                             'scope': 'verified-remote-release', 'repository': result['repository'],
                             'tag': result['tag'], 'release_id': result['release_id'],
                             'draft': result['draft'], 'recorded_at': _utc()})
