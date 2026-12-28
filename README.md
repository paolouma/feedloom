# 阅聚合 · 多源内容聚合工具（MVP）

## ✨ 项目功能

**阅聚合（Feedloom）** 是一个可自托管的轻量 RSS 多源聚合阅读器：把散落在各网站的订阅源织成一页时间线，自动归类、跨端阅读。一个 Python 标准库服务 + 一个单页前端，`python app.py` 即可启动，电脑与手机连同一 WiFi 访问同一套服务、同一份数据。

| 模块 | 能做什么 |
|---|---|
| 📡 多源订阅 | 支持 RSS / Atom / JSON Feed；源的添加、停用、删除与健康状态；给网站首页时自动发现 feed 候选并写回；OPML 导出 |
| 🗂 自动分类 | 14 组有序关键词规则按标题词边界命中即停，未命中回退源分类；侧栏按真实条目分类聚合并显示未读数；`POST /api/recategorize` 幂等重算 |
| 🃏 五类视图 | 文章 / 图片 / 视频 / 音频 / 社交五类内容推断与卡片模板，按顶部标签切换视图（当前真实源有文章、图片两类数据，其余模板就绪待接入对应 RSS） |
| 📖 阅读流转 | 打开详情自动标已读，刷新后归入「已读」视图，默认聚合页只显示未读；支持收藏、标题/摘要搜索、只看未读、只看收藏 |
| 🖥📱 响应式三端 | PC 三栏（导航 / 时间线 / 详情）、平板详情右侧浮层抽屉、手机单栏 + 底部 5 项导航；宽屏列表自适应铺满，右侧详情按视口加宽 |
| 🔄 自动同步 | 启动 6 秒首跑、每 30 分钟定时拉取、顶部「↻ 刷新」手动触发；前端每 60 秒静默同步，两端已读/收藏/源管理实时共享；滚动到底自动续载 |
| 🧹 去重与存储 | SQLite WAL 单文件、`dedupe_key` 去重、`retention_days=365` 时效清理、多线程并发拉取 |
| 🔒 安全与合规 | HTML 白名单净化、SQL 参数化查询、可选 `share_code` 访问网关、图片 `no-referrer` 防盗链；仅存元数据与摘要，不下载媒体文件 |

> 💡 一句话：不是又一个依赖账号与云服务的阅读器客户端，而是**一条命令起服务、数据留在本地、电脑手机同读一份**的聚合工具。

> 结论先行：按 `DESIGN-MVP.md` 落地的可运行程序已完工。`python app.py` 启动后，**电脑浏览器**打开 `http://127.0.0.1:8765/`，**手机**（同一 WiFi）打开启动时打印的局域网地址（本次为 `http://172.16.61.81:8765/`）。两端访问同一套服务、同一份数据，页面由响应式 CSS 自动切换三栏 / 单栏布局。
> <img width="1207" height="872" alt="1" src="https://github.com/user-attachments/assets/30716e13-bcc2-468c-b7b0-e02deede0567" />


## 一、快速启动

```bash
# 1. 安装唯一依赖（已安装可跳过）
python -m pip install -r requirements.txt

# 2. 启动（Windows / macOS / Linux 均可）
python app.py
```

> 🖱 **桌面快捷方式（Windows）**：双击桌面上的 `阅聚合.cmd` 即可。`launcher.py --serve` 先探测服务——已在运行就直接打开页面，未运行则拉起服务并自动打开浏览器；控制台窗口显示启动信息与手机访问地址，**关闭窗口即停止服务**。`python launcher.py --check` 只探测状态、不打开浏览器。快捷方式丢失时可新建一个 `.cmd`，内容如下（Python 不在 PATH 时把 `python` 换成解释器完整路径）：
>
> ```cmd
> @echo off
> chcp 65001 >nul
> cd /d D:\folo
> python launcher.py --serve
> ```
<img width="1210" height="869" alt="2" src="https://github.com/user-attachments/assets/42a99b49-aa7c-4b8f-b989-0af7ac11a97d" />

| 端 | 地址 | 说明 |
|---|---|---|
| 💻 电脑 | `http://127.0.0.1:8765/` | PC 三栏：左导航 / 中时间线 / 右详情 |
| 📱 手机 | `http://<电脑局域网IP>:8765/` | 单栏 + 底部 5 项导航 + 抽屉，适配刘海安全区 |
| 📲 平板 | 同上 | 861–1120px 详情变右侧浮层抽屉 |

> 🖥 **宽屏布局**：`>1120px` 三栏为 `238px / 1fr / clamp(390px,26vw,560px)`——右侧详情随视口按 26vw 增宽（下限 390px、上限 560px）；中间卡片区去掉原 `780px` 固定上限，改为 `max-width:1800px` 自适应铺满。1920px 视口下无论是否打开详情都不再有两侧留白（原为每侧约 234px）。
>
> **列表完整性**：`.app` 固定单行（`grid-template-rows:minmax(0,1fr)` + `grid-auto-rows:0`）、`no-detail` 时强制隐藏详情面板，杜绝第三项换行把主区高度砍半（该情况曾导致首屏只剩 2~3 张卡片、详情面板跑到左下角）；默认一次渲染 100 条并支持**滚动到底自动续载**，切换分类/类型/视图/搜索/未读开关时**自动回到列表顶部**，不再沿用旧滚动位置；`/api/health` 返回 `page_ver`，已打开的旧标签页检测到页面更新后自动刷新。

启动后 **6 秒自动首跑**，之后每 30 分钟一轮；页面顶部「↻ 刷新」可手动立即拉取。电脑与手机的状态（已读 / 收藏 / 源管理）实时共享，前端另每 60 秒静默同步一次。

> 📌 手机访问要点：手机与电脑必须连同一 WiFi；Windows 首次启动如弹「允许访问网络」请选**允许**；若局域网 IP 变化，以启动时打印的地址为准。
<img width="1200" height="867" alt="3" src="https://github.com/user-attachments/assets/c7b1e41b-5e3d-4e6a-84a8-694598b11074" />

## 二、目录结构

```
D:/folo/
├── app.py            # HTTP 路由、静态页面、调度线程入口
├── core.py           # fetch_one / normalize / infer_type / fetch_all + feed 候选自动发现 / 压缩解压
├── db.py             # 建表、索引、连接与 CRUD（SQLite WAL）
├── config.json       # 运行参数、初始订阅源、标签规则、访问口令
├── index.html        # 单页 UI（原生 HTML/CSS/JS，无构建、无 CDN）
├── prototype.html    # 原始前端模型图/交互原型（虚拟数据，保留参考）
├── DESIGN-MVP.md     # 技术设计方案 v1.0
├── requirements.txt  # feedparser==6.0.*
├── .gitignore
└── data/folo.db      # 运行时生成，不入库
```

## 三、配置说明（`config.json`）

| 键 | 默认 | 作用 |
|---|---|---|
| `host` / `port` | `0.0.0.0` / `8765` | 绑定地址；改回 `127.0.0.1` 则仅本机可访问 |
| `share_code` | `""` | 访问口令，非空时需在地址后加 `?sharecode=口令`（Cookie 记住 30 天） |
| `first_run_delay_sec` / `interval_sec` | `6` / `3600` | 首跑延时 / 轮询周期（`3600` 为 402 源规模下调高后的值） |
| `fetch_timeout_sec` / `max_workers` | `10` / `6` | 单源超时 / 并发源数 |
| `per_source_limit` / `retention_days` | `30` / `365` | 单源单轮上限 / 时效窗口；`365` 为兼容月刊、归档型 feed（如 HelloGitHub 月刊 12 期） |
| `video_domains` / `social_domains` | — | 视频 / 社交站域名白名单（`content_type` 推断用） |
| `article_domains` | 微信相关 2 个 | 正文多图仍判「文章」的域名，避免公众号长文误落图片视图 |
| `image_page_rules` | `www.yac8.com` | RSS 不带图的图片站：域名 → `{include, max}`，抓条目文章页补作品图（见第十二章） |
| `tag_rules` | 教研/教育信息化/政策等 | 关键词 → 标签，匹配标题+摘要 |
| `category_rules` | 14 组常见分类 | 有序关键词规则 → 主题分类，按**标题**匹配、命中即停；未命中回退源分类 |
| `initial_sources` | 2 个 | 首次启动幂等写入（按 URL 去重） |

初始源仅 2 个真实公开 feed：**IT之家**、**少数派**。演示源与内置示例 feed 已按用户要求彻底清除，配置与代码中均不再生成演示数据。

## 四、HTTP API 速查

| 方法 | 路径 | 参数 / Body | 返回 |
|---|---|---|---|
| GET | `/` `/index.html` | — | 单页 UI |
| GET | `/api/entries` | `category,type,source,q,unread,starred,limit=50,offset=0` | `{ok,items,total}` |
| GET | `/api/sources` | — | `{ok,items}` |
| GET | `/api/stats` | — | 总数/未读/收藏/类型与分类分布/源健康/`last_run`/`categories`（常见分类规则组列表） |
| GET | `/api/health` | — | `{ok,last_run,sources_ok,sources_fail,page_ver}`；`page_ver` 为 index.html 修改时间戳，供旧页面自动刷新 |
| GET | `/api/opml` | — | `application/xml`，OPML 2.0 |
| POST | `/api/sources` | `{action:add\|update\|delete\|toggle,id?,title?,url?,category?,enabled?}` | `{ok}` |
| POST | `/api/entries/state` | `{ids:[...],field:is_read\|is_starred,value:0\|1}` | `{ok,updated}` |
| POST | `/api/fetch` | `{source_id?}` | `{ok,new,failed}` |
| POST | `/api/recategorize` | — | `{ok,updated}`，按当前规则重算存量条目分类 |

## 五、自动分类与已读视图

**常见分类（`config.category_rules`，14 组，按标题关键词、顺序优先、命中即停）**：教育教研、政策与法规、汽车与出行、能源与交通、人工智能、数码与硬件、产业与制造、开发与开源、网络与安全、科学前沿、游戏与影视、财经与商业、企业与职场、效率与生活。未命中时回退到订阅源自身的分类。

- 侧栏「分类」按**条目自身 category** 聚合（即自动归类结果），并按「未读数 → 条目数」把常见内容排在前面；徽标口径随当前视图的已读/未读开关同步。添加订阅源时的分类下拉也由 `/api/stats` 的 `categories` 动态生成，此处分类只作未命中规则时的兜底。
- 新条目在归一化时自动归类；改动规则后重启服务会自动重算存量条目，也可调 `POST /api/recategorize` 手动重算（幂等）。
- 短英文关键词（`AI` / `CI` / `API` / `App` 等）按**词边界**匹配，避免把 `said`、`official` 里的 `ai` 误判成 AI；后边界只挡字母，故 `Qwen4` / `GPT-5` 这类「品牌名+版本号」仍能命中。
- 补充规则覆盖的常见内容：国家标准/法案/出口管制 → 政策与法规；电站、电能、铁路、高铁 → 能源与交通；产线、量产、MLCC、供应链、车间、数字孪生 → 产业与制造；竞业、仲裁、员工 → 企业与职场；华尔街 → 财经与商业；动漫 → 游戏与影视；快捷指令、提醒事项 → 效率与生活；`HelloGitHub` → 开发与开源。
- 添加订阅源时的分类下拉**默认选中「未分类」**，避免误选首个常见分类后作为兜底扩散成误判；已有源的兜底分类可用 `POST /api/sources` 的 `update` action 修正。
- 当前实测：135 条内容分布在 13 个分类（人工智能 69 / 数码与硬件 19 / 开发与开源 12 / 政策与法规 8 / 游戏与影视 7 / 效率与生活 5 / 汽车与出行 5 / 产业与制造 2 / 网络与安全 2 / 能源与交通 2 / 财经与商业 2 / 企业与职场 1 / 技术 1）；仅 1 条（无标题的 x.com 链接）走源分类兜底。数字随定时拉取变化。

**已读流转**：打开详情即静默把该条写入 `is_read=1`（服务端 SQLite 持久化），打开瞬间不重排列表以免卡片跳走；页面刷新、关闭详情或 60 秒同步后，该条自动归入「已读内容」。默认「聚合首页」**只显示未读**；左侧导航新增「已读内容」，手机底部导航第二项改为「✓ 已读」。顶部「◉ 未读」开关默认开启，可手动关闭以查看含已读的全部内容。

## 六、常见故障排查：添加了网站首页却抓不到内容

**现象**：添加 `https://aihot.news/` 后条目数为 0，源管理里健康状态显示报错。

| 原因 | 说明 |
|---|---|
| 填的是 HTML 首页，不是 feed 地址 | MVP 只接标准 RSS/Atom/JSON Feed；首页会被 feedparser 判为「非 feed」 |
| 站点要求压缩请求 | AIHOT 经 TencentEdgeOne，接口与 RSS **只发压缩内容**，缺 `Accept-Encoding: gzip` 或 `br` 直接返回 406 `compression_required` |
| 旧版错误信息构造有 bug | 解析失败时抛 `AttributeError: __getitem__`，掩盖了真实原因 |

**程序已修复（无需手工改代码）**：请求统一带 `Accept-Encoding: gzip, deflate` 并自动解压；解析不出条目时按优先级**自动发现 feed 候选并逐个实际验证**：① HTML 的 `<link rel="alternate" type="application/rss+xml|atom+xml|json">`；② 页面链接中含 `rss/feed/atom` 的同域地址；③ `/rss`、`/rss.xml`、`/feed`、`/feed.xml`、`/atom.xml`、`/index.xml` 常见路径兜底。命中有效 feed 后把该源 URL 自动写回；错误信息改为明确提示。

**同类案例 HelloGitHub**：`https://hellogithub.com/` 首页没有 `<link rel="alternate">`，只有页脚 `<a href="https://hellogithub.com/rss">`，旧版自动发现因此失效；新版通过第 ② 策略自动切到 `/rss`（RSS 2.0，129 期月刊）。该源是**月刊**，60 天时效窗口只留 2 期，故 `retention_days` 调为 `365`（其余 4 个源的 feed 全部落在 60 天内，放宽窗口对它们零影响），现可拉到 12 期。

**手工方案**：直接在源管理把地址换成 `https://aihot.news/feed.xml`（该站还有 `/feed/all.xml`、`/feed/daily.xml`、`/feed/weekly.xml`、`/feed/monthly.xml` 可选）；HelloGitHub 用 `https://hellogithub.com/rss`（`/rss.xml` 等价）。

排错顺序：① 源管理看「健康状态 / 最近拉取」→ ② 确认地址是 feed 而非首页（浏览器打开应看到 XML）→ ③ `curl --compressed <地址>` 验证是否需要压缩头 → ④ 点「↻ 刷新」立即重拉 → ⑤ 仍无内容时看 `/api/fetch` 的 `failed` 或 `last_error`。

## 七、数据校验与实测结果 ✅

> 下表为**首次验收时（含演示源）**的记录；演示数据清除后的当前状态见表格下方说明。

校验 SQL（可在 `data/folo.db` 上直查）：

```sql
SELECT content_type, COUNT(*) FROM entries GROUP BY content_type;
SELECT s.title, s.last_fetch, s.last_error, COUNT(e.id)
FROM sources s LEFT JOIN entries e ON e.source_id = s.id GROUP BY s.id;
SELECT dedupe_key, COUNT(*) FROM entries GROUP BY dedupe_key HAVING COUNT(*) > 1;
SELECT COUNT(*) FROM entries WHERE published_at < datetime('now', '-60 days');
```

| 校验项 | 期望 | 实测（2026-12-28 首跑） |
|---|---|---|
| 6 秒首跑产出时间线 | 有数据 | ✅ 50 条，`last_run` 已写入 |
| 连续两轮新增数 | 0 | ✅ 第二轮 `new=0` |
| `dedupe_key` 重复 | 0 | ✅ 0 |
| 超时效窗口条目 | 0 | ✅ 0 |
| 孤儿条目 | 0 | ✅ 0 |
| 类型分布 | ≥3 类 | ✅ **5 类**：article 34 / picture 12 / social 2 / video 1 / audio 1 |
| 失效源隔离 | 写 `last_error` 不中断 | ✅ 1 个坏源报错，其余 3 源正常入库 |
| `/api/stats` 与库内一致 | 一致 | ✅ 50 = 50；源条目数一致 |
| 正文净化 | 无 `<script>` / `on*` | ✅ 0 条残留 |
| 筛选 → 阅读 → 收藏闭环 | 可用 | ✅ `POST /api/entries/state` 实测 `updated=1`，收藏筛选返回 1 |
| 源管理增/停/删 | 可用 | ✅ add / toggle / delete 均返回 `ok` |
| OPML 导出 | OPML 2.0 | ✅ 正常返回 XML |
| 语法与引用 | 无错 | ✅ `py_compile`、`node --check`、DOM id 引用检查通过 |

**补充校验（自动分类与已读视图）**：`recategorize` 二次调用 `updated=0`（幂等）；`/api/stats` 的 `categories` 返回 14 组规则；前端侧栏按条目自身 category 聚合，实测渲染 12 个常见分类并按未读数排序，点击分类筛选、聚合首页=未读数、已读视图全部为已读，均通过；自动发现候选、词边界回归（`said`/`official` 不命中，`Qwen4` 命中）实测通过。

**当前状态**：演示源及其条目、失效示例源均已从数据库、配置与代码中删除；当前 5 个真实源（IT之家、少数派、AIhot `/feed.xml`、radarai `/feed.xml`、HelloGitHub `/rss`）、135 条内容全部来自真实 RSS 抓取，类型 article 112 / picture 23，自动归类为 13 个常见分类，未读 97 / 已读 38（数字随定时拉取变化）；5 源全部健康、异常源 0，去重、时效、孤儿、净化等校验项仍为 0 异常。

**补充校验（列表完整性）**：真实浏览器实测 `no-detail` 状态为单行 988px、详情面板 `display:none`；滚动到底后点「文章」标签，`scrollTop` 自动归 0、卡片 88 张；打开再关闭详情，网格仍为单行且详情面板不换行占位；默认上限 100 条（实测当时 98 条未读已全部渲染、无需「加载更多」），滚动自动续载逻辑就绪。

## 八、注意事项与风险

- ⚠️ **网络暴露面**：默认绑定 `0.0.0.0` 是为了手机可访问，仅限于可信局域网；如需在公网/陌生 WiFi 使用，务必在 `config.json` 设置 `share_code`，或改回 `127.0.0.1`。
- ⚠️ **公众号**：MVP 只接受已转成标准 RSS 的地址，不含扫码授权；下一阶段接 we-mp-rss / Wechat2RSS 需交出真实微信身份，建议专门小号、仅内网部署。
- ⚠️ **图片防盗链**：所有图片 `referrerpolicy="no-referrer"` + `loading="lazy"`，外链失效时自动回退到本地 SVG 占位封面；仅存元数据与摘要，**不下载媒体文件**。
- ⚠️ **抓取合规**：RSSHub 严格反爬路由随源站改版失效；源站条款与抓取频率需自行判断。本 MVP 未引入 Folo / RSSHub 代码，无 AGPL 传染风险。
- ⚠️ **时间口径**：统一 UTC 入库、前端本地化显示；Windows 本地时区与 feed 解析时间不混用。
- ⚠️ **安全**：`content_html` 经白名单净化（剥离 script / style / iframe / on* 属性），所有 SQL 参数化查询。
- 💡 与设计方案的 3 处必要偏差：为「手机也能运行」把 `host` 由 `127.0.0.1` 改 `0.0.0.0`、新增可选 `share_code` 网关（沿用既有 `?sharecode=` 模式）；为兼容月刊/归档型 feed 把 `retention_days` 由 `60` 放宽为 `365`（已验证其余源 feed 全在 60 天内，不引入旧内容）。其余（WAL、并发、去重、五类推断、OPML、调度）严格按第 6–12 节实现；曾用于首跑验收的内置示例 feed 已移除。
- 💡 **内容类型视图**：清除演示源后，真实源当前只有「文章 / 图片」两类有数据；五类卡片模板与推断规则仍在，添加 B站 / 播客 / 微博等 RSS 地址后即会自动出现视频、音频、社交视图。
- 💡 **自动发现的边界**：候选仅限同域、最多 6 个且必须实际解析出条目才采纳，不做正文抓取、不自建 RSSHub；页面无任何 feed 线索且常见路径都失效时，仍需手工找到地址或借助 RSSHub 生成的 URL。
- 💡 **自动分类的边界**：基于 `config.category_rules` 的标题关键词规则（非语义 AI 分类），按声明顺序命中即停，未命中回退到源分类；调整关键词顺序或内容后重启或调 `POST /api/recategorize` 即可重算，重算是幂等的。
- 💡 **手机返回键**：详情页打开时会向浏览器历史压入一层 `#entry-<id>` 状态，按系统返回键 / 浏览器后退会收起详情回到列表而不是退出网站；详情内「上一条 / 下一条」只替换当前历史条目，不会让后退需要连按多次；直接打开 `#entry-<id>` 链接也会自动展开，且保留一次后退回到列表。

## 九、版权与许可

完整声明见仓库根目录 [`LICENSE`](LICENSE)。要点：

- 著作权归 `Gaojie Ma` 所有，© 2026，**保留所有权利**（自定义版权声明，非标准开源许可证）。
- 允许：个人学习研究、非营利教学教研、注明出处的合理引用；禁止商业使用、公开再发布、代部署，超出范围需书面授权。
- 抓取条目的版权归原作者 / 原站点所有，本项目仅存元数据与摘要、不下载媒体；产品形态参考 Folo / RSSHub 但未使用其代码，无 AGPL 传染风险。
- 依赖 `feedparser 6.0.*`（BSD-2-Clause）、Python 标准库（PSF License），按各自原许可条款使用。
- 项目按「现状」（AS IS）提供，不附带任何明示或默示担保。
- 联系邮箱：43531009@qq.com

## 十、外网访问（内网穿透 / 快解析）

默认 `0.0.0.0:8765` 只在局域网可达。想从公网访问，需要一条把公网地址映射到本机 8765 的通道，且**必须先开启访问口令**。

**1. 开启口令**：`config.json` 的 `share_code` 由空改为随机口令（当前值见该文件）。网关覆盖 GET / POST 全部请求：无码时页面显示口令输入框、`/api/*` 返回 401；带 `?sharecode=口令` 首次访问会种 30 天 cookie。`CFG` 在启动时加载一次，**改配置后需重启服务**。`launcher.py` 会自动读取该口令，桌面快捷方式打开的页面无需手动输入。

**2. 配置映射**（以快解析 / 内网穿透为例）：

| 项 | 值 |
|---|---|
| 应用名称 | 阅聚合 |
| 内部端口 | `8765` |
| 内网地址 | `127.0.0.1`（客户端装在本机；要求局域网 IP 时填本机内网 IP） |
| 协议 | HTTP（网站类） |
| 公网访问地址 | 由平台分配，例如 `http://<域名>/` |

其他可选通道：Cloudflare Quick Tunnel（`cloudflared tunnel --url http://localhost:8765`，免账号免域名、自动 HTTPS、临时地址）、cpolar（国内线路，免费随机域名约 24 小时一变）、或自建 frp / 云主机。

**3. 访问与校验**：公网地址为 `http://<域名>/?sharecode=口令`。依次验证：本机 `/api/health` 带码返回 `ok` → 公网无码应 401、带码应 200 → 手机切 4G 打开一次。

> ⚠️ 注意：电脑开机、服务在跑、映射客户端在线，三者缺一不可；免费套餐带宽有限（图片为原站外链，不受此带宽影响）；`http` 非 `https`，若平台支持建议开启 HTTPS；快解析跳转到 `50x_.html` 通常表示源站（本机服务）无响应，先查服务是否在运行。口令随 `config.json` 存在于私有仓库，若日后公开仓库请先更换口令。

## 十一、订阅微信公众号

微信公众号**没有官方 RSS / 开放 API**，本项目也只接受标准 RSS / Atom / JSON Feed 地址，不支持直接填公众号名称或扫码授权。流程只有两步：**先用第三方通道把公众号转成 RSS 地址 → 再把该地址当普通源添加**。

### 1. 选一条取数通道（2026-12 现状）

| 通道 | 代表 | 部署 | 需交出身份 | 成本 | 适合 |
|---|---|---|---|---|---|
| ⭐ 免费公开收录 | Wechat2RSS 免费列表、Feeddd | 免 | 免 | 免费 | 先试水，目标号已收录就最省事 |
| 自建中转（活跃） | WeRSS / we-mp-rss | Docker 一键 | 公众号后台扫码或微信读书 cookie | 免费 | 想订任意号、数据自持 |
| 私有部署 | Wechat2RSS | Docker | 微信读书扫码 + 授权码 | 付费 | 全文、稳定、低时延 |
| 商业数据 API | 按次计费接口 | 需写脚本 | 免 | 按次付费 | 接自动化 / AI 工作流 |
| RSSHub 公共实例 | `/wechat/*` 路由 | 免 | 免 | 免费 | 大多已失效，不建议 |

- 公开收录只覆盖已收录的号（Wechat2RSS 列表约 395 个，以技术 / 安全 / AI / 财经为主），**只收群发消息**、只留最新 20 篇，平均时延约 6 小时；冷门号常没有。
- 自建方案需交出真实微信身份，有封号与上游接口变动风险，**建议专门小号、仅内网部署**；`wewe-rss` 已归档（2026-03）、`wechat-article-exporter` 已停维（2026-07），不建议新部署。
- RSSHub 公共实例的公众号路由实测超时 / 403，官方文档亦标注「严格反爬」。

### 2. 最快路径：用免费公开列表

1. 打开 `https://wechat2rss.xlab.app/list/all`（完整收录列表），找到目标公众号，复制其 `/feed/<id>.xml` 地址，格式如 `https://wechat2rss.xlab.app/feed/90c827b8290310a96ef80a13df9dbcc06ab69892.xml`。
2. 阅聚合右上角「源管理」→ 填「新源标题」「新源 URL」→ 分类下拉选一个**兜底分类**（公众号标题常命中不了 14 组关键词规则，不选会落「未分类」）→ 点「+ 添加订阅源」。
3. 点「刷新」立即拉取，或等 30 分钟定时轮次。命令行等价写法：

   ```
   curl -X POST 'http://127.0.0.1:8765/api/sources?sharecode=<口令>' \
     -H 'Content-Type: application/json' \
     -d '{"action":"add","title":"公众号名","url":"https://.../feed/<id>.xml","category":"效率与生活"}'
   ```

4. 校验：`/api/stats` 中该源 `last_error` 为空、`item_count` > 0；此后分类、已读、收藏、搜索与普通源完全一致。

### 3. 自建通道接入

自建服务只要产出标准 RSS，把它的 feed 地址按上一步添加即可。若服务跑在本机（如 `http://127.0.0.1:8001/feed/xxx.xml`），阅聚合服务也在本机，可直接访问，**不需要**再映射到公网；外网 / 手机用户看到的是阅聚合已入库的数据，不会直连自建服务。

### 4. 实测校验与一处适配

用项目实际链路（`_http_get` + feedparser + `normalize`）验证两个公开 feed：均返回 `application/xml`、20 条、`bozo=False`，标题分别为「思想花火」「吾爱破解论坛」；`normalize` 后 `published_at`、封面、12 个媒体链接与摘要均正常，自动分类命中「网络与安全」。

⚠️ 已适配一处坑：微信文章正文普遍含多图，旧 `infer_type` 的「≥2 张 `<img>` 即判 picture」规则会把公众号长文全判进「图片」视图。现新增 `config.article_domains`（`mp.weixin.qq.com`、`wechat2rss.xlab.app`），在图片判断之前命中即返回 `article`；实测 20 条全部为 article，封面与媒体链接仍保留。**改 core.py / config.json 后需重启服务生效。**

> 注意：微信图片有防盗链，公开收录服务自带图片反向代理（`img-proxy`），本项目不下载媒体、只存外链；源站条款、抓取合规与微信账号风险需自行判断，聚合器侧 30 分钟一轮属正常订阅频率。

### 5. 批量导入免费列表（本次实测）

- 来源 `https://wechat2rss.xlab.app/list/all`（`/list/all.html` 会 308 到此）：按 `<h2>` 分类 + `<p><a href=".../feed/<id>.xml">名称</a></p>` 提取，共 **395 个**，分组为 安全 326 / 开发 12 / 其他 8 / 用户提交 49；URL 无重复。
- 批量添加走 `POST /api/sources` 的 `add` action（源 URL 有 UNIQUE 约束，重复会返回「该订阅地址已存在」）。兜底分类用 `core.infer_category(公众号名)` 命中关键词规则，未命中按组回退：安全 → 网络与安全、开发 → 开发与开源、其他 / 用户提交 → 效率与生活。
- 实测结果：402 源（原有 7 + 新增 395）、4163 条（其中公众号 3958 条）、`article` 4134 / `picture` 29、14 组常见分类；4 个源站侧失败（2 个空 feed、2 个 404），只写 `last_error` 不中断整轮。重复 `dedupe_key`、孤儿条目、超 365 天、净化残留均为 0。
- ⚠️ **规模代价**：一次全量拉取 402 源耗时约 **6 分 30 秒**，期间服务响应变慢（health 探测可能超时），每轮下载数百 MB。故 `interval_sec` 由 1800 调为 **3600**（1 小时一轮），`max_workers` 保持 6；若只想看部分号，建议在源管理里停用其余源。改 `interval_sec` 后需重启服务，而**重启会触发一次首跑全量拉取**。
- 回滚：源与条目都存在 `data/folo.db`（不入库），按 URL 删除即可：

  ```
  python -c "import db; c=db.connect(); c.execute(\"DELETE FROM entries WHERE source_id IN (SELECT id FROM sources WHERE url LIKE '%wechat2rss%')\"); c.execute(\"DELETE FROM sources WHERE url LIKE '%wechat2rss%'\"); c.commit(); c.close()"
  ```

### 6. 大批量源下的白屏修复（本次实测）

**根因**：前端 `mockAPI.load()` 原先一次性请求 `/api/entries?limit=100000`。导入 395 个公众号后共 4165 条、含微信文章正文，单响应 **58.18 MB**（`content_html` 占 83%）；经 1Mb 快解析隧道需约 8 分钟，前端 `await` 期间页面一直空白。服务端、映射与口令网关本身都正常（公网页面 200 / 61890 字节 / 0.7 秒）。

**修复**（`app.py` + `index.html`）：

| 改动 | 效果 |
|---|---|
| 后端 `_send` 对 >4KB 且客户端支持 gzip 的响应压缩 | `stats` 116KB → 20KB，`sources` 116KB → 20KB |
| `/api/entries` 列表不再返回 `content_html` | 全量 58.18MB → 9.76MB（gzip 3.44MB） |
| 新增 `GET /api/entry?id=<id>` 返回单条完整（含净化后正文） | 详情按需取，单次约 2.7KB |
| 前端 `load()` 首屏只取 300 条并立即渲染 | **首屏传输 206KB**，公网约 1–2 秒 |
| 后台 `backfill()` 每批 600 条补齐、完成后原子替换 | 侧栏统计与筛选逐步恢复全量；替换时保留本地已读/收藏状态 |

`request()` 走浏览器 `fetch`，`Content-Encoding: gzip` 由浏览器透明解压；`/api/entry` 位于 `_gate` 之后，同样受访问凭证保护。`page_ver` 随 `index.html` 变化，已打开的旧标签页 60 秒内自动刷新到新版。

> 注意：改 `app.py` / `index.html` 需重启服务，而重启会触发一次首跑全量拉取（约 6 分钟），期间接口耗时偏高属正常，完成后恢复。

## 十二、特殊站点适配：RSS 不带图的图片站（书法网）

**现象**：源「书法网」（`http://www.yac8.com/rss.asp?typeStr=&maxNum=50`）在「图片」视图里一条都不显示，卡片也没有缩略图。

**根因**：该站 RSS 的 `<item>` 只有标题、链接、`description` 纯文本 —— **无 `<img>`、无 `<enclosure>`、无 `media:thumbnail`**（50 个 item 统计均为 0）。因此 `extract_media` 返回空、`infer_type` 落到默认 `article`，前端 `cardHTML` 对文章类型本就不渲染媒体块；作品图实际藏在 `news/<id>.html` 文章页里（如 `../upFiles/infoImg/202610/xxx.jpg`）。

**修复机制**：`config.image_page_rules` 按**源域名**白名单启用「文章页补图」，`core.enrich_images_from_page()` 抓条目链接页、提取图片绝对地址并回填：

| 环节 | 做法 |
|---|---|
| 解码 | 先 UTF-8，失败回退 GB18030（兼容 GBK / GB2312 站点） |
| 过滤 | `urljoin` 转绝对地址；只保留命中 `include` 子串（书法网为 `upFiles/infoImg`）且为常见图片后缀的地址，自动排除 `inc_img` 等站点 UI 图 |
| 上限 | 每条目最多 `max`（当前 6）张，去重 |
| 落库 | 命中则写 `cover_url` / `media_urls`，并把 `content_type` 改为 `picture` |
| 防重复抓 | `fetch_one` 先查该源「已入库且带封面」的 URL 集合，命中即跳过，只在**新条目**时抓文章页；异常吞掉返回空列表，不中断整轮 |

配置示例：

```json
"image_page_rules": {
  "www.yac8.com": { "include": ["upFiles/infoImg"], "max": 6 }
}
```

**实测结果**（源 id=10，30 条）：30 条全部补图成功、0 失败，`content_type` 全为 `picture`，每条目 2–6 张作品图；全局 `picture` 由 30 增至 60，`/api/entries?type=picture` 正常返回书法网 30 条。图片为原站绝对地址、无防盗链（无 Referer 请求亦返回 200），前端 `imgTag` 带 `referrerpolicy="no-referrer"` 与之匹配；本项目只存外链、不下载媒体，图片由浏览器直连原站，**不占用快解析 1Mb 带宽**。

**存量回填**：`upsert_entry` 是 `INSERT OR IGNORE`（已有条目不更新），所以改代码后需对已入库条目回填一次。用项目自身函数按 URL 补图并 UPDATE 即可（本次已执行）：

```
python -c "
import json,db,core
cfg=json.load(open('config.json',encoding='utf-8'))
rule=core._image_page_rule({'url':'http://www.yac8.com/rss.asp'},cfg)
c=db.connect()
for i,u in list(c.execute(\"SELECT id,url FROM entries WHERE source_id=10 AND cover_url IS NULL\")):
    imgs=core.enrich_images_from_page(u,rule,cfg)
    if imgs: c.execute(\"UPDATE entries SET content_type='picture',cover_url=?,media_urls=? WHERE id=?\",(imgs[0],json.dumps(imgs,ensure_ascii=False),i))
c.commit(); c.close()
"
```

> 注意：改 `core.py` / `config.json` 需重启服务生效，而重启会触发一次首跑全量拉取（402 源约 6–8 分钟），期间接口偏慢属正常。补图只作用于配置了白名单的源，其余 401 个源不受影响；每轮最多新增数十次文章页请求。

### 7. 宽屏图片宫格美化（本次实测）

**现象**：书法网的竖条作品图在宽屏下被 `.grid-3` 三等分整行，三张窄图分散在近千像素宽的灰色条带里，视觉上「图片距离太远」。

**改动**（`index.html`）：

| 位置 | 原样式 | 现样式 |
|---|---|---|
| `.grid-3` | `grid repeat(3,1fr)` + 整行灰底 | `flex` 紧凑并排 + `width:fit-content` + `max-width:640px` 的浅色圆角画布（padding 8px、gap 6px），靠左且紧贴内容 |
| `.grid-3 img` | 仅 `height:118px`（竖条图只占格子一角） | 高 160px、`width:auto`、`object-fit:contain`，按作品真实比例并排、不裁切长卷 |
| `.card-media img` | `width:100%;height:auto;object-fit:cover` | 限高 210px + `contain`，避免单张竖长图被拉成超高（视频封面仍 `cover`） |
| 详情 `.gallery img` | `height:110px;object-fit:cover` | `height:170px;object-fit:contain`，保证作品全貌 |
| 移动端 | `.grid-3 img{height:92px}` | 高 120px、`max-width:140px` |

**深链接**：`?type=picture` 直接打开图片视图，`?source=<源id>` 只看某源，可与 `?sharecode=` 叠加，例如 `http://<域名>/?sharecode=<口令>&type=picture&source=10` 直达书法网图片列表。`listURL()` 保留查询串，详情历史与后退逻辑不受影响。

**实测**：Edge headless 1600×1000 截图对比，三张竖条图由横贯整行变为约 260px 宽的紧凑画布、间距 6px；`node --check` 通过；`page_ver` 随 `index.html` 更新，已打开的旧标签页 60 秒内自动刷新到新版（改前端不需要重启服务）。

## 十三、清理「抓取为零」的订阅源（本次实测）

**现象**：源管理里有一批源 `item_count=0`。全量扫描后确认共 **134 个**（占 402 源的 1/3），用项目自身链路（`_http_get` + feedparser + `_published`）逐个探测并按 `retention_days` 截止日 `2025-12-28` 分类：

| 类别 | 数量 | 判定依据 | 能否修复 |
|---|---|---|---|
| 停更 / 归档号 | 130 | feed 正常返回 10–20 条、`bozo=False`，但最新文章落在 `2018-09-28 ~ 2025-12-26`，全部早于 365 天时效窗口，被 `cutoff` 过滤 | ❌ 程序无故障，是源站停更；feed 地址有效，换地址也无新内容 |
| 账号冻结 / 注销 | 2 | 碳基体 → channel title「该账号已冻结」；Skynet 安全团队 →「该账号已注销」，返回空 RSS 骨架 | ❌ 账号层面失效 |
| feed 已下线 | 2 | 卢瑟经济学之安生杂谈 / 卢瑟经济学安生杂谈，`HTTPError 404`（`/list/all` 仍列着地址，服务端已删） | ❌ 上游删除 |

**结论与处理**：134 个全部属**源站侧不可修复**，按用户要求经 `POST /api/sources` 的 `delete` action 逐个删除（134/134 成功、0 失败）。`db.delete_source` 会级联删除该源条目，而这些源本就 0 条，因此**内容一条未丢**。

**清理后状态**：268 源全部启用、`last_error` 全空、`item_count=0` 的源为 0、`sources_fail=0`；4171 条内容（`article` 4111 / `picture` 60）与重复 `dedupe_key`、孤儿条目校验均为 0。副作用是每轮全量拉取从 402 源降为 **268 源**，耗时与流量相应下降。

**为何不靠放宽时效「修」**：把 `retention_days` 从 365 调大确实能让这 130 个号的历史文章入库，但会一次性灌入约 2300 条 2018–2025 年的陈年旧文，且这些号已长期不再更新，对聚合阅读没有价值；`cutoff` 是全局的，不该为死号牺牲整体策略。

**回滚 / 恢复**：源与条目都在 `data/folo.db`（不入库）。想恢复某个号，在源管理里重新添加其 `/feed/<id>.xml` 地址即可；想整体恢复，可重新按第十一章「5. 批量导入免费列表」的口径从 `https://wechat2rss.xlab.app/list/all` 导入 395 个（会再次带入这批停更号，建议导入后按 `item_count=0` 再清一轮）。当前 `/api/opml` 导出的为清理后的 268 源。
