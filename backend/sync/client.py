"""
The laptop's sync agent: pushes local changes to the hub, pulls everyone
else's, and applies them. Built for bad connections:

* every step is resumable: cursors only move after the hub confirms, and a
  re-sent change is recognised by its id, so a cut in the middle of a push or
  pull just means the next run picks up where this one stopped;
* nothing here blocks the app: with no network, run_once() records the
  error and returns, and local work carries on;
* small batches, so a slow 4G link makes progress instead of timing out.

Files (photos, PDFs) are not transferred here yet; see sync/README.md.
"""

import requests
from django.utils import timezone

from . import node
from .apply import apply_changes
from .models import Change, Cursor

PUSH_BATCH = 200
PULL_BATCH = 500
TIMEOUT = (10, 60)   # connect, read (seconds)


class SyncError(Exception):
    pass


def get_cursor(key, default=None):
    row = Cursor.objects.filter(key=key).first()
    return row.value if row else default


def set_cursor(key, value):
    Cursor.objects.update_or_create(key=key, defaults={'value': str(value)})


def register(hub_url, username, password, name, platform='', app_version=''):
    """Log in to the hub once and store this laptop's device token."""
    hub_url = hub_url.rstrip('/')
    try:
        login = requests.post(
            f'{hub_url}/api/auth/login/',
            json={'username': username, 'password': password}, timeout=TIMEOUT,
        )
    except requests.RequestException as exc:
        raise SyncError(f'cannot reach {hub_url}: {exc}') from None
    if login.status_code != 200:
        raise SyncError('login refused: check the username and password')
    access = login.json()['access']
    resp = requests.post(
        f'{hub_url}/api/sync/devices/',
        json={'id': node.node_id(), 'name': name, 'platform': platform, 'app_version': app_version},
        headers={'Authorization': f'Bearer {access}'}, timeout=TIMEOUT,
    )
    if resp.status_code not in (200, 201):
        raise SyncError(f'registration refused: {resp.status_code} {resp.text[:200]}')
    set_cursor('hub_url', hub_url)
    set_cursor('device_token', resp.json()['token'])
    return resp.json()['device']


class SyncClient:
    def __init__(self, hub_url=None, token=None, session=None):
        self.hub_url = (hub_url or get_cursor('hub_url') or '').rstrip('/')
        self.token = token or get_cursor('device_token')
        if not self.hub_url or not self.token:
            raise SyncError('this laptop is not registered with a hub yet')
        self.http = session or requests.Session()
        self.http.headers['Authorization'] = f'Device {self.token}'

    def _call(self, method, path, **kwargs):
        try:
            resp = self.http.request(method, f'{self.hub_url}{path}', timeout=TIMEOUT, **kwargs)
        except requests.RequestException as exc:
            raise SyncError(f'offline or hub unreachable: {exc.__class__.__name__}') from None
        if resp.status_code == 401:
            raise SyncError('device token refused (revoked?): register this laptop again')
        if resp.status_code >= 400:
            raise SyncError(f'hub answered {resp.status_code}: {resp.text[:200]}')
        return resp.json()

    # ------------------------------------------------------------------ push
    def push(self):
        me = node.node_id()
        sent = rejected = 0
        while True:
            pushed = int(get_cursor('pushed_seq', 0))
            batch = list(
                Change.objects.filter(seq__gt=pushed, origin=me).order_by('seq')[:PUSH_BATCH]
            )
            if not batch:
                return {'sent': sent, 'rejected': rejected}
            body = self._call('POST', '/api/sync/push/', json={'changes': [c.to_wire() for c in batch]})
            node.clock().receive(body['hlc'])
            bad = [r for r in body['results'] if r['status'] == 'rejected']
            rejected += len(bad)
            if bad:
                set_cursor('last_rejected', '; '.join(f"{r['id']}: {r.get('reason')}" for r in bad[:5]))
            sent += len(batch)
            set_cursor('pushed_seq', batch[-1].seq)

    # ------------------------------------------------------------------ pull
    def pull(self):
        received = 0
        while True:
            since = int(get_cursor('pulled_seq', 0))
            body = self._call('GET', '/api/sync/pull/', params={'since': since, 'limit': PULL_BATCH})
            node.clock().receive(body['hlc'])
            if body['changes']:
                # Logged with origin 'hub' so they're never pushed back.
                apply_changes(body['changes'], origin=node.HUB)
                received += len(body['changes'])
            set_cursor('pulled_seq', body['cursor'])
            if not body['has_more']:
                return {'received': received}

    def run_once(self):
        """One full round: push, then pull. Returns counts; raises SyncError."""
        try:
            stats = {**self.push(), **self.pull()}
        except SyncError as exc:
            set_cursor('last_error', str(exc))
            raise
        set_cursor('last_error', '')
        set_cursor('last_sync_at', timezone.now().isoformat())
        return stats
