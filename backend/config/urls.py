"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.0/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve

urlpatterns = [
    # Prometheus scrape endpoint. Not routed by nginx (only /api and /media
    # are), so it's reachable inside the cluster only.
    path('', include('django_prometheus.urls')),
    path('admin/', admin.site.urls),
    path('api/', include('accounts.urls')),
    path('api/', include('api.urls')),
    path('api/', include('sync.urls')),
]

# Serve user-uploaded media from MEDIA_ROOT. Unlike the DEBUG-only static()
# helper, this route also works with DEBUG=False, so annotated/image URLs
# resolve in production. Fine for a single-node MVP; put a CDN or object
# store in front of this if it ever needs to scale.
urlpatterns += [
    re_path(
        r'^%s(?P<path>.*)$' % settings.MEDIA_URL.lstrip('/'),
        serve,
        {'document_root': settings.MEDIA_ROOT},
    ),
]
