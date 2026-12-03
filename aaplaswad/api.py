import hmac
import json
import logging
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from .demo import nightly_sample_data
from .integrations import IntegrationError
from .reporting import export_html_report
from .service import Service, promotion_audience
from .validation import ValidationError

MAX_BODY = 5 * 1024 * 1024
REVIEW_FILENAME = re.compile(r"review-\d{4}-\d{2}-\d{2}-\d{8}-\d{6}-\d{6}-[a-f0-9]{8}\.html")


def make_server(settings, host="127.0.0.1", port=8000):
    if len(settings.api_token) < 24 or settings.api_token.startswith("replace-with-"):
        raise ValueError("Set API_TOKEN to a random value of at least 24 characters before starting the API")
    service = Service(settings)

    class Handler(BaseHTTPRequestHandler):
        server_version = "AaplaSwad/1.0"

        def setup(self):
            super().setup()
            self.connection.settimeout(40)

        def log_message(self, message, *args):
            logging.info("HTTP request completed")

        def respond(self, status, payload):
            data = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(data)

        def authorized(self):
            expected = f"Bearer {settings.api_token}".encode()
            supplied = self.headers.get("Authorization", "").encode()
            if not hmac.compare_digest(supplied, expected):
                self.respond(401, {"error": "Unauthorized"})
                return False
            return True

        def serve_review(self, filename):
            if not REVIEW_FILENAME.fullmatch(filename):
                self.respond(404, {"error": "Review not found"})
                return
            try:
                data = (Path(settings.report_export_directory) / filename).read_bytes()
            except FileNotFoundError:
                self.respond(404, {"error": "Review not found"})
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            path = urlsplit(self.path).path
            if path == "/health":
                self.respond(200, {"status": "ok"})
                return
            if settings.report_review_port and path.startswith("/reviews/"):
                self.serve_review(path.removeprefix("/reviews/"))
                return
            if not self.authorized():
                return
            if path == "/v1/reports":
                self.respond(200, {"reports": service.store.recent_reports()})
            elif path == "/v1/deliveries":
                self.respond(200, {"deliveries": service.deliveries()})
            elif path.startswith("/v1/reports/"):
                report = service.store.report(path.removeprefix("/v1/reports/"))
                self.respond(200 if report else 404, report or {"error": "Report not found"})
            else:
                self.respond(404, {"error": "Not found"})

        def do_POST(self):
            if not self.authorized():
                return
            try:
                if self.headers.get("Transfer-Encoding"):
                    raise ValidationError("Chunked requests are not supported")
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= MAX_BODY:
                    self.respond(413, {"error": "Body must be between 1 byte and 5 MiB"})
                    return
                if self.headers.get_content_type() != "application/json":
                    self.respond(415, {"error": "Use application/json"})
                    return
                payload = json.loads(self.rfile.read(size))
                if not isinstance(payload, dict):
                    raise ValidationError("Request body must be a JSON object")
                path = urlsplit(self.path).path
                if path == "/v1/orders/import":
                    result = service.store.ingest(payload)
                elif path == "/v1/demo/seed" and settings.dummy_orders_enabled:
                    day = service.previous_business_day()
                    result = service.store.ingest(nightly_sample_data(day))
                    result["report_date"] = day
                elif path == "/v1/reports/run":
                    export_requested = payload.get("export_html", False)
                    if not isinstance(export_requested, bool):
                        raise ValidationError("export_html must be a boolean")
                    if export_requested and not settings.report_export_directory:
                        raise IntegrationError("Set REPORT_EXPORT_DIR to enable HTML report exports")
                    result = service.run(payload.get("date"))
                    if export_requested:
                        export = export_html_report(result, settings.report_export_directory,
                                                    dummy_orders=settings.dummy_orders_enabled)
                        if settings.report_review_port:
                            export["url"] = f"http://localhost:{settings.report_review_port}/reviews/{export['filename']}"
                        result["html_export"] = export
                elif path == "/v1/deliveries":
                    result = service.deliver(payload.get("report_id"), payload.get("priority", "routine"))
                elif path == "/v1/promotions/preview":
                    result = promotion_audience(payload.get("campaign"), payload.get("customers"))
                else:
                    self.respond(404, {"error": "Not found"})
                    return
                self.respond(200, result)
            except (ValidationError, ValueError, TypeError, UnicodeDecodeError) as error:
                self.respond(400, {"error": str(error)})
            except IntegrationError as error:
                self.respond(503, {"error": str(error)})
            except Exception:
                logging.exception("Request failed")
                self.respond(500, {"error": "Internal failure; inspect service logs"})

    return ThreadingHTTPServer((host, port), Handler)
