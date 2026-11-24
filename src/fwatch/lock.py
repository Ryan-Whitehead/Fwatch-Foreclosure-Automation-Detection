"""Make sure only one run happens at a time.

Uses flock, an operating-system lock on an open file. The OS drops the lock
automatically if our process dies, so a crash cannot leave it stuck.
(Linux/macOS only.)
"""
import fcntl
from contextlib import contextmanager
from pathlib import Path


class AlreadyRunning(RuntimeError):
    """Another run holds the lock."""


@contextmanager
def single_instance(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    f = open(path, "w")
    try:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)   # NB: do not wait
        except BlockingIOError:
            raise AlreadyRunning(f"another run holds {path}") from None
        yield
    finally:
        f.close()                                           