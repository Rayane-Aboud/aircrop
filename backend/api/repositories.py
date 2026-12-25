"""
Data access for lands, crop analyses and orthomosaic runs.

Everything that reads or writes these tables goes through the module-level
instances at the bottom (``lands``, ``analyses``, ``orthomosaics``). See
core/repository.py for why.

Every ``for_user`` / ``get_for_user`` method applies the role scoping:
a super admin sees everything, an agronomist what they manage, a farmer what
they own.
"""

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from core.repository import Repository

from . import geo
from .models import AnalysisImage, FlightMission, ImageAnalysis, Land, OrthomosaicTask


class LandRepository(Repository):
    model = Land

    def for_user(self, user, farmer_id=None):
        if user.is_super_admin or user.is_operator:
            # Operators fly over any field; writes stay agronomist/admin-only.
            qs = self.all()
        elif user.is_agronomist:
            qs = self.all().filter(agronomist=user)
        else:
            qs = self.all().filter(farmer=user)
        if farmer_id:
            qs = qs.filter(farmer_id=farmer_id)
        return qs

    def get_for_user(self, user, land_id):
        return self.first(self.for_user(user), id=land_id)

    def create(self, **fields):
        _derive_from_boundary(fields)
        return super().create(**fields)

    def update(self, land, **fields):
        _derive_from_boundary(fields)
        return super().update(land, **fields)

    def set_location(self, land, latitude, longitude, location_name):
        return super().update(
            land, latitude=latitude, longitude=longitude, location_name=location_name
        )

    def set_webodm_project(self, land, project_id):
        return super().update(land, webodm_project_id=project_id)


def _derive_from_boundary(fields):
    """
    When a write sets the boundary, fill in area, centroid and the boundary
    timestamp from it, so every write path (API, admin, sync) stays consistent.
    """
    if 'boundary' not in fields:
        return
    boundary = fields['boundary']
    if boundary:
        area = geo.polygon_area_hectares(boundary)
        if area is not None:
            fields['area_hectares'] = area
        centroid = geo.polygon_centroid(boundary)
        if centroid:
            fields['latitude'], fields['longitude'] = centroid
        fields['boundary_updated_at'] = timezone.now()
    else:
        fields['boundary_updated_at'] = None


class AnalysisRepository(Repository):
    """Crop-health surveys (``ImageAnalysis``) and their images."""

    model = ImageAnalysis

    def for_user(self, user, land_id=None):
        qs = self.all()
        if user.is_agronomist:
            qs = qs.filter(land__agronomist=user)
        elif not user.is_super_admin:
            qs = qs.filter(land__farmer=user)
        if land_id:
            qs = qs.filter(land_id=land_id)
        return qs

    def get_for_user(self, user, analysis_id):
        return self.first(self.for_user(user), id=analysis_id)

    @transaction.atomic
    def create_survey(self, land, created_by, files):
        """
        A survey and one ``AnalysisImage`` per uploaded file. The survey's own
        ``image`` holds the first shot (thumbnails, legacy single-image code).
        """
        analysis = self.create(image=files[0], land=land, created_by=created_by)
        for order, upload in enumerate(files):
            image = AnalysisImage(analysis=analysis, order=order)
            if order == 0:
                # Reuse the file already stored on the survey (no second copy).
                image.image.name = analysis.image.name
            else:
                image.image = upload
            self.save_image(image)
        return analysis

    def images(self, analysis):
        return list(analysis.images.all())

    def save_image(self, image, fields=None):
        created = image._state.adding
        with transaction.atomic():
            if fields is not None and not created:
                image.save(update_fields=fields)
            else:
                image.save()
            self._record(image, 'create' if created else 'update', fields)
        return image

    def mark_processing(self, analysis):
        return self.update(analysis, status=ImageAnalysis.Status.PROCESSING)

    def mark_failed(self, analysis_id, error):
        """Record a failure without needing the (possibly stale) instance."""
        analysis = self.get(analysis_id)
        if analysis is not None:
            self.update(analysis, status=ImageAnalysis.Status.FAILED, error=error)


class OrthomosaicRepository(Repository):
    model = OrthomosaicTask

    def for_user(self, user, land_id=None):
        qs = self.all().filter(land__in=lands.for_user(user))
        if land_id:
            qs = qs.filter(land_id=land_id)
        return qs

    def get_for_user(self, user, task_id):
        return self.first(self.for_user(user).select_related('land'), id=task_id)

    def unfinished(self):
        """Runs WebODM is still working on (committed, not yet finished)."""
        return self.all().filter(
            status__in=[OrthomosaicTask.Status.QUEUED, OrthomosaicTask.Status.RUNNING]
        ).select_related('land')

    def get_completed(self, task_id):
        return self.first(self.all(), id=task_id, status=OrthomosaicTask.Status.COMPLETED)

    def add_images(self, task, count):
        """Count uploaded images atomically (batches may arrive in parallel)."""
        self.all().filter(id=task.id).update(
            image_count=F('image_count') + count, updated_at=timezone.now()
        )
        task.refresh_from_db(fields=['image_count', 'updated_at'])
        self._record(task, 'update', ['image_count'])
        return task


class FlightMissionRepository(Repository):
    model = FlightMission

    def for_user(self, user, land_id=None):
        qs = self.all().filter(land__in=lands.for_user(user)).select_related('land')
        if land_id:
            qs = qs.filter(land_id=land_id)
        return qs

    def get_for_user(self, user, mission_id):
        return self.first(self.for_user(user), id=mission_id)


lands = LandRepository()
analyses = AnalysisRepository()
orthomosaics = OrthomosaicRepository()
flight_missions = FlightMissionRepository()
