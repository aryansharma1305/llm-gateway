import asyncio
import ipaddress
import socket
from urllib.parse import urlparse

from app.config import get_settings


async def validate_outbound_url(url: str, *, label: str) -> str:
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError(f"{label} must be an absolute HTTP(S) URL")
    if parsed.username or parsed.password:
        raise ValueError(f"{label} must not contain embedded credentials")
    if get_settings().is_production and parsed.scheme != "https":
        raise ValueError(f"{label} must use HTTPS in production")

    try:
        literal = ipaddress.ip_address(parsed.hostname)
    except ValueError:
        literal = None
    if literal and _blocked_address(literal):
        raise ValueError(f"{label} cannot target a private or internal address")

    if get_settings().is_production:
        addresses = await asyncio.to_thread(_resolve_addresses, parsed.hostname, parsed.port or 443)
        if not addresses:
            raise ValueError(f"{label} hostname could not be resolved")
        if any(_blocked_address(address) for address in addresses):
            raise ValueError(f"{label} cannot resolve to a private or internal address")
    return url.strip().rstrip("/")


def _resolve_addresses(hostname: str, port: int) -> set[ipaddress.IPv4Address | ipaddress.IPv6Address]:
    resolved: set[ipaddress.IPv4Address | ipaddress.IPv6Address] = set()
    for result in socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM):
        try:
            resolved.add(ipaddress.ip_address(result[4][0]))
        except ValueError:
            continue
    return resolved


def _blocked_address(address: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return any(
        (
            address.is_private,
            address.is_loopback,
            address.is_link_local,
            address.is_multicast,
            address.is_reserved,
            address.is_unspecified,
        )
    )
