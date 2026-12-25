"""
Device tokens: how a laptop's sync agent authenticates to the hub.

    Authorization: Device <token>

The token is shown once at registration and stored only as a SHA-256 hash.
It identifies both the device (its node id, for the change log) and the
user it belongs to (for permissions). Revoking a device kills its token
without touching the user's password.
"""

import hashlib
import secrets

from django.utils import timezone
from rest_framework import authentication, exceptions

from .models import Device


def new_token():
    return secrets.token_urlsafe(32)


def hash_token(token):
    return hashlib.sha256(token.encode()).hexdigest()


class DeviceTokenAuthentication(authentication.BaseAuthentication):
    keyword = 'Device'

    def authenticate(self, request):
        header = authentication.get_authorization_header(request).split()
        if not header or header[0].decode().lower() != self.keyword.lower():
            return None
        if len(header) != 2:
            raise exceptions.AuthenticationFailed('Malformed device token header.')
        device = (
            Device.objects.select_related('user')
            .filter(token_hash=hash_token(header[1].decode()))
            .first()
        )
        if device is None or device.revoked:
            raise exceptions.AuthenticationFailed('Unknown or revoked device.')
        if not device.user.is_active:
            raise exceptions.AuthenticationFailed('Account disabled.')
        Device.objects.filter(pk=device.pk).update(last_seen_at=timezone.now())
        return device.user, device

    def authenticate_header(self, request):
        return self.keyword
