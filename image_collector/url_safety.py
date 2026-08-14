from __future__ import annotations

import ipaddress
import socket
from typing import Callable, Iterable, Optional
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, build_opener


class UnsafeUrl(ValueError):
    pass


Resolver = Callable[[str], Iterable[str]]


def _resolve(host: str) -> Iterable[str]:
    return {item[4][0] for item in socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)}


def _is_public_address(value: str) -> bool:
    try:
        address = ipaddress.ip_address(value.split("%", 1)[0])
    except ValueError:
        return False
    return bool(address.is_global)


def validate_public_url(url: str, resolver: Optional[Resolver] = None) -> str:
    parsed = urlparse(str(url).strip())
    if parsed.scheme.lower() not in {"http", "https"}:
        raise UnsafeUrl("only public HTTP and HTTPS URLs are allowed")
    if parsed.username is not None or parsed.password is not None:
        raise UnsafeUrl("credentials embedded in URLs are not allowed")
    host = (parsed.hostname or "").rstrip(".").lower()
    if not host or host == "localhost" or host.endswith(".localhost"):
        raise UnsafeUrl("local destinations are not allowed")
    try:
        parsed.port
    except ValueError as exc:
        raise UnsafeUrl("invalid URL port") from exc
    try:
        addresses = list((resolver or _resolve)(host))
    except (OSError, socket.gaierror) as exc:
        raise UnsafeUrl("host could not be resolved") from exc
    if not addresses:
        raise UnsafeUrl("host could not be resolved")
    if any(not _is_public_address(address) for address in addresses):
        raise UnsafeUrl("destination is not a public network address")
    return parsed.geturl()


class SafeRedirectHandler(HTTPRedirectHandler):
    def __init__(self, validator=validate_public_url):
        super().__init__()
        self.validator = validator

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        self.validator(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class SafeOpener:
    def __init__(self, validator=validate_public_url):
        self.validator = validator
        self.opener = build_opener(SafeRedirectHandler(validator))

    def open(self, request, *args, **kwargs):
        self.validator(request.full_url if hasattr(request, "full_url") else str(request))
        return self.opener.open(request, *args, **kwargs)


def build_safe_opener(validator=validate_public_url) -> SafeOpener:
    return SafeOpener(validator)
