"""
Settings for the desktop app (a laptop "edge" node, see sync/README.md).

Same code as the cloud, run by desktop/launcher.py inside the installed app:
SQLite and files in the user's data folder, no Redis (background work runs
on threads, see api/jobs.py), served on 127.0.0.1 only, and the built
frontend served by Django itself so the app needs no web server.
"""

import os
import secrets
import sys
from pathlib import Path

from .settings import *  # noqa: F401,F403
from .settings import BASE_DIR


def _default_data_dir():
    if sys.platform == 'win32':
        return Path(os.environ.get('LOCALAPPDATA', Path.home() / 'AppData' / 'Local')) / 'Aircrop'
    if sys.platform == 'darwin':
        return Path.home() / 'Library' / 'Application Support' / 'Aircrop'
    return Path(os.environ.get('XDG_DATA_HOME', Path.home() / '.local' / 'share')) / 'aircrop'


DATA_DIR = Path(os.environ.get('AIRCROP_DATA_DIR') or _default_data_dir())
DATA_DIR.mkdir(parents=True, exist_ok=True)


def _secret_key():
    """One random key per installation, kept next to its database."""
    path = DATA_DIR / 'secret.key'
    if not path.exists():
        path.write_text(secrets.token_urlsafe(50))
    return path.read_text().strip()


SECRET_KEY = _secret_key()
DEBUG = False
ALLOWED_HOSTS = ['127.0.0.1', 'localhost']
CORS_ALLOW_ALL_ORIGINS = False
CORS_ALLOWED_ORIGINS = []

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': DATA_DIR / 'aircrop.sqlite3',
        # Waits instead of failing when the sync thread and a request write at once.
        'OPTIONS': {'timeout': 20, 'init_command': 'PRAGMA journal_mode=WAL;'},
    }
}
MEDIA_ROOT = DATA_DIR / 'media'

SYNC_ROLE = 'edge'
SYNC_INTERVAL_SECONDS = float(os.environ.get('SYNC_INTERVAL_SECONDS', '30'))
CELERY_BROKER_URL = ''          # no Redis: threads
FLEET_REDIS_URL = ''            # live drones need the fleet service (cloud / field kit)
WEBODM_URL = ''                 # orthomosaics are made in the cloud and synced down
YOLO_BACKEND = 'onnx'

# The built React app (frontend/dist), served at / by config/urls_desktop.py.
FRONTEND_DIR = Path(os.environ.get('AIRCROP_FRONTEND_DIR') or BASE_DIR / 'frontend_dist')
ROOT_URLCONF = 'config.urls_desktop'

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {
        'file': {
            'class': 'logging.handlers.RotatingFileHandler',
            'filename': DATA_DIR / 'aircrop.log',
            'maxBytes': 2_000_000,
            'backupCount': 3,
        },
    },
    'root': {'handlers': ['file'], 'level': 'INFO'},
}
