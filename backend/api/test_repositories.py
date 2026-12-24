"""Tests for the repository layer (core/repository.py, */repositories.py)."""

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from rest_framework.test import APITestCase

from accounts.models import Role
from accounts.repositories import users
from api.models import ImageAnalysis
from api.repositories import analyses, lands, orthomosaics
from config.settings import _database_from_url
from core import repository

User = get_user_model()

SQUARE = {
    'type': 'Polygon',
    'coordinates': [[[2.80, 36.40], [2.81, 36.40], [2.81, 36.41], [2.80, 36.41], [2.80, 36.40]]],
}


class RecordingChangeRecorder(repository.ChangeRecorder):
    def __init__(self):
        self.events = []

    def record(self, instance, op, fields=None):
        self.events.append((type(instance).__name__, op, tuple(fields or ())))


class _People(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user('admin', password='pw', role=Role.SUPER_ADMIN)
        self.agro = User.objects.create_user('agro', password='pw', role=Role.AGRONOMIST)
        self.other_agro = User.objects.create_user('agro2', password='pw', role=Role.AGRONOMIST)
        self.farmer = User.objects.create_user(
            'farmer', password='pw', role=Role.FARMER, managed_by=self.agro
        )
        self.other_farmer = User.objects.create_user(
            'farmer2', password='pw', role=Role.FARMER, managed_by=self.other_agro
        )
        self.land = lands.create(name='Mine', farmer=self.farmer, agronomist=self.agro)
        self.other_land = lands.create(
            name='Theirs', farmer=self.other_farmer, agronomist=self.other_agro
        )


class ScopingTests(_People):
    def test_lands_are_scoped_by_role(self):
        self.assertEqual(set(lands.for_user(self.admin)), {self.land, self.other_land})
        self.assertEqual(list(lands.for_user(self.agro)), [self.land])
        self.assertEqual(list(lands.for_user(self.farmer)), [self.land])

    def test_get_for_user_hides_other_peoples_rows(self):
        self.assertEqual(lands.get_for_user(self.agro, self.land.id), self.land)
        self.assertIsNone(lands.get_for_user(self.agro, self.other_land.id))

    def test_malformed_id_is_not_found(self):
        self.assertIsNone(lands.get_for_user(self.admin, 'not-a-uuid'))
        self.assertIsNone(analyses.get('not-a-uuid'))
        self.assertIsNone(orthomosaics.get_completed('nope'))

    def test_analyses_follow_land_ownership(self):
        mine = analyses.create(image='x.jpg', land=self.land)
        analyses.create(image='y.jpg', land=self.other_land)
        self.assertEqual(list(analyses.for_user(self.farmer)), [mine])
        self.assertEqual(list(analyses.for_user(self.agro, land_id=self.land.id)), [mine])
        self.assertEqual(analyses.for_user(self.admin).count(), 2)

    def test_users_are_scoped_by_actor(self):
        self.assertEqual(list(users.for_actor(self.agro)), [self.farmer])
        self.assertEqual(list(users.for_actor(self.farmer)), [])
        self.assertEqual(
            set(users.for_actor(self.admin, role=Role.FARMER)),
            {self.farmer, self.other_farmer},
        )


class WriteTests(_People):
    def test_boundary_derives_area_centroid_and_stamp(self):
        land = lands.update(self.land, boundary=SQUARE)
        self.assertGreater(land.area_hectares, 0)
        self.assertAlmostEqual(land.latitude, 36.405, places=3)
        self.assertIsNotNone(land.boundary_updated_at)

        land = lands.update(land, boundary=None)
        self.assertIsNone(land.boundary_updated_at)

    def test_create_user_hashes_password(self):
        user = users.create_user(username='new', password='s3cret!', role=Role.FARMER)
        self.assertTrue(user.check_password('s3cret!'))
        self.assertNotEqual(user.password, 's3cret!')

    def test_deactivate_keeps_the_row(self):
        users.deactivate(self.farmer)
        self.farmer.refresh_from_db()
        self.assertFalse(self.farmer.is_active)

    def test_mark_failed_records_error(self):
        analysis = analyses.create(image='x.jpg', land=self.land)
        analyses.mark_failed(analysis.id, 'boom')
        analysis.refresh_from_db()
        self.assertEqual(analysis.status, ImageAnalysis.Status.FAILED)
        self.assertEqual(analysis.error, 'boom')


class ChangeRecorderTests(_People):
    """Every write made through a repository reaches the change recorder."""

    def setUp(self):
        super().setUp()
        self.recorder = RecordingChangeRecorder()
        self.previous = repository.change_recorder
        repository.set_change_recorder(self.recorder)

    def tearDown(self):
        repository.set_change_recorder(self.previous)

    def test_create_update_delete_are_recorded(self):
        land = lands.create(name='Tracked', farmer=self.farmer, agronomist=self.agro)
        lands.update(land, crop_type='wheat')
        lands.delete(land)
        self.assertEqual(
            self.recorder.events,
            [
                ('Land', 'create', ()),
                ('Land', 'update', ('crop_type', 'updated_at')),
                ('Land', 'delete', ()),
            ],
        )

    def test_api_writes_go_through_repositories(self):
        client = APITestCase.client_class()
        client.force_authenticate(self.agro)
        res = client.post(
            '/api/lands/', {'name': 'Via API', 'farmer': self.farmer.id}, format='json'
        )
        self.assertEqual(res.status_code, 201, res.data)
        res = client.patch(f"/api/lands/{res.data['id']}/", {'crop_type': 'olive'}, format='json')
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(
            [(m, op) for m, op, _ in self.recorder.events], [('Land', 'create'), ('Land', 'update')]
        )


class DatabaseUrlTests(SimpleTestCase):
    def test_postgres(self):
        db = _database_from_url('postgres://aircrop:p%40ss@db.example:6543/aircrop')
        self.assertEqual(db['ENGINE'], 'django.db.backends.postgresql')
        self.assertEqual(
            (db['NAME'], db['USER'], db['PASSWORD'], db['HOST'], db['PORT']),
            ('aircrop', 'aircrop', 'p@ss', 'db.example', '6543'),
        )

    def test_sqlite_absolute_path(self):
        db = _database_from_url('sqlite:////var/lib/aircrop/aircrop.db')
        self.assertEqual(db, {
            'ENGINE': 'django.db.backends.sqlite3', 'NAME': '/var/lib/aircrop/aircrop.db',
        })

    def test_unknown_scheme_is_rejected(self):
        with self.assertRaises(ValueError):
            _database_from_url('mysql://x/y')


class JobDispatchTests(TestCase):
    """api/jobs.py sends work to Celery when a broker is set, else a thread."""

    def test_without_broker_runs_on_a_thread(self):
        from unittest import mock

        from api import jobs

        with self.settings(CELERY_BROKER_URL=''), \
                mock.patch('api.pipeline.process_analysis') as process:
            jobs.submit_analysis('abc')
            # The thread runs immediately; give it a moment to call through.
            for _ in range(50):
                if process.called:
                    break
                import time
                time.sleep(0.01)
        process.assert_called_once_with('abc')

    def test_with_broker_enqueues_the_ml_stage(self):
        from unittest import mock

        from api import jobs

        with self.settings(CELERY_BROKER_URL='redis://broker:6379/0'), \
                mock.patch('api.tasks.detect_analysis.delay') as delay:
            jobs.submit_analysis('abc')
        delay.assert_called_once_with('abc')

    def test_ml_stage_is_routed_to_the_ml_queue(self):
        from django.conf import settings

        self.assertEqual(
            settings.CELERY_TASK_ROUTES['api.tasks.detect_analysis'], {'queue': 'ml'}
        )


class PipelineStageTests(_People):
    def test_detect_then_enrich_marks_done(self):
        from unittest import mock

        from api import pipeline

        analysis = analyses.create(image='x.jpg', land=self.land)
        with mock.patch('api.pipeline._analyze_survey_image',
                        return_value=([{'class_name': 'healthy', 'confidence': 0.9}], False)), \
                mock.patch('api.pipeline._attach_weather'), \
                mock.patch('api.pipeline._attach_llm_report'), \
                mock.patch('api.pipeline._attach_pdf'):
            self.assertTrue(pipeline.detect(analysis.id))
            analysis.refresh_from_db()
            self.assertEqual(analysis.status, ImageAnalysis.Status.PROCESSING)
            self.assertEqual(analysis.crop_health['status'], 'healthy')

            pipeline.enrich(analysis.id)
        analysis.refresh_from_db()
        self.assertEqual(analysis.status, ImageAnalysis.Status.DONE)


class HealthTests(TestCase):
    def test_probes(self):
        self.assertEqual(self.client.get('/api/healthz').json(), {'status': 'ok'})
        self.assertEqual(self.client.get('/api/readyz').json(), {'status': 'ok'})
