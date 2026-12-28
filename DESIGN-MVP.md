# 多源内容聚合工具 · MVP 技术设计方案

| 项目 | 内容 |
|---|---|
| 项目根目录 | `D:/folo`（已 `git init`，分支 `master`） |
| 文档版本 | v1.0 / 2026-12-28 |
| 目标 | 仿 Folo 形态，做网站 / RSS / 公众号等文字、图片、视频内容的分类聚合工具的最小可用版本 |
| 状态 | 待评审，评审通过后按第 13 节步骤实施 |

---

## 1. 背景与结论

GitHub 上的 RSSNext/Folo 是 AGPL-3.0 的 TypeScript 重型 monorepo（pnpm + Turborepo + Electron/Expo/Fastify + Drizzle/SQLite），客户端开源但账号、跨端同步、AI 能力依赖官方云服务，官方不提供自建服务端；其「万物皆可订阅」的能力主要来自 RSSHub 生态。因此本 MVP **不 fork Folo 主体**，改为三层拼装中的最小闭环：

- 源层：只接**标准 RSS/Atom/JSON Feed**（含 RSSHub 生成的 URL、公众号已转好的 RSS 地址），不自建 RSSHub，不做公众号授权。
- 聚合层：复用团队已有的「阅聚合」Python + SQLite 骨架思路，自研轻量归一化服务。
- 展示层：单页 Web，按 `content_type` 渲染不同卡片，复刻 Folo 的「多视图」体感。

一句话：**单进程、单文件前端、零 Docker、零 AI、零公众号授权**，先把「多源 → 归一化 → 分类视图」链路跑通。

---

## 2. 范围与验收标准

### 2.1 做 ✅

- ≤20 个标准 feed 源的订阅、启停、增删；支持 OPML 导出（导入可后置）。
- 定时拉取：启动 6 秒首跑，之后每 30 分钟一轮；单源 30 条上限、60 天时效窗口（沿用「阅聚合」既有口径）。
- 统一 Entry 表与稳定去重；`article / social / picture / video / audio` 五类 `content_type` 规则化推断。
- 分类/类型/关键词筛选、全文搜索（标题+摘要）、已读、收藏，均为本地状态。
- 源健康统计（`last_fetch / last_error / item_count`）、手动触发拉取、OPML 导出。

### 2.2 不做 ❌（明确排除，避免范围蔓延）

Docker / RSSHub 自建 / 公众号扫码授权（we-mp-rss 等）、AI 摘要与翻译、正文全文抓取与离线存档、媒体文件下载、多用户与登录、云端同步、Electron/移动客户端、WebSub 被动推送（现有 14 个源均无 hub 声明，必须定时拉取）。

### 2.3 验收线

1. 启动后 6 秒首跑产出数据，页面可见时间线。
2. 连续两轮拉取新增数为 0 且库内无重复条目。
3. 人为配置一个失效源，其余源正常入库，失效源写入 `last_error` 而非中断整体流程。
4. 单页可完成「筛选 → 阅读 → 收藏」闭环。
5. `content_type` 分布覆盖 ≥3 类；`/api/stats` 与库内直查结果一致。

---

## 3. 架构与数据流

```mermaid
flowchart TD
    A[定时调度线程<br/>30min / 单源30条] --> B[feedparser 拉取<br/>10s 超时 · 失败隔离]
    B --> C[归一化 + 去重<br/>content_type 推断 · dedupe_key]
    C --> D[(SQLite WAL<br/>sources / entries / meta)]
    D --> E[HTTP API<br/>ThreadingHTTPServer]
    E --> F[index.html 单页<br/>时间线 · 筛选 · 已读收藏]
    G[POST /api/fetch 手动触发] --> B
    H[POST /api/sources 源管理] --> D
```

单进程内三条执行流：主线程跑 HTTP 服务；后台 daemon 线程跑调度；`ThreadPoolExecutor(max_workers=6)` 并发送源请求。SQLite 连接**不跨线程共享**，每线程自行开连接，写操作用短事务 + WAL。

---

## 4. 技术选型

| 项 | 选择 | 说明 |
|---|---|---|
| 运行时 | Python 3.10+ | Windows 直接跑，无虚拟环境强制要求（建议 venv） |
| 第三方依赖 | `feedparser==6.0.*` | 唯一第三方依赖；`requirements.txt` 只此一行 |
| HTTP | 标准库 `http.server.ThreadingHTTPServer` | 端口 `8765`，绑定 `127.0.0.1` |
| 存储 | `sqlite3`，`PRAGMA journal_mode=WAL` | 单文件 `data/folo.db` |
| 调度 | `threading.Thread(daemon=True)` + `concurrent.futures` | 首次延时 6 秒，周期 1800 秒 |
| 前端 | 单个 `index.html`（原生 HTML/CSS/JS） | 无构建、无 npm、无 CDN 依赖 |
| 配置 | `config.json` | 运行参数、初始源、标签规则 |
| 部署（后续） | WorkBuddy sites 单端口服务 | MVP 阶段仅本地 |

---

## 5. 目录结构

```
D:/folo/
├── app.py            # HTTP 路由、静态文件、调度线程启动入口
├── core.py           # fetch_one / normalize / infer_type / fetch_all
├── db.py             # 建表、索引、连接与 CRUD
├── config.json       # 运行参数、初始订阅源、标签规则
├── index.html        # 单页 UI（原生 JS，全部走 fetch API）
├── requirements.txt  # feedparser==6.0.*
├── .gitignore        # data/、__pycache__/、venv/、.workbuddy/memory/
├── README.md         # 启动方式、API 速查
├── DESIGN-MVP.md     # 本文档
└── data/
    └── folo.db       # 运行时生成，不入库
```

---

## 6. 数据库设计

```sql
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
  published_at TEXT    NOT NULL,           -- UTC ISO8601
  content_type TEXT    NOT NULL DEFAULT 'article',
  category     TEXT    NOT NULL DEFAULT '未分类',
  tags         TEXT    NOT NULL DEFAULT '[]',  -- JSON array text
  summary      TEXT,
  content_html TEXT,
  cover_url    TEXT,
  media_urls   TEXT    NOT NULL DEFAULT '[]',  -- JSON array text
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
```

`meta.last_run` 记录最近一轮完成时间（UTC ISO8601），供 `/api/health` 与 `/api/stats` 读取。

---

## 7. 核心模块与函数签名

`db.py`
```python
connect() -> sqlite3.Connection          # 每线程独立连接，row_factory=sqlite3.Row
init_db() -> None                        # 建表 + 索引 + WAL
upsert_entry(conn, entry: dict) -> bool  # INSERT OR IGNORE，返回是否新增
update_source_health(conn, source_id, ok: bool, err: str|None, count: int) -> None
query_entries(conn, filters: dict) -> list[dict]
```

`core.py`
```python
canonical_url(url: str) -> str                     # 去 utm_* / fragment / 尾斜杠
dedupe_key(entry: dict) -> str                     # sha1(guid or canonical_url)
infer_type(feed_entry: dict, source: dict) -> str  # 五类规则
extract_media(feed_entry: dict) -> (cover, media_urls, duration)
match_tags(text: str, rules: dict) -> list[str]
normalize(feed_entry: dict, source: dict) -> dict  # 产出 entries 行字典
fetch_one(source: dict) -> tuple[int, str|None]    # 返回 (新增数, 错误)
fetch_all(source_ids: list[int]|None = None) -> dict  # 并发送源，返回本轮汇总
```

`app.py`
```python
class Handler(BaseHTTPRequestHandler)  # do_GET / do_POST 路由分发
def start_scheduler(interval_sec: int) -> None
def main() -> None                     # init_db → start_scheduler → serve_forever
```

---

## 8. 归一化规则（实现约定）

1. **去重**：`dedupe_key = sha1(guid)`，无 guid 时 `sha1(canonical_url)`；`INSERT OR IGNORE` 依赖唯一约束，不用先查后插。
2. **时间**：优先 `published_parsed`，退 `updated_parsed`，再退当前 UTC；统一转 UTC ISO8601 字符串入库，前端按本地时区显示。
3. **content_type 推断顺序**（命中即停）：
   - `enclosures[].type` 以 `video/` 开头 → `video`；`audio/` 开头 → `audio`。
   - 源域名命中视频站白名单（bilibili / youtube / 抖音等）→ `video`。
   - 有 `media_thumbnail` 或正文 `<img>` ≥2 → `picture`。
   - 源域名命中社交站白名单（weibo / x / 小红书 / 知乎等）→ `social`。
   - 其余 → `article`。
4. **封面与媒体**：取 `media_thumbnail` → `enclosures` 中 image → 正文首图；`media_urls` 存 JSON 数组字符串；视频/音频只存链接与缩略图，**不下载文件**。
5. **摘要与净化**：`summary` 取 feed 的 `summary`/`description` 纯文本前 300 字；`content_html` 只保留白名单标签（`p, a, img, br, ul, ol, li, blockquote, strong, em, code, pre`），剥离 `script` 与所有 `on*` 属性，防 XSS。
6. **分类与标签**：`category` 继承 `sources.category`；`tags` 由 `config.json` 的 `tag_rules` 关键词匹配标题+摘要生成。
7. **时效与上限**：丢弃 `published_at` 早于 60 天的条目；单源单轮最多处理 30 条，按时间倒序。

---

## 9. `config.json` 示例

```json
{
  "host": "127.0.0.1",
  "port": 8765,
  "first_run_delay_sec": 6,
  "interval_sec": 1800,
  "fetch_timeout_sec": 10,
  "max_workers": 6,
  "per_source_limit": 30,
  "retention_days": 60,
  "video_domains": ["bilibili.com", "youtube.com", "douyin.com"],
  "social_domains": ["weibo.com", "xiaohongshu.com", "zhihu.com"],
  "tag_rules": {
    "教研": ["教研", "备课", "课标", "教学设计"],
    "教育信息化": ["AI", "数字化", "智慧教育"],
    "政策": ["通知", "文件", "教育部"]
  },
  "initial_sources": [
    { "title": "示例科技博客", "url": "https://example.com/feed.xml", "category": "技术" },
    { "title": "示例图片源", "url": "https://example.com/photos.xml", "category": "兴趣" }
  ]
}
```

首次启动时把 `initial_sources` 幂等写入 `sources`（按 url UNIQUE）。

---

## 10. HTTP API 契约

统一返回 `application/json; charset=utf-8`；错误返回 `{"ok": false, "error": "..."}` 与对应 HTTP 状态码。

| 方法 | 路径 | 参数 / Body | 返回 |
|---|---|---|---|
| GET | `/` `/index.html` | — | 静态页面 |
| GET | `/api/entries` | `category, type, source, q, unread, starred, limit=50, offset=0` | `{"ok":true,"items":[...],"total":120}` |
| GET | `/api/sources` | — | `{"ok":true,"items":[...]}` |
| GET | `/api/stats` | — | 源健康、分类分布、类型分布、总数、`last_run` |
| GET | `/api/health` | — | `{"ok":true,"last_run":"...","sources_ok":12,"sources_fail":1}` |
| GET | `/api/opml` | — | `application/xml`，OPML 2.0 |
| POST | `/api/sources` | `{action: add\|update\|delete\|toggle, id?, title?, url?, category?, enabled?}` | `{"ok":true}` |
| POST | `/api/entries/state` | `{ids:[1,2], field: "is_read"\|"is_starred", value: 0\|1}` | `{"ok":true,"updated":2}` |
| POST | `/api/fetch` | `{source_id?: 3}` | `{"ok":true,"new":7,"failed":["..."]}` |

`/api/entries` 的 `q` 走 `title LIKE` + `summary LIKE`（`LIKE` 参数化，防注入）；`type` 对应 `content_type`；分页按 `published_at DESC, id DESC` 稳定排序。

---

## 11. 前端设计（`index.html`）

- **三区布局**：左侧源/分类导航（带未读数角标）、中间时间线卡片列表、右侧详情抽屉（摘要 + 「打开原文」）。
- **顶部工具条**：关键词搜索、`content_type` 切换、未读/收藏过滤、手动刷新按钮（调 `POST /api/fetch`）、源管理入口。
- **卡片模板按 `content_type` 切换**：`article` 标题+摘要+来源时间；`picture` 封面网格；`video` 封面+角标（点击跳原站，**不内嵌播放器**，规避防盗链）；`audio` 简易播放条（仅当 enclosure 为直链）；`social` 短文本卡片。
- 图片一律 `referrerpolicy="no-referrer"` + `loading="lazy"`，外链 `rel="noopener noreferrer"`。
- 状态操作（已读/收藏）乐观更新后 `POST /api/entries/state`，失败回滚并提示。

---

## 12. 调度、并发与容错

- 启动流程：`init_db()` → 幂等写入初始源 → 启动 daemon 调度线程（首跑延时 6 秒，之后每 `interval_sec`）→ `serve_forever()`。
- `fetch_all` 用 `ThreadPoolExecutor` 并发各源，单源 `fetch_timeout_sec=10`，异常捕获后写 `sources.last_error`，不影响其他源。
- 一轮结束更新 `sources.last_fetch / item_count` 与 `meta.last_run`；`/api/fetch` 手动触发与定时任务共用同一入口，用一把 `threading.Lock` 防止并发重复拉取。
- SQLite 连接按线程创建，WAL 模式 + 短事务；不做跨线程 connection 共享。
- MVP 仅绑定 `127.0.0.1`；对外发布时改 `0.0.0.0` 并增加访问凭证（沿用既有 `?sharecode=` 网关模式），不在 MVP 范围内。

---

## 13. 实施步骤与验收 Checklist

| # | 内容 | 验收点 |
|---|---|---|
| 1 | `db.py` 建表 + `config.json` + `.gitignore` + `requirements.txt` | 表/索引正确，`data/` 未被 git 跟踪 |
| 2 | `core.py` 对接 3 个不同类源 | `dedupe_key` 稳定，坏源写入 `last_error` 而非中断 |
| 3 | `app.py` 路由 + 调度线程 | 6 秒首跑、30 分钟轮次、`/api/health` 正常 |
| 4 | `index.html` 单页 | 筛选 / 已读 / 收藏闭环可用 |
| 5 | 源管理 + OPML 导出 + `/api/stats` | 新增源后下一轮出现数据，统计与库内一致 |
| 6 | README + 首次 `git commit`（master） | 工作区干净、他人可复现启动 |

**上线前数据校验**
```sql
SELECT content_type, COUNT(*) FROM entries GROUP BY content_type;
SELECT s.title, s.last_fetch, s.last_error, COUNT(e.id)
FROM sources s LEFT JOIN entries e ON e.source_id = s.id GROUP BY s.id;
SELECT dedupe_key, COUNT(*) FROM entries GROUP BY dedupe_key HAVING COUNT(*) > 1;
SELECT COUNT(*) FROM entries WHERE published_at < datetime('now', '-60 days');
```
期望：类型分布 ≥3 类；源条目数与 `/api/stats` 一致；重复 `dedupe_key` 为 0；超 60 天条目为 0。

---

## 14. 注意事项与风险

- **公众号是后续阶段最大不确定性**：MVP 只接受「已转成 RSS 的地址」；下一阶段接 we-mp-rss / Wechat2RSS 需交出真实微信身份，建议专门小号、仅内网部署、修改默认口令；wewe-rss 已于 2026-01-19 归档。
- RSSHub 严格反爬路由随源站改版失效；图片防盗链需 `no-referrer`；仅存元数据与摘要、不下载媒体，规避版权与磁盘膨胀，源站条款与抓取频率仍需自行判断。
- 若以网络服务形式对外提供，注意上游组件（Folo / RSSHub）AGPL-3.0 的开源义务；本 MVP 未引入其代码。
- 现有 14 个订阅源均无 WebSub hub 声明，**必须**依赖定时拉取，源端协议推送不可行。
- 时间统一 UTC 入库、前端本地化显示，避免 Windows 本地时区与 feed 解析时间混用导致排序错乱。
- `content_html` 必须白名单净化；所有 SQL 使用参数化查询。

---

## 15. 后续演进（非 MVP，供评审参考）

1. 接入自建 RSSHub + we-mp-rss，扩展无 feed 站点与公众号。
2. 补 `trafilatura` 全文提取、AI 摘要/翻译/自动标签（OpenAI 兼容接口）。
3. OPML 导入、每日简报、对外 RSS 输出、云端镜像回灌（复用已有 `rss_engine.py sync` 口径）。
4. 前端换 Vue3/React；或把自建 feed 的 OPML 导入 Folo 客户端，作为第二前端。
