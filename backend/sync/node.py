"""
This machine's place in the sync topology.

* ``SYNC_ROLE = 'hub'``  - the cloud. Node id ``hub``. Devices push to it and
  pull from it.
* ``SYNC_ROLE = 'edge'`` - a laptop (desktop app). Node id is a UUID chosen on
  first start and kept in the database, so changes made offline before the
  laptop was ever registered are already stamped with it.
"""

import threading
import uuid

from django.conf import settings

from .hlc import HybridLogicalClock

HUB = 'hub'

_lock = threading.Lock()
_clock = None


def role():
    return getattr(settings, 'SYNC_ROLE', HUB)


def is_hub():
    return role() == HUB


def node_id():
    if is_hub():
        return HUB
    from .models import Cursor

    cursor, _ = Cursor.objects.get_or_create(key='node_id', defaults={'value': str(uuid.uuid4())})
    return cursor.value


def clock():
    """The process-wide HLC, seeded from the newest timestamp on disk."""
    global _clock
    with _lock:
        if _clock is None:
            from .models import Change

            c = HybridLogicalClock(node_id())
            last = Change.objects.order_by('-seq').values_list('hlc', flat=True).first()
            if last:
                c.observe_local(last)
            _clock = c
        return _clock


def reset():
    """Forget the cached clock (tests, or after the node id changes)."""
    global _clock
    with _lock:
        _clock = None
