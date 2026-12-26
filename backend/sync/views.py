"""
Sync endpoints.

Hub (cloud):
  POST /api/sync/devices/              register this laptop (user login)  -> token, once
  GET  /api/sync/devices/              my devices (admin: all)
  POST /api/sync/devices/<id>/revoke/  stop a lost or retired laptop
  POST /api/sync/push/                 device token: send local changes
  GET  /api/sync/pull/?since=<seq>     device token: changes since a cursor
  GET/PUT /api/sync/files/<sha256>/... device token: resumable upload (sync/files.py)
  GET  /api/sync/files/download/?name= device token: download, HTTP Range

Both:
  GET  /api/sync/status/               role, node, what is waiting (for the UI)
"""

import re
import uuid
from datetime import timedelta

from django.conf import settings
from django.core.files.storage import default_storage
from django.db import transaction
from django.http import HttpResponse, StreamingHttpResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from . import files, node
from .apply import apply_changes
from .auth import DeviceTokenAuthentication, hash_token, new_token
from .models import Change, Conflict, Cursor, Device
from .visibility import visible_changes

MAX_PUSH = 500
MAX_PULL = 1000
DEFAULT_PULL = 500


def hub_only(view):
    """Devices, push and pull exist on the hub only; a laptop is never a hub."""
    def wrapped(request, *args, **kwargs):
        if not node.is_hub():
            return Response({'detail': 'Not a sync hub.'}, status=404)
        return view(request, *args, **kwargs)
    wrapped.__name__ = view.__name__
    return wrapped


def _device_json(d):
    return {
        'id': str(d.id), 'name': d.name, 'platform': d.platform,
        'user': d.user.username, 'revoked': d.revoked,
        'created_at': d.created_at, 'last_seen_at': d.last_seen_at,
        'app_version': d.app_version,
    }


@api_view(['GET', 'POST'])
@hub_only
def devices(request):
    if request.method == 'GET':
        qs = Device.objects.select_related('user')
        if not request.user.is_super_admin:
            qs = qs.filter(user=request.user)
        return Response([_device_json(d) for d in qs])

    try:
        device_id = uuid.UUID(str(request.data.get('id')))
    except ValueError:
        return Response({'detail': 'id must be the device node id (a UUID).'}, status=400)
    name = (request.data.get('name') or '').strip()[:120] or 'Laptop'
    token = new_token()
    with transaction.atomic():
        existing = Device.objects.select_for_update().filter(id=device_id).first()
        if existing and existing.user_id != request.user.id:
            return Response({'detail': 'This device belongs to another account.'}, status=409)
        device = existing or Device(id=device_id, user=request.user)
        device.name = name
        device.platform = (request.data.get('platform') or '')[:40]
        device.app_version = (request.data.get('app_version') or '')[:40]
        device.token_hash = hash_token(token)   # re-registering rotates the token
        device.revoked = False
        device.save()
    return Response(
        {'device': _device_json(device), 'token': token, 'hub': node.HUB},
        status=status.HTTP_201_CREATED if not existing else status.HTTP_200_OK,
    )


@api_view(['POST'])
@hub_only
def revoke_device(request, device_id):
    qs = Device.objects.filter(id=device_id)
    if not request.user.is_super_admin:
        qs = qs.filter(user=request.user)
    if not qs.update(revoked=True):
        return Response({'detail': 'Not found.'}, status=404)
    return Response(status=204)


@api_view(['POST'])
@authentication_classes([DeviceTokenAuthentication])
@permission_classes([IsAuthenticated])
@hub_only
def push(request):
    if not isinstance(request.auth, Device):
        return Response({'detail': 'Sync needs a device token.'}, status=403)
    changes = request.data.get('changes')
    if not isinstance(changes, list):
        return Response({'detail': 'changes must be a list.'}, status=400)
    if len(changes) > MAX_PUSH:
        return Response({'detail': f'At most {MAX_PUSH} changes per push.'}, status=413)
    results = apply_changes(changes, origin=request.auth.node, actor=request.user)
    return Response({'results': results, 'hlc': node.clock().now()})


@api_view(['GET'])
@authentication_classes([DeviceTokenAuthentication])
@permission_classes([IsAuthenticated])
@hub_only
def pull(request):
    if not isinstance(request.auth, Device):
        return Response({'detail': 'Sync needs a device token.'}, status=403)
    try:
        since = max(0, int(request.query_params.get('since', 0)))
        limit = min(MAX_PULL, max(1, int(request.query_params.get('limit', DEFAULT_PULL))))
    except ValueError:
        return Response({'detail': 'since and limit must be integers.'}, status=400)
    qs = Change.objects.filter(seq__gt=since)
    # Rows from transactions still committing could get a lower seq than one
    # already read; holding back the last few seconds keeps cursors safe.
    lag = getattr(settings, 'SYNC_PULL_LAG_SECONDS', 5)
    if lag:
        qs = qs.filter(created_at__lt=timezone.now() - timedelta(seconds=lag))
    upper = qs.order_by('-seq').values_list('seq', flat=True).first() or since
    rows = list(
        qs.exclude(origin=request.auth.node)
        .filter(visible_changes(request.user))
        .order_by('seq')[: limit + 1]
    )
    has_more = len(rows) > limit
    rows = rows[:limit]
    # The cursor moves past rows the user can't see too, so they're never re-scanned.
    cursor = rows[-1].seq if has_more else upper
    Device.objects.filter(pk=request.auth.pk).update(last_pull_seq=cursor)
    return Response({
        'changes': [r.to_wire() for r in rows],
        'cursor': cursor,
        'has_more': has_more,
        'hlc': node.clock().now(),
    })


@api_view(['GET'])
def sync_status(request):
    body = {'role': node.role(), 'node': node.node_id()}
    if node.is_hub():
        body['latest_seq'] = Change.objects.order_by('-seq').values_list('seq', flat=True).first() or 0
        return Response(body)
    cursors = dict(Cursor.objects.values_list('key', 'value'))
    pushed = int(cursors.get('pushed_seq', 0))
    body.update({
        'registered': 'device_token' in cursors,
        'hub_url': cursors.get('hub_url'),
        'pending': Change.objects.filter(seq__gt=pushed, origin=body['node']).count(),
        'last_sync_at': cursors.get('last_sync_at'),
        'last_error': cursors.get('last_error') or None,
        'conflicts': Conflict.objects.filter(resolved=False).count(),
    })
    from .client import pending_file_count

    body['files_to_send'], body['files_to_fetch'] = pending_file_count()
    return Response(body)


# --------------------------------------------------------------------- files
def _device_or_403(request):
    if not isinstance(request.auth, Device):
        raise files.FileRefused(403, 'Sync needs a device token.')


def _file_errors(view):
    def wrapped(request, *args, **kwargs):
        try:
            return view(request, *args, **kwargs)
        except files.FileRefused as exc:
            return Response({'detail': str(exc)}, status=exc.status)
    wrapped.__name__ = view.__name__
    return wrapped


def _name_and_size(request):
    name = request.query_params.get('name', '')
    files.check_name(name)
    try:
        size = int(request.query_params.get('size', 0))
    except ValueError:
        raise files.FileRefused(400, 'size must be an integer') from None
    return name, size


@api_view(['GET', 'PUT'])
@authentication_classes([DeviceTokenAuthentication])
@permission_classes([IsAuthenticated])
@hub_only
@_file_errors
def file_upload(request, sha256, offset=None):
    _device_or_403(request)
    files.check_sha(sha256)
    name, size = _name_and_size(request)
    if not files.may_upload(request.user, name):
        raise files.FileRefused(403, 'No record you may write points at this file.')
    if request.method == 'GET':
        return Response(files.upload_status(sha256, name))
    if offset is None:
        raise files.FileRefused(400, 'PUT needs an offset')
    return Response(files.receive_chunk(sha256, name, size, int(offset), request.body))


@api_view(['GET'])
@authentication_classes([DeviceTokenAuthentication])
@permission_classes([IsAuthenticated])
@hub_only
@_file_errors
def file_download(request):
    _device_or_403(request)
    name = request.query_params.get('name', '')
    files.check_name(name)
    if not files.may_download(request.user, name):
        raise files.FileRefused(403, 'You may not see this file.')
    if not default_storage.exists(name):
        raise files.FileRefused(404, 'Not on the hub yet.')
    size = default_storage.size(name)
    start = 0
    match = re.match(r'bytes=(\d+)-$', request.headers.get('Range', ''))
    if match:
        start = int(match.group(1))
        if start >= size:
            return HttpResponse(status=416, headers={'Content-Range': f'bytes */{size}'})
    handle = default_storage.open(name, 'rb')
    handle.seek(start)

    def stream():
        try:
            for block in iter(lambda: handle.read(files.CHUNK_SIZE), b''):
                yield block
        finally:
            handle.close()

    response = StreamingHttpResponse(stream(), content_type='application/octet-stream',
                                     status=206 if start else 200)
    response['Content-Length'] = str(size - start)
    response['Accept-Ranges'] = 'bytes'
    if start:
        response['Content-Range'] = f'bytes {start}-{size - 1}/{size}'
    return response
