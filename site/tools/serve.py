"""Serve site/ on localhost with the same headers the host will send, gzipped as a CDN would.

Usage: python3 site/tools/serve.py [port]
"""

import gzip
import sys
from functools import partial
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ZIP = {".html", ".css", ".js", ".svg", ".txt"}
HIDDEN = {"tools", "_headers", "_redirects"}


def rules():
    """The blocks of _headers: a path pattern, then indented "Name: value" lines."""
    found = []
    for line in (ROOT / "_headers").read_text().splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if not line.startswith((" ", "\t")):
            found.append((line.strip(), []))
        else:
            found[-1][1].append(tuple(part.strip() for part in line.split(":", 1)))
    return found


class Handler(SimpleHTTPRequestHandler):
    def send_head(self):
        path = Path(self.translate_path(self.path))
        if path.is_dir():
            path /= "index.html"
        path = path.resolve()
        if not path.is_relative_to(ROOT) or not path.is_file() or path.relative_to(ROOT).parts[0] in HIDDEN:
            path, status = ROOT / "404.html", HTTPStatus.NOT_FOUND
        else:
            status = HTTPStatus.OK
        body = path.read_bytes() if path.is_file() else b""
        self.send_response(status)
        self.send_header("Content-Type", self.guess_type(str(path)))
        if path.suffix in ZIP and "gzip" in self.headers.get("Accept-Encoding", ""):
            body = gzip.compress(body, 6)
            self.send_header("Content-Encoding", "gzip")
        url = self.path.split("?")[0]
        out = {}
        for pattern, headers in rules():
            if url == pattern or (pattern.endswith("*") and url.startswith(pattern[:-1])):
                for header in headers:
                    if len(header) == 1:  # "! Name" drops what an earlier block set
                        out.pop(header[0].lstrip("! "), None)
                    else:
                        out[header[0]] = header[1]
        for name, value in out.items():
            if name != "Strict-Transport-Security":  # neither suits plain http on this machine
                self.send_header(name, value.replace("; upgrade-insecure-requests", ""))
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        return BytesIO(body)


class Server(ThreadingHTTPServer):
    request_queue_size = 128


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8123
    Server(("127.0.0.1", port), partial(Handler, directory=str(ROOT))).serve_forever()
