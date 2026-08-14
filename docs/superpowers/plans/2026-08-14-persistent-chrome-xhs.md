# Persistent Chrome Xiaohongshu Collector Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a dedicated, reusable Chrome login session and automatic Xiaohongshu profile-cover collection to Atlas Collector.

**Architecture:** A focused browser-session module owns Chrome lifecycle and CDP extraction. The worker consumes normalized image candidates and reuses all existing download/catalog behavior. The Web API and UI expose session controls and job opt-in without handling credentials.

**Tech Stack:** Python standard library, Node.js Playwright over CDP, existing SQLite catalog, vanilla HTML/CSS/JavaScript.

---

### Task 1: Persistent browser session contract

**Files:**
- Create: `image_collector/browser_session.py`
- Test: `tests/test_browser_session.py`

- [ ] Write failing tests for localhost status probing, dedicated-profile Chrome startup, safe URL validation, candidate filtering, and collector JSON parsing.
- [ ] Run the focused tests and confirm they fail because the module is missing.
- [ ] Implement the minimal session manager and CDP collector.
- [ ] Run the focused tests and confirm they pass.

### Task 2: Worker integration

**Files:**
- Modify: `image_collector/models.py`
- Modify: `image_collector/worker.py`
- Modify: `tests/test_worker.py`

- [ ] Write a failing worker test proving persistent-session candidates use the existing download path.
- [ ] Add the browser-session configuration field and Xiaohongshu dispatch path.
- [ ] Run worker tests and confirm they pass.

### Task 3: Web API and UI

**Files:**
- Modify: `image_collector/web.py`
- Modify: `image_collector/static/index.html`
- Modify: `image_collector/static/app.js`
- Modify: `image_collector/static/app.css`
- Modify: `tests/test_web.py`

- [ ] Write failing API/UI tests for browser status, session start, and job opt-in.
- [ ] Implement API endpoints and session controls.
- [ ] Run Web tests and confirm they pass.

### Task 4: Verification

**Files:**
- Modify: `README.md`

- [ ] Document first-login and automatic profile collection behavior.
- [ ] Run the complete unit test suite.
- [ ] Restart the local Web service and verify session controls render at `http://127.0.0.1:8765/`.
