from django.urls import path

from . import views

urlpatterns = [
    path('sync/status/', views.sync_status, name='sync-status'),
    path('sync/devices/', views.devices, name='sync-devices'),
    path('sync/devices/<uuid:device_id>/revoke/', views.revoke_device, name='sync-device-revoke'),
    path('sync/push/', views.push, name='sync-push'),
    path('sync/pull/', views.pull, name='sync-pull'),
    path('sync/files/download/', views.file_download, name='sync-file-download'),
    path('sync/files/<str:sha256>/', views.file_upload, name='sync-file-status'),
    path('sync/files/<str:sha256>/<int:offset>/', views.file_upload, name='sync-file-chunk'),
]
