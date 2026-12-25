from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import F

from sync import node, registry
from sync.models import RecordClock
from sync.recorder import log_upsert


class Command(BaseCommand):
    help = (
        'Log a full snapshot of every synced row that has no sync history yet '
        '(rows created before sync existed, or by code that bypassed the '
        'repositories). Safe to re-run.'
    )

    def handle(self, **_):
        origin = node.node_id()
        for name in registry.ORDER:
            entity = registry.ENTITIES[name]
            known = set(
                RecordClock.objects.filter(entity=name).values_list('entity_id', flat=True)
            )
            count = 0
            qs = entity.model.objects.order_by('pk')
            if name == 'user':
                # Agronomists before the farmers they manage.
                qs = qs.order_by(F('managed_by').asc(nulls_first=True), 'pk')
            for instance in qs.iterator():
                if str(instance.pk) in known:
                    continue
                with transaction.atomic():
                    log_upsert(entity, instance, list(entity.fields), node.clock().now(), origin)
                count += 1
            self.stdout.write(f'{name}: {count} row(s) logged')
