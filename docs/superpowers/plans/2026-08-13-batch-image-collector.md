# Batch Image Collector Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a local-first Python MVP that batch-downloads images from Xiaohongshu links and generic image pages, preserves the highest available resolution, runs as a quiet background worker, and catalogs assets with categories, tags, deduplication, resumable jobs, and reports.

**Architecture:** A standard-library Python package will separate adapters, downloader/scheduler, SQLite catalog, and CLI. The worker is a separate process launched by the CLI, while the catalog is the source of truth for resumable jobs and metrics. The generic adapter is implemented fully; the Xiaohongshu adapter supports publicly accessible note pages and an optional user-supplied browser/session cookie, and clearly reports login or anti-bot blocks without bypassing them.

**Tech Stack:** Python 3.11+, SQLite, `urllib`, `http.server`, `argparse`, `unittest`; optional Pillow for richer image metadata.

---

### Task 1: Project bootstrap and domain contracts

**Files:**
- Create: `image_collector/__init__.py`
- Create: `image_collector/models.py`
- Create: `image_collector/errors.py`
- Create: `pyproject.toml`
- Test: `tests/test_models.py`

- [ ] **Step 1: Write the failing test**

```python
from image_collector.models import ImageCandidate, JobConfig


def test_job_config_defaults_to_quiet_high_quality_mode():
    config = JobConfig(name="demo", target_count=10)
    assert config.quality_mode == "highest_available"
    assert config.run_mode == "background"
    assert config.max_workers >= 1


def test_candidate_normalizes_relative_urls():
    candidate = ImageCandidate.from_url("/assets/a.jpg", "https://example.test/page")
    assert candidate.url == "https://example.test/assets/a.jpg"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests.test_models -v`
Expected: FAIL because the package and model classes do not exist.

- [ ] **Step 3: Write minimal implementation**

Define dataclasses for `JobConfig`, `ImageCandidate`, `SourceItem`, `DownloadResult`, and `JobStats`. Validate quality/run modes, clamp worker and retry counts to positive values, and normalize candidate URLs with `urllib.parse.urljoin`.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m unittest tests.test_models -v`
Expected: PASS.

### Task 2: SQLite catalog, categories, tags, and resumable job state

**Files:**
- Create: `image_collector/catalog.py`
- Test: `tests/test_catalog.py`

- [ ] **Step 1: Write the failing test**

```python
from tempfile import TemporaryDirectory
from pathlib import Path
from image_collector.catalog import Catalog


def test_catalog_deduplicates_bytes_but_keeps_multiple_sources():
    with TemporaryDirectory() as tmp:
        db = Catalog(Path(tmp) / "catalog.sqlite3")
        asset_id, created = db.upsert_asset(
            sha256="same", local_path="a.jpg", mime_type="image/jpeg",
            width=100, height=200, file_size=4
        )
        same_id, created_again = db.upsert_asset(
            sha256="same", local_path="b.jpg", mime_type="image/jpeg",
            width=100, height=200, file_size=4
        )
        assert (asset_id, created) == (same_id, True)
        assert created_again is False


def test_catalog_can_pause_and_resume_job():
    with TemporaryDirectory() as tmp:
        db = Catalog(Path(tmp) / "catalog.sqlite3")
        job_id = db.create_job("job", {"target_count": 2})
        db.set_job_status(job_id, "paused")
        assert db.get_job(job_id)["status"] == "paused"
        db.set_job_status(job_id, "running")
        assert db.get_job(job_id)["status"] == "running"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests.test_catalog -v`
Expected: FAIL because `Catalog` does not exist.

- [ ] **Step 3: Write minimal implementation**

Create SQLite tables for jobs, job_inputs, assets, sources, asset_sources, categories, tags, asset_tags, and events. Add transaction-safe methods for job lifecycle, exact SHA-256 asset upsert, source linking, category/tag creation and assignment, event logging, stats aggregation, and JSON/CSV export rows.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m unittest tests.test_catalog -v`
Expected: PASS.

### Task 3: Adapter interface and generic HTML image discovery

**Files:**
- Create: `image_collector/adapters/base.py`
- Create: `image_collector/adapters/generic.py`
- Create: `image_collector/adapters/xiaohongshu.py`
- Create: `image_collector/adapters/__init__.py`
- Test: `tests/test_adapters.py`

- [ ] **Step 1: Write the failing test**

```python
from image_collector.adapters.generic import GenericHtmlAdapter


def test_generic_adapter_prefers_srcset_largest_candidate_and_og_image():
    html = '''
    <meta property="og:image" content="/large/og.jpg">
    <img src="/small/a.jpg" srcset="/small/a.jpg 400w, /large/a.jpg 1600w">
    '''
    urls = [c.url for c in GenericHtmlAdapter().parse(
        "https://example.test/page", html
    )]
    assert urls[:2] == [
        "https://example.test/large/og.jpg",
        "https://example.test/large/a.jpg",
    ]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests.test_adapters -v`
Expected: FAIL because adapters do not exist.

- [ ] **Step 3: Write minimal implementation**

Implement the adapter protocol and HTML parser using standard-library regex/HTML parsing. Read `src`, `data-src`, `data-original`, `data-lazy-src`, `srcset`, Open Graph image, and JSON-LD image fields; normalize absolute URLs, deduplicate candidates, and sort by declared width. Implement the Xiaohongshu adapter as a conservative parser for accessible HTML/JSON fields and mark pages containing login/captcha/forbidden signals with a typed `BlockedAccess` result.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m unittest tests.test_adapters -v`
Expected: PASS.

### Task 4: Download engine, image validation, high-resolution selection, and resource-aware scheduling

**Files:**
- Create: `image_collector/downloader.py`
- Create: `image_collector/scheduler.py`
- Test: `tests/test_downloader.py`

- [ ] **Step 1: Write the failing test**

```python
from image_collector.downloader import choose_candidate, sha256_bytes
from image_collector.models import ImageCandidate


def test_choose_candidate_uses_highest_declared_resolution():
    candidates = [
        ImageCandidate("https://x.test/a.jpg", declared_width=400),
        ImageCandidate("https://x.test/b.jpg", declared_width=1600),
    ]
    assert choose_candidate(candidates).url.endswith("b.jpg")


def test_sha256_is_stable():
    assert sha256_bytes(b"abc") == sha256_bytes(b"abc")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests.test_downloader -v`
Expected: FAIL because downloader functions do not exist.

- [ ] **Step 3: Write minimal implementation**

Implement streaming HTTP downloads with a shared opener, timeout, retry with exponential backoff, optional cookie header, content-type/size checks, safe filenames, temp-file then atomic rename, SHA-256 hashing, optional Pillow dimensions, and highest-candidate selection. Implement a token-bucket bandwidth limiter and a load-aware worker limiter that reduces concurrency when local CPU/memory/disk/network thresholds are exceeded. Never add proxy/account rotation or anti-bot bypass.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m unittest tests.test_downloader -v`
Expected: PASS.

### Task 5: Worker process and end-to-end job execution

**Files:**
- Create: `image_collector/worker.py`
- Test: `tests/test_worker.py`

- [ ] **Step 1: Write the failing test**

```python
from image_collector.worker import classify_error


def test_blocked_access_is_not_retried_forever():
    result = classify_error(403, "captcha page")
    assert result.kind == "blocked_access"
    assert result.retryable is False
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests.test_worker -v`
Expected: FAIL because the worker does not exist.

- [ ] **Step 3: Write minimal implementation**

Build a worker that claims queued job inputs, selects an adapter, discovers candidates, downloads until the job quota is met, writes catalog/source/event records after validation, pauses site work on login/captcha/rate-limit signals, and leaves an explicit error record. Make the worker process-safe by using SQLite transactions and a heartbeat. Add signal handlers for graceful pause and shutdown.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m unittest tests.test_worker -v`
Expected: PASS.

### Task 6: CLI, background launch, reports, and exports

**Files:**
- Create: `image_collector/cli.py`
- Create: `image_collector/__main__.py`
- Create: `README.md`
- Create: `THIRD_PARTY_NOTICES.md`
- Test: `tests/test_cli.py`

- [ ] **Step 1: Write the failing test**

```python
from image_collector.cli import build_parser


def test_cli_exposes_background_job_and_report_commands():
    parser = build_parser()
    assert parser.parse_args(["job-create", "--name", "x", "--url", "https://x.test"]).command == "job-create"
    assert parser.parse_args(["report", "--json"]).command == "report"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests.test_cli -v`
Expected: FAIL because the CLI does not exist.

- [ ] **Step 3: Write minimal implementation**

Expose `init`, `job-create`, `worker`, `status`, `pause`, `resume`, `cancel`, `report`, `export`, `category-add`, and `tag-add`. `job-create --background` starts a detached worker without stealing focus; resource presets map to explicit worker/bandwidth limits. Reports show counts, bytes, duration, images/minute, MB/minute, and categorized failures.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m unittest discover -s tests -v`
Expected: PASS.

### Task 7: Integration verification and local test fixtures

**Files:**
- Create: `tests/fixtures/page.html`
- Create: `tests/fixtures/large.jpg`
- Create: `tests/test_integration.py`
- Modify: `README.md`

- [ ] **Step 1: Write the failing integration test**

Start a local `http.server` fixture that serves one HTML page with a thumbnail and a larger `srcset` image. Create a job from the page URL and assert one asset is stored, dimensions are recorded, and the report contains a nonzero byte count.

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests.test_integration -v`
Expected: FAIL because the end-to-end application is not implemented.

- [ ] **Step 3: Implement the fixture and integration path**

Use a temporary SQLite database and download directory; do not touch the existing `outputs/` tree. Document the quick start, background mode, quality modes, safe site behavior, and the current Xiaohongshu adapter limitations.

- [ ] **Step 4: Run the full verification suite**

Run: `python -m unittest discover -s tests -v`
Expected: all tests pass with exit code 0.

