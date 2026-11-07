"""Read-only shared release lifecycle; never authorizes or dispatches side effects.

Each status is based on current queue/evidence data rather than a guessed release state.
"""
from common_release_status_panel import summarize
from operation_history import OperationHistory

STEPS = ('Kaynak', 'Test', 'Paket', 'İmza', 'Yayın')


def lifecycle(queue_path, app=None):
    history = OperationHistory(queue_path)
    jobs = history.jobs(app)
    results = []
    for record in summarize(queue_path, app):
        app_jobs = [job for job in jobs if job['app'] == record['app']]
        completed = [job for job in app_jobs if job['status'] == 'completed']
        source = any(job['operation'] in {'source-check', 'local-test-package'} for job in completed)
        # A successful local test packaging workflow does not prove that Windows
        # installation/update, or a separately audited test suite, has passed.
        package_workflow = any(job['operation'] == 'local-test-package' for job in completed)
        states = {
            'Kaynak': 'Kaynak kontrolü tamamlandı' if source else 'Kaynak kontrolü eksik',
            'Test': 'Bağımsız test kanıtı gerekli',
            'Paket': ('SHA-256 doğrulandı' if record['file_count'] else
                      'Paket üretildi; geçerli SHA-256 eksik' if package_workflow else 'Paket kanıtı eksik'),
            'İmza': 'Ed25519 doğrulandı' if record['signature_count'] else 'Doğrulanmış imza eksik',
            'Yayın': ('GitHub yayını doğrulandı' if record['published_count'] else
                      'Yalnızca taslak doğrulandı' if record['draft_count'] else 'GitHub yayın kanıtı eksik'),
        }
        if not source:
            next_step = 'Kaynak kontrolünü çalıştır (ayrı kullanıcı işlemi)'
        elif not record['file_count']:
            next_step = 'Yerel test paketi oluştur ve SHA-256 kanıtını doğrula'
        elif not record['signature_count']:
            next_step = 'Bağımsız test/kurulum kontrolünü yap; imzayı ayrı onayla ve doğrula'
        elif not record['published_count']:
            next_step = 'Kurulum/güncelleme kanıtını ve yayın onayını ayrıca kontrol et'
        else:
            next_step = 'Kurulum/güncelleme testini ve yayın onayını ayrıca gözden geçir'
        results.append({**record, 'steps': states, 'next_step': next_step,
                        'installation_test_verified': False, 'approval_granted': False,
                        'ready_to_publish': False})
    return results
