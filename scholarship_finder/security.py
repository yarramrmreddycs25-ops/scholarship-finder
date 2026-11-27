"""URL validation helpers for stored links; this module performs no HTTP requests."""
import ipaddress
import re
import socket
from urllib.parse import parse_qsl, urlencode, urlparse, urlunsplit


def validate_public_url(url):
    parsed = urlparse(str(url))
    if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("URL must be HTTP(S) without credentials")
    if parsed.port not in (None, 80, 443):
        raise ValueError("Only standard HTTP/HTTPS ports are allowed")
    host = parsed.hostname.rstrip(".").lower()
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        raise ValueError("Local and internal destinations are blocked")
    try:
        addresses = ([ipaddress.ip_address(host)] if re.fullmatch(r"[0-9a-fA-F:.]+", host)
                     else [ipaddress.ip_address(item[4][0]) for item in socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)])
    except (socket.gaierror, ValueError) as exc:
        raise ValueError("Hostname could not be safely resolved") from exc
    if not addresses or any(not address.is_global for address in addresses):
        raise ValueError("Private, reserved, loopback and internal network addresses are blocked")
    return True


def normalize_source_url(url):
    """Drop tracking parameters while preserving content-identifying query values."""
    parsed = urlparse(str(url).strip())
    tracking = {"gclid", "dclid", "fbclid", "msclkid", "mc_cid", "mc_eid"}
    query = [(key, value) for key, value in parse_qsl(parsed.query, keep_blank_values=True)
             if key.casefold() not in tracking and not key.casefold().startswith("utm_")]
    host = (parsed.hostname or "").casefold().rstrip(".")
    netloc = f"[{host}]" if ":" in host else host
    port = parsed.port
    default_port = 80 if parsed.scheme.casefold() == "http" else 443 if parsed.scheme.casefold() == "https" else None
    if port is not None and port != default_port:
        netloc += f":{port}"
    return urlunsplit((parsed.scheme.casefold(), netloc, parsed.path or "/", urlencode(query, doseq=True), ""))
