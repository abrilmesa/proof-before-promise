"""Local web application for the ProofBeforePromise demo."""

from __future__ import annotations

import argparse
import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

from engine import build_report


ROOT = Path(__file__).resolve().parent
WEB_ROOT = ROOT / "web"
RUNS_ROOT = ROOT / "runs"


def latest_run_record(runs_root: Path = RUNS_ROOT) -> dict:
    """Return the most recent decision-room run record and its verification, read-only.

    Runs are non-final demonstrations; the dashboard shows them as such. No path
    comes from the request, so nothing outside runs/ can be served here.
    """
    runs = sorted(path for path in runs_root.glob("*")
                  if (path / "record.json").is_file() and (path / "verification.json").is_file())
    if not runs:
        return {"available": False}
    latest = runs[-1]
    return {
        "available": True,
        "run_id": latest.name,
        "record": json.loads((latest / "record.json").read_text(encoding="utf-8")),
        "verification": json.loads((latest / "verification.json").read_text(encoding="utf-8")),
    }


class ProofBeforePromiseHandler(BaseHTTPRequestHandler):
    """Serve the dashboard and its read-only report API."""

    server_version = "ProofBeforePromise/1.0"

    def _send_bytes(self, body: bytes, content_type: str, status: int = 200) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, payload: object, status: int = 200) -> None:
        body = json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")
        self._send_bytes(body, "application/json; charset=utf-8", status)

    def _send_file(self, path: Path) -> None:
        media_type, _ = mimetypes.guess_type(path.name)
        self._send_bytes(path.read_bytes(), media_type or "application/octet-stream")

    def do_GET(self) -> None:  # noqa: N802 - required by BaseHTTPRequestHandler
        request_path = unquote(urlparse(self.path).path)

        if request_path == "/api/health":
            self._send_json({"status": "ok", "service": "proof-before-promise"})
            return

        if request_path == "/api/report":
            self._send_json(build_report())
            return

        if request_path == "/api/run":
            self._send_json(latest_run_record())
            return

        relative_path = "index.html" if request_path == "/" else request_path.lstrip("/")
        requested_path = (WEB_ROOT / relative_path).resolve()
        resolved_web_root = WEB_ROOT.resolve()

        try:
            requested_path.relative_to(resolved_web_root)
        except ValueError:
            self.send_error(403, "Path outside the web application")
            return

        if requested_path.is_dir():
            requested_path = requested_path / "index.html"

        if not requested_path.is_file():
            self.send_error(404, "Not found")
            return

        self._send_file(requested_path)

    def log_message(self, format_string: str, *args: object) -> None:
        """Keep demo output concise while preserving useful request logs."""
        print(f"[web] {self.address_string()} - {format_string % args}")


def create_server(host: str = "127.0.0.1", port: int = 8000) -> ThreadingHTTPServer:
    """Create a server instance, allowing tests to request an ephemeral port."""
    return ThreadingHTTPServer((host, port), ProofBeforePromiseHandler)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the ProofBeforePromise dashboard")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    server = create_server(args.host, args.port)
    print(f"ProofBeforePromise is ready at http://{args.host}:{server.server_port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping ProofBeforePromise")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
