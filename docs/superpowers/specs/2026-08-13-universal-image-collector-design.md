# Universal Image Collector Design

## Objective

Extend Atlas Collector from a small set of site adapters into a local-first image collection platform that accepts plain-language requirements, preset sites, or arbitrary public URLs. The system should discover the highest available image resources, apply explainable first-pass filters, run quietly in the background, and expose live progress without bypassing login walls, CAPTCHAs, rate limits, or access controls.

## First-Principles Model

Every collection job is the same pipeline:

1. Convert user intent into an explicit collection policy.
2. Validate each starting URL before any network request.
3. Fetch a page with lightweight HTTP.
4. If allowed and necessary, render the page with an optional local browser engine.
5. Extract image candidates and bounded navigation links.
6. Rank and filter candidates using metadata available before download.
7. Download, decode, validate, deduplicate, and classify images.
8. Record every transition as an event so progress and estimates are derived from facts.

"Universal" means broad standards-based discovery plus adapters and optional rendering. It does not mean guaranteed access to every site.

## Architecture

### Collection Policy

`CollectionPolicy` is compiled from UI fields and optional Chinese or English free text. It stores image type, include and exclude terms, allowed formats, orientation, minimum dimensions, crawl depth, page limit, same-domain behavior, and browser fallback. Explicit UI fields override inferred values. Ambiguous requirements remain broad rather than silently excluding assets.

### Safe Fetch Boundary

All page and image URLs pass through one validator. Only HTTP and HTTPS are accepted. Loopback, private, link-local, multicast, reserved, and unspecified IP ranges are rejected, including hostnames that resolve to those ranges. Redirect destinations are validated again. Credentials are referenced from macOS Keychain and never returned by the API or stored in job events.

### Discovery Engine

The generic adapter extracts `img`, `picture/source`, `srcset`, common lazy-load attributes, Open Graph, Twitter cards, JSON-LD, inline JSON image URLs, CSS `background-image`, canonical URLs, and navigable links. A bounded frontier follows same-domain links up to configured depth and page count. Site-specific adapters remain higher-priority plugins.

### Browser Fallback

Playwright is an optional dependency. It runs headless in the background only when static HTML produces too few candidates and browser rendering is enabled. It reuses a dedicated persistent profile or user-supplied cookie reference. Missing Playwright is recorded as `renderer_unavailable`; blocked access is recorded and not bypassed.

### Filtering

Pre-download filtering uses URL, alt text, title, declared dimensions, format, and orientation. Post-download filtering uses decoded dimensions, MIME type, OCR language and density, perceptual hash, and deterministic image heuristics. Human/portrait, illustration, infographic, and general are initial profiles. Model-based visual scoring is an optional future provider; uncertain matches are tagged for review instead of deleted.

### Progress And Estimation

Job progress reports pages scanned, pages queued, candidates discovered, filtered, requests, downloaded, duplicates, failures, bytes, current and average rates, completion percentage, and ETA. Site reports retain historical throughput and valid-image yield so a requested target can produce time, request, and storage estimates.

## Web Experience

The task composer has one primary requirements input, site presets, custom URL input, image type, quality, target, and an expandable advanced section. Creation immediately returns a task ID. Task cards poll lightweight progress JSON and show a phase label, progress bar, counters, speed, ETA, and blocking reason. Technical errors are translated into actionable Chinese text while detailed events remain available.

## Open-Source Strategy

- Scrapy (BSD-3-Clause): queue, retry, throttling, and pipeline concepts.
- scrapy-playwright (BSD-3-Clause): browser lifecycle and page-context patterns.
- img2dataset (MIT): bounded concurrency, atomic writes, and throughput accounting.
- Crawl4AI (Apache-2.0): static-first/browser-fallback crawl strategy.
- Crawlab (BSD-3-Clause): task monitoring and operational dashboard concepts.
- gallery-dl (GPL-2.0): plugin boundary inspiration only; no GPL source is copied into this project.

The implementation remains original and keeps third-party attribution in `THIRD_PARTY_NOTICES.md`.

## Error Handling

Network and server errors use bounded exponential retry. HTTP 401/403/429, CAPTCHA signals, login walls, robots denial, unsafe destinations, and renderer absence receive distinct event types. A blocked seed marks only that input blocked; the job may continue with other inputs. Partial success is preserved and resumable.

## Test Strategy

Unit tests cover policy compilation, safe URL decisions, extraction, ranking, and progress math. Integration tests use local HTTP fixtures for pagination, redirects, images, and filtering. Browser tests are optional and skipped when Playwright is absent. Web API and static UI tests verify task creation and progress fields. The full existing suite must remain green.

## Initial Delivery Boundary

This iteration delivers the universal static discovery engine, bounded crawl frontier, structured requirements, deterministic filters, progress/ETA API, expanded task composer, safe URL guard, and optional Playwright fallback interface. It does not include distributed workers, CAPTCHA solving, fingerprint or proxy rotation, a cloud service, or a bundled multimodal model.
