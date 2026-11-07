"""Per-project operation results; successful commands are never release proof."""
from recovery_storage import read, write


class Feedback:
    def __init__(self, path):
        self.path = path
        self.data = read(path, {})

    def start(self, app, description):
        if any(v.get('status') == 'running' for v in self.data.values()):
            raise ValueError('Bir işlem zaten çalışıyor')
        self.data[app] = {'status': 'running', 'description': description, 'published': False}
        write(self.path, self.data)

    def finish(self, app, code):
        if self.data.get(app, {}).get('status') != 'running':
            raise ValueError('İşlem başlatılmadı')
        self.data[app].update(status='complete' if code == 0 else 'failed', code=code)
        write(self.path, self.data)
