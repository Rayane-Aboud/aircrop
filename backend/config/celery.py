"""
Celery app: runs the heavy and slow work outside the API process.

Queues (see CELERY_TASK_ROUTES in settings.py):
  ml       YOLO inference. Served only by the worker-ml container, the only
           image with PyTorch.
  default  weather, LLM report, PDF, orthomosaic status sync. Served by the
           light worker container (same image as the API).

The scheduler (celery beat) container enqueues the periodic jobs.
"""

import os

from celery import Celery

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

app = Celery('aircrop')
app.config_from_object('django.conf:settings', namespace='CELERY')
app.autodiscover_tasks()
