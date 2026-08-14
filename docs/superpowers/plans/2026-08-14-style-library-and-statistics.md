# Style Library And Statistics Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a Feishu-derived style search library and a read-only local dataset statistics page to Atlas Collector.

**Architecture:** A new dependency-free style-library module owns searchable profiles and query planning. `inputs`, `policy`, and the Web API consume that module without changing crawler adapters. `Catalog` owns aggregation and the local Web UI renders the resulting JSON.

**Tech Stack:** Python 3.9+, SQLite, stdlib HTTP server, vanilla JavaScript, Pillow, unittest.

---

### Task 1: Style library and query planning

**Files:**

- Create: `image_collector/style_library.py`
- Modify: `image_collector/inputs.py`
- Test: `tests/test_style_library.py`

- [ ] **Step 1: Write failing tests for profile lookup and site/language query selection.**

```python
from image_collector.style_library import get_style_profile, planned_search_terms

def test_style_profile_prefers_distinct_site_terms_and_language():
    profile = get_style_profile("social-vlog-cover")
    assert profile["name_zh"] == "社媒封面/头图"
    assert planned_search_terms("social-vlog-cover", "pinterest", ["en"])[0].isascii()
    assert planned_search_terms("social-vlog-cover", "huaban", ["zh"])[0] != planned_search_terms("social-vlog-cover", "pinterest", ["en"])[0]
```

- [ ] **Step 2: Run the new test and verify it fails because the module is missing.**

Run: `python3 -m unittest tests.test_style_library`

Expected: `ModuleNotFoundError: No module named 'image_collector.style_library'`.

- [ ] **Step 3: Implement profiles and planner.**

```python
def planned_search_terms(profile_id: str, site: str = "", languages=None) -> list[str]:
    profile = get_style_profile(profile_id)
    terms = profile.get("site_terms", {}).get(site, profile["broad_terms"])
    return _filter_languages(terms, languages)
```

Include all Feishu-derived profile ids described in the design, use broad public search terms, and return a copy so callers cannot mutate the library.

- [ ] **Step 4: Connect `broad_search_terms()` to the optional profile.**

```python
def broad_search_terms(image_type="general", languages=None, requirement="", style_profile="", site=""):
    return planned_search_terms(style_profile, site, languages) if style_profile else existing_terms
```

- [ ] **Step 5: Run focused tests.**

Run: `python3 -m unittest tests.test_style_library tests.test_inputs`

Expected: all tests pass.

### Task 2: Policy and job planning

**Files:**

- Modify: `image_collector/policy.py`
- Modify: `image_collector/web.py`
- Test: `tests/test_policy.py`
- Test: `tests/test_web.py`

- [ ] **Step 1: Write failing tests for profile inference and Web job input metadata.**

```python
assert compile_policy("小红书 vlog 封面").style_profile == "social-vlog-cover"
assert detail["config"]["style_profile"] == "marketing-poster"
```

- [ ] **Step 2: Run focused tests and verify the missing `style_profile` assertion fails.**

Run: `python3 -m unittest tests.test_policy tests.test_web`

Expected: failure mentioning `style_profile`.

- [ ] **Step 3: Add `style_profile` to `CollectionPolicy` and infer aliases.**

```python
if not explicit.get("style_profile"):
    inferred["style_profile"] = infer_style_profile(requirement)
```

Keep explicit UI selection authoritative, while inheriting profile defaults only when orientation and density were not explicitly specified.

- [ ] **Step 4: Plan site-specific terms in `POST /api/jobs`.**

```python
terms = broad_search_terms(policy.image_type, policy.languages, requirement, policy.style_profile, site)
```

Store `style_profile` in every generated input's metadata. Preserve one query when diversity is off and all broad profile queries when it is on.

- [ ] **Step 5: Run focused tests.**

Run: `python3 -m unittest tests.test_policy tests.test_web`

Expected: all tests pass.

### Task 3: Dataset statistics API

**Files:**

- Modify: `image_collector/catalog.py`
- Modify: `image_collector/web.py`
- Test: `tests/test_catalog.py`
- Test: `tests/test_web.py`

- [ ] **Step 1: Write failing tests for aggregate statistics and the endpoint.**

```python
stats = catalog.dataset_statistics()
assert stats["assets"]["total"] == 2
assert stats["distribution"]["categories"][0]["name"] == "海报"
status, _, body = app.api_get("/api/statistics")
assert status == 200
```

- [ ] **Step 2: Run focused tests and verify failure.**

Run: `python3 -m unittest tests.test_catalog tests.test_web`

Expected: `AttributeError` or a 404 for `/api/statistics`.

- [ ] **Step 3: Add bounded, deterministic aggregation to `Catalog`.**

```python
return {"assets": {"total": total, "verified": verified, "missing": missing, "bytes": total_bytes},
        "distribution": {"categories": category_rows, "sites": site_rows, "tags": tag_rows,
                         "quality": quality_rows, "mime_types": mime_rows, "orientation": orientation_rows,
                         "resolution": resolution_rows}, "jobs": job_rows, "performance": performance}
```

Use catalog metadata and `Path(local_path).is_file()` only; do not mutate assets or read image binaries.

- [ ] **Step 4: Expose `GET /api/statistics`.**

```python
if parsed.path == "/api/statistics":
    return self._json(self.catalog.dataset_statistics())
```

- [ ] **Step 5: Run focused tests.**

Run: `python3 -m unittest tests.test_catalog tests.test_web`

Expected: all tests pass.

### Task 4: Web UI and documentation

**Files:**

- Modify: `image_collector/static/index.html`
- Modify: `image_collector/static/app.js`
- Modify: `README.md`
- Modify: `AGENTS.md`
- Test: `tests/test_web.py`

- [ ] **Step 1: Write a failing static UI assertion.**

```python
assert "data-view=\"statistics\"" in index_html
assert "loadStatistics" in app_js
```

- [ ] **Step 2: Run it and verify failure.**

Run: `python3 -m unittest tests.test_web`

Expected: assertion failure for the missing view.

- [ ] **Step 3: Add a profile selector and a statistics tab.**

```html
<select id="job-style-profile"></select>
<button data-view="statistics">统计</button>
<section id="statistics" class="view"><div id="statistics-summary"></div><div id="statistics-tables"></div></section>
```

Populate profiles from a read-only API, render summary metrics and distributions with escaped text, and refresh only while the statistics tab is active.

- [ ] **Step 4: Document the private reference-library boundary and new UI.**

State that internal reference images remain local and ignored, while style profiles are plain-text metadata.

- [ ] **Step 5: Run the full suite.**

Run: `python3 -m unittest discover -s tests`

Expected: all tests pass.

### Task 5: Verification and integration

**Files:**

- Modify: `docs/superpowers/specs/2026-08-14-style-library-and-statistics-design.md` only if implementation requires a documented correction.

- [ ] **Step 1: Inspect the complete diff and check formatting.**

Run: `git diff --check && git diff --stat`

Expected: no whitespace errors and only planned files changed.

- [ ] **Step 2: Commit the feature.**

```bash
git add image_collector tests README.md AGENTS.md docs/superpowers
git commit -m "feat: add style library and dataset statistics"
```

- [ ] **Step 3: Re-run the full suite from the committed tree.**

Run: `python3 -m unittest discover -s tests`

Expected: all tests pass.
