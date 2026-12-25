"""
Applying changes that come from another node.

The same code runs on both sides:

* on the hub, for changes a device pushes (``actor`` = the device's user:
  direction and permissions are checked);
* on a laptop, for changes it pulls from the hub (``actor`` = None: the hub
  already checked them).

Rule: **field-level last-writer-wins by HLC timestamp.** For each field, the
incoming value is kept only if its timestamp is newer than the last write to
that field here. Losing values are saved as ``Conflict`` rows for review.
A delete wins over concurrent edits. Every node applies the same rule to
the same timestamps, so all nodes converge on the same values.
"""

import uuid

from django.db import IntegrityError, transaction
from django.db.models import Q

from accounts.models import Role

from . import node, registry
from .hlc import ClockDriftError, parse_ts
from .models import Change, Conflict, RecordClock
from .recorder import applying_remote, log_delete, log_upsert

APPLIED = 'applied'      # every field written
PARTIAL = 'partial'      # some fields lost to newer values (kept as conflicts)
STALE = 'stale'          # nothing newer than what is here already
DUPLICATE = 'duplicate'  # this change was applied before (a retry)
REJECTED = 'rejected'    # invalid or not allowed; see 'reason'


class Rejected(Exception):
    pass


def apply_changes(changes, origin, actor=None):
    results = []
    for change in changes:
        try:
            with transaction.atomic():
                status = _apply_one(change, origin, actor)
            results.append({'id': change.get('id'), 'status': status})
        except Rejected as exc:
            results.append({'id': _safe_id(change), 'status': REJECTED, 'reason': str(exc)})
        except IntegrityError as exc:
            results.append({'id': _safe_id(change), 'status': REJECTED, 'reason': f'integrity: {exc}'})
    return results


def _safe_id(change):
    return change.get('id') if isinstance(change, dict) else None


def _validate(change):
    if not isinstance(change, dict):
        raise Rejected('change must be an object')
    try:
        change_id = uuid.UUID(str(change.get('id')))
    except ValueError:
        raise Rejected('id must be a UUID') from None
    entity = registry.ENTITIES.get(change.get('entity'))
    if entity is None:
        raise Rejected(f"unknown entity {change.get('entity')!r}")
    op = change.get('op')
    if op not in (Change.Op.UPSERT, Change.Op.DELETE):
        raise Rejected(f'unknown op {op!r}')
    try:
        parse_ts(change.get('hlc'))
    except ValueError as exc:
        raise Rejected(str(exc)) from None
    data = change.get('data') or {}
    if not isinstance(data, dict):
        raise Rejected('data must be an object')
    unknown = set(data) - set(entity.fields)
    if unknown:
        raise Rejected(f'fields not synced: {", ".join(sorted(unknown))}')
    try:
        pk = entity.model._meta.pk.to_python(change.get('entity_id'))
    except Exception:  # noqa: BLE001 - ValidationError from to_python
        raise Rejected('bad entity_id') from None
    if pk is None:
        raise Rejected('bad entity_id')
    return change_id, entity, op, change['hlc'], data, pk


def _apply_one(change, origin, actor):
    change_id, entity, op, hlc, data, pk = _validate(change)
    if Change.objects.filter(change_id=change_id).exists():
        return DUPLICATE
    if actor is not None and entity.direction == registry.DOWN:
        raise Rejected(f'{entity.name} is managed in the cloud only')
    try:
        node.clock().receive(hlc)
    except ClockDriftError as exc:
        raise Rejected(str(exc)) from None

    model = entity.model
    instance = model.objects.filter(pk=pk).first()
    key = str(pk)
    clock_row = RecordClock.objects.filter(entity=entity.name, entity_id=key).first()
    if clock_row and clock_row.deleted_hlc:
        return STALE   # deleted here already; an edit can't bring it back
    if actor is not None:
        _check_permission(entity, actor, instance, data, op)

    if op == Change.Op.DELETE:
        land_id = entity.land_id_of(instance) if instance is not None else None
        if instance is not None:
            with applying_remote():
                instance.delete()
        log_delete(entity, None, hlc, origin, change_id=change_id, land_id=land_id, entity_id=key)
        return APPLIED

    stamps = clock_row.fields if clock_row else {}
    winners = {}
    lost = 0
    for name, value in data.items():
        if hlc > stamps.get(name, ''):
            winners[name] = value
            continue
        lost += 1
        if instance is not None:
            kept = entity.dump(instance, [name])[name]
            if kept != value:
                Conflict.objects.create(
                    entity=entity.name, entity_id=key, field=name,
                    kept_value=kept, kept_hlc=stamps[name],
                    lost_value=value, lost_hlc=hlc, lost_origin=origin,
                )
    if not winners:
        return STALE

    created = instance is None
    if created:
        instance = model(pk=pk)
    _drop_dangling_references(entity, winners)
    entity.load_into(instance, winners)
    with applying_remote():
        if created:
            instance.save(force_insert=True)
        else:
            names = list(winners)
            if any(f.name == 'updated_at' for f in model._meta.fields):
                names.append('updated_at')
            instance.save(update_fields=names)
    log_upsert(entity, instance, list(winners), hlc, origin, change_id=change_id, data=winners)
    return PARTIAL if lost else APPLIED


def _drop_dangling_references(entity, winners):
    """
    A nullable reference to a row this node doesn't have (e.g. the admin who
    created a report, on a laptop that only knows its own team) is stored as
    empty rather than failing the whole change.
    """
    for name, value in list(winners.items()):
        f = entity.model_field(name)
        if value is None or not f.is_relation or not f.null:
            continue
        if not f.related_model.objects.filter(pk=value).exists():
            winners[name] = None


# ------------------------------------------------------------- permissions
def _writable_lands(actor, operator_ok=False):
    from api.models import Land

    if actor.role == Role.SUPER_ADMIN or (operator_ok and actor.role == Role.OPERATOR):
        return Land.objects.all()
    if actor.role == Role.AGRONOMIST:
        return Land.objects.filter(agronomist=actor)
    return Land.objects.none()


def _check_land(actor, land_id, operator_ok=False):
    if land_id is None or not _writable_lands(actor, operator_ok).filter(id=land_id).exists():
        raise Rejected('not allowed on this land')


def _check_permission(entity, actor, instance, data, op):
    from accounts.models import User
    from api.models import ImageAnalysis

    if not actor.is_active:
        raise Rejected('account disabled')
    name = entity.name
    if name == 'land':
        if actor.role == Role.SUPER_ADMIN:
            return
        if actor.role != Role.AGRONOMIST:
            raise Rejected('only agronomists edit fields')
        if instance is not None and instance.agronomist_id != actor.id:
            raise Rejected('not your field')
        agronomist = data.get('agronomist', instance.agronomist_id if instance else None)
        if agronomist != actor.id:
            raise Rejected('a field you create must be yours')
        if op == Change.Op.UPSERT and 'farmer' in data:
            ok = User.objects.filter(
                Q(id=data['farmer']), role=Role.FARMER, managed_by=actor
            ).exists()
            if not ok:
                raise Rejected('farmer is not one of yours')
        return
    if name == 'analysis':
        if instance is not None:
            _check_land(actor, instance.land_id)
        if 'land' in data or instance is None:
            _check_land(actor, data.get('land'))
        return
    if name == 'analysis_image':
        parents = []
        if instance is not None:
            parents.append(instance.analysis_id)
        if 'analysis' in data or instance is None:
            parents.append(data.get('analysis'))
        for parent in parents:
            land_id = ImageAnalysis.objects.filter(id=parent).values_list('land_id', flat=True).first()
            _check_land(actor, land_id)
        return
    if name == 'flight_mission':
        if instance is not None:
            _check_land(actor, instance.land_id, operator_ok=True)
        if 'land' in data or instance is None:
            _check_land(actor, data.get('land'), operator_ok=True)
        return
    raise Rejected(f'{name} cannot be pushed')
