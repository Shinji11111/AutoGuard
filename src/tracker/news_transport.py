"""Verified HTTPS and bounded publisher retry delays (no TLS bypass)."""
import os
import ssl
import urllib.error
import urllib.request
from email.utils import parsedate_to_datetime


def read(url, headers=None):
    context = ssl.create_default_context()
    # Embedded Windows Python may have no OpenSSL CA file. Keep Windows roots
    # and supplement them with the bundled Mozilla trust store.
    context.load_verify_locations(os.path.join(os.path.dirname(__file__), 'news-ca.pem'))
    request = urllib.request.Request(url, headers=dict({
        'User-Agent': 'AutoGuard/4.13 News Reader',
        'Accept': 'application/json, application/rss+xml, application/atom+xml, text/xml'
    }, **(headers or {})))
    try:
        with urllib.request.urlopen(request, context=context, timeout=12) as response:
            raw = response.read(2_000_001)
    except urllib.error.HTTPError as exc:
        exc.close()
        raise
    if len(raw) > 2_000_000:
        raise ValueError('Source exceeds 2 MB')
    return raw


def retry_delay(error, now, failures):
    from datetime import timezone

    delay = min(3600, 60 * 2 ** min(failures, 6))
    headers = getattr(error, 'headers', None)
    if headers:
        value = headers.get('Retry-After')
        try:
            delay = max(delay, float(value))
        except (ValueError, TypeError):
            try:
                d = parsedate_to_datetime(value)
                if d.tzinfo is None:
                    d = d.replace(tzinfo=timezone.utc)
                delay = max(delay, d.timestamp() - now)
            except (ValueError, TypeError, OverflowError):
                pass
    return min(86400, max(60, delay))
