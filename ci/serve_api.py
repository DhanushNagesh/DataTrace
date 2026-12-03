"""Serves the API Lambda handler over plain HTTP, so `next build` can prerender against CI Postgres.

    DATABASE_URL=postgresql://api_reader:...@localhost/datatrace uv run python ci/serve_api.py 8000

It builds the same event shape an API Gateway HTTP API (payload v2) sends, with the route key
taken from the path, and hands it to datatrace.api.handler unchanged. Gateway only forwards
routes it has configured; an unknown path here reaches the handler and gets its own 404, which
is the same answer.
"""

import re
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qsl, unquote, urlsplit

from datatrace import api

# "GET /postings/{posting_key}/history" -> a regex with one named group per path parameter. A
# parameter matches one path segment, as Gateway's {name} does.
TEMPLATES = [
    (key, re.compile(re.sub(r"\\{(\w+)\\}", r"(?P<\1>[^/]+)", re.escape(key)) + "$"))
    for key in api.ROUTES
    if "{" in key
]


def resolve(method: str, path: str) -> tuple[str, dict | None]:
    for key, pattern in TEMPLATES:
        m = pattern.match(f"{method} {path}")
        if m:
            return key, {k: unquote(v) for k, v in m.groupdict().items()}
    return f"{method} {path}", None


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlsplit(self.path)
        route_key, path_params = resolve("GET", url.path)
        event = {
            "routeKey": route_key,
            "pathParameters": path_params,
            # v2 events join repeated keys with commas; the API never takes repeated keys
            "queryStringParameters": dict(parse_qsl(url.query)) or None,
        }
        result = api.handler(event, None)
        body = result["body"].encode()
        self.send_response(result["statusCode"])
        for name, value in result["headers"].items():
            self.send_header(name, value)
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    # Single-threaded on purpose: the handler keeps one module-level connection, as a warm
    # Lambda does, and concurrent requests would share it
    HTTPServer(("127.0.0.1", port), Handler).serve_forever()
