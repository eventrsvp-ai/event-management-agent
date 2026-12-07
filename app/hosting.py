"""Public-host settings for hosted deployments (e.g. Render).

Locally nothing changes: only 127.0.0.1/localhost hosts and the local UI
origins are accepted, and the web workspace binds to 127.0.0.1:8501.

On a host, the public name is added from either
* ``RENDER_EXTERNAL_HOSTNAME`` (set automatically by Render), or
* ``PUBLIC_HOSTNAMES`` (comma-separated, e.g. ``eventrsvp.example.org``).

Each public name is accepted as a Host header and as an ``https://`` Origin for
write requests. Write requests still need the ``X-Event-Agent-Request`` header
and JSON, so other websites cannot post to the API.
"""

from __future__ import annotations

import os
import re

LOCAL_HOSTS = ("127.0.0.1", "localhost")
DEFAULT_PORT = 8501
_HOSTNAME = re.compile(r"^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")


def public_hostnames() -> list[str]:
    """Validated public host names from the environment (lower-case, no duplicates)."""
    raw = [os.getenv("RENDER_EXTERNAL_HOSTNAME", "")] + os.getenv("PUBLIC_HOSTNAMES", "").split(",")
    names: list[str] = []
    for item in raw:
        name = item.strip().lower().rstrip(".")
        if not name:
            continue
        if not _HOSTNAME.match(name):
            raise ValueError(f"invalid public host name: {item!r}")
        if name not in names:
            names.append(name)
    return names


def allowed_hosts() -> list[str]:
    return [*LOCAL_HOSTS, *public_hostnames()]


def public_origins() -> frozenset[str]:
    return frozenset(f"https://{name}" for name in public_hostnames())


def bind_address() -> tuple[str, int]:
    """Where the web workspace listens: loopback locally, all interfaces on a host."""
    hosted = bool(os.getenv("RENDER")) or bool(public_hostnames())
    host = os.getenv("HOST") or ("0.0.0.0" if hosted else "127.0.0.1")
    port = int(os.getenv("PORT") or DEFAULT_PORT)
    if not 1 <= port <= 65535:
        raise ValueError(f"invalid port: {port}")
    return host, port
