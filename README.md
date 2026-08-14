# Local Image Collector

[中文](#中文) | [English](#english)

Local Image Collector is a local-first batch image collection and asset management tool. It can crawl standard public webpages, run background download jobs, manage categories and tags, deduplicate images, track per-site speed, and use a dedicated logged-in Chrome session for Xiaohongshu profile cover collection when the user has access to the page.

> Use this tool only for content you are allowed to access and save. It does not bypass CAPTCHA, login walls, rate limits, paid access, platform controls, or anti-abuse systems.

## 中文

### 功能亮点

- 通用网页图片采集：解析 `img`、`picture/source`、懒加载属性、`srcset`、CSS 背景、Open Graph、JSON-LD 和受限大小的内嵌 JSON 图片地址。
- 小红书专用会话：启动独立 Chrome 配置目录，用户登录后可让后台 worker 打开账号主页、滚动加载、提取封面并下载。
- 高速后台任务：支持多进程后台运行、并发下载、断点续采、暂停/恢复/取消和任务日志。
- 素材管理：SQLite catalog、图片瀑布流、本地文件保存、分类、标签、批量编辑、质量审核队列。
- 去重与质量检查：SHA-256 精确去重、感知哈希近似重复、Pillow 尺寸/格式校验、可选 OCR 文本密度标签。
- 速度统计：记录每个网站的发现数、下载数、重复数、失败数、字节数、耗时、图片/分钟和 MB/分钟。
- 图片多样性：宽泛关键词搜索时，每个关键词新增指定数量后自动切换，减少风格过度重复。
- 风格搜索库：内置人像海报、社媒封面、产品宣传、营销海报、信息图、摄影、插画等子类的中英文宽泛词与站点词池；不同网站优先使用不同的检索词组合。
- 数据统计：Web UI 的“数据统计”页显示本机素材数量、缺失文件、存储占用、分类、标签、网站、质量、分辨率与历史下载速度。

### 安装

```bash
python3 -m pip install -e .
```

可选浏览器渲染能力：

```bash
python3 -m pip install -e '.[browser]'
python3 -m playwright install chromium
```

### 快速开始

```bash
python3 -m image_collector --db outputs/image_collector/catalog.sqlite3 init

python3 -m image_collector --db outputs/image_collector/catalog.sqlite3 job-create \
  --name demo \
  --url https://example.com/gallery \
  --target 100 \
  --requirement '英文高密度信息图，竖版，至少 1200x1800' \
  --image-type infographic \
  --max-pages 30 \
  --max-depth 2 \
  --category '信息图/待审核' \
  --tag infographic \
  --background

python3 -m image_collector --db outputs/image_collector/catalog.sqlite3 report --json
```

启动 Web UI：

```bash
python3 -m image_collector --db outputs/image_collector/catalog.sqlite3 web
```

打开 [http://127.0.0.1:8765/](http://127.0.0.1:8765/)。

### 小红书账号主页采集

Web UI 里使用“小红书专用登录会话”：

1. 点击“打开登录浏览器”。
2. 在独立 Chrome 窗口里登录小红书，并打开你有权访问的账号主页。
3. 在任务里填写账号主页 URL。
4. 勾选“本任务使用专用 Chrome 会话”。
5. 开始任务。

专用 Chrome 使用 `127.0.0.1:9223` 调试端口，配置目录在 `outputs/image_collector/browser_profiles/xiaohongshu`。它不会读取日常 Chrome 的密码、Cookie 数据库或其它标签页。遇到验证码、登录失效或页面验证时，任务会标记为需要人工处理。

### 常用命令

```text
init
job-create --name NAME --url URL [--url URL ...] [--requirement TEXT]
worker JOB_ID
status JOB_ID [--json]
pause JOB_ID
resume JOB_ID
cancel JOB_ID
report [--job-id JOB_ID] [--json]
site-report [--json]
asset-search [--category NAME] [--tag NAME] [--site DOMAIN] [--json]
export PATH [--format jsonl|csv]
category-add NAME
tag-add NAME
credential-set SITE --cookie COOKIE
credential-delete REFERENCE
web [--host 127.0.0.1] [--port 8765]
```

### 数据位置

- 数据库：`outputs/image_collector/catalog.sqlite3`
- 图片：`outputs/image_collector/assets`
- 日志：`outputs/image_collector/logs/job-{id}.log`
- 小红书专用 Chrome 资料：`outputs/image_collector/browser_profiles/xiaohongshu`

这些运行产物默认被 `.gitignore` 忽略，不会提交到 GitHub。

飞书等内部文档的参考图不写入源码或提交到 GitHub。程序内置的是从参考样本归纳出的关键词、构图和质量规则；如需保留私有参考文件，可放在 `outputs/image_collector/reference_library/`，该目录同样会被忽略。

### 合规边界

本项目不会移除平台水印，不会破解验证码，不会绕过登录墙、反爬、访问控制、付费墙或限流。所谓“原图/高清”表示站点在当前访问权限下返回的最高可用版本，不代表拥有再分发授权。使用者需要自行确认内容权利、站点规则和用途合规性。

### 贡献者

- Liangping

### 许可证

MIT License. See [LICENSE](LICENSE).

## English

### Highlights

- Generic image crawling: extracts images from `img`, `picture/source`, lazy-load attributes, `srcset`, CSS backgrounds, Open Graph, JSON-LD, and bounded embedded JSON.
- Dedicated Xiaohongshu workflow: launches an isolated Chrome profile, lets the user sign in, scrolls profile pages, extracts visible cover images, and downloads them in the background.
- Fast background jobs: supports worker processes, concurrent downloads, checkpoints, pause/resume/cancel, and job logs.
- Asset management: SQLite catalog, local file storage, Web UI, categories, tags, bulk edits, and a quality review queue.
- Deduplication and quality checks: SHA-256 exact dedupe, perceptual near-duplicate review, Pillow dimension/format validation, and optional OCR text-density tags.
- Site metrics: records discovered candidates, downloads, duplicates, failures, bytes, duration, images per minute, and MB per minute.
- Diversity mode: rotates broad search keywords after a configured number of successful new downloads.
- Style search library: built-in bilingual broad terms and site-specific query pools for portrait posters, social covers, product promotion, marketing posters, infographics, photography, and illustration.
- Dataset statistics: the Web UI shows local asset totals, missing files, storage use, categories, tags, sites, quality, resolution, and historical download speed.

### Install

```bash
python3 -m pip install -e .
```

Optional browser rendering support:

```bash
python3 -m pip install -e '.[browser]'
python3 -m playwright install chromium
```

### Quick Start

```bash
python3 -m image_collector --db outputs/image_collector/catalog.sqlite3 init

python3 -m image_collector --db outputs/image_collector/catalog.sqlite3 job-create \
  --name demo \
  --url https://example.com/gallery \
  --target 100 \
  --requirement 'English high-density portrait infographics, at least 1200x1800' \
  --image-type infographic \
  --max-pages 30 \
  --max-depth 2 \
  --category 'Infographics/Review' \
  --tag infographic \
  --background

python3 -m image_collector --db outputs/image_collector/catalog.sqlite3 report --json
```

Start the Web UI:

```bash
python3 -m image_collector --db outputs/image_collector/catalog.sqlite3 web
```

Open [http://127.0.0.1:8765/](http://127.0.0.1:8765/).

### Xiaohongshu Profile Collection

Use the dedicated Xiaohongshu login session in the Web UI:

1. Click the button that opens the dedicated login browser.
2. Sign in inside the isolated Chrome window and open a profile page you are allowed to access.
3. Paste the profile URL into a job.
4. Enable the dedicated Chrome session option.
5. Start the job.

The dedicated Chrome session listens only on `127.0.0.1:9223` and stores its profile under `outputs/image_collector/browser_profiles/xiaohongshu`. It does not read your normal Chrome passwords, Cookie database, or unrelated tabs. If a page requires CAPTCHA, verification, or a fresh login, the job is marked for user action.

### Common Commands

```text
init
job-create --name NAME --url URL [--url URL ...] [--requirement TEXT]
worker JOB_ID
status JOB_ID [--json]
pause JOB_ID
resume JOB_ID
cancel JOB_ID
report [--job-id JOB_ID] [--json]
site-report [--json]
asset-search [--category NAME] [--tag NAME] [--site DOMAIN] [--json]
export PATH [--format jsonl|csv]
category-add NAME
tag-add NAME
credential-set SITE --cookie COOKIE
credential-delete REFERENCE
web [--host 127.0.0.1] [--port 8765]
```

### Data Locations

- Database: `outputs/image_collector/catalog.sqlite3`
- Images: `outputs/image_collector/assets`
- Logs: `outputs/image_collector/logs/job-{id}.log`
- Dedicated Xiaohongshu Chrome profile: `outputs/image_collector/browser_profiles/xiaohongshu`

Runtime outputs are ignored by `.gitignore` and should not be committed.

Internal reference images from Feishu or similar documents are not stored in source control. The built-in library contains only derived keywords and style/quality rules. Keep any private reference files under `outputs/image_collector/reference_library/`, which is also ignored.

### Compliance Boundaries

This project does not remove platform watermarks, solve CAPTCHA, bypass login walls, evade anti-bot systems, access paid content, or ignore rate limits. “Original/high quality” means the highest version available from the site under the current user-accessible session. Users are responsible for rights, platform rules, and downstream use.

### Contributors

- Liangping

### License

MIT License. See [LICENSE](LICENSE).
