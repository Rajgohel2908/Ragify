"""
backend/connectors/postgres/safety.py — SSRF Protection and DNS Pre-resolution.

Rules:
- Resolves hostname to an IPv4/IPv6 address exactly once before connecting.
- Rejects loopback (127.0.0.0/8, ::1), link-local (169.254.0.0/16, fe80::/10),
  RFC1918 private ranges (10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16), and cloud metadata IPs
  unless ALLOW_PRIVATE_DB_HOSTS=1 is explicitly set in environment (dev/test override only).
- Returns resolved IP and original hostname for use with psycopg2 hostaddr + host.
"""

import ipaddress
import os
import socket
from typing import Tuple


class SSRFSafetyError(Exception):
    """Raised when target host/IP is prohibited by SSRF safety rules."""
    pass


# Specific cloud metadata addresses to block unconditionally unless in test override
_CLOUD_METADATA_IPS = {
    ipaddress.ip_address("169.254.169.254"),  # AWS/GCP/Azure instance metadata
    ipaddress.ip_address("100.100.100.200"),  # Alibaba cloud metadata
}


def is_private_or_restricted_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Check if an IP is loopback, link-local, private RFC1918, or cloud metadata."""
    if ip.is_loopback:
        return True
    if ip.is_link_local:
        return True
    if ip.is_private:
        return True
    if ip in _CLOUD_METADATA_IPS:
        return True
    if ip.is_reserved or ip.is_multicast:
        return True
    return False


def validate_and_resolve_host(host: str) -> Tuple[str, str]:
    """
    Resolve host to an IP address and enforce SSRF restrictions.
    Returns (resolved_ip, original_host).
    """
    host = host.strip()
    if not host:
        raise SSRFSafetyError("Database host cannot be empty.")

    # 1. Resolve host to IP
    try:
        addr_info = socket.getaddrinfo(host, None, socket.AF_UNSPEC, socket.SOCK_STREAM)
        if not addr_info:
            raise SSRFSafetyError(f"DNS resolution returned no addresses for host '{host}'.")
        resolved_ip_str = addr_info[0][4][0]
    except socket.gaierror as e:
        raise SSRFSafetyError(f"DNS resolution failed for host '{host}': {e}")

    ip_obj = ipaddress.ip_address(resolved_ip_str)

    # 2. Check SSRF restrictions
    allow_private = os.getenv("ALLOW_PRIVATE_DB_HOSTS", "0").lower() in ("1", "true", "yes")

    if is_private_or_restricted_ip(ip_obj):
        if not allow_private:
            raise SSRFSafetyError(
                f"Connection to host '{host}' (resolved to {resolved_ip_str}) refused: "
                "Target is in a restricted local, private, or metadata network (SSRF protection). "
                "To connect to internal test databases during local development, set ALLOW_PRIVATE_DB_HOSTS=1."
            )

    return resolved_ip_str, host
