# Style Library And Statistics Design

## Goal

Turn the Feishu `AGL preview 风格引导` taxonomy into a local-first search library for Atlas Collector, then expose a read-only statistics page that describes the current local dataset.

## Source And Privacy Boundary

The document was reviewed in the user's signed-in Safari session. Its images are internal references. The repository will contain only derived descriptions: taxonomy names, bilingual search terms, visual style profiles, and rejection signals. A local `outputs/image_collector/reference_library/` location is reserved for any user-provided private reference files and remains ignored by Git.

## Search Library

Create `image_collector/style_library.py` as a dependency-free source of truth. Each profile has:

- stable id, major category, Chinese and English names;
- intentionally broad Chinese and English terms, plus narrower quality/style terms;
- site-specific query pools for Pinterest, Huaban, and Xiaohongshu;
- target orientation and text-density defaults;
- positive visual descriptors and negative/rejection descriptors.

The profile set covers poster (portrait, social/Vlog cover, product promotion, short-video cover, marketing, film), infographic (academic, editorial page, explanatory, general), photography (portrait, nature, city, product still life), illustration (painting, cover illustration), and fallback styles (cyber and parchment).

`broad_search_terms()` keeps its existing public API. With an optional style profile it returns the profile's broad terms first, deduplicates them, filters by requested language, and can prefer the site-specific pool. Existing image types retain compatible defaults.

## Policy And Collection Flow

`compile_policy()` recognises category names and aliases in Chinese and English. The policy stores a `style_profile` id and merges that profile's orientation, text density, include, and exclude signals only when the user has not explicitly supplied a conflicting option.

The web job composer adds a style-profile selector. The keyword preview and the generated job inputs use the selected profile. Diversity mode still rotates after 150 successful images but rotates within that profile's broad query pool. Different selected sites receive deterministic, non-identical query sequences where possible.

The existing deterministic pre-download filtering remains the enforcement mechanism. It adds the profile's explicit negative terms to rejected metadata. Downloaded image inspection continues to provide resolution, OCR, and duplicate checks. Visual descriptors are recorded as tags and review context; no bundled model or attempt to remove watermarks is introduced.

## Dataset Statistics

Add `Catalog.dataset_statistics()` and `GET /api/statistics`. The response reports:

- total assets, verified local assets, missing local files, aggregate bytes, and average dimensions;
- counts by site, primary category, tag, quality status, MIME type, orientation, and resolution tier;
- job status totals and historical average download speed;
- top values are deterministic and bounded for UI rendering.

Add a `统计` tab to the local Web UI. It renders summary metrics and compact distribution tables. It is read-only and gracefully displays an empty state for a new catalog.

## Tests

Add tests before implementation for profile lookup and site/language-aware term planning, explicit policy override behavior, catalog statistics aggregation, and the statistics API. Preserve all existing tests.

## Acceptance Criteria

1. A user can choose a Feishu-derived style profile and see its search terms before creating a job.
2. Profile-selected jobs keep queries broad, diversify in 150-success batches, and vary term order across sites.
3. The program applies documented rejection cues without deleting files automatically.
4. The local statistics page shows asset totals, storage, categories, sites, quality, resolution, and historical rate from the SQLite catalog.
5. Internal reference images are neither copied into versioned source nor sent to GitHub.
