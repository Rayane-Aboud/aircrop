"""
The change recorder installed into core/repository.py at startup.

Every repository write to a synced table appends one ``Change`` (only the
fields written) and stamps those fields in ``RecordClock``. It runs inside
the repository's transaction, so a write and its log entry commit together.
"""

import threading
from contextlib import contextmanager

from core.repository import ChangeRecorder

from . import node, registry
from .models import Change, RecordClock

_state = threading.local()


@contextmanager
def applying_remote():
    """Writes made by the applier are logged by the applier itself, not here."""
    previous = getattr(_state, 'applying', False)
    _state.applying = True
    try:
        yield
    finally:
        _state.applying = previous


class LogChangeRecorder(ChangeRecorder):
    def record(self, instance, op, fields=None):
        entity = registry.for_instance(instance)
        if entity is None or getattr(_state, 'applying', False):
            return None
        if op == 'delete':
            return log_delete(entity, instance, node.clock().now(), node.node_id())
        names = entity.fields if fields is None else [f for f in fields if f in entity.fields]
        if not names:
            return None
        return log_upsert(entity, instance, names, node.clock().now(), node.node_id())


def log_upsert(entity, instance, names, hlc, origin, change_id=None, data=None):
    key = str(instance.pk)
    clock_row, _ = RecordClock.objects.get_or_create(entity=entity.name, entity_id=key)
    for name in names:
        clock_row.fields[name] = hlc
    clock_row.save(update_fields=['fields'])
    extra = {'change_id': change_id} if change_id else {}
    return Change.objects.create(
        entity=entity.name,
        entity_id=key,
        op=Change.Op.UPSERT,
        hlc=hlc,
        data=data if data is not None else entity.dump(instance, names),
        origin=origin,
        land_id=entity.land_id_of(instance),
        subject_user_id=entity.subject_user_id_of(instance),
        **extra,
    )


def log_delete(entity, instance, hlc, origin, change_id=None, land_id=None, entity_id=None):
    key = entity_id or str(instance.pk)
    clock_row, _ = RecordClock.objects.get_or_create(entity=entity.name, entity_id=key)
    clock_row.deleted_hlc = hlc
    clock_row.save(update_fields=['deleted_hlc'])
    extra = {'change_id': change_id} if change_id else {}
    if instance is not None:
        land_id = entity.land_id_of(instance)
    return Change.objects.create(
        entity=entity.name,
        entity_id=key,
        op=Change.Op.DELETE,
        hlc=hlc,
        origin=origin,
        land_id=land_id,
        subject_user_id=int(key) if entity.land_path is None else None,
        **extra,
    )
