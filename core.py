"""采集与归一化层：fetch_one / normalize / infer_type / fetch_all。

唯一第三方依赖 feedparser；请求用标准库 urllib，单源 10s 超时、异常隔离。
"""
import gzip
import hashlib
import html
import re
import sqlite3
import urllib.request
import zlib
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse, parse_qsl, urlencode, urlunparse

import feedparser

import db

UA = "Mozilla/5.0 (compatible; YueJuHe/1.0; +local RSS aggregator)"
ALLOWED_TAGS = {"p", "a", "img", "br", "ul", "ol", "li", "blockquote",
                "strong", "em", "code", "pre", "h3", "h4", "figure"}
VOID_TAGS = {"img", "br"}
SAFE_SCHEMES = ("http://", "https://", "/", "./", "../", "#")


def utcnow():
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def canonical_url(url: str) -> str:
    url = (url or "").strip()
    try:
        p = urlparse(url)
        query = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True)
                 if not k.lower().startswith("utm_") and k.lower() not in ("spm", "from", "ref", "share_token")]
        path = p.path.rstrip("/") or "/"
        return urlunparse((p.scheme.lower(), p.netloc.lower(), path, "", urlencode(query), ""))
    except Exception:
        return url.split("#")[0].rstrip("/")


def dedupe_key(entry: dict) -> str:
    seed = entry.get("guid") or canonical_url(entry.get("url") or entry.get("title") or "")
    return hashlib.sha1(seed.encode("utf-8", "ignore")).hexdigest()


def _domain(url):
    try:
        return (urlparse(url).hostname or "").lower()
    except Exception:
        return ""


def _hit(domain, rules):
    return any(domain == d.lower() or domain.endswith("." + d.lower()) for d in rules)


def _entry_html(fe):
    parts = []
    for c in fe.get("content") or []:
        if isinstance(c, dict) and c.get("value"):
            parts.append(c["value"])
    if not parts:
        parts.append(fe.get("summary") or fe.get("description") or "")
    return "\n".join(str(p) for p in parts)


def infer_type(fe, source, cfg):
    """五类推断，命中即停（DESIGN-MVP.md §8.3）。"""
    for enc in fe.get("enclosures") or []:
        t = (enc.get("type") or "").lower()
        if t.startswith("video/"):
            return "video"
        if t.startswith("audio/"):
            return "audio"
    doms = [_domain(source.get("url") or ""), _domain(fe.get("link") or "")]
    hit = lambda rules: any(_hit(d, rules) for d in doms if d)
    if hit(cfg.get("video_domains", [])):
        return "video"
    # 正文含多图的长文（典型如微信公众号文章）仍是文章，不落入图片视图
    if hit(cfg.get("article_domains", [])):
        return "article"
    body = _entry_html(fe)
    imgs = re.findall(r"<img\b", body, re.I)
    if fe.get("media_thumbnail") or fe.get("media_content") or len(imgs) >= 2:
        return "picture"
    if hit(cfg.get("social_domains", [])):
        return "social"
    return "article"


def extract_media(fe):
    """返回 (cover_url, media_urls, duration)。不下载任何媒体文件。"""
    urls, cover = [], None
    for t in fe.get("media_thumbnail") or []:
        u = t.get("url") if isinstance(t, dict) else None
        if u:
            urls.append(u)
    if not cover and urls:
        cover = urls[0]
    for enc in fe.get("enclosures") or []:
        u, t = enc.get("href") or enc.get("url"), (enc.get("type") or "").lower()
        if not u:
            continue
        if t.startswith("image/") or u.lower().split("?")[0].endswith((".jpg", ".jpeg", ".png", ".webp", ".gif")):
            urls.append(u)
            cover = cover or u
        elif t.startswith(("audio/", "video/")):
            urls.append(u)
    for u in re.findall(r'<img[^>]+src=["\']([^"\']+)["\']', _entry_html(fe), re.I):
        if u not in urls:
            urls.append(u)
        cover = cover or u
    for c in fe.get("media_content") or []:
        u = c.get("url") if isinstance(c, dict) else None
        if u and u not in urls:
            urls.append(u)
    duration = fe.get("itunes_duration") or None
    return cover, urls[:12], str(duration) if duration else None


class _Sanitizer(HTMLParser):
    """白名单标签净化：剥离 script/style/iframe 内容与所有非白名单属性。"""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "iframe", "object", "embed"):
            self.skip += 1
            return
        if self.skip or tag not in ALLOWED_TAGS:
            return
        keep = []
        for k, v in attrs:
            k = k.lower()
            if k.startswith("on") or k in ("style", "srcset", "formaction"):
                continue
            v = (v or "").strip()
            if k in ("href", "src"):
                if not any(v.lower().startswith(s) for s in SAFE_SCHEMES):
                    continue
                if tag == "img" and k == "src":
                    keep.append('src="%s"' % html.escape(v, quote=True))
                    keep.append('referrerpolicy="no-referrer"')
                    keep.append('loading="lazy"')
                elif tag == "a" and k == "href":
                    keep.append('href="%s"' % html.escape(v, quote=True))
                    keep.append('target="_blank"')
                    keep.append('rel="noopener noreferrer"')
            elif k == "alt" and tag == "img":
                keep.append('alt="%s"' % html.escape(v[:200], quote=True))
        self.out.append("<" + tag + (" " + " ".join(keep) if keep else "") + ">")

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag in VOID_TAGS and not self.skip and tag in ALLOWED_TAGS and self.out:
            pass

    def handle_endtag(self, tag):
        if tag in ("script", "style", "iframe", "object", "embed"):
            self.skip = max(0, self.skip - 1)
            return
        if not self.skip and tag in ALLOWED_TAGS and tag not in VOID_TAGS:
            self.out.append("</" + tag + ">")

    def handle_data(self, data):
        if not self.skip:
            self.out.append(html.escape(data, quote=False))

    def result(self):
        return "".join(self.out).strip()


def sanitize_html(raw):
    try:
        s = _Sanitizer()
        s.feed(raw or "")
        return s.result()[:20000]
    except Exception:
        return ""


def plain_text(raw, limit=300):
    txt = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", " ", raw or "", flags=re.I | re.S)
    txt = re.sub(r"<[^>]+>", " ", txt)
    txt = re.sub(r"\s+", " ", html.unescape(txt)).strip()
    return txt[:limit]


def _kw_hit(low, kw):
    """关键词命中：短 ASCII 词（AI/CI/API/App 等）按词边界匹配，避免把 said/official 里的 ai 当成 AI。"""
    k = str(kw).strip().lower()
    if not k:
        return False
    if k.isascii() and len(k) <= 6 and re.fullmatch(r"[a-z0-9 .+_-]+", k):
        # 后边界只挡字母：Qwen4 / AI4 / GPT-5 这类"品牌名+版本号"应命中，
        # 但 said / official 里的 ai 仍被前边界与字母后边界挡住
        return re.search(r"(?<![a-z0-9])" + re.escape(k) + r"(?![a-z])", low) is not None
    return k in low


def match_tags(text, rules):
    low = (text or "").lower()
    return [name for name, kws in (rules or {}).items()
            if any(_kw_hit(low, k) for k in kws)][:6]


def infer_category(text, cfg):
    """按 config.category_rules 的顺序命中常见主题分类，命中即停；未命中返回 None（回退源分类）。"""
    low = (text or "").lower()
    for name, kws in (cfg.get("category_rules") or {}).items():
        if any(_kw_hit(low, k) for k in kws):
            return name
    return None


def _published(fe):
    st = fe.get("published_parsed") or fe.get("updated_parsed")
    if st:
        try:
            return datetime(*st[:6], tzinfo=timezone.utc)
        except Exception:
            pass
    return datetime.now(timezone.utc)


def normalize(fe, source, cfg):
    body = _entry_html(fe)
    url = fe.get("link") or fe.get("id") or ""
    published = _published(fe)
    cover, media_urls, duration = extract_media(fe)
    title = plain_text(fe.get("title") or "", 250) or "(无标题)"
    summary = plain_text(fe.get("summary") or fe.get("description") or body, 300)
    ctype = infer_type(fe, source, cfg)
    entry = {
        "source_id": source["id"],
        "dedupe_key": dedupe_key({"guid": fe.get("id") or fe.get("guid"), "url": url, "title": title}),
        "title": title,
        "url": canonical_url(url) or url,
        "author": plain_text(fe.get("author") or "", 100) or None,
        "published_at": published.isoformat(timespec="seconds").replace("+00:00", "Z"),
        "content_type": ctype,
        "category": infer_category(title, cfg) or (source.get("category") or "未分类"),
        "tags": match_tags(title + " " + summary, cfg.get("tag_rules", {})),
        "summary": summary,
        "content_html": sanitize_html(body),
        "cover_url": cover,
        "media_urls": media_urls,
        "duration": duration,
        "created_at": utcnow(),
    }
    return entry, published


def _http_get(url, cfg):
    """发起请求并解压；部分站点（如 EdgeOne 后的 AIHOT）只发压缩内容，无 Accept-Encoding 会 406。"""
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "application/rss+xml, application/atom+xml, application/feed+json, application/json, application/xml, text/xml, */*",
        "Accept-Encoding": "gzip, deflate",
    })
    with urllib.request.urlopen(req, timeout=cfg.get("fetch_timeout_sec", 10)) as resp:
        raw = resp.read(3 * 1024 * 1024)
        enc = (resp.headers.get("Content-Encoding") or "").lower()
        if enc == "gzip":
            raw = gzip.decompress(raw)
        elif enc == "deflate":
            try:
                raw = zlib.decompress(raw)
            except zlib.error:
                raw = zlib.decompress(raw, -zlib.MAX_WBITS)
        return raw, (resp.headers.get("Content-Type") or "").lower(), resp.geturl()


def _image_page_rule(source, cfg):
    """按源域名取「文章页补图」规则；未配置返回 None。"""
    dom = _domain(source.get("url") or "")
    for key, rule in (cfg.get("image_page_rules") or {}).items():
        if _hit(dom, [key]):
            return rule
    return None


def enrich_images_from_page(url, rule, cfg):
    """RSS 不带图的图片站（如书法网）：抓条目链接页，提取作品图绝对地址。

    只取命中 include 子串且为常见图片后缀的地址，过滤站点 UI 图；不下载媒体文件。
    异常一律吞掉返回空列表，避免拖垮整轮拉取。
    """
    try:
        raw, _, final = _http_get(url, cfg)
        text = None
        for enc in ("utf-8", "gb18030"):
            try:
                text = raw.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        if text is None:
            text = raw.decode("utf-8", "ignore")
        include = [s.lower() for s in (rule.get("include") or [])]
        maxn = int(rule.get("max", 6))
        out = []
        for src in re.findall(r'<img\b[^>]*?src=["\']([^"\']+)["\']', text, re.I):
            u = urljoin(final, src.strip())
            low = u.lower()
            if include and not any(k in low for k in include):
                continue
            if low.split("?")[0].endswith((".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif")) and u not in out:
                out.append(u)
            if len(out) >= maxn:
                break
        return out
    except Exception:
        return []


_FEED_HINT = re.compile(r"(?:^|[/._-])(?:rss|feed|atom)(?:[/._-]|\.xml|$)", re.I)
_COMMON_FEED_PATHS = ("/rss", "/rss.xml", "/feed", "/feed.xml", "/atom.xml", "/index.xml")


def _same_site(u, base):
    try:
        a = (urlparse(u).netloc or "").lower().removeprefix("www.")
        b = (urlparse(base).netloc or "").lower().removeprefix("www.")
        return bool(a) and a == b
    except Exception:
        return False


def discover_feed_candidates(raw, base_url):
    """自动发现 feed 候选（按优先级，最多 6 个，由 fetch_one 逐个实际验证）：
    1) <link rel="alternate" type="application/rss+xml|atom+xml|json">
    2) 页面链接中含 rss/feed/atom 的同域地址（如 HelloGitHub 页脚的 /rss）
    3) 常见 feed 路径兜底
    """
    text = raw.decode("utf-8", "ignore")
    out = []

    def add(u):
        try:
            full = urljoin(base_url, u.split("#")[0].strip())
            if _same_site(full, base_url) and full not in out and len(out) < 6:
                out.append(full)
        except Exception:
            pass

    for tag in re.findall(r"<link\b[^>]*>", text, re.I):
        if not re.search(r"rel\s*=\s*[\"']?alternate", tag, re.I):
            continue
        tm = re.search(r"type\s*=\s*[\"']([^\"']+)[\"']", tag, re.I)
        hm = re.search(r"href\s*=\s*[\"']([^\"']+)[\"']", tag, re.I)
        if not hm or not tm:
            continue  # 无 type 的多为 hreflang 自身链接，跳过
        typ = tm.group(1).lower()
        if any(x in typ for x in ("rss", "atom", "json", "xml")) and "markdown" not in typ:
            add(hm.group(1))
    for m in re.finditer(r"""(?:href|src)\s*=\s*["']([^"']+)["']|https?://[^\s"'<>\\]+""", text, re.I):
        u = (m.group(1) or m.group(0)).rstrip("\"'>,;")
        try:
            path = urlparse(u).path or ""
        except Exception:
            continue
        if _FEED_HINT.search(path):
            add(u)
    for p in _COMMON_FEED_PATHS:
        add(p)
    return out


def fetch_one(source: dict, cfg: dict):
    """拉取单源，返回 (新增数, 错误字符串|None)。异常只写 last_error，不向外抛。"""
    sid = source["id"]
    url = source["url"]
    try:
        raw, ctype, final = _http_get(url, cfg)
        parsed = feedparser.parse(raw)
        discovered = None
        # 用户填的是网站首页（HTML）或解析不出条目时，自动跟随标准 feed 声明
        if not parsed.entries:
            for alt in discover_feed_candidates(raw, final):
                if canonical_url(alt) == canonical_url(url):
                    continue
                try:
                    raw2, _, final2 = _http_get(alt, cfg)
                    p2 = feedparser.parse(raw2)
                except Exception:
                    continue  # 404 / 超时 / 非 feed 页面，换下一个候选
                if p2.entries:
                    raw, parsed, final, discovered = raw2, p2, final2, alt
                    print("[discover] %s -> %s" % (url, alt), flush=True)
                    break
        if getattr(parsed, "bozo", 0) and not parsed.entries:
            raise ValueError("feed 解析失败：%s" % str(getattr(parsed, "bozo_exception", "unknown"))[:200])
        feed = parsed.entries or []
        if not feed:
            raise ValueError("该地址没有标准 RSS/Atom/JSON Feed 条目（Content-Type: %s），请改填 feed 地址" % (ctype or "未知"))
        cutoff = datetime.now(timezone.utc) - timedelta(days=cfg.get("retention_days", 60))
        limit = cfg.get("per_source_limit", 30)
        prepared = []
        for fe in feed:
            try:
                entry, published = normalize(fe, source, cfg)
            except Exception:
                continue
            if published < cutoff:
                continue
            prepared.append((published, entry))
        prepared.sort(key=lambda x: x[0], reverse=True)
        prepared = prepared[:limit]
        # RSS 本身不带图的图片站：按域名白名单从文章页补作品图，并归入「图片」视图。
        # 已入库且带封面的条目跳过，避免每轮重复抓文章页。
        rule = _image_page_rule(source, cfg)
        if rule:
            with db.connect() as conn:
                known = {r[0] for r in conn.execute(
                    "SELECT url FROM entries WHERE source_id=? AND cover_url IS NOT NULL", (sid,))}
            for _, entry in prepared:
                if entry.get("cover_url") or entry["url"] in known:
                    continue
                imgs = enrich_images_from_page(entry["url"], rule, cfg)
                if imgs:
                    entry["cover_url"] = imgs[0]
                    entry["media_urls"] = imgs
                    entry["content_type"] = "picture"
        added = 0
        with db.connect() as conn:
            for _, entry in prepared:
                if db.upsert_entry(conn, entry):
                    added += 1
            count = conn.execute("SELECT COUNT(*) FROM entries WHERE source_id=?", (sid,)).fetchone()[0]
            db.update_source_health(conn, sid, True, None, count)
            if discovered:
                try:
                    conn.execute("UPDATE sources SET url=? WHERE id=?", (discovered, sid))
                except sqlite3.IntegrityError:
                    pass  # 已有同源占用该地址，不影响本轮拉取
        return added, None
    except Exception as e:
        err = "%s: %s" % (type(e).__name__, str(e)[:400])
        try:
            with db.connect() as conn:
                count = conn.execute("SELECT COUNT(*) FROM entries WHERE source_id=?", (sid,)).fetchone()[0]
                db.update_source_health(conn, sid, False, err, count)
        except Exception:
            pass
        return 0, err


def fetch_all(cfg, source_ids=None):
    """并发送源，返回本轮汇总；与手动 /api/fetch 共用同一入口。"""
    with db.connect() as conn:
        sources = [s for s in db.list_sources(conn) if s["enabled"]]
    if source_ids:
        ids = {int(i) for i in source_ids}
        sources = [s for s in sources if s["id"] in ids]
    total_new, failed = 0, []
    with ThreadPoolExecutor(max_workers=cfg.get("max_workers", 6)) as ex:
        futures = {ex.submit(fetch_one, s, cfg): s for s in sources}
        for fut in as_completed(futures):
            s = futures[fut]
            try:
                n, err = fut.result()
                total_new += n
                if err:
                    failed.append("%s：%s" % (s["title"], err))
            except Exception as e:
                failed.append("%s：%s" % (s["title"], e))
    with db.connect() as conn:
        for s in sources:
            c = conn.execute("SELECT COUNT(*) FROM entries WHERE source_id=?", (s["id"],)).fetchone()[0]
            conn.execute("UPDATE sources SET item_count=? WHERE id=?", (c, s["id"]))
        db.set_meta(conn, "last_run", db.utcnow())
    return {"ok": True, "new": total_new, "failed": failed}


def recategorize_entries(cfg):
    """按当前规则重算存量条目的常见分类；幂等，仅 UPDATE 命中且变化的条目。"""
    changed = 0
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT e.id,e.title,e.category,s.category AS src_cat "
            "FROM entries e LEFT JOIN sources s ON s.id=e.source_id").fetchall()
        for r in rows:
            # 与 normalize 同口径：命中常见分类则用之，否则回退到源分类
            cat = infer_category(r["title"] or "", cfg) or (r["src_cat"] or "未分类")
            if cat != r["category"]:
                conn.execute("UPDATE entries SET category=? WHERE id=?", (cat, r["id"]))
                changed += 1
    return changed
