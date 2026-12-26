"""
The laptop's sync agent: pushes local changes to the hub, pulls everyone
else's, and applies them. Built for bad connections:

* every step is resumable: cursors only move after the hub confirms, and a
  re-sent change is recognised by its id, so a cut in the middle of a push or
  pull just means the next run picks up where this one stopped;
* nothing here blocks the app: with no network, run_once() records the
  error and returns, and local work carries on;
* small batches, so a slow 4G link makes progress instead of timing out.

Files go after the records, results first (annotated images, then report
PDFs, then original photos), within a byte budget per round so a slow link
keeps records flowing instead of spending an hour on one photo.
"""

import hashlib
from pathlib import Path

import requests
from django.conf import settings
from django.core.files import File
from django.core.files.storage import default_storage
from django.utils import timezone

from api.models import AnalysisImage, ImageAnalysis

from . import files, node
from .apply import apply_changes
from .models import Change, Cursor, SyncedFile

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
        if resp.status_code in (400, 403, 413):
            raise Refused(f'hub refused: {resp.text[:200]}')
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

    # ----------------------------------------------------------------- files
    def upload_files(self, budget):
        """Send local files the hub doesn't have, results first. Returns bytes sent."""
        sent = 0
        done = set(SyncedFile.objects.values_list('name', flat=True))
        for name in pending_uploads(done):
            if sent >= budget:
                break
            sha, size = _digest(name)
            params = {'name': name, 'size': size}
            try:
                status = self._call('GET', f'/api/sync/files/{sha}/', params=params)
                offset = size if status['complete'] else status['received']
                with default_storage.open(name, 'rb') as fh:
                    fh.seek(offset)
                    while offset < size and sent < budget:
                        chunk = fh.read(files.CHUNK_SIZE)
                        status = self._call('PUT', f'/api/sync/files/{sha}/{offset}/', params=params,
                                            data=chunk, headers={'Content-Type': 'application/octet-stream'})
                        sent += len(chunk)
                        offset = size if status['complete'] else status['received']
                        fh.seek(offset)
            except Refused as exc:
                SyncedFile.objects.update_or_create(name=name, defaults={
                    'state': SyncedFile.State.REFUSED, 'sha256': sha, 'size': size, 'error': str(exc)})
                continue
            if offset >= size:
                SyncedFile.objects.update_or_create(name=name, defaults={
                    'state': SyncedFile.State.UPLOADED, 'sha256': sha, 'size': size, 'error': ''})
        return sent

    def download_files(self, budget):
        """Fetch files the local records point at but this disk lacks."""
        received = 0
        for name in pending_downloads():
            if received >= budget:
                break
            part = _partial_path(name)
            start = part.stat().st_size if part.exists() else 0
            try:
                resp = self.http.get(
                    f'{self.hub_url}/api/sync/files/download/', params={'name': name},
                    headers={'Range': f'bytes={start}-'} if start else {}, stream=True, timeout=TIMEOUT,
                )
            except requests.RequestException as exc:
                raise SyncError(f'offline or hub unreachable: {exc.__class__.__name__}') from None
            if resp.status_code in (403, 404):   # not allowed, or not uploaded yet by its laptop
                continue
            if resp.status_code == 416:          # partial file is stale: start over
                part.unlink(missing_ok=True)
                continue
            if resp.status_code not in (200, 206):
                raise SyncError(f'hub answered {resp.status_code} for {name}')
            mode = 'ab' if resp.status_code == 206 else 'wb'
            try:
                with part.open(mode) as out:
                    for block in resp.iter_content(files.CHUNK_SIZE):
                        out.write(block)
                        received += len(block)
            except requests.RequestException:
                raise SyncError('connection lost during a download (will resume)') from None
            with part.open('rb') as fh:
                saved = default_storage.save(name, File(fh))
            part.unlink()
            if saved != name:   # should not happen: names are unique
                default_storage.delete(saved)
            SyncedFile.objects.update_or_create(name=name, defaults={
                'state': SyncedFile.State.DOWNLOADED, 'size': default_storage.size(name), 'error': ''})
        return received

    def run_once(self, file_budget=None):
        """
        One full round: records first (push, pull), then files within a byte
        budget. Returns counts; raises SyncError when the hub can't be reached.
        """
        budget = file_budget if file_budget is not None else int(
            getattr(settings, 'SYNC_FILE_BUDGET_MB', 64) * 1024 * 1024)
        try:
            stats = {**self.push(), **self.pull()}
            stats['file_bytes_sent'] = self.upload_files(budget)
            stats['file_bytes_received'] = self.download_files(budget)
        except SyncError as exc:
            set_cursor('last_error', str(exc))
            raise
        set_cursor('last_error', '')
        set_cursor('last_sync_at', timezone.now().isoformat())
        return stats


# ------------------------------------------------------------- file helpers
class Refused(SyncError):
    """The hub won't take this file (no permission, bad name): don't retry it."""


def referenced_files():
    """Every file name the local records point at."""
    names = set()
    for row in ImageAnalysis.objects.values_list('image', 'annotated_image', 'report_pdf'):
        names.update(row)
    for row in AnalysisImage.objects.values_list('image', 'annotated_image'):
        names.update(row)
    return {n for n in names if n and files.priority(n) is not None}


def pending_uploads(done):
    todo = [n for n in referenced_files() - done if default_storage.exists(n)]
    return sorted(todo, key=lambda n: (files.priority(n), n))


def pending_downloads():
    kinds = getattr(settings, 'SYNC_DOWNLOAD', ['crop_annotated/', 'crop_reports/'])
    todo = [
        n for n in referenced_files()
        if any(n.startswith(k) for k in kinds) and not default_storage.exists(n)
    ]
    return sorted(todo, key=lambda n: (files.priority(n), n))


def pending_file_count():
    done = set(SyncedFile.objects.values_list('name', flat=True))
    return len(pending_uploads(done)), len(pending_downloads())


def _digest(name):
    h, size = hashlib.sha256(), 0
    with default_storage.open(name, 'rb') as fh:
        for block in iter(lambda: fh.read(files.CHUNK_SIZE), b''):
            h.update(block)
            size += len(block)
    return h.hexdigest(), size


def _partial_path(name):
    folder = Path(settings.MEDIA_ROOT) / '.sync-downloads'
    folder.mkdir(parents=True, exist_ok=True)
    return folder / (hashlib.sha256(name.encode()).hexdigest() + '.part')
