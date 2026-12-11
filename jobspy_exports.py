"""Atomic exports that cannot overwrite the active workspace or its lock files."""
from contextlib import contextmanager
import os
from pathlib import Path
import tempfile


def export_destination(destination, database):
    destination = Path(destination)
    database = Path(database).resolve()
    reserved = [database, *(Path(str(database) + suffix)
                            for suffix in ('-wal', '-shm', '-journal', '.work.lock'))]
    resolved = destination.resolve()
    for path in reserved:
        if resolved == path or (destination.exists() and path.exists() and os.path.samefile(destination, path)):
            raise ValueError('Choose a different file; exports cannot overwrite the workspace database or its working files.')
    return destination


@contextmanager
def export_stream(destination, database, *, binary=False, encoding='utf-8', newline=None):
    destination = export_destination(destination, database)
    fd, temporary = tempfile.mkstemp(prefix='.studio-export-', dir=destination.parent)
    try:
        options = {} if binary else dict(encoding=encoding, newline=newline)
        with os.fdopen(fd, 'wb' if binary else 'w', **options) as stream:
            yield stream
        os.replace(temporary, destination)
    finally:
        Path(temporary).unlink(missing_ok=True)
