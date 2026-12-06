"""Dev harness: runs the real engine behind a tiny web server so the UI can be tested in a normal browser."""
import json, os, sys, queue, threading
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'app'))
import engine
events = queue.Queue()
eng = engine.Engine(notify=lambda e, d: events.put((e, d)))
class H(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k): super().__init__(*a, directory=engine.UI_DIR, **k)
    def log_message(self, *a): pass
    def do_GET(self):
        if self.path == '/events':
            out = []
            try:
                out.append(events.get(timeout=1))
                while True: out.append(events.get_nowait())
            except queue.Empty: pass
            return self._json(out)
        return super().do_GET()
    def do_POST(self):
        name = self.path.split('/')[-1]
        args = json.loads(self.rfile.read(int(self.headers['Content-Length'])) or b'[]')
        fn = {'sliders': lambda: eng.sliders, 'pick_folder': lambda: ''}.get(name) or getattr(eng, name)
        self._json(fn(*args))
    def _json(self, o):
        b = json.dumps(o).encode(); self.send_response(200); self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
ThreadingHTTPServer(('127.0.0.1', int(sys.argv[1]) if len(sys.argv) > 1 else 8765), H).serve_forever()
