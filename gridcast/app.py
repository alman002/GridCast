"""Generate and serve an offline-capable, self-contained experiment viewer."""
import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from plotly.offline import get_plotlyjs

ROOT = Path(__file__).resolve().parents[1]

def page(benchmark=None):
    src = (ROOT / "gridcast/dashboard.html").read_text()
    data = (ROOT / "docs/benchmark.json").read_text() if benchmark is None else json.dumps(benchmark)
    return src.replace("<!--PLOTLY-->", "<script>"+get_plotlyjs()+"</script>").replace(
        "<!--DATA-->", '<script type="application/json" id="data">'+data.replace("<","\\u003c")+'</script>')

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = urlsplit(self.path).path
        if path not in ("/","/index.html","/health"):
            self.send_error(404); return
        if path == "/health":
            data,ctype = b'{"status":"ok"}',"application/json"
        else:
            data,ctype = self.server.page,"text/html; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type",ctype)
        self.send_header("Content-Length",str(len(data)))
        self.send_header("X-Content-Type-Options","nosniff")
        self.end_headers()
        self.wfile.write(data)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port",type=int,default=8767)
    p.add_argument("--export",type=Path,help="write a standalone HTML dashboard instead of serving")
    args = p.parse_args()
    html = page()
    if args.export:
        args.export.write_text(html); return
    with ThreadingHTTPServer(("127.0.0.1",args.port), Handler) as server:
        server.page = html.encode()
        print(f"GridCast: http://127.0.0.1:{server.server_port}",flush=True)
        server.serve_forever()

if __name__ == "__main__":
    main()
