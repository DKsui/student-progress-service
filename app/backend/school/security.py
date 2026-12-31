"""Shared defensive controls; the database is the authority across workers."""
import hashlib
import ipaddress
from datetime import timedelta
from django.conf import settings
from django.contrib.auth import logout
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from .models import RateLimit


class TrustedProxyMiddleware:
    """Discard proxy assertions unless the immediate peer is explicitly trusted."""
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        peer = request.META.get('REMOTE_ADDR', '')
        trusted = False
        if settings.TRUST_PROXY:
            try:
                address = ipaddress.ip_address(peer)
                trusted = any(address in ipaddress.ip_network(cidr) for cidr in settings.TRUSTED_PROXIES)
            except ValueError:
                trusted = False
        if not trusted:
            request.META.pop('HTTP_X_FORWARDED_PROTO', None)
            request.META.pop('HTTP_X_REAL_IP', None)
        client_ip = request.META.get('HTTP_X_REAL_IP', peer) if trusted else peer
        try:
            request.client_ip = str(ipaddress.ip_address(client_ip))
        except ValueError:
            request.client_ip = peer
        return self.get_response(request)


class SecurityHeadersMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.setdefault('Content-Security-Policy',
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob:; font-src 'self'; media-src 'self' blob:; "
            "connect-src 'self'; object-src 'none'; base-uri 'none'; "
            "form-action 'self'; frame-ancestors 'none'; worker-src 'self'")
        response.setdefault('Permissions-Policy', 'camera=(), microphone=(), geolocation=()')
        response.setdefault('Cross-Origin-Resource-Policy', 'same-origin')
        return response


class DemoIsolationMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not settings.DEMO_MODE and request.user.is_authenticated and request.user.is_demo:
            logout(request)
        return self.get_response(request)


def rate_key(purpose, identity):
    return hashlib.sha256(f'{purpose}:{identity}'.encode()).hexdigest()


def allow_request(purpose, identity, limit=40, seconds=900):
    """Fixed window persisted across restarts. SQLite IMMEDIATE serializes writers."""
    now = timezone.now()
    key = rate_key(purpose, identity)
    with transaction.atomic():
        # Bounded retention; expired counters do not accumulate indefinitely.
        RateLimit.objects.filter(window_start__lt=now - timedelta(days=1)).delete()
        entry, _ = RateLimit.objects.get_or_create(key=key, defaults={'window_start':now, 'count':0})
        if entry.window_start <= now - timedelta(seconds=seconds):
            RateLimit.objects.filter(pk=key).update(window_start=now, count=0)
        updated = RateLimit.objects.filter(pk=key, count__lt=limit).update(count=F('count') + 1)
    return bool(updated)
