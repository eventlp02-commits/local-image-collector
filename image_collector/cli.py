from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from image_collector.catalog import Catalog
from image_collector.credentials import CredentialStore
from image_collector.inputs import keyword_to_url, load_inputs
from image_collector.models import JobConfig
from image_collector.policy import compile_policy
from image_collector.worker import Worker
from image_collector.web import serve


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="image-collector")
    parser.add_argument("--db", default="outputs/image_collector/catalog.sqlite3")
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init")
    init.set_defaults(handler=_init)
    create = sub.add_parser("job-create")
    create.add_argument("--name", required=True)
    create.add_argument("--url", action="append", default=[])
    create.add_argument("--url-file")
    create.add_argument("--keyword", action="append", default=[])
    create.add_argument("--site", choices=("xiaohongshu", "pinterest", "huaban"))
    create.add_argument("--target", type=int, default=100)
    create.add_argument("--output", default="outputs/image_collector/assets")
    create.add_argument("--category", default="")
    create.add_argument("--tag", action="append", default=[])
    create.add_argument("--workers", type=int, default=8)
    create.add_argument("--min-width", type=int, default=0)
    create.add_argument("--min-height", type=int, default=0)
    create.add_argument("--bandwidth", type=int, default=0, help="bytes per second; 0 means unlimited")
    create.add_argument("--credential-ref", default="")
    create.add_argument("--requirement", default="")
    create.add_argument("--image-type", choices=("general", "portrait", "infographic", "illustration"))
    create.add_argument("--orientation", choices=("any", "portrait", "landscape", "square"))
    create.add_argument("--format", action="append", choices=("jpeg", "png", "webp", "gif"), default=[])
    create.add_argument("--include", action="append", default=[])
    create.add_argument("--exclude", action="append", default=[])
    create.add_argument("--max-pages", type=int, default=20)
    create.add_argument("--max-depth", type=int, default=1)
    create.add_argument("--browser-fallback", action="store_true")
    create.add_argument("--crawl-profile", choices=("polite", "balanced", "fast"), default="balanced")
    create.add_argument("--robots", action="store_true", help="obey robots.txt rules and crawl delays")
    create.add_argument("--allow-cross-domain", action="store_true")
    create.add_argument("--background", action="store_true")
    create.set_defaults(handler=_create_job)
    worker = sub.add_parser("worker")
    worker.add_argument("job_id", type=int)
    worker.set_defaults(handler=_run_worker)
    for name, handler in (("status", _status), ("pause", _pause), ("resume", _resume), ("cancel", _cancel)):
        command = sub.add_parser(name)
        command.add_argument("job_id", type=int)
        if name == "status":
            command.add_argument("--json", action="store_true")
        command.set_defaults(handler=handler)
    report = sub.add_parser("report")
    report.add_argument("--job-id", type=int)
    report.add_argument("--json", action="store_true")
    report.set_defaults(handler=_report)
    site_report = sub.add_parser("site-report")
    site_report.add_argument("--json", action="store_true")
    site_report.set_defaults(handler=_site_report)
    search = sub.add_parser("asset-search")
    search.add_argument("--category", default="")
    search.add_argument("--tag", default="")
    search.add_argument("--site", default="")
    search.add_argument("--min-width", type=int, default=0)
    search.add_argument("--min-height", type=int, default=0)
    search.add_argument("--json", action="store_true")
    search.set_defaults(handler=_asset_search)
    export = sub.add_parser("export")
    export.add_argument("output")
    export.add_argument("--format", choices=("jsonl", "csv"), default="jsonl")
    export.set_defaults(handler=_export)
    for name, handler in (("category-add", _category_add), ("tag-add", _tag_add)):
        command = sub.add_parser(name)
        command.add_argument("name")
        command.set_defaults(handler=handler)
    credential_set = sub.add_parser("credential-set")
    credential_set.add_argument("site")
    credential_set.add_argument("--cookie", required=True)
    credential_set.set_defaults(handler=_credential_set)
    credential_delete = sub.add_parser("credential-delete")
    credential_delete.add_argument("reference")
    credential_delete.set_defaults(handler=_credential_delete)
    web = sub.add_parser("web")
    web.add_argument("--host", default="127.0.0.1")
    web.add_argument("--port", type=int, default=8765)
    web.set_defaults(handler=_web)
    return parser


def _catalog(args):
    return Catalog(Path(args.db))


def _init(args):
    _catalog(args).close()
    print(json.dumps({"database": args.db}, ensure_ascii=False))


def _create_job(args):
    urls = list(args.url)
    if args.url_file:
        urls.extend(record.url for record in load_inputs(Path(args.url_file)))
    if args.keyword:
        if not args.site:
            raise SystemExit("--keyword requires --site")
        urls.extend(keyword_to_url(args.site, keyword) for keyword in args.keyword)
    urls = list(dict.fromkeys(urls))
    if not urls:
        raise SystemExit("job-create requires --url or --url-file")
    explicit = {
        "formats": args.format, "include_terms": args.include, "exclude_terms": args.exclude, "max_pages": args.max_pages,
        "max_depth": args.max_depth, "browser_fallback": args.browser_fallback,
        "same_domain_only": not args.allow_cross_domain,
    }
    if args.min_width:
        explicit["min_width"] = args.min_width
    if args.min_height:
        explicit["min_height"] = args.min_height
    if args.image_type:
        explicit["image_type"] = args.image_type
    if args.orientation:
        explicit["orientation"] = args.orientation
    policy = compile_policy(args.requirement, explicit)
    config = JobConfig(name=args.name, target_count=args.target, output_dir=args.output, category=args.category,
                       tags=args.tag, max_workers=args.workers, bandwidth_limit_bps=args.bandwidth,
                       credential_ref=args.credential_ref, crawl_profile=args.crawl_profile,
                       robots_txt_obey=args.robots, **policy.to_config())
    catalog = _catalog(args)
    job_id = catalog.create_job(config.name, config.__dict__, urls)
    if args.background:
        _launch_worker(args.db, job_id, config.output_dir)
    print(json.dumps({"job_id": job_id, "background": args.background}, ensure_ascii=False))


def _run_worker(args):
    catalog = _catalog(args)
    print(json.dumps(Worker(catalog, args.job_id).run(), ensure_ascii=False))


def _status(args):
    catalog = _catalog(args)
    result = catalog.get_job(args.job_id) or {}
    result["progress"] = catalog.job_progress(args.job_id)
    print(json.dumps(result, ensure_ascii=False) if args.json else f"job={args.job_id} status={result.get('status')} progress={result['progress']}")


def _pause(args):
    catalog = _catalog(args)
    catalog.set_job_status(args.job_id, "paused")
    print(json.dumps({"job_id": args.job_id, "status": "paused"}))


def _resume(args):
    catalog = _catalog(args)
    catalog.set_job_status(args.job_id, "running")
    _launch_worker(args.db, args.job_id, "outputs/image_collector/assets")
    print(json.dumps({"job_id": args.job_id, "status": "running", "background": True}))


def _cancel(args):
    catalog = _catalog(args)
    catalog.set_job_status(args.job_id, "cancelled")
    print(json.dumps({"job_id": args.job_id, "status": "cancelled"}))


def _report(args):
    result = _catalog(args).report(args.job_id)
    print(json.dumps(result, ensure_ascii=False) if args.json else "downloaded={downloaded} failed={failed} bytes={bytes} images/min={images_per_minute:.2f} MB/min={megabytes_per_minute:.2f}".format(**result))


def _site_report(args):
    result = _catalog(args).site_report()
    print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else "\n".join(
        f"{site}: downloaded={data['downloaded']} failed={data['failed']} bytes={data['bytes']} images/min={data['images_per_minute']:.2f} MB/min={data['megabytes_per_minute']:.2f}"
        for site, data in sorted(result.items())
    ))


def _asset_search(args):
    result = _catalog(args).search_assets(args.category, args.tag, args.site, args.min_width, args.min_height)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        for row in result:
            print(f"{row['id']}\t{row['local_path']}\t{row['width']}x{row['height']}\t{row['sha256']}")


def _export(args):
    _catalog(args).export_assets(Path(args.output), args.format)
    print(json.dumps({"output": args.output, "format": args.format}))


def _category_add(args):
    catalog = _catalog(args)
    print(json.dumps({"id": catalog.add_category(args.name), "name": args.name}, ensure_ascii=False))


def _tag_add(args):
    catalog = _catalog(args)
    print(json.dumps({"id": catalog.add_tag(args.name), "name": args.name}, ensure_ascii=False))


def _credential_set(args):
    reference = CredentialStore().set(args.site, args.cookie)
    print(json.dumps({"site": args.site, "credential_ref": reference}, ensure_ascii=False))


def _credential_delete(args):
    CredentialStore().delete(args.reference)
    print(json.dumps({"credential_ref": args.reference, "deleted": True}, ensure_ascii=False))


def _web(args):
    print(f"Atlas Collector: http://{args.host}:{args.port}")
    serve(_catalog(args), args.host, args.port)


def _launch_worker(db_path: str, job_id: int, output_dir: str) -> None:
    log_dir = Path(output_dir).parent / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / f"job-{job_id}.log"
    command = (["nice", "-n", "10"] if os.name == "posix" else []) + [sys.executable, "-m", "image_collector", "--db", str(Path(db_path).resolve()), "worker", str(job_id)]
    log_handle = log_path.open("ab")
    subprocess.Popen(command, cwd=str(Path(__file__).resolve().parents[1]), stdout=log_handle, stderr=subprocess.STDOUT, start_new_session=True)
    log_handle.close()


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    args.handler(args)
    return 0
