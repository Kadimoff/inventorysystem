"""The client's IP address, as far as this deployment can trust it.

``X-Forwarded-For`` is a list each proxy appends to; everything left of the
entries our own proxies added was written by the client and can be forged.
With ``TRUSTED_PROXY_COUNT = N`` (the number of reverse proxies in front of
Django, e.g. 1 for the bundled nginx with ``$proxy_add_x_forwarded_for``) the
client is the N-th entry from the right.  With 0 (the default: Django is
reached directly, as in development) the header is ignored entirely.

Rate limits, OTP bookkeeping and audit rows all key on this value, so a forged
header must never move a request into a fresh bucket.
"""

import ipaddress

from django.conf import settings


def _valid(value):
    value = (value or '').strip()
    if not value:
        return None
    try:
        return str(ipaddress.ip_address(value))
    except ValueError:
        return None


def client_ip(request):
    remote = _valid(request.META.get('REMOTE_ADDR'))
    hops = int(getattr(settings, 'TRUSTED_PROXY_COUNT', 0) or 0)
    if hops <= 0:
        return remote
    chain = [part.strip() for part in (request.META.get('HTTP_X_FORWARDED_FOR') or '').split(',') if part.strip()]
    if len(chain) < hops:
        # fewer hops than configured proxies: the request bypassed them
        return remote
    return _valid(chain[-hops]) or remote
