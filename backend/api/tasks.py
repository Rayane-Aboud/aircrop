"""
Celery tasks. Thin wrappers: the work itself lives in pipeline.py and
orthomosaic.py so it also runs without a queue (see jobs.py).
"""

from celery import shared_task

from . import orthomosaic, pipeline
from .repositories import orthomosaics as orthomosaic_runs


@shared_task(name='api.tasks.detect_analysis')
def detect_analysis(analysis_id):
    """Stage 1 on the ml queue; hands over to stage 2 on the default queue."""
    if pipeline.detect(analysis_id):
        enrich_analysis.delay(analysis_id)


@shared_task(name='api.tasks.enrich_analysis')
def enrich_analysis(analysis_id):
    pipeline.enrich(analysis_id)


@shared_task(name='api.tasks.sync_orthomosaics')
def sync_orthomosaics():
    """
    Periodic (celery beat): pull the state of every unfinished WebODM run,
    so runs complete even when nobody has the page open.
    """
    for run in orthomosaic_runs.unfinished():
        orthomosaic.sync(run, force=True)
