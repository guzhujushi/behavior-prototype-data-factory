"""Hard wall deadlines for synchronous local exploration, without worker threads."""
import signal
import threading
import time
from contextlib import contextmanager


class DeadlineUnavailable(RuntimeError):
    pass


@contextmanager
def deadline(seconds):
    if seconds <= 0:
        raise TimeoutError('exploration deadline exhausted')
    if threading.current_thread() is not threading.main_thread() or not hasattr(signal, 'setitimer'):
        raise DeadlineUnavailable('deadline enforcement requires a POSIX main thread')
    if signal.getitimer(signal.ITIMER_REAL)[0]:
        raise DeadlineUnavailable('cannot replace an existing process deadline')
    old_handler = signal.getsignal(signal.SIGALRM)
    def expire(signum, frame):
        raise TimeoutError('exploration operation exceeded its wall deadline')
    signal.signal(signal.SIGALRM, expire)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old_handler)
