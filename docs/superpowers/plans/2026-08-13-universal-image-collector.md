# Universal Image Collector Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn Atlas Collector into a safe, observable, requirements-driven collector for standards-based image pages with optional JavaScript rendering.

**Architecture:** Add a policy compiler and safe network boundary ahead of a bounded crawl frontier. Extend the generic adapter and worker around those interfaces, then expose factual progress through the existing local API and task dashboard.

**Tech Stack:** Python 3.9+, standard library, SQLite, Pillow, optional Playwright, vanilla HTML/CSS/JavaScript.

---

### Task 1: Collection policy compiler

**Files:** `tests/test_policy.py`, `image_collector/policy.py`, `image_collector/models.py`

- [ ] Write failing tests for Chinese/English intent, explicit overrides, type profiles, crawl bounds, formats, orientation, and include/exclude terms.
- [ ] Run `python3 -m unittest tests.test_policy -v` and confirm failures are caused by the missing policy module.
- [ ] Implement `CollectionPolicy` and `compile_policy()` without external AI services.
- [ ] Run the focused tests and preserve the green state before continuing.

### Task 2: Safe URL boundary

**Files:** `tests/test_url_safety.py`, `image_collector/url_safety.py`, `image_collector/downloader.py`, `image_collector/worker.py`

- [ ] Write failing tests rejecting non-HTTP schemes, credentials in URLs, localhost, private/reserved literals, and private DNS results while allowing public HTTP URLs.
- [ ] Verify focused tests fail for the missing validator.
- [ ] Implement injectable DNS-based validation and apply it before page and image requests.
- [ ] Run focused tests and existing downloader tests.

### Task 3: Universal page extraction

**Files:** `tests/test_adapters.py`, `image_collector/adapters/generic.py`

- [ ] Write failing extraction tests for `picture`, lazy `srcset`, CSS backgrounds, inline JSON, canonical links, alt/title metadata, and page links.
- [ ] Verify the failures express missing behavior.
- [ ] Extend the parser while enforcing candidate and inline-data limits.
- [ ] Run adapter and site-adapter tests.

### Task 4: Bounded frontier and filters

**Files:** `tests/test_crawler.py`, `tests/test_filters.py`, `image_collector/crawler.py`, `image_collector/filters.py`, `image_collector/worker.py`

- [ ] Write failing tests for same-domain traversal, depth/page bounds, URL normalization, duplicate pages, candidate metadata filtering, and image type profiles.
- [ ] Verify focused tests fail for missing modules.
- [ ] Implement isolated frontier and filter units, then integrate them into the worker.
- [ ] Run focused tests and worker integration tests.

### Task 5: Optional browser renderer

**Files:** `tests/test_renderer.py`, `image_collector/renderer.py`, `image_collector/worker.py`, `pyproject.toml`

- [ ] Write failing tests for disabled mode, unavailable dependency, static-result threshold, and cookie injection contract.
- [ ] Verify missing renderer behavior fails.
- [ ] Implement a lazy Playwright provider so the base install remains lightweight.
- [ ] Run renderer and worker tests without requiring a browser installation.

### Task 6: Progress and estimates

**Files:** `tests/test_catalog.py`, `tests/test_web.py`, `image_collector/catalog.py`, `image_collector/web.py`

- [ ] Write failing tests for phase, scanned/queued pages, filtered candidates, percentage, rate, ETA, and blocked reason.
- [ ] Verify current progress payload fails those assertions.
- [ ] Derive progress from job configuration, inputs, and immutable events; expose job detail and event endpoints.
- [ ] Run catalog and web API tests.

### Task 7: Simple task composer and live dashboard

**Files:** `image_collector/static/index.html`, `image_collector/static/app.js`, `image_collector/static/app.css`, `tests/test_web.py`

- [ ] Add static-contract tests for requirements, site presets, custom URLs, image type, advanced crawl controls, progress bar, speed, and ETA.
- [ ] Confirm the new assertions fail against the current interface.
- [ ] Implement the responsive task composer and polling task cards using the expanded API.
- [ ] Run web tests and manually inspect desktop and 390px layouts.

### Task 8: Documentation and full verification

**Files:** `README.md`, `THIRD_PARTY_NOTICES.md`, `docs/PRD-batch-image-collector.md`

- [ ] Document universal mode, browser fallback setup, credential inputs, supported filters, safety boundaries, and realistic coverage claims.
- [ ] Run `python3 -m unittest discover -s tests -v`.
- [ ] Run `python3 -m compileall -q image_collector` and CLI help smoke tests.
- [ ] Start the local web server, create a fixture task, verify progress updates, and inspect responsive rendering.
