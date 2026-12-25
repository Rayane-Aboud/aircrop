"""
Which logged changes a user may pull. Mirrors the repositories' role
scoping, expressed on the columns stored with each change (``land_id``,
``subject_user_id``) so a pull is a single indexed query.
"""

from django.db.models import Q

from accounts.repositories import users
from api.models import Land
from api.repositories import lands

LAND_SCOPED = ['land', 'orthomosaic', 'flight_mission']
REPORT_SCOPED = ['analysis', 'analysis_image']


def visible_changes(user):
    field_ids = lands.for_user(user).values('id')
    # Operators fly over every field but never see reports (as in the API).
    report_ids = Land.objects.none().values('id') if user.is_operator else field_ids
    fields_of_user = Land.objects.filter(id__in=field_ids)
    people = (
        Q(subject_user_id=user.id)
        | Q(subject_user_id__in=users.for_actor(user).values('id'))
        | Q(subject_user_id__in=fields_of_user.values('farmer_id'))
        | Q(subject_user_id__in=fields_of_user.values('agronomist_id'))
    )
    return (
        Q(entity__in=LAND_SCOPED, land_id__in=field_ids)
        | Q(entity__in=REPORT_SCOPED, land_id__in=report_ids)
        | (Q(entity='user') & people)
    )
