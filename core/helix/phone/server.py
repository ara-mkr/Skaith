"""A second, much smaller server that a phone on the same network can read.

The engine's own API stays on this computer. This one has no route that changes anything, and hands
out figures only to whoever holds the secret part of the link.
"""

from __future__ import annotations

import hmac
import io
import json
import logging
import secrets
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import segno
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response

from helix.api.security import SlidingWindowLimiter
from helix.fsio import atomic_write_text

logger = logging.getLogger(__name__)

PHONE_PORT = 47616
_HERE = Path(__file__).parent
_WRONG_TRIES = 20  # a minute, from one address


def phone_app(data: Callable[[], dict[str, Any]], token: Callable[[], str]) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    page = (_HERE / "page.html").read_text(encoding="utf-8")
    wrong = SlidingWindowLimiter()

    @app.get("/")
    def home() -> Response:
        """The page holds no figures, so anyone may load it. Scripts run only with this nonce."""
        nonce = secrets.token_urlsafe(16)
        policy = (
            f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'nonce-{nonce}'; "
            "img-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; "
            "frame-ancestors 'none'"
        )
        return HTMLResponse(
            page.replace("__NONCE__", nonce), headers={"Content-Security-Policy": policy}
        )

    @app.get("/icon.png")
    def icon() -> Response:
        return FileResponse(_HERE / "icon.png")

    @app.get("/data")
    def figures(request: Request) -> Response:
        given = request.headers.get("authorization", "").removeprefix("Bearer ")
        secret = token()
        if not secret or not hmac.compare_digest(given.encode(), secret.encode()):
            who = request.client.host if request.client else "unknown"
            allowed, _ = wrong.allow(who, _WRONG_TRIES, 60.0)
            return JSONResponse({"detail": "This link no longer works"}, 401 if allowed else 429)
        return JSONResponse(data())

    @app.middleware("http")
    async def quiet(request: Request, call_next: Any) -> Response:
        response: Response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    return app


def network_name() -> str:
    """What a phone on the same network can call this computer. A Mac's name outlives its number."""
    if sys.platform == "darwin":
        try:
            name = subprocess.run(
                ["/usr/sbin/scutil", "--get", "LocalHostName"],
                capture_output=True,
                text=True,
                timeout=5,
                check=True,
            ).stdout.strip()
            if name:
                return f"{name}.local"
        except (OSError, subprocess.SubprocessError):
            logger.debug("No Bonjour name", exc_info=True)
    return network_address()


def network_address() -> str:
    """This computer's address on its network. Choosing a route sends nothing."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))
        except OSError:
            return ""
        return str(s.getsockname()[0])


class PhoneServer:
    """Off until the person turns it on. The choice and the secret are kept in the data folder."""

    def __init__(
        self, data_dir: Path, data: Callable[[], dict[str, Any]], port: int = PHONE_PORT
    ) -> None:
        self._file = Path(data_dir) / "phone.json"
        self._data = data
        self._port = port
        self._lock = threading.Lock()
        self._server: uvicorn.Server | None = None
        self._thread: threading.Thread | None = None
        self.problem = ""
        self.on, self._token = self._read()

    def _read(self) -> tuple[bool, str]:
        try:
            saved = json.loads(self._file.read_text(encoding="utf-8"))
            # Without a secret the page would open for anyone, so it stays shut.
            return bool(saved["on"] and saved["token"]), str(saved["token"])
        except (OSError, ValueError, KeyError, TypeError):
            return False, ""

    def _save(self) -> None:
        text = json.dumps({"on": self.on, "token": self._token})
        atomic_write_text(self._file, text, mode=0o600)

    def start(self) -> None:
        """Begin answering, if it is switched on."""
        with self._lock:
            if self.on and self._server is None:
                self._open()

    def stop(self) -> None:
        with self._lock:
            self._close()

    def switch(self, on: bool) -> None:
        with self._lock:
            self.on = on
            self._token = self._token or secrets.token_urlsafe(24)
            self._save()
            if not on:
                self._close()
            elif self._server is None:
                self._open()

    def renew(self) -> None:
        """A new secret. Every phone that has the old link stops seeing anything."""
        with self._lock:
            self._token = secrets.token_urlsafe(24)
            self._save()

    def view(self) -> dict[str, Any]:
        running = self._server is not None
        secret = f":{self._port}/#{self._token}"
        name, address = (network_name(), network_address()) if running else ("", "")
        link = f"http://{name}{secret}" if name else ""
        image = io.BytesIO()
        if link:
            segno.make(link, error="m").save(
                image, kind="svg", scale=5, border=3, dark="#111113", light="#ffffff", xmldecl=False
            )
        return {
            "on": self.on,
            "running": running,
            "problem": self.problem,
            "link": link,
            "by_address": f"http://{address}{secret}" if address and address != name else "",
            "qr": image.getvalue().decode(),
        }

    def _open(self) -> None:
        # Every interface on purpose: the phone is another device. See the module's note.
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if sys.platform != "win32":
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("0.0.0.0", self._port))  # noqa: S104
        except OSError:
            sock.close()
            self.problem = f"Port {self._port} is in use, so the phone page could not start"
            logger.warning(self.problem)
            return
        self._port = int(sock.getsockname()[1])
        self.problem = ""
        app = phone_app(self._data, lambda: self._token)
        config = uvicorn.Config(app, log_config=None, access_log=False, lifespan="off")
        self._server = uvicorn.Server(config)
        self._thread = threading.Thread(
            target=self._server.run, kwargs={"sockets": [sock]}, name="phone", daemon=True
        )
        self._thread.start()
        until = time.monotonic() + 5
        while not self._server.started and self._thread.is_alive() and time.monotonic() < until:
            time.sleep(0.02)

    def _close(self) -> None:
        if self._server is not None and self._thread is not None:
            self._server.should_exit = True
            self._thread.join(timeout=5)
        self._server = self._thread = None
