import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from image_collector.browser_session import (
    BrowserSessionUnavailable,
    PersistentChromeSession,
    select_xiaohongshu_candidates,
)


class BrowserSessionTests(unittest.TestCase):
    def test_start_uses_isolated_profile_and_local_debugging_port(self):
        with TemporaryDirectory() as tmp:
            launched = []
            session = PersistentChromeSession(
                profile_dir=Path(tmp) / "profile",
                chrome_binary="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                launcher=lambda command: launched.append(command) or 4321,
                status_provider=lambda: False,
            )

            result = session.start("https://www.xiaohongshu.com/explore")

            self.assertEqual(result["status"], "starting")
            self.assertIn("--remote-debugging-address=127.0.0.1", launched[0])
            self.assertIn(f"--user-data-dir={session.profile_dir}", launched[0])
            self.assertNotIn(str(Path.home() / "Library/Application Support/Google/Chrome"), " ".join(launched[0]))

    def test_start_rejects_non_xiaohongshu_login_url(self):
        with TemporaryDirectory() as tmp:
            session = PersistentChromeSession(Path(tmp), launcher=lambda command: 1, status_provider=lambda: False)
            with self.assertRaises(ValueError):
                session.start("https://example.com/account")

    def test_status_does_not_expose_browser_payload(self):
        session = PersistentChromeSession(
            Path("/tmp/atlas-test-profile"),
            status_provider=lambda: {"Browser": "Chrome", "webSocketDebuggerUrl": "ws://secret"},
        )
        self.assertEqual(session.status(), {"status": "ready", "connected": True})

    def test_cover_filter_prefers_largest_srcset_and_rejects_avatars(self):
        rows = [
            {"src": "https://sns-webpic-qc.xhscdn.com/cover-small.webp", "srcset": "https://sns-webpic-qc.xhscdn.com/cover-small.webp 320w, https://sns-webpic-qc.xhscdn.com/cover-large.webp 1280w", "w": 640, "h": 900, "cls": "cover"},
            {"src": "https://sns-avatar-qc.xhscdn.com/avatar.webp", "w": 300, "h": 300, "cls": "avatar"},
            {"src": "data:image/svg+xml;base64,abc", "w": 1000, "h": 1000, "cls": "icon"},
        ]

        candidates = select_xiaohongshu_candidates(rows, "https://www.xiaohongshu.com/user/profile/abc")

        self.assertEqual([item.url for item in candidates], ["https://sns-webpic-qc.xhscdn.com/cover-large.webp"])
        self.assertEqual(candidates[0].declared_width, 640)

    def test_collector_parses_node_output_without_leaking_session_data(self):
        payload = {"title": "示例账号 - 小红书", "items": [{"src": "https://sns-webpic-qc.xhscdn.com/a.webp", "w": 800, "h": 1100, "cls": "cover"}]}
        seen = {}
        session = PersistentChromeSession(
            Path("/tmp/atlas-test-profile"),
            status_provider=lambda: True,
            runner=lambda command, request, timeout: seen.setdefault("command", command) and json.dumps(payload, ensure_ascii=False),
        )

        result = session.collect_profile("https://www.xiaohongshu.com/user/profile/abc", target_count=10)

        self.assertEqual(result.title, "示例账号 - 小红书")
        self.assertEqual(len(result.candidates), 1)
        self.assertEqual(seen["command"][3], session.endpoint)
        self.assertNotIn("connectOverCDP", seen["command"][2])
        self.assertIn("loginSignal && found.size < 5", seen["command"][2])
        self.assertIn("atBottom", seen["command"][2])
        self.assertNotIn("found.size === before", seen["command"][2])

    def test_collector_requires_running_session(self):
        session = PersistentChromeSession(Path("/tmp/atlas-test-profile"), status_provider=lambda: False)
        with self.assertRaises(BrowserSessionUnavailable):
            session.collect_profile("https://www.xiaohongshu.com/user/profile/abc", 10)


if __name__ == "__main__":
    unittest.main()
