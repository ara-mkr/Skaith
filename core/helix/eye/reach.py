"""Fetching for the sources that need more than one plain request. Everything has a size limit."""

from __future__ import annotations

import ipaddress
import json
import socket
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

import httpx

from helix import __version__
from helix.eye.sources import MAX_BYTES, Found, when

AGENT = f"Skaith/{__version__}"


def public_only(request: httpx.Request) -> None:
    """A feed is written by strangers, so an address in it must not lead into this network."""
    host = request.url.host
    if request.url.scheme not in {"http", "https"}:
        raise ValueError("That is not a web address")
    for *_, where in socket.getaddrinfo(host, request.url.port or 443, type=socket.SOCK_STREAM):
        if not ipaddress.ip_address(str(where[0]).partition("%")[0]).is_global:
            raise ValueError("That address is not on the public internet")


@contextmanager
def opened(
    url: str, *, agent: str = AGENT, body: Any = None, stranger: bool = False
) -> Iterator[httpx.Response]:
    """An answer whose content is still to be read. `stranger` is for addresses found in a feed."""
    hooks: dict[str, list[Callable[..., Any]]] = {"request": [public_only]} if stranger else {}
    with (
        httpx.Client(
            timeout=30.0, follow_redirects=True, headers={"User-Agent": agent}, event_hooks=hooks
        ) as client,
        client.stream("GET" if body is None else "POST", url, json=body) as resp,
    ):
        resp.raise_for_status()
        yield resp


def get(
    url: str,
    *,
    agent: str = AGENT,
    body: Any = None,
    limit: int = MAX_BYTES,
    cut: bool = False,
    stranger: bool = False,
) -> bytes:
    """The whole answer, or with `cut` only its beginning. Podcast feeds run to many megabytes."""
    got = bytearray()
    with opened(url, agent=agent, body=body, stranger=stranger) as resp:
        for part in resp.iter_bytes():
            got += part
            if len(got) > limit:
                if cut:
                    return bytes(got[:limit])
                raise ValueError("The answer is too long")
    return bytes(got)


def pack(rows: Found) -> bytes:
    return json.dumps([(*r[:3], str((len(r) == 4 and r[3]) or "")) for r in rows]).encode()


def read_rows(body: bytes) -> Found:
    """Rows that this app put together itself from several answers."""
    return [(str(t), str(s), str(u), when(at)) for t, s, u, at in json.loads(body)]
