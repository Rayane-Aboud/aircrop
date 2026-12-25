"""
Repository base class: the only layer that talks to the database.

Views, the analysis pipeline and service modules never call
``Model.objects`` or ``instance.save()`` themselves; they go through a
repository. That gives two things:

* **One place for every query.** Role scoping ("which lands may this user
  see?") lives with the data it filters, not scattered across views.
* **One place for every write.** ``save()`` and ``delete()`` call
  ``_record()``, the hook the laptop ↔ cloud sync uses to log changes
  (sync/recorder.py, installed by the sync app at startup).

Which database the repositories use is plain configuration
(``DATABASE_URL``, see config/settings.py): a local Postgres or SQLite on a
field laptop, the managed Postgres in the cloud. Nothing here depends on it.
"""

from django.core.exceptions import ValidationError
from django.db import models, transaction


class ChangeRecorder:
    """
    Receives every write made through a repository. The default does
    nothing; the sync layer replaces it with one that appends to a change log.
    """

    def record(self, instance, op, fields=None):
        """``op`` is 'create', 'update' or 'delete'."""


change_recorder = ChangeRecorder()


def set_change_recorder(recorder):
    """Install the recorder used by every repository (called once at startup)."""
    global change_recorder
    change_recorder = recorder


class Repository:
    model: type[models.Model]

    # ----------------------------------------------------------------- reads
    def all(self):
        return self.model.objects.all()

    def get(self, pk):
        """The row with this primary key, or None (also for a malformed key)."""
        return self.first(self.all(), pk=pk)

    @staticmethod
    def first(queryset, **filters):
        """
        ``queryset.filter(**filters).first()``, but a malformed id (e.g. a
        non-UUID string from a URL or form) counts as "not found" instead of
        raising.
        """
        try:
            return queryset.filter(**filters).first()
        except (ValueError, TypeError, ValidationError):
            return None

    # ---------------------------------------------------------------- writes
    def save(self, instance, fields=None):
        """
        Insert or update ``instance``. With ``fields``, only those columns are
        written (``updated_at`` is added automatically when the model has it).
        """
        created = instance._state.adding
        # The row and its change-log entry commit together or not at all.
        with transaction.atomic():
            if fields is not None and not created:
                fields = list(dict.fromkeys(fields))
                if self._has_field('updated_at') and 'updated_at' not in fields:
                    fields.append('updated_at')
                instance.save(update_fields=fields)
            else:
                instance.save()
            self._record(instance, 'create' if created else 'update', fields)
        return instance

    def create(self, **fields):
        return self.save(self.model(**fields))

    def update(self, instance, **fields):
        for name, value in fields.items():
            setattr(instance, name, value)
        return self.save(instance, fields=list(fields))

    def delete(self, instance):
        with transaction.atomic():
            self._record(instance, 'delete')
            instance.delete()

    # -------------------------------------------------------------- internal
    def _record(self, instance, op, fields=None):
        change_recorder.record(instance, op, fields)

    def _has_field(self, name):
        try:
            self.model._meta.get_field(name)
            return True
        except Exception:  # noqa: BLE001 - FieldDoesNotExist
            return False
