"""Replay the saved live API responses (api_capture.json.gz) on :9077 for a local `npx vite` (README.md)."""
import gzip, json, sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
cap = json.load(gzip.open(sys.argv[1], 'rt'))  # api_capture.json.gz
routes = {k[len('/api'):]: v for k, v in cap.items()}
class H(BaseHTTPRequestHandler):
    def do_GET(self):
        body = routes.get(self.path) or routes.get(self.path.split('?')[0])
        if body is None:
            sys.stderr.write(f"MISS {self.path}\n"); self.send_response(404); self.end_headers(); return
        b = body.encode(); self.send_response(200)
        self.send_header('Content-Type', 'application/json'); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
    def log_message(self, *a): pass
ThreadingHTTPServer(('127.0.0.1', 9077), H).serve_forever()
