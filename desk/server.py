"""The web side of Approval Desk: python -m desk.server

One page, one small server, Python standard library only. It listens on this
computer only (127.0.0.1) and runs the real assistant from this repository.
"""

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import blackbox
from .core import Desk, StaleApproval
from .examples import EXAMPLES

PAGE = Path(__file__).with_name("index.html")


def make_handler(desk):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, status, body, kind="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", kind + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _json_body(self):
            length = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(length) or b"{}")

        def do_GET(self):
            if self.path == "/":
                self._send(200, PAGE.read_bytes(), "text/html")
            elif self.path == "/api/state":
                self._send(200, desk.state())
            elif self.path == "/api/report":
                self._send(200, blackbox.build_report(list(desk.history)))
            elif self.path == "/api/examples":
                self._send(200, EXAMPLES)
            else:
                self._send(404, {"error": "not found"})

        def do_POST(self):
            try:
                body = self._json_body()
                if self.path == "/api/submit":
                    customer = body.get("customer_id") or None
                    run = desk.submit(str(body.get("message", "")), customer)
                    self._send(200, {"run": run.id})
                elif self.path == "/api/decide":
                    desk.decide(body.get("id"), bool(body.get("approve")), body.get("stamp"), str(body.get("who", ""))[:40])
                    self._send(200, {"ok": True})
                else:
                    self._send(404, {"error": "not found"})
            except StaleApproval as problem:
                self._send(409, {"error": str(problem)})
            except (ValueError, KeyError) as problem:
                self._send(400, {"error": f"bad request: {problem}"})

        def log_message(self, *args):
            pass  # keep the terminal quiet

    return Handler


def main():
    parser = argparse.ArgumentParser(description="Approval Desk")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--timeout", type=int, default=3600, help="seconds before an unanswered item is denied (default: one hour)")
    parser.add_argument("--history", default="desk_history.jsonl", help="file that keeps the history across restarts (default: desk_history.jsonl)")
    args = parser.parse_args()
    desk = Desk(timeout_seconds=args.timeout, history_path=args.history)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(desk))
    print(f"Approval Desk is running: http://127.0.0.1:{args.port}  (unanswered items are denied after {args.timeout}s)")
    print(f"History is saved in {args.history}, so it survives a restart.")
    print("Stop it with Ctrl+C.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
