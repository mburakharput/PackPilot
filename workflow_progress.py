"""Ordered persisted progress. Generic status changes cannot approve publication."""
from recovery_storage import read, write
from release_flow import stages

PROTECTED = {'publish', 'remote_verify', 'cleanup'}


class Progress:
    def __init__(self, path, app, kind):
        self.path, self.app, self.kind = path, app, kind
        self.order = stages(kind)
        self.data = read(path, {'schema': 1, 'app': app, 'kind': kind, 'steps': {}})
        if self.data.get('schema') != 1 or self.data.get('app') != app or self.data.get('kind') != kind:
            raise ValueError('İş akışı kimliği uyuşmuyor')

    def start(self, stage):
        if stage not in self.order or stage in PROTECTED:
            raise ValueError('Bu aşama özel doğrulama gerektirir')
        steps = self.data['steps']
        if any(s.get('status') == 'running' for s in steps.values()):
            raise ValueError('Başka işlem çalışıyor')
        index = self.order.index(stage)
        if any(steps.get(s, {}).get('status') != 'complete' for s in self.order[:index]):
            raise ValueError('Önceki aşamalar tamamlanmalı')
        for later in self.order[index:]:
            steps.pop(later, None)
        steps[stage] = {'status': 'running'}
        write(self.path, self.data)

    def finish(self, stage, success, evidence=None):
        if stage in PROTECTED or self.data['steps'].get(stage, {}).get('status') != 'running':
            raise ValueError('Başlatılmamış aşama')
        if success and not evidence:
            raise ValueError('Başarı için işlem kanıtı gerekli')
        self.data['steps'][stage] = {'status': 'complete' if success else 'failed', 'evidence': evidence}
        write(self.path, self.data)
