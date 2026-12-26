"""
Tables behind the sync protocol (see sync/README.md for the whole design).

* ``Change``     - append-only log of every write to a synced table. ``seq``
                   is this database's own order and the cursor devices pull by.
* ``RecordClock``- per record, the HLC timestamp of the last write to each
                   field, plus a tombstone. Decides field-level
                   last-writer-wins without touching the business tables.
* ``Conflict``   - an incoming value that lost to a newer one, kept so a
                   person can review it instead of it silently vanishing.
* ``Device``     - (hub only) a registered laptop and its hashed sync token.
* ``Cursor``     - (edge only) small key/value store: this node's id, how far
                   it has pushed and pulled.
"""

import uuid

from django.conf import settings
from django.db import models


class Change(models.Model):
    class Op(models.TextChoices):
        UPSERT = 'upsert', 'Insert or update'
        DELETE = 'delete', 'Delete'

    seq = models.BigAutoField(primary_key=True)
    # Globally unique id, set where the change was first made. Re-sending a
    # change (retry after a dropped connection) is recognised by it.
    change_id = models.UUIDField(unique=True, default=uuid.uuid4, editable=False)
    entity = models.CharField(max_length=40)
    entity_id = models.CharField(max_length=64)
    op = models.CharField(max_length=10, choices=Op.choices)
    hlc = models.CharField(max_length=80)
    # Only the fields this change wrote, in wire format (sync/registry.py).
    data = models.JSONField(default=dict, blank=True)
    # Node that made the change: 'hub' or a device id.
    origin = models.CharField(max_length=64)
    # Who may see it, resolved when it is written so pulls are one indexed
    # query: the land it belongs to, or (for users) the user it is about.
    land_id = models.UUIDField(null=True, blank=True, db_index=True)
    subject_user_id = models.BigIntegerField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['seq']
        indexes = [models.Index(fields=['entity', 'entity_id'])]

    def to_wire(self):
        return {
            'id': str(self.change_id),
            'seq': self.seq,
            'entity': self.entity,
            'entity_id': self.entity_id,
            'op': self.op,
            'hlc': self.hlc,
            'data': self.data,
        }


class RecordClock(models.Model):
    entity = models.CharField(max_length=40)
    entity_id = models.CharField(max_length=64)
    # {field: hlc of the last write to it}
    fields = models.JSONField(default=dict, blank=True)
    # Set when the record was deleted: the delete's HLC. Deletes win over
    # concurrent edits (an edit can't resurrect a deleted record).
    deleted_hlc = models.CharField(max_length=80, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['entity', 'entity_id'], name='sync_recordclock_entity'),
        ]


class Conflict(models.Model):
    entity = models.CharField(max_length=40)
    entity_id = models.CharField(max_length=64)
    field = models.CharField(max_length=60)
    kept_value = models.JSONField(null=True, blank=True)
    kept_hlc = models.CharField(max_length=80)
    lost_value = models.JSONField(null=True, blank=True)
    lost_hlc = models.CharField(max_length=80)
    lost_origin = models.CharField(max_length=64)
    resolved = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class Device(models.Model):
    # Chosen by the device on first start, so it can stamp offline changes
    # with its own node id before it ever reaches the hub.
    id = models.UUIDField(primary_key=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='sync_devices')
    name = models.CharField(max_length=120)
    platform = models.CharField(max_length=40, blank=True)
    token_hash = models.CharField(max_length=64, unique=True)
    revoked = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    last_seen_at = models.DateTimeField(null=True, blank=True)
    last_pull_seq = models.BigIntegerField(default=0)
    app_version = models.CharField(max_length=40, blank=True)

    class Meta:
        ordering = ['-last_seen_at']

    @property
    def node(self):
        return str(self.id)


class Cursor(models.Model):
    key = models.CharField(max_length=60, primary_key=True)
    value = models.CharField(max_length=255)


class SyncedFile(models.Model):
    """
    (laptop only) What happened to each file the local records point at.
    A file with no row here still has to be sent or fetched.
    """

    class State(models.TextChoices):
        UPLOADED = 'uploaded', 'On the hub (sent from here)'
        DOWNLOADED = 'downloaded', 'Fetched from the hub'
        REFUSED = 'refused', 'Hub refused it'

    name = models.CharField(max_length=255, primary_key=True)
    state = models.CharField(max_length=20, choices=State.choices)
    sha256 = models.CharField(max_length=64, blank=True)
    size = models.BigIntegerField(default=0)
    error = models.TextField(blank=True)
    updated_at = models.DateTimeField(auto_now=True)
