"""Recognize a visitor again within the hour, without ever keeping the address."""

import ipaddress

from django.conf import settings
from django.utils.crypto import salted_hmac


def parse_ip(text):
    try:
        ip = ipaddress.ip_address(text.strip())
    except ValueError:
        return None
    # The same visitor can appear in both forms: 192.0.2.1 and ::ffff:192.0.2.1.
    return getattr(ip, "ipv4_mapped", None) or ip


def get_client_ip(request):
    """Return the address of the visitor, or None if the server does not give a valid one.

    A visitor can write anything in `X-Forwarded-For`, and every proxy adds one address at its
    end. So only the addresses that our own proxies added are true: with N proxies, the visitor
    is the Nth from the right.
    """
    count = settings.TRUSTED_PROXY_COUNT
    if count:
        addresses = request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")
        if len(addresses) >= count and (ip := parse_ip(addresses[-count])):
            return ip
    return parse_ip(request.META.get("REMOTE_ADDR", ""))


def hash_ip(ip):
    """Return a code that cannot be turned back into the address without the secret key."""
    if ip.version == 6:
        # One visitor usually has the whole range of the first 64 bits.
        ip = ipaddress.ip_network((int(ip) >> 64 << 64, 64))
    return salted_hmac("contact.client_ip", str(ip), algorithm="sha256").hexdigest()
