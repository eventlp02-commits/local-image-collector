from __future__ import annotations

import json
import os
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Optional
from urllib.parse import urlparse
from urllib.request import urlopen

from image_collector.models import ImageCandidate


class BrowserSessionUnavailable(RuntimeError):
    pass


class BrowserLoginRequired(BrowserSessionUnavailable):
    pass


@dataclass
class BrowserCollection:
    title: str
    candidates: list[ImageCandidate]


def _largest_srcset_url(srcset: str) -> str:
    choices = []
    for entry in str(srcset or "").split(","):
        parts = entry.strip().split()
        if not parts:
            continue
        score = 0
        if len(parts) > 1:
            descriptor = parts[-1].lower()
            try:
                score = float(descriptor[:-1]) if descriptor.endswith(("w", "x")) else 0
            except ValueError:
                score = 0
        choices.append((score, parts[0]))
    return max(choices, default=(0, ""))[1]


def select_xiaohongshu_candidates(rows: Iterable[dict], source_url: str) -> list[ImageCandidate]:
    selected: dict[str, ImageCandidate] = {}
    for row in rows:
        url = _largest_srcset_url(str(row.get("srcset", ""))) or str(row.get("src", ""))
        parsed = urlparse(url)
        marker = " ".join((url, str(row.get("cls", "")), str(row.get("alt", "")))).lower()
        if parsed.scheme != "https" or not parsed.hostname or not parsed.hostname.endswith("xhscdn.com"):
            continue
        if not any(token in parsed.hostname for token in ("sns-webpic", "sns-img")):
            continue
        if any(token in marker for token in ("avatar", "icon", "logo", "emoji", "qrcode", "qr-code")):
            continue
        width = max(0, int(row.get("w") or 0))
        height = max(0, int(row.get("h") or 0))
        if width and height and (width < 240 or height < 240):
            continue
        selected[url] = ImageCandidate(
            url=url,
            declared_width=width,
            declared_height=height,
            source_url=source_url,
            metadata={"source": "persistent_chrome", "platform_mark": "xiaohongshu"},
        )
    return list(selected.values())


class PersistentChromeSession:
    DEFAULT_PORT = 9223
    DEFAULT_PROFILE = Path("outputs/image_collector/browser_profiles/xiaohongshu")
    DEFAULT_CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

    def __init__(
        self,
        profile_dir: Path | str = DEFAULT_PROFILE,
        port: int = DEFAULT_PORT,
        chrome_binary: str = DEFAULT_CHROME,
        launcher: Optional[Callable[[list[str]], int]] = None,
        status_provider: Optional[Callable[[], object]] = None,
        runner: Optional[Callable[[list[str], dict, float], str]] = None,
    ):
        self.profile_dir = Path(profile_dir).resolve()
        self.port = int(port)
        self.chrome_binary = chrome_binary
        self.launcher = launcher or self._launch
        self.status_provider = status_provider or self._probe_status
        self.runner = runner or self._run

    @property
    def endpoint(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def status(self) -> dict:
        connected = bool(self.status_provider())
        return {"status": "ready" if connected else "offline", "connected": connected}

    def start(self, url: str = "https://www.xiaohongshu.com/explore") -> dict:
        self._validate_xiaohongshu_url(url)
        if self.status()["connected"]:
            return {"status": "ready", "connected": True}
        if not Path(self.chrome_binary).is_file():
            raise BrowserSessionUnavailable("未找到 Google Chrome，请先安装 Chrome")
        self.profile_dir.mkdir(parents=True, exist_ok=True)
        command = [
            self.chrome_binary,
            f"--remote-debugging-port={self.port}",
            "--remote-debugging-address=127.0.0.1",
            f"--user-data-dir={self.profile_dir}",
            "--profile-directory=Default",
            "--no-first-run",
            "--no-default-browser-check",
            "--new-window",
            url,
        ]
        self.launcher(command)
        return {"status": "starting", "connected": False}

    def collect_profile(self, url: str, target_count: int, max_scrolls: int = 120, timeout: float = 180.0) -> BrowserCollection:
        self._validate_xiaohongshu_url(url)
        if not self.status()["connected"]:
            raise BrowserSessionUnavailable("专用 Chrome 会话未启动，请先点击“打开登录浏览器”")
        node = self._node_binary()
        if not node:
            raise BrowserSessionUnavailable("缺少 Node.js 浏览器运行环境")
        payload = {"url": url, "targetCount": max(1, int(target_count)), "maxScrolls": max(1, int(max_scrolls))}
        output = self.runner([node, "-e", self._collector_script(), self.endpoint], payload, timeout)
        try:
            data = json.loads(output)
        except (TypeError, ValueError) as exc:
            raise BrowserSessionUnavailable("浏览器采集结果无法解析") from exc
        if data.get("loginRequired"):
            raise BrowserLoginRequired("专用 Chrome 需要登录或完成页面验证后再继续")
        return BrowserCollection(
            title=str(data.get("title", "")),
            candidates=select_xiaohongshu_candidates(data.get("items", []), url),
        )

    def _probe_status(self):
        try:
            with urlopen(f"{self.endpoint}/json/version", timeout=0.5) as response:
                return json.loads(response.read().decode("utf-8"))
        except (OSError, ValueError):
            return False

    @staticmethod
    def _launch(command: list[str]) -> int:
        process = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return int(process.pid)

    @staticmethod
    def _run(command: list[str], payload: dict, timeout: float) -> str:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".json", delete=False) as handle:
            json.dump(payload, handle, ensure_ascii=False)
            payload_path = handle.name
        try:
            result = subprocess.run(command + [payload_path], capture_output=True, text=True, timeout=timeout, check=False)
        finally:
            os.unlink(payload_path)
        if result.returncode != 0:
            raise BrowserSessionUnavailable(result.stderr.strip() or "Chrome 自动采集失败")
        return result.stdout

    @staticmethod
    def _validate_xiaohongshu_url(url: str) -> None:
        parsed = urlparse(url)
        hostname = (parsed.hostname or "").lower()
        if parsed.scheme != "https" or not (hostname == "xiaohongshu.com" or hostname.endswith(".xiaohongshu.com")):
            raise ValueError("专用登录浏览器只接受 Xiaohongshu HTTPS 地址")

    @staticmethod
    def _node_binary() -> str:
        candidates = [
            os.environ.get("NODE_BINARY", ""),
            "/Users/liangping/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node",
            "node",
        ]
        for candidate in candidates:
            if candidate and (not os.path.isabs(candidate) or os.path.isfile(candidate)):
                return candidate
        return ""

    @staticmethod
    def _playwright_module() -> str:
        candidates = [
            os.environ.get("NODE_PLAYWRIGHT_MODULE", ""),
            "/Users/liangping/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright",
        ]
        return next((item for item in candidates if item and os.path.exists(item)), "")

    @staticmethod
    def _collector_script() -> str:
        return r"""
const fs = require('fs');
const endpoint = process.argv[1];
const payload = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));

class CdpClient {
  constructor(wsUrl) {
    this.wsUrl = wsUrl;
    this.nextId = 1;
    this.pending = new Map();
  }
  async connect() {
    this.ws = new WebSocket(this.wsUrl);
    this.ws.addEventListener('message', (event) => {
      const message = JSON.parse(event.data);
      if (!message.id || !this.pending.has(message.id)) return;
      const { resolve, reject } = this.pending.get(message.id);
      this.pending.delete(message.id);
      if (message.error) reject(new Error(message.error.message || JSON.stringify(message.error)));
      else resolve(message.result || {});
    });
    await new Promise((resolve, reject) => {
      this.ws.addEventListener('open', resolve, { once: true });
      this.ws.addEventListener('error', reject, { once: true });
    });
  }
  send(method, params = {}) {
    const id = this.nextId++;
    const message = JSON.stringify({ id, method, params });
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      this.ws.send(message);
    });
  }
  async evaluate(expression) {
    const result = await this.send('Runtime.evaluate', {
      expression,
      awaitPromise: true,
      returnByValue: true,
    });
    if (result.exceptionDetails) throw new Error('Runtime.evaluate failed');
    return result.result ? result.result.value : undefined;
  }
  close() {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) this.ws.close();
  }
}

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

(async () => {
  const targetResponse = await fetch(`${endpoint}/json/new?${encodeURIComponent('about:blank')}`, { method: 'PUT' });
  if (!targetResponse.ok) throw new Error(`unable to open Chrome target: ${targetResponse.status}`);
  const target = await targetResponse.json();
  const client = new CdpClient(target.webSocketDebuggerUrl);
  await client.connect();
  await client.send('Runtime.enable');
  await client.send('Page.enable');
  await client.send('Page.navigate', { url: payload.url });
  for (let i = 0; i < 60; i += 1) {
    const state = await client.evaluate('document.readyState').catch(() => '');
    if (state === 'interactive' || state === 'complete') break;
    await sleep(500);
  }
  await sleep(1800);
  const pageText = String(await client.evaluate('(document.body && document.body.innerText || "").slice(0, 6000)').catch(() => ''));
  const loginSignal = /登录后|登录以继续|验证码|安全验证|完成验证|login to continue|captcha/i.test(pageText);
  const found = new Map();
  let stableBottom = 0;
  let lastHeight = 0;
  for (let index = 0; index < payload.maxScrolls && stableBottom < 8; index += 1) {
    const rows = await client.evaluate(`(() => [...document.querySelectorAll('img')].map((img) => ({
      src: img.currentSrc || img.src || '', srcset: img.srcset || '', w: img.naturalWidth || 0,
      h: img.naturalHeight || 0, alt: img.alt || '', cls: String(img.className || '')
    })))()`);
    for (const row of rows) if (row.src) found.set(row.src, row);
    if (found.size >= payload.targetCount * 2) break;
    const metrics = await client.evaluate(`(() => {
      const doc = document.scrollingElement || document.documentElement;
      const height = Math.max(doc.scrollHeight || 0, document.body ? document.body.scrollHeight : 0);
      const top = Math.max(window.scrollY || 0, doc.scrollTop || 0);
      const viewport = window.innerHeight || doc.clientHeight || 0;
      return { height, top, viewport, atBottom: top + viewport >= height - 24 };
    })()`);
    stableBottom = metrics.atBottom && metrics.height === lastHeight ? stableBottom + 1 : 0;
    lastHeight = metrics.height;
    await client.evaluate(`(() => {
      const doc = document.scrollingElement || document.documentElement;
      const step = Math.max(700, Math.floor((window.innerHeight || 900) * 0.85));
      window.scrollBy(0, step);
      if (doc) doc.scrollTop = Math.max(doc.scrollTop || 0, window.scrollY || 0);
    })()`);
    await sleep(850);
  }
  const loginRequired = loginSignal && found.size < 5;
  const result = { title: await client.evaluate('document.title').catch(() => ''), loginRequired, items: [...found.values()] };
  client.close();
  await fetch(`${endpoint}/json/close/${target.id}`).catch(() => {});
  process.stdout.write(JSON.stringify(result));
})().catch((error) => { process.stderr.write(String(error && error.stack || error)); process.exit(1); });
"""
