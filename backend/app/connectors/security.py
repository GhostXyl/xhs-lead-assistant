import ipaddress
import socket
from urllib.parse import urlsplit

from ..errors import DomainError


def validate_evidence_url(url: str, allowed_hosts: set[str]) -> None:
    try:
        parsed = urlsplit(url)
        hostname = parsed.hostname
        port = parsed.port
    except ValueError as error:
        raise DomainError(422, "SSRF_BLOCKED", "证据 URL 无效") from error
    if (
        parsed.scheme != "https"
        or not hostname
        or hostname not in allowed_hosts
        or parsed.username
        or parsed.password
        or port not in {None, 443}
    ):
        raise DomainError(422, "SSRF_BLOCKED", "证据 URL 不符合 HTTPS 或主机准入规则")
    try:
        addresses = socket.getaddrinfo(hostname, 443, type=socket.SOCK_STREAM)
    except socket.gaierror as error:
        raise DomainError(422, "SSRF_BLOCKED", "证据主机无法安全解析") from error
    for address in addresses:
        ip = ipaddress.ip_address(address[4][0])
        if not ip.is_global or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved:
            raise DomainError(422, "SSRF_BLOCKED", "证据主机解析到非公网地址")
