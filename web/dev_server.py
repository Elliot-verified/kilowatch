"""Local development server: the static site in public/ plus the fee-check API.

    python dev_server.py            # http://localhost:4173
    python dev_server.py 8000

Production runs on Vercel (public/ as static files, api/fee_check.py as a function). This
server uses the same request handler, so what works here works there.
"""
import importlib.util
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("fee_check_function", ROOT / "api" / "fee_check.py")
fee_check_function = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fee_check_function)


class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path.split("?")[0] in ("/api/fee-check", "/api/fee_check"):
            return fee_check_function.handler.do_GET(self)
        return super().do_GET()

    _send = fee_check_function.handler._send


def main(port: int = 4173) -> None:
    server = ThreadingHTTPServer(("127.0.0.1", port), partial(Handler, directory=str(ROOT / "public")))
    print(f"Kilowatch Fee Check on http://localhost:{port}")
    server.serve_forever()


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 4173)
