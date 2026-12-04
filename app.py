"""Run the discovery dashboard on a local HTTP server."""

import argparse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path

from discovery import DataError, csv_export, discover, validate_dataset
from ranking import SemanticRanker


ROOT = Path(__file__).resolve().parent
MAX_BODY_BYTES = 6 * 1024 * 1024
ASSET_TYPES = {
    "/": ("index.html", "text/html"),
    "/styles.css": ("styles.css", "text/css"),
    "/app.js": ("app.js", "text/javascript"),
}


class DiscoveryServer(ThreadingHTTPServer):
    def __init__(self, address):
        self.ranker = SemanticRanker(ROOT / "data/rubric.json")
        self.demo = validate_dataset(json.loads((ROOT / "data/demo.json").read_text(encoding="utf-8")))
        self.assets = {
            route: ((ROOT / "web" / filename).read_bytes(), content_type)
            for route, (filename, content_type) in ASSET_TYPES.items()
        }
        super().__init__(address, DiscoveryHandler)


class DiscoveryHandler(BaseHTTPRequestHandler):
    def send_content(self, status, data, content_type):
        self.send_response(status)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; style-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'",
        )
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def send_json(self, status, payload):
        self.send_content(status, json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json")

    def do_GET(self):
        asset = self.server.assets.get(self.path)
        if asset is None:
            self.send_json(HTTPStatus.NOT_FOUND, {"error": "Page not found."})
            return
        self.send_content(HTTPStatus.OK, *asset)

    do_HEAD = do_GET

    def do_POST(self):
        if self.path != "/api/discover":
            self.send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found."})
            return
        if self.headers.get_content_type() != "application/json":
            self.send_json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"error": "Send a JSON request."})
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if size < 1:
                raise DataError("The request body is empty.")
            if size > MAX_BODY_BYTES:
                self.send_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "The import is too large."})
                return
            try:
                request = json.loads(self.rfile.read(size))
            except (ValueError, RecursionError):
                raise DataError("The import contains invalid JSON.") from None
            if not isinstance(request, dict):
                raise DataError("The request must be a JSON object.")
            dataset = validate_dataset(request["dataset"]) if "dataset" in request else self.server.demo
            result = discover(dataset, request.get("phrase"), self.server.ranker)
        except ValueError as error:
            message = str(error) if isinstance(error, DataError) else "The request could not be read."
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": message})
            return
        self.send_json(HTTPStatus.OK, {"result": result, "csv": csv_export(result)})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000, help="Local port (default 8000)")
    args = parser.parse_args()
    with DiscoveryServer(("127.0.0.1", args.port)) as server:
        print(f"Discovery dashboard: http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
