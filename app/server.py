import json, threading, webbrowser
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from deepseek import ROOT, read_json
import split, game

busy = threading.Lock()
PORT = int(read_json(ROOT / "设置.json")["端口"])

def library():
    books = [f.name for f in (ROOT / "books").glob("*.txt")]
    ready = [d.name for d in (ROOT / "data").iterdir() if (d / "资料.json").exists()]
    names = sorted(set(ready + [b[:-4] for b in books]))
    return [{"name": n, "txt": n + ".txt" in books, "ready": n in ready,
             "save": game.paths(n)[1].exists()} for n in names]

class Handler(BaseHTTPRequestHandler):
    def send(self, code, body, kind="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.end_headers()
        self.wfile.write(body)

    def local(self):
        return self.headers.get("Host") in (f"127.0.0.1:{PORT}", f"localhost:{PORT}")

    def do_GET(self):
        if self.path == "/" and self.local():
            self.send(200, (ROOT / "web" / "index.html").read_bytes(), "text/html")
        else:
            self.send(404, b"")

    def do_POST(self):
        if not self.local() or self.headers.get("Content-Type") != "application/json":
            return self.send(403, b"")
        try:
            q = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            name = str(q.get("name", ""))
            if name and name not in [b["name"] for b in library()]:
                raise RuntimeError("找不到这本书")
            if self.path == "/state":
                result = {"books": library(), **split.progress}
            elif self.path == "/split":
                split.start(name + ".txt", int(q.get("max") or 0))
                result = {}
            elif self.path == "/roll":
                result = game.roll(name)
            else:
                if not busy.acquire(blocking=False):
                    raise RuntimeError("上一步还没生成完")
                try:
                    result = game.start(name, str(q.get("player", "")).strip()[:20]) if self.path == "/start" else game.act(name, str(q.get("text", "")))
                finally:
                    busy.release()
            self.send(200, json.dumps(result, ensure_ascii=False).encode())
        except Exception as e:
            self.send(400, json.dumps({"error": str(e)}, ensure_ascii=False).encode())

    def log_message(self, *args):
        pass

server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
print(f"已启动：http://127.0.0.1:{PORT}  （关掉这个窗口就退出）")
webbrowser.open(f"http://127.0.0.1:{PORT}")
server.serve_forever()
