"""
File transfer for the sync: photos, annotated images and report PDFs.

Records carry a file's storage name; the bytes travel here, separately, so
results (small) never wait behind photos (large).

Identity: the storage name, unique on every machine (api/storage_paths.py).
Integrity: SHA-256, checked by the hub before a file becomes visible.

Upload (laptop -> hub), resumable and safe with several hub replicas:
    GET  /api/sync/files/<sha256>/?name=&size=      -> {complete, received}
    PUT  /api/sync/files/<sha256>/<offset>/?name=&size=   body = one chunk
Each chunk is stored as its own object under ``.sync-uploads/<sha256>/`` in
the default storage (disk now, S3 later), so any replica can take the next
chunk. The last chunk assembles the file, checks the hash, and saves it
under its name.

Download (hub -> laptop), resumable with HTTP Range:
    GET  /api/sync/files/download/?name=

Who may do what follows the records that point at the file: upload if you
may write one of them, download if you may see one of them.
"""

import hashlib
import re
import tempfile

from django.core.files import File
from django.core.files.storage import default_storage
from django.db.models import Q

from api.models import AnalysisImage, ImageAnalysis

CHUNK_SIZE = 1024 * 1024
MAX_FILE_SIZE = 512 * 1024 * 1024
UPLOAD_DIR = '.sync-uploads'
# Name prefixes the sync may move, and the order results go out in.
PRIORITY = {'crop_annotated/': 0, 'crop_reports/': 1, 'crop_images/': 2}

_SHA = re.compile(r'^[0-9a-f]{64}$')


class FileRefused(Exception):
    def __init__(self, status, detail):
        super().__init__(detail)
        self.status = status


def priority(name):
    for prefix, rank in PRIORITY.items():
        if name.startswith(prefix):
            return rank
    return None


def check_name(name):
    if not name or len(name) > 255 or '..' in name.split('/') or name.startswith('/') or '\\' in name:
        raise FileRefused(400, 'bad file name')
    if priority(name) is None:
        raise FileRefused(400, 'not a synced file')


def check_sha(sha):
    if not _SHA.match(sha or ''):
        raise FileRefused(400, 'sha256 must be 64 lowercase hex characters')


# ------------------------------------------------------------- permissions
def _referencing(name):
    analyses = ImageAnalysis.objects.filter(
        Q(image=name) | Q(annotated_image=name) | Q(report_pdf=name)
    ).values_list('land_id', flat=True)
    images = AnalysisImage.objects.filter(
        Q(image=name) | Q(annotated_image=name)
    ).values_list('analysis__land_id', flat=True)
    return set(analyses) | set(images)


def may_upload(user, name):
    from .apply import _writable_lands

    lands = _referencing(name)
    return bool(lands) and _writable_lands(user).filter(id__in=lands).exists()


def may_download(user, name):
    from api.repositories import lands as land_repo

    if user.is_operator:   # no reports for operators, as in the API
        return False
    lands = _referencing(name)
    return bool(lands) and land_repo.for_user(user).filter(id__in=lands).exists()


# ------------------------------------------------------------- hub: upload
def _chunk_dir(sha):
    return f'{UPLOAD_DIR}/{sha}'


def _chunks(sha):
    try:
        _, names = default_storage.listdir(_chunk_dir(sha))
    except FileNotFoundError:
        return []
    return sorted(n for n in names if n.isdigit())


def received_bytes(sha):
    """Bytes received so far, counting only chunks contiguous from 0."""
    total = 0
    for n in _chunks(sha):
        if int(n) != total:
            break
        total += default_storage.size(f'{_chunk_dir(sha)}/{n}')
    return total


def upload_status(sha, name):
    if default_storage.exists(name):
        return {'complete': True, 'received': None}
    return {'complete': False, 'received': received_bytes(sha)}


def receive_chunk(sha, name, size, offset, body):
    if default_storage.exists(name):
        return {'complete': True, 'received': size}
    if not 0 < size <= MAX_FILE_SIZE:
        raise FileRefused(413, 'file too large')
    received = received_bytes(sha)
    if offset < received:          # a chunk sent twice (retry)
        return {'complete': False, 'received': received}
    if offset > received:
        raise FileRefused(409, f'expected offset {received}')
    if not body or len(body) > CHUNK_SIZE or offset + len(body) > size:
        raise FileRefused(400, 'bad chunk size')
    default_storage.save(f'{_chunk_dir(sha)}/{offset:012d}', _bytes_file(body))
    received += len(body)
    if received < size:
        return {'complete': False, 'received': received}
    _assemble(sha, name, size)
    return {'complete': True, 'received': size}


def _bytes_file(body):
    tmp = tempfile.TemporaryFile()
    tmp.write(body)
    tmp.seek(0)
    return File(tmp)


def _assemble(sha, name, size):
    digest = hashlib.sha256()
    with tempfile.TemporaryFile() as out:
        for n in _chunks(sha):
            with default_storage.open(f'{_chunk_dir(sha)}/{n}', 'rb') as part:
                for block in iter(lambda: part.read(CHUNK_SIZE), b''):
                    digest.update(block)
                    out.write(block)
        _discard(sha)
        if out.tell() != size or digest.hexdigest() != sha:
            raise FileRefused(422, 'file corrupted in transit; send it again')
        out.seek(0)
        saved = default_storage.save(name, File(out))
    if saved != name:   # someone else stored it first under a new name: keep theirs
        default_storage.delete(saved)


def _discard(sha):
    for n in _chunks(sha):
        default_storage.delete(f'{_chunk_dir(sha)}/{n}')
