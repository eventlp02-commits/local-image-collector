# Agent Guide

This document is written for coding agents that operate this repository after a user clones it.

## Project Summary

Local Image Collector is a Python package with a CLI, Web UI, SQLite catalog, downloader, crawler adapters, and a dedicated Xiaohongshu Chrome session workflow. The user goal is usually to collect, organize, and audit images locally while keeping credentials and runtime data out of Git.

## First Commands

```bash
python3 -m pip install -e .
python3 -m image_collector --db outputs/image_collector/catalog.sqlite3 init
python3 -m unittest discover -s tests
python3 -m image_collector --db outputs/image_collector/catalog.sqlite3 web
```

The Web UI runs at `http://127.0.0.1:8765/`.

## Important Paths

- Package: `image_collector/`
- Web UI: `image_collector/static/`
- Tests: `tests/`
- Runtime DB: `outputs/image_collector/catalog.sqlite3`
- Runtime assets: `outputs/image_collector/assets`
- Job logs: `outputs/image_collector/logs/job-{id}.log`
- Dedicated Xiaohongshu Chrome profile: `outputs/image_collector/browser_profiles/xiaohongshu`
- Style library: `image_collector/style_library.py`

Never commit `outputs/`, downloaded images, browser profiles, cookies, SQLite databases, or credentials.
Never add internal-document reference images to source control. `style_library.py` may contain derived search terms and visual rules only; private reference files belong under `outputs/image_collector/reference_library/`.

## Recommended Agent Workflow

1. Inspect the current code before changing behavior:

```bash
rg --files image_collector tests docs
```

2. Run focused tests for the area you touch:

```bash
python3 -m unittest tests.test_browser_session
python3 -m unittest tests.test_worker
python3 -m unittest discover -s tests
```

3. Prefer explicit commands and local files. Do not use private APIs, CAPTCHA bypasses, proxy rotation, hidden browser credential extraction, or anti-bot evasion.

4. For Web UI verification, start:

```bash
python3 -m image_collector --db outputs/image_collector/catalog.sqlite3 web --host 127.0.0.1 --port 8765
```

5. For Xiaohongshu profile collection, use the app’s dedicated Chrome session. The user must sign in or open accessible profile pages. The agent may drive the isolated session through `127.0.0.1:9223` only for visible page extraction and scrolling.

6. For style-sensitive jobs, select a profile in the Web UI or use matching Chinese/English requirement text. The profile controls broad query planning and documents rejection cues, but it does not remove watermarks or use private reference images as network inputs.

## Common Tasks

### Create a Background Job

```bash
python3 -m image_collector --db outputs/image_collector/catalog.sqlite3 job-create \
  --name "poster run" \
  --url "https://example.com/gallery" \
  --target 500 \
  --requirement "poster, marketing poster, portrait poster" \
  --category "Posters" \
  --tag poster \
  --background
```

### Check Progress

```bash
python3 -m image_collector --db outputs/image_collector/catalog.sqlite3 status JOB_ID --json
python3 -m image_collector --db outputs/image_collector/catalog.sqlite3 report --job-id JOB_ID --json
python3 -m image_collector --db outputs/image_collector/catalog.sqlite3 site-report --json
```

### Pause, Resume, Cancel

```bash
python3 -m image_collector --db outputs/image_collector/catalog.sqlite3 pause JOB_ID
python3 -m image_collector --db outputs/image_collector/catalog.sqlite3 resume JOB_ID
python3 -m image_collector --db outputs/image_collector/catalog.sqlite3 cancel JOB_ID
```

## Xiaohongshu Agent Notes

- Use `PersistentChromeSession` in `image_collector/browser_session.py`.
- It launches a separate Chrome profile and local CDP endpoint at `127.0.0.1:9223`.
- It should only collect visible DOM image candidates from user-accessible pages.
- Do not remove watermarks. Keep platform/source markings.
- If the page shows CAPTCHA, safety verification, login expiration, or blank content, stop and surface the blocker.
- Full profile collection relies on scrolling until the document bottom and height are stable. Avoid early-stop logic based only on temporary candidate-count stability; Xiaohongshu virtual lists can replace DOM nodes while more content remains available.

## Safety And Compliance Rules

- Do not bypass access controls, CAPTCHA, paywalls, robots enforcement requested by the user, or platform abuse protections.
- Do not scrape private data or unrelated browser tabs.
- Do not store plaintext cookies in the repository.
- Do not claim copyright clearance for downloaded content.
- Preserve source URLs, categories, tags, and site metrics for auditing.

## Good Completion Criteria

- Relevant tests pass.
- Runtime artifacts are ignored.
- The Web UI can start locally.
- Jobs report useful progress and site metrics.
- Downloaded files exist on disk and are linked in SQLite.
- Any blocked site/login/CAPTCHA condition is explicitly reported.
