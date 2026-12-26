"""Tests for the laptop ↔ cloud sync (hub side, applier, clock, files)."""

import hashlib
import tempfile
import time
import uuid
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.test import SimpleTestCase, TestCase, override_settings
from rest_framework.test import APIClient

from accounts.models import Role
from accounts.repositories import users
from api.models import ImageAnalysis, Land
from api.repositories import analyses, lands

from . import files, node
from .apply import apply_changes
from .hlc import ClockDriftError, HybridLogicalClock, format_ts
from .models import Change, Conflict, Device, RecordClock

User = get_user_model()


def ts(offset_ms=0, node_id='dev1'):
    """An HLC timestamp relative to now, as a device would stamp it."""
    return format_ts(int(time.time() * 1000) + offset_ms, 0, node_id)


class ClockTests(SimpleTestCase):
    def test_monotonic_even_when_wall_clock_goes_back(self):
        wall = iter([1000, 900, 900, 2000])
        c = HybridLogicalClock('a', wall=lambda: next(wall))
        stamps = [c.now() for _ in range(4)]
        self.assertEqual(stamps, sorted(stamps))
        self.assertEqual(len(set(stamps)), 4)

    def test_receive_moves_clock_past_remote(self):
        c = HybridLogicalClock('a', wall=lambda: 1000)
        c.receive(format_ts(5000, 3, 'b'))
        self.assertGreater(c.now(), format_ts(5000, 3, 'b'))

    def test_refuses_absurd_future(self):
        c = HybridLogicalClock('a', wall=lambda: 1000)
        with self.assertRaises(ClockDriftError):
            c.receive(format_ts(1000 + 3 * 24 * 3600 * 1000, 0, 'b'))


class _World(TestCase):
    def setUp(self):
        node.reset()
        self.admin = users.create_user(username='admin', password='pw', role=Role.SUPER_ADMIN)
        self.agro = users.create_user(username='agro', password='pw', role=Role.AGRONOMIST)
        self.agro2 = users.create_user(username='agro2', password='pw', role=Role.AGRONOMIST)
        self.farmer = users.create_user(username='farmer', password='pw', role=Role.FARMER, managed_by=self.agro)
        self.pilot = users.create_user(username='pilot', password='pw', role=Role.OPERATOR)
        self.land = lands.create(name='North', farmer=self.farmer, agronomist=self.agro, crop_type='wheat')
        self.other_land = lands.create(name='Elsewhere', farmer=self.farmer, agronomist=self.agro2)

    def device(self, user):
        api = APIClient()
        api.force_authenticate(user)
        resp = api.post('/api/sync/devices/', {'id': str(uuid.uuid4()), 'name': 'Laptop'}, format='json')
        self.assertEqual(resp.status_code, 201, resp.content)
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Device {resp.json()['token']}")
        client.device_id = resp.json()['device']['id']
        return client

    def push(self, client, *changes):
        resp = client.post('/api/sync/push/', {'changes': list(changes)}, format='json')
        self.assertEqual(resp.status_code, 200, resp.content)
        return [r['status'] for r in resp.json()['results']], resp.json()['results']

    @staticmethod
    def change(entity, entity_id, data=None, op='upsert', hlc=None):
        return {
            'id': str(uuid.uuid4()), 'entity': entity, 'entity_id': str(entity_id),
            'op': op, 'hlc': hlc or ts(), 'data': data or {},
        }


class RecorderTests(_World):
    def test_create_logs_every_synced_field(self):
        c = Change.objects.filter(entity='land', entity_id=str(self.land.id)).get()
        self.assertEqual(c.op, 'upsert')
        self.assertEqual(c.data['name'], 'North')
        self.assertEqual(c.data['farmer'], self.farmer.id)
        self.assertEqual(c.land_id, self.land.id)
        self.assertNotIn('webodm_project_id', c.data)

    def test_update_logs_only_written_fields(self):
        lands.update(self.land, crop_type='barley')
        c = Change.objects.filter(entity='land').order_by('-seq').first()
        self.assertEqual(c.data, {'crop_type': 'barley'})
        clock = RecordClock.objects.get(entity='land', entity_id=str(self.land.id))
        self.assertEqual(clock.fields['crop_type'], c.hlc)

    def test_delete_logs_tombstone(self):
        land_id = self.land.id
        lands.delete(self.land)
        c = Change.objects.order_by('-seq').first()
        self.assertEqual((c.op, c.entity_id, c.land_id), ('delete', str(land_id), land_id))
        self.assertTrue(RecordClock.objects.get(entity='land', entity_id=str(land_id)).deleted_hlc)

    def test_passwords_never_logged(self):
        for c in Change.objects.filter(entity='user'):
            self.assertNotIn('password', c.data)


class DeviceTests(_World):
    def test_token_authenticates_and_revoke_stops_it(self):
        client = self.device(self.agro)
        self.assertEqual(client.get('/api/sync/pull/').status_code, 200)
        api = APIClient()
        api.force_authenticate(self.agro)
        self.assertEqual(api.post(f'/api/sync/devices/{client.device_id}/revoke/').status_code, 204)
        self.assertEqual(client.get('/api/sync/pull/').status_code, 401)

    def test_device_id_belongs_to_one_account(self):
        client = self.device(self.agro)
        api = APIClient()
        api.force_authenticate(self.agro2)
        resp = api.post('/api/sync/devices/', {'id': client.device_id, 'name': 'x'}, format='json')
        self.assertEqual(resp.status_code, 409)

    def test_jwt_cannot_push(self):
        api = APIClient()
        api.force_authenticate(self.agro)
        self.assertIn(api.post('/api/sync/push/', {'changes': []}, format='json').status_code, (401, 403))

    def test_token_stored_hashed(self):
        self.device(self.agro)
        d = Device.objects.get()
        self.assertEqual(len(d.token_hash), 64)


class PushTests(_World):
    def test_new_field_from_laptop(self):
        client = self.device(self.agro)
        land_id = uuid.uuid4()
        change = self.change('land', land_id, {
            'name': 'Offline field', 'farmer': self.farmer.id, 'agronomist': self.agro.id,
            'crop_type': 'potato',
        })
        self.assertEqual(self.push(client, change)[0], ['applied'])
        self.assertEqual(Land.objects.get(id=land_id).crop_type, 'potato')
        # A retry after a dropped connection changes nothing.
        self.assertEqual(self.push(client, change)[0], ['duplicate'])
        logged = Change.objects.get(change_id=change['id'])
        self.assertEqual(logged.origin, client.device_id)

    def test_analysis_with_images_in_one_push(self):
        client = self.device(self.agro)
        a, img = uuid.uuid4(), uuid.uuid4()
        statuses, _ = self.push(
            client,
            self.change('analysis', a, {'land': str(self.land.id), 'image': 'crop_images/x.jpg',
                                        'status': 'done', 'crop_health': {'verdict': 'healthy'},
                                        'created_by': self.agro.id}),
            self.change('analysis_image', img, {'analysis': str(a), 'image': 'crop_images/x.jpg', 'order': 0}),
        )
        self.assertEqual(statuses, ['applied', 'applied'])
        self.assertEqual(ImageAnalysis.objects.get(id=a).images.get().id, img)

    def test_permissions(self):
        agro = self.device(self.agro)
        farmer = self.device(self.farmer)
        statuses, results = self.push(
            agro,
            self.change('land', self.other_land.id, {'name': 'mine now'}),           # not theirs
            self.change('land', uuid.uuid4(), {'name': 'x', 'farmer': self.farmer.id,
                                               'agronomist': self.agro2.id}),          # for someone else
            self.change('user', self.farmer.id, {'role': 'super_admin'}),             # cloud-only table
            self.change('analysis', uuid.uuid4(), {'land': str(self.other_land.id), 'image': 'a.jpg'}),
            self.change('land', self.land.id, {'password': 'x'}),                     # not a synced field
        )
        self.assertEqual(statuses, ['rejected'] * 5, results)
        self.assertEqual(self.push(farmer, self.change('land', self.land.id, {'name': 'x'}))[0], ['rejected'])
        self.assertEqual(Land.objects.get(id=self.other_land.id).name, 'Elsewhere')
        self.assertEqual(User.objects.get(id=self.farmer.id).role, Role.FARMER)

    def test_operator_may_log_flights_but_not_edit_fields(self):
        client = self.device(self.pilot)
        statuses, _ = self.push(
            client,
            self.change('flight_mission', uuid.uuid4(), {'land': str(self.other_land.id), 'vehicles': ['sim-1']}),
            self.change('land', self.land.id, {'name': 'x'}),
        )
        self.assertEqual(statuses, ['applied', 'rejected'])

    def test_bad_input_is_rejected_per_change(self):
        client = self.device(self.agro)
        statuses, _ = self.push(
            client,
            {'id': 'nope'},
            self.change('land', 'not-a-uuid', {'name': 'x'}),
            self.change('land', self.land.id, {'name': 'x'}, hlc='yesterday'),
            self.change('land', self.land.id, {'name': 'from 2099'}, hlc=ts(10 * 24 * 3600 * 1000)),
            self.change('land', self.land.id, {'name': 'ok'}),
        )
        self.assertEqual(statuses, ['rejected'] * 4 + ['applied'])

    def test_too_many_changes(self):
        client = self.device(self.agro)
        resp = client.post('/api/sync/push/', {'changes': [{}] * 501}, format='json')
        self.assertEqual(resp.status_code, 413)


class ConflictTests(_World):
    def test_field_level_last_writer_wins(self):
        client = self.device(self.agro)
        offline_edit = ts(1000)                  # made on the laptop
        node.clock().receive(ts(2000, 'hub'))    # ...and later, in the office:
        lands.update(self.land, name='Renamed in the office')
        statuses, _ = self.push(
            client,
            self.change('land', self.land.id, {'name': 'Renamed in the field', 'crop_type': 'olive'},
                        hlc=offline_edit),
        )
        self.assertEqual(statuses, ['partial'])
        land = Land.objects.get(id=self.land.id)
        self.assertEqual(land.name, 'Renamed in the office')   # newer edit kept
        self.assertEqual(land.crop_type, 'olive')              # untouched field merged
        conflict = Conflict.objects.get()
        self.assertEqual((conflict.field, conflict.lost_value), ('name', 'Renamed in the field'))

    def test_newer_offline_edit_wins(self):
        client = self.device(self.agro)
        self.assertEqual(self.push(client, self.change('land', self.land.id, {'name': 'Field edit'}))[0], ['applied'])
        self.assertEqual(Land.objects.get(id=self.land.id).name, 'Field edit')

    def test_delete_beats_concurrent_edit(self):
        client = self.device(self.agro)
        statuses, _ = self.push(
            client,
            self.change('land', self.land.id, op='delete'),
            self.change('land', self.land.id, {'name': 'zombie'}, hlc=ts(1000)),
        )
        self.assertEqual(statuses, ['applied', 'stale'])
        self.assertFalse(Land.objects.filter(id=self.land.id).exists())

    def test_hub_and_laptop_converge(self):
        """Apply the same two edits in opposite orders: same result."""
        older, newer = ts(1000, 'a'), ts(5000, 'b')
        e1 = self.change('land', self.land.id, {'name': 'older'}, hlc=older)
        e2 = self.change('land', self.land.id, {'name': 'newer'}, hlc=newer)
        other = lands.create(name='?', farmer=self.farmer, agronomist=self.agro)
        apply_changes([e2, e1], origin='x')
        self.assertEqual(Land.objects.get(id=self.land.id).name, 'newer')
        f1 = self.change('land', other.id, {'name': 'older'}, hlc=older)
        f2 = self.change('land', other.id, {'name': 'newer'}, hlc=newer)
        apply_changes([f1, f2], origin='x')
        self.assertEqual(Land.objects.get(id=other.id).name, 'newer')


class PullTests(_World):
    def pull_all(self, client, since=0, limit=500):
        out, has_more = [], True
        while has_more:
            body = client.get('/api/sync/pull/', {'since': since, 'limit': limit}).json()
            out += body['changes']
            since, has_more = body['cursor'], body['has_more']
        return out, since

    def test_scoped_to_what_the_user_may_see(self):
        analyses.create(land=self.other_land, image='a.jpg')
        mine = analyses.create(land=self.land, image='b.jpg')
        changes, _ = self.pull_all(self.device(self.agro))
        lands_seen = {c['entity_id'] for c in changes if c['entity'] == 'land'}
        self.assertEqual(lands_seen, {str(self.land.id)})
        self.assertEqual({c['entity_id'] for c in changes if c['entity'] == 'analysis'}, {str(mine.id)})
        users_seen = {int(c['entity_id']) for c in changes if c['entity'] == 'user'}
        self.assertEqual(users_seen, {self.agro.id, self.farmer.id})

    def test_operator_sees_fields_but_no_reports(self):
        analyses.create(land=self.land, image='b.jpg')
        changes, _ = self.pull_all(self.device(self.pilot))
        self.assertEqual({c['entity'] for c in changes}, {'land', 'user'})
        self.assertEqual(len({c['entity_id'] for c in changes if c['entity'] == 'land'}), 2)

    def test_own_changes_not_echoed_and_cursor_resumes(self):
        client = self.device(self.agro)
        _, cursor = self.pull_all(client)
        self.push(client, self.change('land', self.land.id, {'name': 'from laptop'}))
        lands.update(self.land, crop_type='corn')
        changes, cursor2 = self.pull_all(client, since=cursor)
        self.assertEqual([c['data'] for c in changes], [{'crop_type': 'corn'}])
        self.assertEqual(self.pull_all(client, since=cursor2)[0], [])

    def test_pagination(self):
        for i in range(7):
            lands.update(self.land, crop_type=f'c{i}')
        client = self.device(self.agro)
        paged, _ = self.pull_all(client, limit=2)
        whole, _ = self.pull_all(client, limit=500)
        self.assertEqual([c['id'] for c in paged], [c['id'] for c in whole])


class EdgeTests(_World):
    @override_settings(SYNC_ROLE='edge')
    def test_edge_has_no_hub_endpoints_and_reports_status(self):
        node.reset()
        api = APIClient()
        api.force_authenticate(self.agro)
        self.assertEqual(api.post('/api/sync/devices/', {'id': str(uuid.uuid4())}, format='json').status_code, 404)
        body = api.get('/api/sync/status/').json()
        self.assertEqual(body['role'], 'edge')
        self.assertFalse(body['registered'])
        lands.update(self.land, name='offline edit')
        self.assertEqual(api.get('/api/sync/status/').json()['pending'], 1)
        node.reset()


class FileTests(_World):
    DATA = b'0123456789' * 3   # 30 bytes, sent in 8-byte chunks

    def setUp(self):
        media = tempfile.TemporaryDirectory(prefix='aircrop-sync-test-')
        self.addCleanup(media.cleanup)
        override = self.settings(MEDIA_ROOT=media.name)
        override.enable()
        self.addCleanup(override.disable)
        super().setUp()
        self.name = 'crop_images/2026/12/26/abc123-photo.jpg'
        self.analysis = analyses.create(land=self.land, image=self.name)
        self.sha = hashlib.sha256(self.DATA).hexdigest()
        self.client_ = self.device(self.agro)
        patcher = mock.patch.object(files, 'CHUNK_SIZE', 8)
        patcher.start()
        self.addCleanup(patcher.stop)

    def put(self, offset, body, sha=None, name=None, size=None, client=None):
        q = f'?name={name or self.name}&size={size or len(self.DATA)}'
        return (client or self.client_).put(
            f'/api/sync/files/{sha or self.sha}/{offset}/{q}', body,
            content_type='application/octet-stream')

    def status(self):
        return self.client_.get(f'/api/sync/files/{self.sha}/', {'name': self.name, 'size': 30}).json()

    def test_resumable_upload(self):
        self.assertEqual(self.status(), {'complete': False, 'received': 0})
        self.assertEqual(self.put(0, self.DATA[0:8]).json()['received'], 8)
        self.assertEqual(self.put(0, self.DATA[0:8]).json()['received'], 8)   # retry: no-op
        self.assertEqual(self.put(16, self.DATA[16:24]).status_code, 409)      # gap
        self.assertEqual(self.status()['received'], 8)                          # resume point
        for offset in (8, 16, 24):
            resp = self.put(offset, self.DATA[offset:offset + 8])
        self.assertEqual(resp.json(), {'complete': True, 'received': 30})
        with default_storage.open(self.name, 'rb') as fh:
            self.assertEqual(fh.read(), self.DATA)
        self.assertEqual(files._chunks(self.sha), [])   # chunks cleaned up

    def test_corrupted_upload_is_refused(self):
        bad = hashlib.sha256(b'other').hexdigest()
        for offset in (0, 8, 16, 24):
            resp = self.put(offset, self.DATA[offset:offset + 8], sha=bad)
        self.assertEqual(resp.status_code, 422)
        self.assertFalse(default_storage.exists(self.name))

    def test_upload_permissions(self):
        other = self.device(self.agro2)
        self.assertEqual(self.put(0, self.DATA[:8], client=other).status_code, 403)
        self.assertEqual(self.put(0, self.DATA[:8], name='crop_images/not-referenced.jpg').status_code, 403)
        self.assertEqual(self.put(0, self.DATA[:8], name='../etc/passwd').status_code, 400)
        self.assertEqual(self.put(0, self.DATA[:8], name='surveys/x.jpg').status_code, 400)
        self.assertEqual(self.put(0, self.DATA[:8], sha='zz').status_code, 400)

    def test_download_with_range(self):
        default_storage.save(self.name, ContentFile(self.DATA))
        url = '/api/sync/files/download/'
        full = self.client_.get(url, {'name': self.name})
        self.assertEqual((full.status_code, b''.join(full.streaming_content)), (200, self.DATA))
        part = self.client_.get(url, {'name': self.name}, HTTP_RANGE='bytes=25-')
        self.assertEqual(part.status_code, 206)
        self.assertEqual(b''.join(part.streaming_content), self.DATA[25:])
        self.assertEqual(part['Content-Range'], 'bytes 25-29/30')
        self.assertEqual(self.device(self.pilot).get(url, {'name': self.name}).status_code, 403)
        self.assertEqual(self.client_.get(url, {'name': 'crop_reports/missing.pdf'}).status_code, 403)

    def test_new_files_get_unique_names(self):
        a = analyses.create(land=self.land, image=ContentFile(b'x', name='DJI_0001.JPG'))
        b = analyses.create(land=self.land, image=ContentFile(b'y', name='DJI_0001.JPG'))
        self.assertNotEqual(a.image.name, b.image.name)
        self.assertTrue(a.image.name.endswith('-DJI_0001.JPG'))


class DesktopEndpointTests(_World):
    def test_hub_info_and_edge_only_endpoints(self):
        anon = APIClient()
        self.assertEqual(anon.get('/api/sync/info/').json(), {'role': 'hub'})
        self.assertEqual(anon.post('/api/sync/connect/', {}, format='json').status_code, 404)

    @override_settings(SYNC_ROLE='edge')
    def test_edge_connect_validates_and_info_is_public(self):
        node.reset()
        anon = APIClient()
        self.assertEqual(anon.get('/api/sync/info/').json()['registered'], False)
        self.assertEqual(anon.post('/api/sync/connect/', {'hub_url': 'ftp://x'}, format='json').status_code, 400)
        from .client import set_cursor
        set_cursor('linked_user', 'agro')
        resp = anon.post('/api/sync/connect/', {'hub_url': 'https://x', 'username': 'agro2',
                                                'password': 'pw'}, format='json')
        self.assertEqual(resp.status_code, 409)   # a laptop belongs to one account
        node.reset()
