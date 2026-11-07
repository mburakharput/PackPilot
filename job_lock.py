"""One mutating local operation per managed job; never silently steal stale locks."""
import os
from contextlib import contextmanager
from common_job_workspace import validate


@contextmanager
def locked(job):
    path, _ = validate(job)
    target = path / '.operation.lock'
    try:
        with target.open('x', encoding='ascii') as stream:
            stream.write(str(os.getpid()))
    except FileExistsError as exc:
        raise ValueError('Bu iş kullanımda veya önceki işlem kesildi; başka bir iş seçin') from exc
    try:
        yield
    finally:
        target.unlink(missing_ok=True)
