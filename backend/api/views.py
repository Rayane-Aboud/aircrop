import logging
from datetime import datetime
from pathlib import Path

from django.db import connection
from django.http import FileResponse, HttpResponse, JsonResponse, StreamingHttpResponse
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from django.views.decorators.http import require_GET
from rest_framework import status, viewsets
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from accounts.permissions import IsAgronomistOrSuperAdmin

from . import exif, jobs, orthomosaic, weather, webodm
from .models import ImageAnalysis, OrthomosaicTask
from .repositories import analyses, lands
from .repositories import orthomosaics as orthomosaic_runs  # `orthomosaics` is a view below
from .serializers import LandSerializer, ReportListSerializer

logger = logging.getLogger(__name__)

SAMPLE_IMAGES_DIR = Path(__file__).resolve().parent / 'sample_images'
SAMPLE_IMAGE_SUFFIXES = {'.jpg', '.jpeg', '.png'}


# Data access goes through api/repositories.py, which also applies the role
# scoping: every list and lookup below only sees what the caller may see.


class LandViewSet(viewsets.ModelViewSet):
    serializer_class = LandSerializer

    def get_permissions(self):
        # Farmers may read their lands; only agronomists/admins mutate.
        if self.action in ('list', 'retrieve'):
            return [IsAuthenticated()]
        return [IsAgronomistOrSuperAdmin()]

    def get_queryset(self):
        return lands.for_user(
            self.request.user, farmer_id=self.request.query_params.get('farmer')
        )

    def perform_create(self, serializer):
        actor = self.request.user
        farmer = serializer.validated_data.get('farmer')
        if actor.is_agronomist:
            if farmer is None or farmer.managed_by_id != actor.id:
                raise PermissionDenied('You can only add lands for your own farmers.')
            agronomist = actor
        elif actor.is_super_admin:
            # Super admin sets the managing agronomist from the farmer's owner.
            agronomist = getattr(farmer, 'managed_by', None) or actor
        else:
            raise PermissionDenied('Not allowed.')
        serializer.instance = lands.create(**serializer.validated_data, agronomist=agronomist)

    def perform_update(self, serializer):
        serializer.instance = lands.update(serializer.instance, **serializer.validated_data)

    def perform_destroy(self, instance):
        lands.delete(instance)


class ReportViewSet(viewsets.ReadOnlyModelViewSet):
    """Report history, role-scoped. This is what farmers see."""

    serializer_class = ReportListSerializer

    def get_queryset(self):
        return analyses.for_user(
            self.request.user, land_id=self.request.query_params.get('land')
        )


# --------------------------------------------------------------------------
# Analysis pipeline endpoints (agronomist uploads for a land).
# --------------------------------------------------------------------------
def _parse_captured_at(raw):
    if not raw:
        return None
    dt = parse_datetime(raw)
    if dt is None:
        d = parse_date(raw)
        if d is not None:
            dt = datetime(d.year, d.month, d.day)
    if dt is not None and timezone.is_naive(dt):
        dt = timezone.make_aware(dt, timezone.get_current_timezone())
    return dt


def _parse_float(raw):
    try:
        return float(raw) if raw not in (None, '') else None
    except (TypeError, ValueError):
        return None


def _analysis_payload(analysis):
    images = [
        {
            'id': str(ai.id),
            'image_url': ai.image.url if ai.image else None,
            'annotated_image_url': ai.annotated_image.url if ai.annotated_image else None,
            'crop_health': ai.crop_health,
            'detections': ai.detections or [],
        }
        for ai in analyses.images(analysis)
    ]
    data = {
        'id': str(analysis.id),
        'status': analysis.status,
        'land': str(analysis.land_id) if analysis.land_id else None,
        'image_url': analysis.image.url if analysis.image else None,
        'annotated_image_url': (
            analysis.annotated_image.url if analysis.annotated_image else None
        ),
        'images': images,
        'image_count': len(images) or (1 if analysis.image else 0),
        'captured_at': analysis.captured_at.isoformat() if analysis.captured_at else None,
        'latitude': analysis.latitude,
        'longitude': analysis.longitude,
        'location_name': analysis.location_name,
        'weather': analysis.weather,
    }
    if analysis.status == ImageAnalysis.Status.DONE:
        data['report'] = analysis.report
        data['crop_health'] = analysis.crop_health
        data['report_pdf_url'] = (
            f'/api/analyze/{analysis.id}/report.pdf' if analysis.report_pdf else None
        )
    elif analysis.status == ImageAnalysis.Status.FAILED:
        data['error'] = analysis.error
    return data


@api_view(['POST'])
@permission_classes([IsAgronomistOrSuperAdmin])
def analyze_image(request):
    # Accept a multi-image survey (field "images") or a single image (field
    # "image", kept for backward compatibility). All images belong to one report.
    files = request.FILES.getlist('images') or request.FILES.getlist('image')
    if not files:
        single = request.FILES.get('image')
        files = [single] if single else []
    if not files:
        return Response(
            {'error': 'No image files provided (expected multipart field "images").'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    # A land must be supplied so the report is owned by a farmer.
    land_id = request.data.get('land') or request.data.get('land_id')
    if not land_id:
        return Response(
            {'error': 'A land id is required (field "land").'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    land = lands.get_for_user(request.user, land_id)
    if land is None:
        return Response({'error': 'Land not found.'}, status=status.HTTP_404_NOT_FOUND)

    # The survey, plus one AnalysisImage row per shot for per-image analysis.
    analysis = analyses.create_survey(land, request.user, files)

    # Date & location: EXIF first, then manual overrides, then the land's own
    # coordinates as a final fallback so weather still resolves.
    meta = exif.extract_metadata(analysis.image.path)

    captured_at = _parse_captured_at(request.data.get('captured_at')) or meta.get('captured_at')
    if captured_at is not None and timezone.is_naive(captured_at):
        captured_at = timezone.make_aware(captured_at, timezone.get_current_timezone())

    manual_lat = _parse_float(request.data.get('latitude'))
    manual_lon = _parse_float(request.data.get('longitude'))

    analyses.update(
        analysis,
        captured_at=captured_at,
        latitude=(
            manual_lat if manual_lat is not None else meta.get('latitude') or land.latitude
        ),
        longitude=(
            manual_lon if manual_lon is not None else meta.get('longitude') or land.longitude
        ),
        location_name=(
            (request.data.get('location_name') or '').strip()
            or land.location_name
            or None
        ),
    )

    # YOLO + enrichment run on the workers (or a thread when no queue is set).
    jobs.submit_analysis(analysis.id)

    return Response(_analysis_payload(analysis), status=status.HTTP_202_ACCEPTED)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def analysis_status(request, analysis_id):
    analysis = analyses.get_for_user(request.user, analysis_id)
    if analysis is None:
        return Response({'error': 'Not found'}, status=status.HTTP_404_NOT_FOUND)
    return Response(_analysis_payload(analysis))


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def analysis_report_pdf(request, analysis_id):
    """Stream the generated PDF report for download (role-scoped)."""
    analysis = analyses.get_for_user(request.user, analysis_id)
    if analysis is None:
        return Response({'error': 'Not found'}, status=status.HTTP_404_NOT_FOUND)

    if not analysis.report_pdf:
        return Response({'error': 'Report not ready'}, status=status.HTTP_404_NOT_FOUND)

    response = FileResponse(analysis.report_pdf.open('rb'), content_type='application/pdf')
    response['Content-Disposition'] = (
        f'attachment; filename="aircrop-report-{analysis.id}.pdf"'
    )
    return response


# --------------------------------------------------------------------------
# Live weather (current conditions + short forecast) for a land or coordinate.
# --------------------------------------------------------------------------
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def weather_now(request):
    """
    Real-time weather for a land (``?land=<id>``) or explicit coordinates
    (``?lat=&lon=``).

    Coordinate resolution for a land: use its stored latitude/longitude; if
    missing, geocode its ``location_name`` and persist the result back onto the
    land so every later lookup (and the analysis pipeline) stays consistent.
    """
    lat = _parse_float(request.query_params.get('lat'))
    lon = _parse_float(request.query_params.get('lon'))
    location_name = None
    land_id = request.query_params.get('land')

    if land_id:
        land = lands.get_for_user(request.user, land_id)
        if land is None:
            return Response({'error': 'Land not found.'}, status=status.HTTP_404_NOT_FOUND)

        lat, lon = land.latitude, land.longitude
        location_name = land.location_name or None

        # No coordinates on the land yet — resolve from the place name and save.
        if (lat is None or lon is None) and land.location_name:
            geo = weather.geocode(land.location_name)
            if geo:
                lat, lon = geo['latitude'], geo['longitude']
                lands.set_location(
                    land, lat, lon, land.location_name or geo['location_name']
                )
                location_name = land.location_name

    if lat is None or lon is None:
        return Response(
            {'error': 'No coordinates available. Add a location or lat/lon to this land.'},
            status=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    live = weather.get_live(lat, lon)
    if not live:
        return Response(
            {'error': 'Weather is temporarily unavailable.'},
            status=status.HTTP_502_BAD_GATEWAY,
        )

    return Response({
        'latitude': lat,
        'longitude': lon,
        'location_name': location_name,
        'current': live['current'],
        'forecast': live['forecast'],
        'fetched_at': timezone.now().isoformat(),
    })


# --------------------------------------------------------------------------
# Orthomosaics (WebODM). Upload is batched: create → images (×N) → commit.
# --------------------------------------------------------------------------
def _webodm_error(exc):
    return Response({'error': str(exc)}, status=status.HTTP_502_BAD_GATEWAY)


def _get_orthomosaic(request, task_id):
    return orthomosaic_runs.get_for_user(request.user, task_id)


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def orthomosaics(request):
    if request.method == 'GET':
        qs = orthomosaic_runs.for_user(request.user, land_id=request.query_params.get('land'))
        tasks = [orthomosaic.sync(t) for t in qs[:50]]
        return Response({
            'configured': webodm.is_configured(),
            'results': [orthomosaic.payload(t) for t in tasks],
        })

    if not IsAgronomistOrSuperAdmin().has_permission(request, None):
        raise PermissionDenied('Only agronomists can start orthomosaic runs.')
    if not webodm.is_configured():
        return Response(
            {'error': 'Orthomosaic processing is not configured on this server.'},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    land = lands.get_for_user(request.user, request.data.get('land'))
    if land is None:
        return Response({'error': 'Land not found.'}, status=status.HTTP_404_NOT_FOUND)

    preset = request.data.get('preset') or OrthomosaicTask.Preset.FAST
    if preset not in OrthomosaicTask.Preset.values:
        return Response({'error': 'Unknown preset.'}, status=status.HTTP_400_BAD_REQUEST)
    name = (request.data.get('name') or '').strip() or (
        f'{land.name} · {timezone.localtime():%Y-%m-%d %H:%M}'
    )

    try:
        task = orthomosaic.start_task(land, request.user, name[:255], preset)
    except webodm.WebODMError as exc:
        return _webodm_error(exc)
    return Response(orthomosaic.payload(task), status=status.HTTP_201_CREATED)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def orthomosaic_detail(request, task_id):
    task = _get_orthomosaic(request, task_id)
    if task is None:
        return Response({'error': 'Not found'}, status=status.HTTP_404_NOT_FOUND)
    return Response(orthomosaic.payload(orthomosaic.sync(task)))


@api_view(['POST'])
@permission_classes([IsAgronomistOrSuperAdmin])
def orthomosaic_images(request, task_id):
    task = _get_orthomosaic(request, task_id)
    if task is None:
        return Response({'error': 'Not found'}, status=status.HTTP_404_NOT_FOUND)
    if task.status != OrthomosaicTask.Status.UPLOADING:
        return Response(
            {'error': 'This run is no longer accepting images.'},
            status=status.HTTP_409_CONFLICT,
        )
    files = request.FILES.getlist('images')
    if not files:
        return Response(
            {'error': 'No image files provided (expected multipart field "images").'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    try:
        orthomosaic.add_images(task, files)
    except webodm.WebODMError as exc:
        return _webodm_error(exc)
    return Response(orthomosaic.payload(task))


@api_view(['POST'])
@permission_classes([IsAgronomistOrSuperAdmin])
def orthomosaic_commit(request, task_id):
    task = _get_orthomosaic(request, task_id)
    if task is None:
        return Response({'error': 'Not found'}, status=status.HTTP_404_NOT_FOUND)
    if task.status != OrthomosaicTask.Status.UPLOADING:
        return Response(orthomosaic.payload(task))  # already committed
    # ODM needs overlapping shots to match; fewer than this can't produce a map.
    if task.image_count < 2:
        return Response(
            {'error': 'Upload at least 2 overlapping images.'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    try:
        orthomosaic.commit(task)
    except webodm.WebODMError as exc:
        return _webodm_error(exc)
    return Response(orthomosaic.payload(task), status=status.HTTP_202_ACCEPTED)


# Tiles and downloads are plain Django views authorised by the signed ``sig``
# query param (see orthomosaic.access_token), because <img> tiles and download
# links can't send the Bearer header.
def _signed_orthomosaic(request, task_id):
    if not orthomosaic.check_access_token(task_id, request.GET.get('sig')):
        return None
    return orthomosaic_runs.get_completed(task_id)


@require_GET
def orthomosaic_tile(request, task_id, z, x, y):
    task = _signed_orthomosaic(request, task_id)
    if task is None:
        return HttpResponse(status=403)
    try:
        png = webodm.get_tile(task.webodm_project_id, task.webodm_task_id, z, x, y)
    except webodm.WebODMError:
        return HttpResponse(status=502)
    if png is None:
        return HttpResponse(status=404)
    response = HttpResponse(png, content_type='image/png')
    response['Cache-Control'] = 'private, max-age=86400'
    return response


@require_GET
def orthomosaic_download(request, task_id, asset):
    task = _signed_orthomosaic(request, task_id)
    if task is None:
        return HttpResponse(status=403)
    if asset not in task.available_assets:
        return HttpResponse(status=404)
    try:
        upstream = webodm.open_asset(task.webodm_project_id, task.webodm_task_id, asset)
    except webodm.WebODMError:
        return HttpResponse(status=502)

    def stream():
        try:
            yield from upstream.iter_content(chunk_size=256 * 1024)
        finally:
            upstream.close()

    response = StreamingHttpResponse(
        stream(), content_type=upstream.headers.get('Content-Type', 'application/octet-stream')
    )
    if 'Content-Length' in upstream.headers:
        response['Content-Length'] = upstream.headers['Content-Length']
    response['Content-Disposition'] = (
        f'attachment; filename="aircrop-{task.land_id}-{asset}"'
    )
    return response


# --------------------------------------------------------------------------
# Sample images (public — used by the upload UI).
# --------------------------------------------------------------------------
def _sample_files():
    if not SAMPLE_IMAGES_DIR.exists():
        return []
    return sorted(
        p for p in SAMPLE_IMAGES_DIR.iterdir() if p.suffix.lower() in SAMPLE_IMAGE_SUFFIXES
    )


@api_view(['GET'])
@permission_classes([AllowAny])
def list_samples(request):
    samples = [
        {'id': p.stem, 'image_url': f'/api/samples/{p.stem}/image/'}
        for p in _sample_files()
    ]
    return Response({'samples': samples})


@api_view(['GET'])
@permission_classes([AllowAny])
def sample_image(request, sample_id):
    for p in _sample_files():
        if p.stem == sample_id:
            return FileResponse(open(p, 'rb'), content_type='image/jpeg')
    return Response({'error': 'Not found'}, status=status.HTTP_404_NOT_FOUND)


# --------------------------------------------------------------------------
# Health probes (k3s liveness/readiness). Plain Django views: no auth, no DRF.
# --------------------------------------------------------------------------
@require_GET
def healthz(request):
    """Liveness: the process answers. Never touches the database."""
    return JsonResponse({'status': 'ok'})


@require_GET
def readyz(request):
    """Readiness: the database is reachable, so the pod can take traffic."""
    try:
        connection.ensure_connection()
    except Exception as exc:  # noqa: BLE001
        return JsonResponse({'status': 'unavailable', 'error': str(exc)}, status=503)
    return JsonResponse({'status': 'ok'})
