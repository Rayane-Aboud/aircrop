# PyInstaller spec: the Django backend as one folder that the desktop app
# ships and starts (see desktop/launcher.py and ../desktop/src-tauri).
#
#   cd backend && pyinstaller --noconfirm desktop/aircrop-backend.spec
#   -> dist/backend/aircrop-backend[.exe] + dist/backend/_internal/
#
# The built frontend must be in ../frontend/dist first (npm run build).
# A folder (not one file) starts in about a second instead of unpacking
# ~150 MB to a temp folder on every launch.
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = Path(SPECPATH).parent          # backend/
FRONTEND = ROOT.parent / 'frontend' / 'dist'
if not (FRONTEND / 'index.html').exists():
    raise SystemExit('Build the frontend first: cd frontend && npm run build')

# Django finds apps, migrations, middleware and URL modules by name, so
# every module is listed: our own straight from the source tree (they can't
# be imported while bundling), third-party ones through PyInstaller.
hidden = []
for pkg in ('config', 'core', 'accounts', 'api', 'sync', 'desktop'):
    for path in (ROOT / pkg).rglob('*.py'):
        if 'tests' in path.stem or path.stem.startswith('test_'):
            continue
        parts = path.relative_to(ROOT).with_suffix('').parts
        hidden.append('.'.join(parts[:-1] if parts[-1] == '__init__' else parts))
for pkg in ('django', 'rest_framework', 'rest_framework_simplejwt', 'corsheaders',
            'django_prometheus', 'waitress', 'celery', 'kombu'):
    hidden += collect_submodules(pkg)

datas = [
    (str(ROOT / 'api' / 'ml_models' / 'crop_health' / 'best.onnx'), 'api/ml_models/crop_health'),
    (str(ROOT / 'api' / 'assets'), 'api/assets'),
    (str(ROOT / 'api' / 'sample_images'), 'api/sample_images'),
    (str(FRONTEND), 'frontend_dist'),
]
for pkg in ('django', 'rest_framework', 'reportlab'):
    datas += collect_data_files(pkg)

a = Analysis(
    [str(ROOT / 'desktop' / 'launcher.py')],
    pathex=[str(ROOT)],
    hiddenimports=hidden,
    datas=datas,
    excludes=['torch', 'ultralytics', 'cv2', 'matplotlib', 'tkinter', 'IPython',
              'psycopg2', 'gunicorn', 'pytest'],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name='aircrop-backend',
    # Console app: the desktop shell starts it hidden (CREATE_NO_WINDOW) and
    # reads AIRCROP_READY from its stdout, which a windowed build can't write.
    console=True,
)
coll = COLLECT(exe, a.binaries, a.datas, name='backend')
