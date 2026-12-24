"""
Gunicorn settings for the API container.

Prometheus: with several worker processes, each one keeps its own metrics.
prometheus_client's multiprocess mode makes them write to a shared directory
that /metrics (django-prometheus) reads and sums. Set here, before the app
loads, so only the API uses it (the Celery containers don't run gunicorn).
"""

import os
import shutil

bind = '0.0.0.0:8000'
workers = int(os.environ.get('GUNICORN_WORKERS', '2'))
# Threads: map tiles arrive ~20 at a time and asset downloads stream for
# minutes; they mostly wait on WebODM, so threads are cheap concurrency.
threads = int(os.environ.get('GUNICORN_THREADS', '8'))
timeout = 120
accesslog = '-'

os.environ.setdefault('PROMETHEUS_MULTIPROC_DIR', '/tmp/prometheus')


def on_starting(server):
    path = os.environ['PROMETHEUS_MULTIPROC_DIR']
    shutil.rmtree(path, ignore_errors=True)
    os.makedirs(path, exist_ok=True)


def child_exit(server, worker):
    from prometheus_client import multiprocess

    multiprocess.mark_process_dead(worker.pid)
