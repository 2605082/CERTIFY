import base64
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from backend.local_store import build_local_service
from backend.lambda_function import handle_request
from backend.lambda_function import response as api_response


ROOT = Path(__file__).resolve().parents[1]


class LocalHandler(BaseHTTPRequestHandler):
    service = None
    issuer_api_key = ""

    def do_GET(self):
        parsed = urlsplit(self.path)
        if parsed.path.startswith("/api/"):
            event = self._event(parsed.path, "GET")
            self._send_api(handle_request(event, self.service, self.issuer_api_key))
            return
        self._serve_static(parsed.path)

    def do_POST(self):
        self._serve_api()

    def do_PUT(self):
        self._serve_api()

    def do_OPTIONS(self):
        self._send_api(handle_request(self._event(self.path, "OPTIONS"), self.service, self.issuer_api_key))

    def _serve_api(self):
        path = urlsplit(self.path).path
        event = self._event(path, self.command)
        body = self._read_body()
        if body is None:
            return
        event["body"] = base64.b64encode(body).decode("ascii")
        event["isBase64Encoded"] = True
        event["headers"]["content-type"] = self.headers.get("Content-Type", "")
        if self.headers.get("Content-Type", "").lower().startswith("application/json"):
            event["body"] = base64.b64decode(event["body"]).decode("utf-8")
            event["isBase64Encoded"] = False
        self._send_api(handle_request(event, self.service, self.issuer_api_key))

    def _event(self, path, method):
        headers = {key.lower(): value for key, value in self.headers.items()}
        headers.setdefault("origin", "http://localhost:8000")
        return {
            "rawPath": path,
            "headers": headers,
            "requestContext": {"http": {"method": method}},
        }

    def _read_body(self):
        length = int(self.headers.get("Content-Length", "0"))
        if length > 10 * 1024 * 1024 + 1024:
            self._send_api(api_response(413, {"message": "Request body is too large."}))
            self.close_connection = True
            return None
        return self.rfile.read(length)

    def _send_api(self, result):
        content = result["body"].encode("utf-8")
        self.send_response(result["statusCode"])
        for key, value in result["headers"].items():
            self.send_header(key, value)
        self.send_header("content-length", str(len(content)))
        self.end_headers()
        if content:
            self.wfile.write(content)

    def _serve_static(self, url_path):
        relative = unquote(url_path.lstrip("/")) or "index.html"
        requested = (ROOT / "frontend" / relative).resolve()
        static_root = (ROOT / "frontend").resolve()
        if not requested.is_relative_to(static_root) or not requested.is_file():
            self.send_error(404, "Page not found.")
            return
        content_type = {
            ".html": "text/html; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".js": "text/javascript; charset=utf-8",
            ".svg": "image/svg+xml",
        }.get(requested.suffix.lower(), "application/octet-stream")
        content = requested.read_bytes()
        self.send_response(200)
        self.send_header("content-type", content_type)
        self.send_header("content-length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, format_string, *args):
        print("[CERTIFY local] {} - {}".format(self.address_string(), format_string % args))


def main():
    os.environ["CERTIFY_LOCAL"] = "1"
    os.environ.setdefault("LOCAL_DATA_DIR", str(ROOT / "local-data"))
    os.environ.setdefault("ISSUER_API_KEY", "certify-local-demo")
    LocalHandler.service = build_local_service()
    LocalHandler.issuer_api_key = os.environ["ISSUER_API_KEY"]
    port = int(os.environ.get("LOCAL_PORT", "8000"))
    server = ThreadingHTTPServer(("127.0.0.1", port), LocalHandler)
    print("CERTIFY local demo: http://127.0.0.1:{}/  (Ctrl+C to stop)".format(port))
    print("Local-only issuer key: {}".format(LocalHandler.issuer_api_key))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping local CERTIFY server.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
