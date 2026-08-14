# Persistent Chrome Xiaohongshu Collector Design

## Goal

Replace the manual DevTools clipboard workflow with a dedicated Chrome session that the user signs into once and Atlas Collector reuses for profile-cover collection.

## Design

- Atlas launches a separate Chrome process with its own profile under `outputs/image_collector/browser_profiles/xiaohongshu` and a localhost-only DevTools endpoint.
- The Web UI exposes session status and an explicit button that opens the dedicated login browser. It never reads the user's normal Chrome profile, cookie database, passwords, or unrelated tabs.
- Xiaohongshu jobs can opt into the persistent session. A background worker connects to that session, opens only the submitted profile URL, scrolls until the target or stability limit is reached, and extracts loaded cover resources.
- Existing downloader, SHA-256 deduplication, categories, tags, quality checks, review queue, and site-rate metrics remain authoritative.
- Login or verification pages produce a clear blocked event. The collector does not solve CAPTCHAs, forge request signatures, bypass access controls, or remove platform watermarks.

## Candidate Rules

Accept HTTPS image resources from Xiaohongshu CDN hosts, prefer the largest `srcset` entry, and reject avatars, icons, SVGs, data URLs, and tiny declared images. Preserve the submitted profile URL as the source record.

## Failure Handling

An offline session, missing Chrome/Playwright runtime, login wall, verification challenge, or navigation timeout marks the input blocked or failed with a visible explanation. Existing files and database records remain intact and resumable.

## Verification

Unit tests cover session startup/status, candidate filtering, collector output parsing, Web API configuration, and UI controls. The full test suite and a local Web UI smoke test must pass.
