import http.server, socketserver, os, sys

ROOT = os.path.dirname(os.path.abspath(__file__))

PAGE_IMG = """<!doctype html><html><head><meta charset="utf-8"><title>test photo page</title>
<meta property="og:title" content="test photo page">
<meta property="og:image" content="http://127.0.0.1:8080/pic.png">
</head><body style="background:#fff;color:#000;font-family:sans-serif">
<h2>test photo page</h2>
<img id="pic" src="/pic.png" width="600">
<p>this page has one big image</p>
</body></html>"""

PAGE_IMG2 = """<!doctype html><html><head><meta charset="utf-8"><title>img2 absolute</title></head>
<body style="background:#fff"><h2>img2</h2>
<img src="http://127.0.0.1:8080/pic2.jpg" width="600">
</body></html>"""

PAGE_VID = """<!doctype html><html><head><meta charset="utf-8"><title>test video page</title>
<meta property="og:title" content="test video page">
<meta property="og:video" content="http://127.0.0.1:8080/vid.mp4">
<meta property="og:video:secure_url" content="http://127.0.0.1:8080/vid.mp4">
<meta property="og:video:type" content="video/mp4">
</head><body style="background:#fff;color:#000;font-family:sans-serif">
<h2>test video page</h2>
<video id="v" src="/vid.mp4" width="600" autoplay loop muted controls playsinline></video>
<p>this page has one playing video</p>
</body></html>"""


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        p = self.path.split("?")[0]
        if p in ("/", "/img", "/a"):
            self._send(200, "text/html; charset=utf-8", PAGE_IMG.encode())
        elif p == "/img2":
            self._send(200, "text/html; charset=utf-8", PAGE_IMG2.encode())
        elif p in ("/vid", "/b"):
            self._send(200, "text/html; charset=utf-8", PAGE_VID.encode())
        elif p == "/pic.png":
            self._file("pic.png", "image/png")
        elif p == "/pic2.jpg":
            self._file("pic2.jpg", "image/jpeg")
        elif p == "/vid.mp4":
            self._file("vid.mp4", "video/mp4")
        else:
            self._send(404, "text/plain", b"not found")

    def _file(self, name, ctype):
        fp = os.path.join(ROOT, name)
        if not os.path.exists(fp):
            self._send(404, "text/plain", b"missing " + name.encode())
            return
        data = open(fp, "rb").read()
        self._send(200, ctype, data, extra={"Accept-Ranges": "bytes"})

    def _send(self, code, ctype, body, extra=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("0.0.0.0", port), H) as httpd:
        print("serving on", port, flush=True)
        httpd.serve_forever()
