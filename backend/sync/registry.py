"""
Which tables sync, which of their fields, in which direction, and who may
see or write them.

Adding a table to sync = adding one ``Entity`` here. The protocol, the
recorder and the applier are generic.

Directions:
  BOTH  - created and edited on laptops and in the cloud (fields, analyses)
  DOWN  - managed in the cloud only, copied to laptops (users, orthomosaics)

Wire format of a value: JSON as-is; foreign keys as the target's id
(UUID string or integer); dates and times as ISO 8601; files as their
storage name (the bytes travel separately, see sync/README.md).
"""

from dataclasses import dataclass

from django.apps import apps
from django.db import models
from django.utils.dateparse import parse_date, parse_datetime

BOTH = 'both'
DOWN = 'down'


@dataclass(frozen=True)
class Entity:
    name: str
    model_label: str
    fields: tuple
    direction: str = BOTH
    # Attribute path from a row to its land id ('id' for Land itself,
    # 'land_id', 'analysis__land_id'); None for user rows.
    land_path: str | None = 'land_id'

    @property
    def model(self):
        return apps.get_model(self.model_label)

    def model_field(self, name):
        return self.model._meta.get_field(name)

    # ------------------------------------------------------------ wire format
    def dump(self, instance, names):
        return {name: _dump_value(self.model_field(name), instance) for name in names}

    def load_into(self, instance, data):
        for name, value in data.items():
            f = self.model_field(name)
            if isinstance(f, models.ForeignKey):
                setattr(instance, f.attname, value)
            elif isinstance(f, models.FileField):
                getattr(instance, name).name = value or None
            elif isinstance(f, models.DateTimeField):
                setattr(instance, name, parse_datetime(value) if value else None)
            elif isinstance(f, models.DateField):
                setattr(instance, name, parse_date(value) if value else None)
            else:
                setattr(instance, name, value)

    def land_id_of(self, instance):
        if self.land_path is None:
            return None
        if self.land_path == 'id':
            return instance.pk
        if self.land_path == 'land_id':
            return instance.land_id
        if self.land_path == 'analysis__land_id':
            return instance.analysis.land_id
        raise ValueError(self.land_path)

    def subject_user_id_of(self, instance):
        return instance.pk if self.land_path is None else None


def _dump_value(f, instance):
    if isinstance(f, models.ForeignKey):
        value = getattr(instance, f.attname)
        return str(value) if value is not None and not isinstance(value, int) else value
    value = getattr(instance, f.name)
    if isinstance(f, models.FileField):
        return value.name or None
    if isinstance(f, (models.DateTimeField, models.DateField)):
        return value.isoformat() if value else None
    if isinstance(f, models.UUIDField):
        return str(value) if value else None
    return value


ENTITIES = {
    e.name: e
    for e in (
        Entity(
            'user', 'accounts.User',
            ('username', 'first_name', 'last_name', 'email', 'role', 'phone',
             'managed_by', 'is_active', 'date_joined'),
            direction=DOWN, land_path=None,
        ),
        Entity(
            'land', 'api.Land',
            ('name', 'farmer', 'agronomist', 'area_hectares', 'crop_type',
             'location_name', 'latitude', 'longitude', 'boundary',
             'boundary_updated_at'),
            land_path='id',
        ),
        Entity(
            'analysis', 'api.ImageAnalysis',
            ('land', 'created_by', 'image', 'annotated_image', 'report_pdf',
             'status', 'report', 'crop_health', 'captured_at', 'latitude',
             'longitude', 'location_name', 'weather', 'error'),
        ),
        Entity(
            'analysis_image', 'api.AnalysisImage',
            ('analysis', 'image', 'annotated_image', 'detections',
             'crop_health', 'order'),
            land_path='analysis__land_id',
        ),
        Entity(
            'orthomosaic', 'api.OrthomosaicTask',
            ('land', 'created_by', 'name', 'preset', 'webodm_project_id',
             'webodm_task_id', 'status', 'progress', 'image_count',
             'available_assets', 'orthophoto_bounds', 'orthophoto_minzoom',
             'orthophoto_maxzoom', 'processing_time_ms', 'error'),
            direction=DOWN,
        ),
        Entity(
            'flight_mission', 'api.FlightMission',
            ('land', 'created_by', 'vehicles', 'params', 'stats', 'routes'),
        ),
    )
}

# Order a full snapshot (backfill, first sync) must follow so parents
# arrive before the rows that point at them.
ORDER = ['user', 'land', 'analysis', 'analysis_image', 'orthomosaic', 'flight_mission']

_BY_LABEL = {}


def for_instance(instance):
    """The Entity for this model instance, or None if the table doesn't sync."""
    if not _BY_LABEL:
        _BY_LABEL.update({e.model_label.lower(): e for e in ENTITIES.values()})
    return _BY_LABEL.get(instance._meta.label_lower)
