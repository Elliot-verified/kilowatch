"""Small helpers shared by the Vercel functions in api/ and the local dev server.

Each function file defines ``class handler(BaseHTTPRequestHandler)``, which is what Vercel's
Python runtime looks for, and leaves the HTTP plumbing to these helpers.
"""
from __future__ import annotations

import json
import traceback
from urllib.parse import parse_qs, urlparse

MAX_BODY_BYTES = 8_192


def query_params(handler) -> dict[str, str]:
    return {k: v[-1] for k, v in parse_qs(urlparse(handler.path).query, keep_blank_values=True).items()}


def json_body(handler) -> dict:
    """The request's JSON object. Raises ValueError for anything else."""
    try:
        length = int(handler.headers.get("Content-Length") or 0)
    except ValueError:
        length = 0
    if length <= 0:
        return {}
    if length > MAX_BODY_BYTES:
        raise ValueError("That request is too large.")
    try:
        body = json.loads(handler.rfile.read(length).decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise ValueError("The request body must be JSON.") from None
    if not isinstance(body, dict):
        raise ValueError("The request body must be a JSON object.")
    return body


def origin(handler) -> str:
    """The site's public address as the browser sees it, for building links back to it."""
    host = (handler.headers.get("X-Forwarded-Host") or handler.headers.get("Host") or "localhost").split(",")[0].strip()
    local = host.startswith(("localhost", "127.0.0.1"))
    proto = (handler.headers.get("X-Forwarded-Proto") or ("http" if local else "https")).split(",")[0].strip()
    return f"{proto}://{host}"


def send_json(handler, status: int, payload: dict, cache: str = "no-store", cors: bool = False) -> None:
    body = json.dumps(payload).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Cache-Control", cache if status == 200 else "no-store")
    if cors:
        handler.send_header("Access-Control-Allow-Origin", "*")
    handler.end_headers()
    if handler.command != "HEAD":
        handler.wfile.write(body)


def respond(handler, work, cache: str = "no-store", cors: bool = False) -> None:
    """Run ``work() -> (status, payload)`` and send the result. A bad request becomes a 400; an
    engine bug becomes a clean 500 with the stack trace in the function's logs, not the response."""
    try:
        status, payload = work()
    except ValueError as error:
        status, payload = 400, {"ok": False, "error": str(error)}
    except Exception:
        traceback.print_exc()
        status, payload = 500, {"ok": False, "error": "Something went wrong on our side."}
    send_json(handler, status, payload, cache, cors)
