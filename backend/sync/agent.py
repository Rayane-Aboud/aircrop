"""
Background sync loop for the desktop app.

Runs in a daemon thread next to the web server: syncs every
SYNC_INTERVAL_SECONDS while registered, backs off (up to 5 minutes) while
the hub is unreachable, and can be woken up early by "Sync now".
"""

import logging
import threading

from django.conf import settings
from django.db import close_old_connections

log = logging.getLogger(__name__)
MAX_BACKOFF = 300

_wake = threading.Event()
_running = threading.Lock()
_thread = None


def wake():
    """Run a sync round as soon as possible."""
    _wake.set()


def run_now():
    """One round, now, in the caller's thread. Returns stats or raises SyncError."""
    from .client import SyncClient

    with _running:   # never two rounds at once
        return SyncClient().run_once()


def _loop():
    from .client import SyncError, get_cursor

    interval = getattr(settings, 'SYNC_INTERVAL_SECONDS', 30)
    delay = interval
    while True:
        _wake.wait(timeout=delay)
        _wake.clear()
        close_old_connections()
        if not get_cursor('device_token'):
            delay = interval
            continue
        try:
            stats = run_now()
            log.info('sync round: %s', stats)
            delay = interval
        except SyncError as exc:
            log.warning('sync skipped: %s', exc)
            delay = min(MAX_BACKOFF, max(interval, delay * 2))
        except Exception:  # noqa: BLE001 - keep the loop alive whatever happens
            log.exception('sync round crashed')
            delay = MAX_BACKOFF


def start():
    global _thread
    if _thread is None:
        _thread = threading.Thread(target=_loop, name='aircrop-sync', daemon=True)
        _thread.start()
        wake()   # first round right away
