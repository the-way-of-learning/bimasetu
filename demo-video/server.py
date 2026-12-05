"""Serves demo-video/ on 127.0.0.1:8765 and saves the rendered video.

GET  /<path>          static files (render.html, shots/, audio/)
POST /save?name=<f>   writes the request body to out/<f>
"""

import http.server
import os
import pathlib
import urllib.parse

ROOT = pathlib.Path(__file__).parent
OUT = ROOT / "out"


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(ROOT), **kw)

    def do_POST(self):  # noqa: N802
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        name = os.path.basename(q.get("name", ["video.webm"])[0])
        n = int(self.headers["content-length"])
        OUT.mkdir(exist_ok=True)
        (OUT / name).write_bytes(self.rfile.read(n))
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"saved")
        print("saved", name, n, flush=True)


http.server.ThreadingHTTPServer(("127.0.0.1", 8765), Handler).serve_forever()
