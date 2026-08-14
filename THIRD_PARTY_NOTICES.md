# Third-Party Notices

当前 MVP 仅使用 Python 标准库运行，未直接复制第三方项目代码。

参考过的公开项目与许可证：

- JoeanAmier/XHS-Downloader — GPL-3.0
- hostinger-bot/rednote-api — MIT
- arsya371/prenivdlapp-cli — GPL-3.0

后续如果直接引入外部代码，必须在这里记录仓库版本、许可证、文件范围、版权声明和修改内容，并在发布前完成许可证审查。
# Design References

The universal collection architecture was informed by public interfaces and
documentation from Scrapy (BSD-3-Clause), scrapy-playwright (BSD-3-Clause),
img2dataset (MIT), Crawl4AI (Apache-2.0), Crawlab (BSD-3-Clause), and gallery-dl
(GPL-2.0). No source code from these projects is included. gallery-dl is treated
only as an architectural reference or optional external user-installed tool.
# Scrapling

Copyright (c) 2024, Karim shoair

Licensed under the BSD 3-Clause License. Atlas Collector references Scrapling's public documentation and architectural ideas for per-domain auto-throttling, persistent crawl checkpoints, fetcher/session separation, and optional robots.txt compliance. No Scrapling source code is bundled, and anti-bot bypass, fingerprint spoofing, CAPTCHA solving, or proxy rotation features are not incorporated.
