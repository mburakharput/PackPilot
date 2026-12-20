"""Exact raw Ed25519 message; never substitute a prehash or new wire format."""
from contextlib import contextmanager
from pathlib import Path
import os


@contextmanager
def raw_message(path):
    path = Path(path)
    # On Windows a read-only mapping is safe only while writers and replacement
    # are blocked. On other platforms retain one immutable byte snapshot.
    if os.name == 'nt':
        import mmap
        from windows_file_locks import locked_artifact
        with locked_artifact(path), path.open('rb') as stream:
            if os.fstat(stream.fileno()).st_size:
                with mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as mapped:
                    with memoryview(mapped) as view:
                        yield view
            else:
                yield b''
    else:
        yield path.read_bytes()
