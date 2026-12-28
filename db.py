"""SQLite 存储层：建表、索引、连接与 CRUD。

约定：连接不跨线程共享；每次调用自行 connect()，写操作用短事务 + WAL。
"""
import json
import os
import sqlite3
from datetime import datetime, timezone

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "data", "folo.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS sources (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  title       TEXT    NOT NULL,
  url         TEXT    NOT NULL UNIQUE,
  category    TEXT    NOT NULL DEFAULT '未分类',
  enabled     INTEGER NOT NULL DEFAULT 1,
  last_fetch  TEXT,
  last_error  TEXT,
  item_count  INTEGER NOT NULL DEFAULT 0,
  created_at  TEXT    NOT NULL
);
CREATE TABLE IF NOT EXISTS entries (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  source_id    INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
  dedupe_key   TEXT    NOT NULL UNIQUE,
  title        TEXT    NOT NULL,
  url          TEXT    NOT NULL,
  author       TEXT,
  published_at TEXT    NOT NULL,
  content_type TEXT    NOT NULL DEFAULT 'article',
  category     TEXT    NOT NULL DEFAULT '未分类',
  tags         TEXT    NOT NULL DEFAULT '[]',
  summary      TEXT,
  content_html TEXT,
  cover_url    TEXT,
  media_urls   TEXT    NOT NULL DEFAULT '[]',
  duration     TEXT,
  is_read      INTEGER NOT NULL DEFAULT 0,
  is_starred   INTEGER NOT NULL DEFAULT 0,
  created_at   TEXT    NOT NULL
);
CREATE TABLE IF NOT EXISTS meta (
  key   TEXT PRIMARY KEY,
  value TEXT
);
CREATE INDEX IF NOT EXISTS idx_entries_time   ON entries(published_at DESC);
CREATE INDEX IF NOT EXISTS idx_entries_type   ON entries(content_type);
CREATE INDEX IF NOT EXISTS idx_entries_source ON entries(source_id);
CREATE INDEX IF NOT EXISTS idx_entries_star   ON entries(is_starred);
"""

ENTRY_FIELDS = (
    "source_id", "dedupe_key", "title", "url", "author", "published_at",
    "content_type", "category", "tags", "summary", "content_html",
    "cover_url", "media_urls", "duration", "created_at",
)


def utcnow():
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def connect():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=10000")
    return conn


def init_db():
    with connect() as conn:
        conn.executescript(SCHEMA)


def row_to_dict(row):
    """sqlite3.Row -> dict，并把 JSON 文本字段还原为数组，方便前端使用。"""
    d = dict(row)
    for key in ("tags", "media_urls"):
        try:
            d[key] = json.loads(d.get(key) or "[]")
        except (ValueError, TypeError):
            d[key] = []
    return d


def upsert_entry(conn, entry: dict) -> bool:
    """INSERT OR IGNORE，唯一约束去重；返回是否新增。"""
    vals = []
    for k in ENTRY_FIELDS:
        v = entry.get(k)
        if k in ("tags", "media_urls") and not isinstance(v, str):
            v = json.dumps(v or [], ensure_ascii=False)
        vals.append(v)
    sql = "INSERT OR IGNORE INTO entries (%s) VALUES (%s)" % (
        ",".join(ENTRY_FIELDS), ",".join("?" for _ in ENTRY_FIELDS))
    cur = conn.execute(sql, vals)
    return cur.rowcount > 0


def update_source_health(conn, source_id, ok: bool, err, count: int):
    conn.execute(
        "UPDATE sources SET last_fetch=?, last_error=?, item_count=? WHERE id=?",
        (utcnow(), None if ok else (err or "unknown error")[:500], count, source_id),
    )


def query_entries(conn, filters: dict):
    """参数化筛选 + 稳定分页；q 走 title/summary/tags LIKE。返回 (items, total)。"""
    where, args = [], []
    if filters.get("category"):
        where.append("category = ?"); args.append(filters["category"])
    if filters.get("type") and filters["type"] != "all":
        where.append("content_type = ?"); args.append(filters["type"])
    if filters.get("source"):
        where.append("source_id = ?"); args.append(int(filters["source"]))
    if filters.get("unread"):
        where.append("is_read = 0")
    if filters.get("starred"):
        where.append("is_starred = 1")
    if filters.get("q"):
        q = "%" + str(filters["q"]).replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        where.append("(title LIKE ? ESCAPE '\\' OR summary LIKE ? ESCAPE '\\' OR tags LIKE ? ESCAPE '\\')")
        args += [q, q, q]
    clause = (" WHERE " + " AND ".join(where)) if where else ""
    total = conn.execute("SELECT COUNT(*) FROM entries" + clause, args).fetchone()[0]
    limit = max(1, min(int(filters.get("limit") or 50), 100000))
    offset = max(0, int(filters.get("offset") or 0))
    rows = conn.execute(
        "SELECT * FROM entries" + clause +
        " ORDER BY published_at DESC, id DESC LIMIT ? OFFSET ?",
        args + [limit, offset],
    ).fetchall()
    return [row_to_dict(r) for r in rows], total


def list_sources(conn):
    return [dict(r) for r in conn.execute("SELECT * FROM sources ORDER BY id").fetchall()]


def get_source(conn, sid):
    r = conn.execute("SELECT * FROM sources WHERE id=?", (sid,)).fetchone()
    return dict(r) if r else None


def add_source(conn, title, url, category="未分类"):
    if not title or not url:
        raise ValueError("标题和 URL 不能为空")
    try:
        conn.execute(
            "INSERT INTO sources(title,url,category,enabled,created_at) VALUES(?,?,?,1,?)",
            (title, url, category or "未分类", utcnow()),
        )
    except sqlite3.IntegrityError:
        raise ValueError("该订阅地址已存在")
    return conn.execute("SELECT last_insert_rowid()").fetchone()[0]


def update_source(conn, sid, **fields):
    allowed = {"title", "url", "category", "enabled"}
    sets, args = [], []
    for k, v in fields.items():
        if k in allowed and v is not None:
            sets.append(f"{k}=?"); args.append(int(v) if k == "enabled" else v)
    if not sets:
        return 0
    cur = conn.execute(f"UPDATE sources SET {','.join(sets)} WHERE id=?", args + [sid])
    return cur.rowcount


def delete_source(conn, sid):
    conn.execute("DELETE FROM entries WHERE source_id=?", (sid,))
    conn.execute("DELETE FROM sources WHERE id=?", (sid,))


def set_entry_state(conn, ids, field, value):
    if field not in ("is_read", "is_starred"):
        raise ValueError("field 必须是 is_read 或 is_starred")
    clean = []
    for i in ids or []:
        try:
            clean.append(int(i))
        except (ValueError, TypeError):
            pass
    if not clean:
        return 0
    marks = ",".join("?" for _ in clean)
    cur = conn.execute(
        f"UPDATE entries SET {field}=? WHERE id IN ({marks})", [1 if value else 0] + clean)
    return cur.rowcount


def get_meta(conn, key):
    r = conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return r[0] if r else None


def set_meta(conn, key, value):
    conn.execute("INSERT INTO meta(key,value) VALUES(?,?) "
                 "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))


def get_stats(conn):
    total = conn.execute("SELECT COUNT(*) FROM entries").fetchone()[0]
    unread = conn.execute("SELECT COUNT(*) FROM entries WHERE is_read=0").fetchone()[0]
    starred = conn.execute("SELECT COUNT(*) FROM entries WHERE is_starred=1").fetchone()[0]
    by_type = {r[0]: r[1] for r in conn.execute(
        "SELECT content_type, COUNT(*) FROM entries GROUP BY content_type")}
    by_category = {r[0]: r[1] for r in conn.execute(
        "SELECT category, COUNT(*) FROM entries GROUP BY category")}
    by_source = {r[0]: r[1] for r in conn.execute(
        "SELECT source_id, COUNT(*) FROM entries GROUP BY source_id")}
    sources = list_sources(conn)
    for s in sources:
        s["item_count"] = by_source.get(s["id"], 0)
    return {
        "ok": True, "total": total, "unread": unread, "starred": starred,
        "by_type": by_type, "by_category": by_category,
        "sources": sources, "last_run": get_meta(conn, "last_run"),
        "sources_ok": sum(1 for s in sources if s["enabled"] and not s["last_error"]),
        "sources_fail": sum(1 for s in sources if s["last_error"]),
    }
