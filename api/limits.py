"""
Page sizes and the rate limit of the public API. The cache is in caching.py:
REST framework loads this module before its views exist.
"""

import ipaddress

from django.conf import settings
from rest_framework.pagination import LimitOffsetPagination
from rest_framework.request import Request
from rest_framework.throttling import AnonRateThrottle


class CappedPagination(LimitOffsetPagination):
    """A higher `?limit=` gives the maximum; `next` links to the rest."""

    default_limit = 100
    max_limit = 500


class MatrixPagination(LimitOffsetPagination):
    """Each matrix holds every pair of parties, so a page has only a few."""

    default_limit = 10
    max_limit = 10


class VisitorRateThrottle(AnonRateThrottle):
    """
    At most settings.API_RATE_LIMIT requests per visitor; off when empty.
    Answers from the cache do not count. Each server process counts on its
    own, so the real limit is up to that many times higher.
    """

    def get_rate(self) -> str | None:
        return settings.API_RATE_LIMIT or None

    def get_ident(self, request: Request) -> str:
        # DigitalOcean's proxy puts the visitor's address in this header.
        # X-Forwarded-For is not used: a visitor can add addresses to it.
        address = request.META.get("HTTP_DO_CONNECTING_IP", "").strip()
        try:
            ip = ipaddress.ip_address(address)
        except ValueError:
            return str(request.META.get("REMOTE_ADDR", ""))
        if isinstance(ip, ipaddress.IPv6Address):
            if ip.ipv4_mapped:
                return str(ip.ipv4_mapped)
            # One connection usually has a whole /64 network to pick from.
            return str(ipaddress.ip_network((ip, 64), strict=False))
        return str(ip)
