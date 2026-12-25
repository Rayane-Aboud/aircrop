import time

from django.core.management.base import BaseCommand, CommandError

from sync import client, node


class Command(BaseCommand):
    help = 'Sync this laptop with the hub: once, or forever with --loop. Edge only.'

    def add_arguments(self, parser):
        parser.add_argument('--loop', action='store_true')
        parser.add_argument('--interval', type=float, default=30.0, help='seconds between rounds')

    def handle(self, loop, interval, **_):
        if node.is_hub():
            raise CommandError('This node is the hub; the sync agent runs on laptops.')
        while True:
            try:
                stats = client.SyncClient().run_once()
                self.stdout.write(f"synced: {stats}")
            except client.SyncError as exc:
                if not loop:
                    raise CommandError(str(exc)) from None
                self.stderr.write(f'sync skipped: {exc}')
            if not loop:
                return
            time.sleep(interval)
