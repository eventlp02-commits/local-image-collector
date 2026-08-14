from __future__ import annotations

import csv
import json
import sqlite3
import time
import threading
from pathlib import Path
from typing import Any, Dict, Iterable, Optional


class Catalog:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(str(self.path), timeout=30, check_same_thread=False)
        self.connection.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        self.connection.execute("PRAGMA journal_mode=WAL")
        self._create_schema()

    def _create_schema(self) -> None:
        self.connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                config_json TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'queued',
                created_at REAL NOT NULL,
                started_at REAL,
                finished_at REAL
            );
            CREATE TABLE IF NOT EXISTS job_inputs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id INTEGER NOT NULL REFERENCES jobs(id),
                input_value TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'queued',
                attempts INTEGER NOT NULL DEFAULT 0,
                error TEXT DEFAULT '',
                metadata_json TEXT NOT NULL DEFAULT '{}',
                UNIQUE(job_id, input_value)
            );
            CREATE TABLE IF NOT EXISTS assets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sha256 TEXT NOT NULL UNIQUE,
                local_path TEXT NOT NULL,
                mime_type TEXT NOT NULL,
                width INTEGER NOT NULL DEFAULT 0,
                height INTEGER NOT NULL DEFAULT 0,
                file_size INTEGER NOT NULL DEFAULT 0,
                quality_status TEXT NOT NULL DEFAULT 'unreviewed',
                perceptual_hash TEXT NOT NULL DEFAULT '',
                created_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sources (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                site TEXT NOT NULL,
                source_url TEXT NOT NULL UNIQUE,
                canonical_url TEXT NOT NULL DEFAULT '',
                site_item_id TEXT NOT NULL DEFAULT '',
                title TEXT NOT NULL DEFAULT '',
                description TEXT NOT NULL DEFAULT '',
                author TEXT NOT NULL DEFAULT '',
                published_at TEXT NOT NULL DEFAULT '',
                raw_metadata TEXT NOT NULL DEFAULT '{}'
            );
            CREATE TABLE IF NOT EXISTS asset_sources (
                asset_id INTEGER NOT NULL REFERENCES assets(id),
                source_id INTEGER NOT NULL REFERENCES sources(id),
                source_media_url TEXT NOT NULL,
                source_index INTEGER NOT NULL DEFAULT 0,
                keyword TEXT NOT NULL DEFAULT '',
                resolution_at_download TEXT NOT NULL DEFAULT '',
                PRIMARY KEY(asset_id, source_id, source_media_url)
            );
            CREATE TABLE IF NOT EXISTS categories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                parent_id INTEGER REFERENCES categories(id)
            );
            CREATE TABLE IF NOT EXISTS tags (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE
            );
            CREATE TABLE IF NOT EXISTS asset_tags (
                asset_id INTEGER NOT NULL REFERENCES assets(id),
                tag_id INTEGER NOT NULL REFERENCES tags(id),
                PRIMARY KEY(asset_id, tag_id)
            );
            CREATE TABLE IF NOT EXISTS asset_categories (
                asset_id INTEGER PRIMARY KEY REFERENCES assets(id),
                category_id INTEGER NOT NULL REFERENCES categories(id)
            );
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id INTEGER REFERENCES jobs(id),
                site TEXT NOT NULL DEFAULT '',
                level TEXT NOT NULL,
                event_type TEXT NOT NULL,
                message TEXT NOT NULL,
                payload_json TEXT NOT NULL DEFAULT '{}',
                created_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS review_queue (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                asset_id INTEGER REFERENCES assets(id),
                reason TEXT NOT NULL,
                details_json TEXT NOT NULL DEFAULT '{}',
                status TEXT NOT NULL DEFAULT 'pending',
                created_at REAL NOT NULL,
                UNIQUE(asset_id, reason)
            );
            CREATE TABLE IF NOT EXISTS crawl_pages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id INTEGER NOT NULL REFERENCES jobs(id),
                input_id INTEGER NOT NULL REFERENCES job_inputs(id),
                url TEXT NOT NULL,
                depth INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'queued',
                error TEXT NOT NULL DEFAULT '',
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL,
                UNIQUE(input_id, url)
            );
            CREATE TABLE IF NOT EXISTS rules (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                rule_json TEXT NOT NULL,
                enabled INTEGER NOT NULL DEFAULT 1,
                created_at REAL NOT NULL
            );
            """
        )
        self._ensure_column("assets", "perceptual_hash", "TEXT NOT NULL DEFAULT ''")
        self._ensure_column("job_inputs", "metadata_json", "TEXT NOT NULL DEFAULT '{}'")
        self.connection.commit()

    def _ensure_column(self, table: str, column: str, definition: str) -> None:
        columns = {row["name"] for row in self.connection.execute(f"PRAGMA table_info({table})")}
        if column not in columns:
            self.connection.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")

    def close(self) -> None:
        self.connection.close()

    def create_job(self, name: str, config: Dict[str, Any], inputs: Iterable[str] = ()) -> int:
        now = time.time()
        cursor = self.connection.execute(
            "INSERT INTO jobs(name, config_json, created_at) VALUES (?, ?, ?)",
            (name, json.dumps(config, ensure_ascii=False), now),
        )
        job_id = int(cursor.lastrowid)
        normalized = {}
        for item in inputs:
            if isinstance(item, str):
                value, metadata = item, {}
            else:
                value = str(item["url"])
                metadata = {key: item.get(key) for key in ("keyword", "category", "tags", "source_url", "theme") if item.get(key)}
            normalized[value] = metadata
        for value, metadata in normalized.items():
            self.connection.execute(
                "INSERT OR IGNORE INTO job_inputs(job_id, input_value, metadata_json) VALUES (?, ?, ?)",
                (job_id, value, json.dumps(metadata, ensure_ascii=False)),
            )
        self.connection.commit()
        return job_id

    def get_job(self, job_id: int) -> Optional[Dict[str, Any]]:
        row = self.connection.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return dict(row) if row else None

    def set_job_status(self, job_id: int, status: str) -> None:
        allowed = {"queued", "running", "paused", "completed", "partial", "failed", "cancelled"}
        if status not in allowed:
            raise ValueError("unsupported job status")
        now = time.time()
        if status == "running":
            self.connection.execute("UPDATE jobs SET status = ?, started_at = COALESCE(started_at, ?) WHERE id = ?", (status, now, job_id))
        elif status in {"completed", "partial", "failed", "cancelled"}:
            self.connection.execute("UPDATE jobs SET status = ?, finished_at = ? WHERE id = ?", (status, now, job_id))
        else:
            self.connection.execute("UPDATE jobs SET status = ? WHERE id = ?", (status, job_id))
        self.connection.commit()

    def pending_inputs(self, job_id: int):
        return self.connection.execute(
            "SELECT * FROM job_inputs WHERE job_id = ? AND status IN ('queued', 'running', 'retry') ORDER BY id",
            (job_id,),
        ).fetchall()

    def downloaded_count(self, job_id: int, keyword: str = "") -> int:
        rows = self.connection.execute(
            "SELECT payload_json FROM events WHERE job_id = ? AND event_type = 'downloaded'", (job_id,)
        ).fetchall()
        if not keyword:
            return len(rows)
        return sum(1 for row in rows if json.loads(row["payload_json"] or "{}").get("keyword") == keyword)

    def completed_keyword_count(self, job_id: int) -> int:
        rows = self.connection.execute(
            "SELECT metadata_json FROM job_inputs WHERE job_id = ? AND status = 'completed'", (job_id,)
        ).fetchall()
        return sum(1 for row in rows if json.loads(row["metadata_json"] or "{}").get("keyword"))

    def ensure_crawl_seed(self, job_id: int, input_id: int, url: str) -> None:
        now = time.time()
        self.connection.execute(
            "INSERT OR IGNORE INTO crawl_pages(job_id, input_id, url, depth, created_at, updated_at) VALUES (?, ?, ?, 0, ?, ?)",
            (job_id, input_id, url, now, now),
        )
        self.connection.execute("UPDATE crawl_pages SET status = 'queued' WHERE input_id = ? AND status = 'running'", (input_id,))
        self.connection.commit()

    def add_crawl_page(self, job_id: int, input_id: int, url: str, depth: int, max_pages: int) -> bool:
        count = self.connection.execute("SELECT COUNT(*) AS n FROM crawl_pages WHERE input_id = ?", (input_id,)).fetchone()["n"]
        if int(count) >= max(1, int(max_pages)):
            return False
        now = time.time()
        cursor = self.connection.execute(
            "INSERT OR IGNORE INTO crawl_pages(job_id, input_id, url, depth, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            (job_id, input_id, url, depth, now, now),
        )
        self.connection.commit()
        return cursor.rowcount > 0

    def next_crawl_page(self, input_id: int):
        row = self.connection.execute(
            "SELECT * FROM crawl_pages WHERE input_id = ? AND status = 'queued' ORDER BY id LIMIT 1", (input_id,)
        ).fetchone()
        if not row:
            return None
        self.connection.execute("UPDATE crawl_pages SET status = 'running', updated_at = ? WHERE id = ?", (time.time(), row["id"]))
        self.connection.commit()
        return dict(row)

    def set_crawl_page_status(self, page_id: int, status: str, error: str = "") -> None:
        if status not in {"queued", "running", "completed", "failed"}:
            raise ValueError("unsupported crawl page status")
        self.connection.execute(
            "UPDATE crawl_pages SET status = ?, error = ?, updated_at = ? WHERE id = ?", (status, error, time.time(), page_id)
        )
        self.connection.commit()

    def crawl_page_counts(self, input_id: int):
        rows = self.connection.execute(
            "SELECT status, COUNT(*) AS n FROM crawl_pages WHERE input_id = ? GROUP BY status", (input_id,)
        ).fetchall()
        counts = {row["status"]: int(row["n"]) for row in rows}
        return {key: counts.get(key, 0) for key in ("queued", "running", "completed", "failed")}

    def job_progress(self, job_id: int) -> Dict[str, int]:
        rows = self.connection.execute(
            "SELECT status, COUNT(*) AS count FROM job_inputs WHERE job_id = ? GROUP BY status",
            (job_id,),
        ).fetchall()
        counts = {row["status"]: int(row["count"]) for row in rows}
        return {
            "total": sum(counts.values()),
            "queued": counts.get("queued", 0) + counts.get("running", 0) + counts.get("retry", 0),
            "completed": counts.get("completed", 0),
            "failed": counts.get("failed", 0) + counts.get("retry", 0),
            "blocked": counts.get("blocked", 0),
        }

    def recent_events(self, job_id: int, limit: int = 100):
        rows = self.connection.execute(
            "SELECT * FROM events WHERE job_id = ? ORDER BY id DESC LIMIT ?",
            (job_id, max(1, min(int(limit), 1000))),
        ).fetchall()
        return [dict(row) | {"payload": json.loads(row["payload_json"] or "{}")} for row in rows]

    def job_detail(self, job_id: int) -> Optional[Dict[str, Any]]:
        job = self.get_job(job_id)
        if not job:
            return None
        config = json.loads(job["config_json"] or "{}")
        events = self.connection.execute(
            "SELECT event_type, level, message, payload_json, created_at FROM events WHERE job_id = ? ORDER BY id",
            (job_id,),
        ).fetchall()
        counts = {"pages_scanned": 0, "pages_queued": 0, "discovered": 0, "filtered": 0,
                  "downloaded": 0, "duplicates": 0, "failures": 0}
        blocking_reason = ""
        current_keyword = ""
        keyword_index = 0
        current_throttle_delay = 0.0
        for event in events:
            payload = json.loads(event["payload_json"] or "{}")
            event_type = event["event_type"]
            if event_type == "page_scanned":
                counts["pages_scanned"] += 1
            elif event_type == "page_queued":
                counts["pages_queued"] += 1
            elif event_type == "discovered":
                counts["discovered"] += int(payload.get("count", 0))
            elif event_type == "filtered":
                counts["filtered"] += int(payload.get("count", 0))
            elif event_type == "downloaded":
                counts["downloaded"] += 1
            elif event_type == "duplicate":
                counts["duplicates"] += 1
            elif event_type == "keyword_started":
                current_keyword = str(payload.get("keyword", ""))
                keyword_index = int(payload.get("keyword_index", 0))
            if event_type == "request" and "throttle_delay" in payload:
                current_throttle_delay = float(payload.get("throttle_delay", 0.0))
            if event["level"] == "error":
                counts["failures"] += 1
            if event_type == "blocked_access":
                blocking_reason = event["message"]
        target = max(1, int(config.get("target_count", 100)))
        duration = max(0.0, ((job.get("finished_at") or time.time()) - job["started_at"])) if job.get("started_at") else 0.0
        rate = counts["downloaded"] / (duration / 60.0) if duration else 0.0
        remaining = max(0, target - counts["downloaded"])
        if blocking_reason:
            phase = "blocked"
        elif job["status"] in {"completed", "partial", "failed", "cancelled", "paused"}:
            phase = job["status"]
        elif counts["downloaded"]:
            phase = "downloading"
        elif counts["pages_scanned"]:
            phase = "discovering"
        else:
            phase = "queued" if job["status"] == "queued" else "starting"
        page_rows = self.connection.execute(
            "SELECT status, COUNT(*) AS n FROM crawl_pages WHERE job_id = ? GROUP BY status", (job_id,)
        ).fetchall()
        page_counts = {row["status"]: int(row["n"]) for row in page_rows}
        checkpoint_pages = {key: page_counts.get(key, 0) for key in ("queued", "running", "completed", "failed")}
        progress = {
            **self.job_progress(job_id), **counts, "phase": phase,
            "target_count": target,
            "percent": round(min(100.0, counts["downloaded"] * 100.0 / target), 1),
            "images_per_minute": rate,
            "eta_seconds": remaining / (rate / 60.0) if rate else None,
            "blocking_reason": blocking_reason,
            "current_keyword": current_keyword,
            "keyword_index": keyword_index,
            "keyword_rotation_size": int(config.get("keyword_rotation_size", 150)),
            "diversity_enabled": bool(config.get("diversity_enabled", False)),
            "crawl_profile": str(config.get("crawl_profile", "balanced")),
            "robots_txt_obey": bool(config.get("robots_txt_obey", False)),
            "current_throttle_delay": current_throttle_delay,
            "checkpoint_pages": checkpoint_pages,
        }
        return dict(job) | {"config": config, "progress": progress}

    def set_input_status(self, input_id: int, status: str, error: str = "") -> None:
        allowed = {"queued", "running", "retry", "completed", "failed", "blocked"}
        if status not in allowed:
            raise ValueError("unsupported input status")
        self.connection.execute(
            """UPDATE job_inputs
               SET attempts = attempts + CASE WHEN ? = 'running' AND status != 'running' THEN 1 ELSE 0 END,
                   status = ?, error = ?
               WHERE id = ?""",
            (status, status, error, input_id),
        )
        self.connection.commit()

    def find_asset(self, sha256: str) -> Optional[Dict[str, Any]]:
        row = self.connection.execute("SELECT * FROM assets WHERE sha256 = ?", (sha256,)).fetchone()
        return dict(row) if row else None

    def search_assets(self, category: str = "", tag: str = "", site: str = "", min_width: int = 0, min_height: int = 0):
        clauses = ["a.width >= ?", "a.height >= ?"]
        params: list[Any] = [max(0, min_width), max(0, min_height)]
        joins = []
        if category:
            joins.append("JOIN asset_categories ac ON ac.asset_id = a.id JOIN categories c ON c.id = ac.category_id")
            clauses.append("c.name = ?")
            params.append(category)
        if tag:
            joins.append("JOIN asset_tags at ON at.asset_id = a.id JOIN tags t ON t.id = at.tag_id")
            clauses.append("t.name = ?")
            params.append(tag)
        if site:
            joins.append("JOIN asset_sources ass ON ass.asset_id = a.id JOIN sources s ON s.id = ass.source_id")
            clauses.append("s.site = ?")
            params.append(site)
        sql = "SELECT DISTINCT a.* FROM assets a " + " ".join(joins) + " WHERE " + " AND ".join(clauses) + " ORDER BY a.id DESC"
        return [dict(row) for row in self.connection.execute(sql, params).fetchall()]

    def site_report(self) -> Dict[str, Dict[str, Any]]:
        return self.report(None)["sites"]

    def dataset_statistics(self) -> Dict[str, Any]:
        """Return bounded, read-only aggregates for the local dataset dashboard."""
        assets = [dict(row) for row in self.connection.execute(
            "SELECT local_path, width, height, file_size FROM assets"
        ).fetchall()]
        total = len(assets)
        verified = sum(1 for asset in assets if Path(asset["local_path"]).is_file())
        total_bytes = sum(int(asset["file_size"] or 0) for asset in assets)
        average_width = round(sum(int(asset["width"] or 0) for asset in assets) / total) if total else 0
        average_height = round(sum(int(asset["height"] or 0) for asset in assets) / total) if total else 0
        distributions = {
            "categories": self._named_distribution(
                "SELECT COALESCE(c.name, '未分类') AS name, COUNT(*) AS count FROM assets a "
                "LEFT JOIN asset_categories ac ON ac.asset_id = a.id LEFT JOIN categories c ON c.id = ac.category_id "
                "GROUP BY name"
            ),
            "tags": self._named_distribution(
                "SELECT t.name AS name, COUNT(*) AS count FROM asset_tags at JOIN tags t ON t.id = at.tag_id GROUP BY t.name"
            ),
            "sites": self._named_distribution(
                "SELECT s.site AS name, COUNT(DISTINCT ass.asset_id) AS count FROM asset_sources ass "
                "JOIN sources s ON s.id = ass.source_id WHERE s.site != '' GROUP BY s.site"
            ),
            "quality": self._named_distribution(
                "SELECT quality_status AS name, COUNT(*) AS count FROM assets GROUP BY quality_status"
            ),
            "mime_types": self._named_distribution(
                "SELECT mime_type AS name, COUNT(*) AS count FROM assets GROUP BY mime_type"
            ),
            "orientation": self._named_distribution(
                "SELECT CASE WHEN width = height THEN '方形' WHEN width > height THEN '横版' ELSE '竖版' END AS name, "
                "COUNT(*) AS count FROM assets WHERE width > 0 AND height > 0 GROUP BY name"
            ),
            "resolution": self._named_distribution(
                "SELECT CASE WHEN width >= 1600 AND height >= 1000 THEN '高清' "
                "WHEN width < 640 OR height < 480 THEN '低分辨率' ELSE '标准' END AS name, COUNT(*) AS count "
                "FROM assets GROUP BY name"
            ),
        }
        job_rows = self._named_distribution("SELECT status AS name, COUNT(*) AS count FROM jobs GROUP BY status")
        completed_jobs = self.connection.execute(
            "SELECT started_at, finished_at FROM jobs WHERE started_at IS NOT NULL AND finished_at IS NOT NULL"
        ).fetchall()
        duration = sum(max(0.0, float(row["finished_at"]) - float(row["started_at"])) for row in completed_jobs)
        downloaded = self.connection.execute(
            "SELECT COUNT(*) AS count FROM events WHERE event_type = 'downloaded'"
        ).fetchone()["count"]
        return {
            "assets": {"total": total, "verified": verified, "missing": total - verified, "bytes": total_bytes,
                       "average_width": average_width, "average_height": average_height},
            "distribution": distributions,
            "jobs": job_rows,
            "performance": {"historical_images_per_minute": downloaded / (duration / 60.0) if duration else 0.0},
        }

    def _named_distribution(self, query: str, limit: int = 20) -> list[Dict[str, Any]]:
        rows = self.connection.execute(
            f"SELECT name, count FROM ({query}) "
            "ORDER BY count DESC, CASE WHEN name IN ('未分类', '未标记') THEN 1 ELSE 0 END, name ASC LIMIT ?",
            (limit,),
        ).fetchall()
        return [{"name": str(row["name"] or "未标记"), "count": int(row["count"])} for row in rows]

    def upsert_asset(self, sha256: str, local_path: str, mime_type: str, width: int, height: int, file_size: int):
        row = self.connection.execute("SELECT id FROM assets WHERE sha256 = ?", (sha256,)).fetchone()
        if row:
            return int(row["id"]), False
        cursor = self.connection.execute(
            "INSERT INTO assets(sha256, local_path, mime_type, width, height, file_size, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (sha256, local_path, mime_type, width, height, file_size, time.time()),
        )
        self.connection.commit()
        return int(cursor.lastrowid), True

    def update_asset_analysis(self, asset_id: int, width: int, height: int, quality_status: str, perceptual_hash: str = "") -> None:
        self.connection.execute(
            "UPDATE assets SET width = ?, height = ?, quality_status = ?, perceptual_hash = ? WHERE id = ?",
            (width, height, quality_status, perceptual_hash, asset_id),
        )
        self.connection.commit()

    def edit_asset(self, asset_id: int, category: str = "", tags: Optional[Iterable[str]] = None, quality_status: str = "") -> None:
        if quality_status:
            self.connection.execute("UPDATE assets SET quality_status = ? WHERE id = ?", (quality_status, asset_id))
        if category:
            self.assign_category(asset_id, self.add_category(category))
        if tags is not None:
            for tag in tags:
                self.assign_tag(asset_id, self.add_tag(tag))
        self.connection.commit()

    def merge_tag(self, old_name: str, new_name: str) -> None:
        old = self.connection.execute("SELECT id FROM tags WHERE name = ?", (old_name,)).fetchone()
        new_id = self.add_tag(new_name)
        if old:
            self.connection.execute("INSERT OR IGNORE INTO asset_tags(asset_id, tag_id) SELECT asset_id, ? FROM asset_tags WHERE tag_id = ?", (new_id, old["id"]))
            self.connection.execute("DELETE FROM asset_tags WHERE tag_id = ?", (old["id"],))
            self.connection.execute("DELETE FROM tags WHERE id = ?", (old["id"],))
            self.connection.commit()

    def delete_tag(self, name: str) -> None:
        row = self.connection.execute("SELECT id FROM tags WHERE name = ?", (name,)).fetchone()
        if row:
            self.connection.execute("DELETE FROM asset_tags WHERE tag_id = ?", (row["id"],))
            self.connection.execute("DELETE FROM tags WHERE id = ?", (row["id"],))
            self.connection.commit()

    def add_rule(self, name: str, rule: Dict[str, Any]) -> int:
        cursor = self.connection.execute("INSERT INTO rules(name, rule_json, created_at) VALUES (?, ?, ?)", (name, json.dumps(rule, ensure_ascii=False), time.time()))
        self.connection.commit()
        return int(cursor.lastrowid)

    def list_rules(self):
        return [dict(row) for row in self.connection.execute("SELECT id, name, rule_json, enabled FROM rules ORDER BY id").fetchall()]

    def set_rule_enabled(self, rule_id: int, enabled: bool) -> None:
        self.connection.execute("UPDATE rules SET enabled = ? WHERE id = ?", (1 if enabled else 0, rule_id))
        self.connection.commit()

    def find_similar_assets(self, perceptual_hash: str, max_distance: int = 6, exclude_asset_id: int = 0):
        from image_collector.quality import hamming_distance
        rows = self.connection.execute("SELECT * FROM assets WHERE perceptual_hash != '' AND id != ?", (exclude_asset_id,)).fetchall()
        return [dict(row) | {"distance": hamming_distance(perceptual_hash, row["perceptual_hash"])} for row in rows if hamming_distance(perceptual_hash, row["perceptual_hash"]) <= max_distance]

    def enqueue_review(self, asset_id: Optional[int], reason: str, details: Optional[Dict[str, Any]] = None) -> None:
        self.connection.execute(
            "INSERT OR IGNORE INTO review_queue(asset_id, reason, details_json, created_at) VALUES (?, ?, ?, ?)",
            (asset_id, reason, json.dumps(details or {}, ensure_ascii=False), time.time()),
        )
        self.connection.commit()

    def list_reviews(self, status: str = "pending"):
        return [dict(row) for row in self.connection.execute("SELECT * FROM review_queue WHERE status = ? ORDER BY id DESC", (status,)).fetchall()]

    def resolve_review(self, review_id: int, status: str = "resolved") -> None:
        self.connection.execute("UPDATE review_queue SET status = ? WHERE id = ?", (status, review_id))
        self.connection.commit()

    def bulk_assign(self, asset_ids: Iterable[int], category: str = "", tags: Iterable[str] = ()) -> int:
        ids = list(dict.fromkeys(int(item) for item in asset_ids))
        category_id = self.add_category(category) if category else None
        tag_ids = [self.add_tag(tag) for tag in tags if tag]
        for asset_id in ids:
            if category_id:
                self.assign_category(asset_id, category_id)
            for tag_id in tag_ids:
                self.assign_tag(asset_id, tag_id)
        return len(ids)

    def upsert_source(self, data: Dict[str, Any]) -> int:
        self.connection.execute(
            """INSERT INTO sources(site, source_url, canonical_url, site_item_id, title, description, author, published_at, raw_metadata)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(source_url) DO UPDATE SET title=excluded.title, description=excluded.description,
               author=excluded.author, raw_metadata=excluded.raw_metadata""",
            (data.get("site", ""), data["source_url"], data.get("canonical_url", ""), data.get("site_item_id", ""),
             data.get("title", ""), data.get("description", ""), data.get("author", ""), data.get("published_at", ""),
             json.dumps(data.get("raw_metadata", {}), ensure_ascii=False)),
        )
        row = self.connection.execute("SELECT id FROM sources WHERE source_url = ?", (data["source_url"],)).fetchone()
        self.connection.commit()
        return int(row["id"])

    def link_asset_source(self, asset_id: int, source_id: int, media_url: str, source_index: int = 0, keyword: str = "", resolution: str = "") -> None:
        self.connection.execute(
            "INSERT OR IGNORE INTO asset_sources(asset_id, source_id, source_media_url, source_index, keyword, resolution_at_download) VALUES (?, ?, ?, ?, ?, ?)",
            (asset_id, source_id, media_url, source_index, keyword, resolution),
        )
        self.connection.commit()

    def add_category(self, name: str, parent_id: Optional[int] = None) -> int:
        self.connection.execute("INSERT OR IGNORE INTO categories(name, parent_id) VALUES (?, ?)", (name, parent_id))
        row = self.connection.execute("SELECT id FROM categories WHERE name = ?", (name,)).fetchone()
        self.connection.commit()
        return int(row["id"])

    def add_tag(self, name: str) -> int:
        self.connection.execute("INSERT OR IGNORE INTO tags(name) VALUES (?)", (name,))
        row = self.connection.execute("SELECT id FROM tags WHERE name = ?", (name,)).fetchone()
        self.connection.commit()
        return int(row["id"])

    def assign_category(self, asset_id: int, category_id: int) -> None:
        self.connection.execute("INSERT OR REPLACE INTO asset_categories(asset_id, category_id) VALUES (?, ?)", (asset_id, category_id))
        self.connection.commit()

    def assign_tag(self, asset_id: int, tag_id: int) -> None:
        self.connection.execute("INSERT OR IGNORE INTO asset_tags(asset_id, tag_id) VALUES (?, ?)", (asset_id, tag_id))
        self.connection.commit()

    def add_event(self, level: str, event_type: str, message: str, job_id: Optional[int] = None, site: str = "", payload: Optional[Dict[str, Any]] = None) -> None:
        self.connection.execute("INSERT INTO events(job_id, site, level, event_type, message, payload_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                                (job_id, site, level, event_type, message, json.dumps(payload or {}, ensure_ascii=False), time.time()))
        self.connection.commit()

    def report(self, job_id: Optional[int] = None) -> Dict[str, Any]:
        where = "WHERE job_id = ?" if job_id is not None else ""
        params = (job_id,) if job_id is not None else ()
        row = self.connection.execute(
            f"SELECT COUNT(*) AS events, SUM(CASE WHEN event_type='downloaded' THEN 1 ELSE 0 END) AS downloaded, SUM(CASE WHEN level='error' THEN 1 ELSE 0 END) AS failed, SUM(CASE WHEN event_type='downloaded' THEN json_extract(payload_json, '$.bytes') ELSE 0 END) AS bytes FROM events {where}", params
        ).fetchone()
        job = self.get_job(job_id) if job_id is not None else None
        duration = 0.0
        if job and job.get("started_at"):
            duration = max(0.0, (job.get("finished_at") or time.time()) - job["started_at"])
        downloaded = int(row["downloaded"] or 0)
        total_bytes = int(row["bytes"] or 0)
        report = {"job_id": job_id, "status": job.get("status") if job else "all", "events": int(row["events"] or 0), "downloaded": downloaded,
                  "failed": int(row["failed"] or 0), "bytes": total_bytes, "duration_seconds": duration,
                  "images_per_minute": downloaded / (duration / 60) if duration else 0.0,
                  "megabytes_per_minute": (total_bytes / 1048576) / (duration / 60) if duration else 0.0,
                  "sites": {}}
        site_where = "WHERE site != ''" + (" AND job_id = ?" if job_id is not None else "")
        site_params = (job_id,) if job_id is not None else ()
        site_names = self.connection.execute(f"SELECT DISTINCT site FROM events {site_where}", site_params).fetchall()
        for site_row in site_names:
            site = site_row["site"]
            site_events = self.connection.execute(
                f"SELECT event_type, level, payload_json, created_at, message FROM events {site_where} AND site = ? ORDER BY created_at",
                site_params + (site,),
            ).fetchall()
            site_downloaded = sum(1 for item in site_events if item["event_type"] == "downloaded")
            site_duplicates = sum(1 for item in site_events if item["event_type"] == "duplicate")
            site_requests = sum(1 for item in site_events if item["event_type"] == "request")
            site_skipped = sum(1 for item in site_events if item["event_type"] in {"low_resolution", "skipped"})
            site_discovered = sum(int(json.loads(item["payload_json"]).get("count", 0)) for item in site_events if item["event_type"] == "discovered")
            site_bytes = sum(int(json.loads(item["payload_json"]).get("bytes", 0)) for item in site_events if item["event_type"] in {"downloaded", "duplicate"})
            failure_reasons: Dict[str, int] = {}
            response_times = []
            retry_count = 0
            for item in site_events:
                payload = json.loads(item["payload_json"])
                if "response_ms" in payload:
                    response_times.append(float(payload["response_ms"]))
                retry_count += max(0, int(payload.get("attempts", 1)) - 1)
                if item["level"] != "error":
                    continue
                reason = item["event_type"]
                failure_reasons[reason] = failure_reasons.get(reason, 0) + 1
            if site_events:
                site_duration = max(0.0, site_events[-1]["created_at"] - site_events[0]["created_at"])
                site_duration = max(site_duration, 0.001)
            else:
                site_duration = 0.0
            report["sites"][site] = {
                "events": len(site_events), "discovered": site_discovered, "downloaded": site_downloaded,
                "duplicates": site_duplicates, "requests": site_requests, "skipped": site_skipped, "retries": retry_count,
                "failed": sum(failure_reasons.values()), "bytes": site_bytes,
                "duration_seconds": site_duration, "images_per_minute": site_downloaded / (site_duration / 60) if site_duration else 0.0,
                "megabytes_per_minute": (site_bytes / 1048576) / (site_duration / 60) if site_duration else 0.0,
                "success_rate": site_downloaded / max(1, site_downloaded + sum(failure_reasons.values())),
                "valid_image_rate": site_downloaded / max(1, site_downloaded + site_skipped + site_duplicates),
                "average_response_ms": sum(response_times) / len(response_times) if response_times else 0.0,
                "recent_5m_images_per_minute": self._window_rate(site_events, 300),
                "peak_images_per_minute": self._peak_minute_rate(site_events),
                "failure_reasons": failure_reasons,
            }
        return report

    @staticmethod
    def _window_rate(events, seconds: int) -> float:
        if not events:
            return 0.0
        end = events[-1]["created_at"]
        count = sum(1 for item in events if item["event_type"] == "downloaded" and item["created_at"] >= end - seconds)
        span = min(seconds, max(1.0, end - events[0]["created_at"]))
        return count / (span / 60)

    @staticmethod
    def _peak_minute_rate(events) -> float:
        buckets: Dict[int, int] = {}
        for item in events:
            if item["event_type"] == "downloaded":
                minute = int(item["created_at"] // 60)
                buckets[minute] = buckets.get(minute, 0) + 1
        return float(max(buckets.values(), default=0))

    def export_assets(self, output: Path, fmt: str = "jsonl") -> None:
        rows = self.export_rows()
        output.parent.mkdir(parents=True, exist_ok=True)
        if fmt == "csv":
            with output.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=rows[0].keys() if rows else ["id"])
                writer.writeheader()
                writer.writerows(rows)
        else:
            with output.open("w", encoding="utf-8") as handle:
                for row in rows:
                    handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    def export_rows(self):
        rows = self.connection.execute(
            """
            SELECT a.*,
                   COALESCE((SELECT c.name FROM asset_categories ac JOIN categories c ON c.id=ac.category_id WHERE ac.asset_id=a.id), '') AS category,
                   COALESCE((SELECT GROUP_CONCAT(name, '|') FROM (SELECT t.name AS name FROM asset_tags at JOIN tags t ON t.id=at.tag_id WHERE at.asset_id=a.id ORDER BY at.rowid)), '') AS tags,
                   COALESCE((SELECT GROUP_CONCAT(source_url, '|') FROM (SELECT DISTINCT s.source_url AS source_url FROM asset_sources ass JOIN sources s ON s.id=ass.source_id WHERE ass.asset_id=a.id ORDER BY s.id)), '') AS source_urls,
                   COALESCE((SELECT GROUP_CONCAT(source_media_url, '|') FROM (SELECT DISTINCT source_media_url FROM asset_sources WHERE asset_id=a.id ORDER BY source_media_url)), '') AS source_media_urls
            FROM assets a ORDER BY a.id
            """
        ).fetchall()
        return [dict(row) for row in rows]
