"""
Desktop URLs: the API as in the cloud, plus the built frontend at / (the
role nginx plays in the cloud). No admin, no metrics endpoint.
"""

from django.conf import settings
from django.http import FileResponse, Http404
from django.urls import include, path, re_path
from django.views.static import serve


def spa(request, path=''):
    """Static files from the build; any other path is a client-side route."""
    root = settings.FRONTEND_DIR
    candidate = (root / path).resolve()
    if path and candidate.is_file() and root.resolve() in candidate.parents:
        return serve(request, path, document_root=root)
    index = root / 'index.html'
    if not index.exists():
        raise Http404('frontend not built')
    return FileResponse(index.open('rb'), content_type='text/html')


urlpatterns = [
    path('api/', include('accounts.urls')),
    path('api/', include('api.urls')),
    path('api/', include('sync.urls')),
    re_path(r'^media/(?P<path>.*)$', serve, {'document_root': settings.MEDIA_ROOT}),
    re_path(r'^(?P<path>.*)$', spa),
]
