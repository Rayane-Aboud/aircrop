import getpass
import platform

from django.core.management.base import BaseCommand, CommandError

from sync import client, node


class Command(BaseCommand):
    help = 'Register this laptop with the cloud hub (once). Edge only.'

    def add_arguments(self, parser):
        parser.add_argument('hub_url')
        parser.add_argument('username')
        parser.add_argument('--name', default=platform.node() or 'Laptop')

    def handle(self, hub_url, username, name, **_):
        if node.is_hub():
            raise CommandError('This node is the hub (SYNC_ROLE=hub); only laptops register.')
        password = getpass.getpass(f'Password for {username} on {hub_url}: ')
        try:
            device = client.register(hub_url, username, password, name, platform.system())
        except client.SyncError as exc:
            raise CommandError(str(exc)) from None
        self.stdout.write(self.style.SUCCESS(f"Registered as {device['name']} ({device['id']})."))
