from __future__ import annotations

import json
import os
import subprocess
import tempfile
from typing import Callable, Optional


class RendererUnavailable(RuntimeError):
    pass


def should_render(enabled: bool, static_candidates: int, threshold: int = 4) -> bool:
    return bool(enabled and static_candidates < max(1, threshold))


class BrowserRenderer:
    def __init__(self, provider: Optional[Callable[[str, str, float], str]] = None,
                 importer: Optional[Callable[[], object]] = None,
                 node_provider: Optional[Callable[[str, str, float], str]] = None):
        self.provider = provider
        self.importer = importer
        self.node_provider = node_provider

    def render(self, url: str, cookies: str = "", timeout: float = 30.0) -> str:
        if self.provider:
            return self.provider(url, cookies, timeout)
        try:
            sync_api = self.importer() if self.importer else self._import_playwright()
        except ImportError as exc:
            try:
                return self._render_with_node(url, cookies, timeout)
            except RendererUnavailable:
                raise RendererUnavailable("Playwright is not installed; static collection will continue") from exc
        return self._render_with_playwright(sync_api, url, cookies, timeout)

    @staticmethod
    def _import_playwright():
        from playwright import sync_api
        return sync_api

    @staticmethod
    def _render_with_playwright(sync_api, url: str, cookies: str, timeout: float) -> str:
        with sync_api.sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context()
            if cookies:
                values = []
                for item in cookies.split(";"):
                    if "=" not in item:
                        continue
                    name, value = item.strip().split("=", 1)
                    values.append({"name": name, "value": value, "url": url})
                if values:
                    context.add_cookies(values)
            page = context.new_page()
            page.goto(url, wait_until="domcontentloaded", timeout=int(timeout * 1000))
            page.wait_for_timeout(1200)
            for _ in range(8):
                page.mouse.wheel(0, 1800)
                page.wait_for_timeout(800)
            html = page.content()
            browser.close()
            return html

    def _render_with_node(self, url: str, cookies: str, timeout: float) -> str:
        if self.node_provider:
            return self.node_provider(url, cookies, timeout)
        node = self._node_binary()
        module_dir = self._node_playwright_module()
        if not node or not module_dir:
            raise RendererUnavailable("Node Playwright is not available")
        script = """
const fs = require('fs');
const { chromium } = require(process.argv[1]);
const payload = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
(async () => {
  const launchOptions = { headless: true };
  if (payload.executablePath) launchOptions.executablePath = payload.executablePath;
  const browser = await chromium.launch(launchOptions);
  const context = await browser.newContext();
  if (payload.cookies) {
    const values = payload.cookies.split(';').map((item) => item.trim()).filter(Boolean).map((item) => {
      const pos = item.indexOf('=');
      if (pos < 1) return null;
      return { name: item.slice(0, pos), value: item.slice(pos + 1), url: payload.url };
    }).filter(Boolean);
    if (values.length) await context.addCookies(values);
  }
  const page = await context.newPage();
  await page.goto(payload.url, { waitUntil: 'domcontentloaded', timeout: Math.round(payload.timeout * 1000) });
  await page.waitForTimeout(1200);
  for (let index = 0; index < 8; index += 1) {
    await page.mouse.wheel(0, 1800);
    await page.waitForTimeout(800);
  }
  process.stdout.write(await page.content());
  await browser.close();
})().catch(async (error) => {
  process.stderr.write(String(error && error.stack || error));
  process.exit(1);
});
"""
        payload = {"url": url, "cookies": cookies, "timeout": timeout, "executablePath": self._playwright_executable()}
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".json", delete=False) as handle:
            json.dump(payload, handle)
            payload_path = handle.name
        try:
            result = subprocess.run(
                [node, "-e", script, module_dir, payload_path],
                check=False, capture_output=True, text=True, timeout=timeout + 10,
            )
        finally:
            os.unlink(payload_path)
        if result.returncode != 0:
            raise RendererUnavailable(result.stderr.strip() or "Node Playwright render failed")
        return result.stdout

    @staticmethod
    def _node_binary() -> str:
        candidates = [
            os.environ.get("NODE_BINARY", ""),
            "/Users/liangping/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node",
            "node",
        ]
        for candidate in candidates:
            if not candidate:
                continue
            if os.path.isabs(candidate) and os.path.exists(candidate):
                return candidate
            if not os.path.isabs(candidate):
                return candidate
        return ""

    @staticmethod
    def _node_playwright_module() -> str:
        candidates = [
            os.environ.get("NODE_PLAYWRIGHT_MODULE", ""),
            "/Users/liangping/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright",
        ]
        for candidate in candidates:
            if candidate and os.path.exists(candidate):
                return candidate
        return ""

    @staticmethod
    def _playwright_executable() -> str:
        candidates = [
            os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE", ""),
            "/Users/liangping/Library/Caches/ms-playwright/chromium_headless_shell-1228/chrome-headless-shell-mac-arm64/chrome-headless-shell",
        ]
        for candidate in candidates:
            if candidate and os.path.exists(candidate):
                return candidate
        return ""
