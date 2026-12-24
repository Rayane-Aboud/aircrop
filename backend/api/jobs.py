"""
Where background work is sent.

With a job queue configured (CELERY_BROKER_URL, as in docker-compose and
k3s), the analysis goes to the Celery workers: YOLO on the ml queue, then
weather/LLM/PDF on the default queue. Without one (local dev, a laptop
without Redis, tests), it runs on a thread inside the API process, as before.
"""

import threading

from django.conf import settings

from . import pipeline


def submit_analysis(analysis_id):
    if settings.CELERY_BROKER_URL:
        from .tasks import detect_analysis

        detect_analysis.delay(str(analysis_id))
    else:
        threading.Thread(
            target=pipeline.process_analysis, args=(analysis_id,), daemon=True
        ).start()
