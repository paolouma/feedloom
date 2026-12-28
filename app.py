"""HTTP 入口：静态页面、API 路由、后台调度线程。

启动：python app.py   （默认 0.0.0.0:8765，电脑与同一 WiFi 下的手机均可访问）
"""
import gzip
import html
import json
import os
import socket
import sys
import threading
import urllib.parse
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import core
import db

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
FETCH_LOCK = threading.Lock()
CFG = {}


def load_config():
    with open(CONFIG_PATH, encoding="utf-8") as f:
        return json.load(f)


def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except Exception:
        try:
            return socket.gethostbyname_ex(socket.gethostname())[-1][0]
        except Exception:
            return "127.0.0.1"
    finally:
        s.close()


class Handler(BaseHTTPRequestHandler):
    server_version = "YueJuHe/1.0"
    protocol_version = "HTTP/1.1"

    # ---------- 基础响应 ----------
    def _send(self, data, ctype="application/json; charset=utf-8", status=200, extra=None):
        if isinstance(data, str):
            data = data.encode("utf-8")
        # 大响应按客户端能力 gzip 压缩：微信正文等长文本可缩小到 1/6，公网隧道下尤为关键
        ae = (self.headers.get("Accept-Encoding") or "").lower()
        if status == 200 and len(data) > 4096 and "gzip" in ae:
            data = gzip.compress(data, 6)
            extra = dict(extra or {})
            extra["Content-Encoding"] = "gzip"
            extra["Vary"] = "Accept-Encoding"
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _json(self, obj, status=200, extra=None):
        self._send(json.dumps(obj, ensure_ascii=False), status=status, extra=extra)

    def _err(self, msg, status=400):
        self._json({"ok": False, "error": msg}, status=status)

    def _body(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            return {}

    def log_message(self, fmt, *args):
        if os.environ.get("FOLO_VERBOSE"):
            super().log_message(fmt, *args)

    # ---------- 可选访问凭证（沿用 ?sharecode= 网关模式） ----------
    def _gate(self, query):
        code = CFG.get("share_code") or ""
        if not code:
            return True
        cookie = SimpleCookie()
        cookie.load(self.headers.get("Cookie") or "")
        got = query.get("sharecode", [""])[0]
        if cookie.get("folo_code") and cookie["folo_code"].value == code:
            return True
        if got == code:
            self._pending_cookie = "folo_code=%s; Path=/; SameSite=Lax; Max-Age=2592000" % code
            return True
        if self.path.startswith("/api/"):
            self._err("需要访问凭证：在地址后加 ?sharecode=你的口令", 401)
        else:
            page = ("<!DOCTYPE html><html lang='zh-CN'><meta charset='utf-8'>"
                    "<meta name='viewport' content='width=device-width,initial-scale=1'>"
                    "<title>阅聚合 · 访问凭证</title><body style='font:15px/1.7 system-ui;padding:40px;max-width:420px;margin:auto'>"
                    "<h2>请输入访问口令</h2><form method='get'><input name='sharecode' "
                    "style='width:100%;padding:10px;font-size:16px;box-sizing:border-box' placeholder='sharecode'>"
                    "<button style='margin-top:12px;padding:10px 20px'>进入</button></form></body></html>")
            self._send(page, "text/html; charset=utf-8", 401)
        return False

    def _extra_headers(self):
        h = {}
        c = getattr(self, "_pending_cookie", None)
        if c:
            h["Set-Cookie"] = c
            self._pending_cookie = None
        return h

    # ---------- GET ----------
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
        extra = {}
        if not self._gate(query):
            return
        extra.update(self._extra_headers())
        try:
            if path in ("/", "/index.html"):
                p = os.path.join(BASE_DIR, "index.html")
                if not os.path.exists(p):
                    return self._send("index.html 缺失", "text/plain; charset=utf-8", 500)
                with open(p, "rb") as f:
                    return self._send(f.read(), "text/html; charset=utf-8", extra=extra)
            if path == "/favicon.ico":
                return self._send(b"", "image/x-icon", 204)
            if path == "/api/entries":
                f = {k: query.get(k, [""])[0] for k in
                     ("category", "type", "source", "q", "limit", "offset")}
                f["unread"] = query.get("unread", [""])[0] in ("1", "true", "yes")
                f["starred"] = query.get("starred", [""])[0] in ("1", "true", "yes")
                with db.connect() as conn:
                    items, total = db.query_entries(conn, f)
                # 列表不返回正文（占全量响应 8 成），详情按需走 /api/entry
                items = [{k: v for k, v in it.items() if k != "content_html"} for it in items]
                return self._json({"ok": True, "items": items, "total": total}, extra=extra)
            if path == "/api/entry":
                try:
                    sid = int(query.get("id", [""])[0])
                except (TypeError, ValueError):
                    return self._err("无效的 id", 400)
                with db.connect() as conn:
                    row = conn.execute("SELECT * FROM entries WHERE id=?", (sid,)).fetchone()
                if not row:
                    return self._err("条目不存在", 404)
                return self._json({"ok": True, "item": db.row_to_dict(row)}, extra=extra)
            if path == "/api/sources":
                with db.connect() as conn:
                    return self._json({"ok": True, "items": db.list_sources(conn)}, extra=extra)
            if path == "/api/stats":
                with db.connect() as conn:
                    st = db.get_stats(conn)
                st["categories"] = list(CFG.get("category_rules", {}))
                return self._json(st, extra=extra)
            if path == "/api/health":
                with db.connect() as conn:
                    st = db.get_stats(conn)
                try:
                    page_ver = int(os.path.getmtime(os.path.join(BASE_DIR, "index.html")))
                except OSError:
                    page_ver = 0
                return self._json({"ok": True, "last_run": st["last_run"],
                                   "sources_ok": st["sources_ok"],
                                   "sources_fail": st["sources_fail"],
                                   "page_ver": page_ver}, extra=extra)
            if path == "/api/opml":
                with db.connect() as conn:
                    srcs = db.list_sources(conn)
                esc = lambda s: html.escape(str(s or ""), quote=True)
                xml = ['<?xml version="1.0" encoding="UTF-8"?>',
                       '<opml version="2.0"><head><title>阅聚合订阅源</title></head><body>']
                for s in srcs:
                    xml.append('  <outline text="%s" title="%s" type="rss" xmlUrl="%s" category="%s"/>' % (
                        esc(s["title"]), esc(s["title"]), esc(s["url"]), esc(s["category"])))
                xml.append("</body></opml>")
                return self._send("\n".join(xml), "application/xml; charset=utf-8", extra=extra)
            return self._err("未知路径 " + path, 404)
        except Exception as e:
            return self._err("%s: %s" % (type(e).__name__, e), 500)

    # ---------- POST ----------
    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path.rstrip("/")
        query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
        if not self._gate(query):
            return
        extra = self._extra_headers()
        body = self._body()
        try:
            if path == "/api/sources":
                action = body.get("action")
                with db.connect() as conn:
                    if action == "add":
                        sid = db.add_source(conn, body.get("title", "").strip(),
                                            body.get("url", "").strip(), body.get("category"))
                    elif action == "update":
                        if not body.get("id"):
                            return self._err("缺少 id")
                        db.update_source(conn, int(body["id"]), title=body.get("title"),
                                         url=body.get("url"), category=body.get("category"),
                                         enabled=body.get("enabled"))
                    elif action == "toggle":
                        if not body.get("id"):
                            return self._err("缺少 id")
                        s = db.get_source(conn, int(body["id"]))
                        if not s:
                            return self._err("源不存在", 404)
                        val = int(bool(body["enabled"])) if "enabled" in body else (0 if s["enabled"] else 1)
                        db.update_source(conn, int(body["id"]), enabled=val)
                    elif action == "delete":
                        if not body.get("id"):
                            return self._err("缺少 id")
                        db.delete_source(conn, int(body["id"]))
                    else:
                        return self._err("未知 action")
                return self._json({"ok": True}, extra=extra)
            if path == "/api/entries/state":
                field, ids, value = body.get("field"), body.get("ids"), body.get("value")
                with db.connect() as conn:
                    n = db.set_entry_state(conn, ids, field, value)
                return self._json({"ok": True, "updated": n}, extra=extra)
            if path == "/api/recategorize":
                n = core.recategorize_entries(CFG)
                return self._json({"ok": True, "updated": n}, extra=extra)
            if path == "/api/fetch":
                if not FETCH_LOCK.acquire(blocking=False):
                    return self._err("已有拉取任务进行中，请稍后再试", 409)
                try:
                    sid = body.get("source_id")
                    result = core.fetch_all(CFG, [sid] if sid else None)
                finally:
                    FETCH_LOCK.release()
                return self._json(result, extra=extra)
            return self._err("未知路径 " + path, 404)
        except ValueError as e:
            return self._err(str(e), 400)
        except Exception as e:
            return self._err("%s: %s" % (type(e).__name__, e), 500)


def seed_sources(cfg):
    with db.connect() as conn:
        for s in cfg.get("initial_sources", []):
            try:
                sid = db.add_source(conn, s.get("title", ""), s.get("url", ""), s.get("category"))
                if s.get("enabled") in (0, False):
                    db.update_source(conn, sid, enabled=0)
            except ValueError:
                pass  # 幂等：url UNIQUE 冲突即跳过


def start_scheduler(cfg):
    def loop():
        import time
        time.sleep(cfg.get("first_run_delay_sec", 6))
        while True:
            if FETCH_LOCK.acquire(blocking=False):
                try:
                    r = core.fetch_all(cfg)
                    print("[fetch] new=%s failed=%s" % (r["new"], len(r["failed"])), flush=True)
                except Exception as e:
                    print("[fetch] error:", e, flush=True)
                finally:
                    FETCH_LOCK.release()
            time.sleep(cfg.get("interval_sec", 1800))
    threading.Thread(target=loop, name="scheduler", daemon=True).start()


def main():
    global CFG
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    CFG = load_config()
    db.init_db()
    seed_sources(CFG)
    n = core.recategorize_entries(CFG)
    if n:
        print("[category] 按常见分类重算 %d 条" % n, flush=True)
    host, port = CFG.get("host", "0.0.0.0"), int(CFG.get("port", 8765))
    ip = lan_ip()
    print("=" * 56)
    print("阅聚合 MVP 已启动")
    print("  电脑访问：http://127.0.0.1:%d/" % port)
    print("  手机访问：http://%s:%d/  （手机需与电脑同一 WiFi）" % (ip, port))
    if CFG.get("share_code"):
        print("  访问凭证：?sharecode=%s" % CFG["share_code"])
    print("  首跑 %s 秒后开始，之后每 %s 秒一轮" % (
        CFG.get("first_run_delay_sec", 6), CFG.get("interval_sec", 1800)))
    print("=" * 56, flush=True)
    start_scheduler(CFG)
    srv = ThreadingHTTPServer((host, port), Handler)
    srv.daemon_threads = True
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
        srv.server_close()


if __name__ == "__main__":
    main()
