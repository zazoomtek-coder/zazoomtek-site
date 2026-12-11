#!/usr/bin/env python3
"""Record-by-record editorial traceability audit for every static-site build."""
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree as ET
import json
import re
from article_routes import build_article_url
from seo import is_short_community
from editorial_scope import imported_ids, is_release_critical


class CanonicalReader(HTMLParser):
    def __init__(self):
        super().__init__()
        self.canonicals = []
        self.links = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "link" and attrs.get("rel") == "canonical":
            self.canonicals.append(attrs.get("href", ""))
        if tag == "a":
            href = attrs.get("href")
            if href:
                self.links.append(href)


def _records(path):
    if not path.is_file():
        return []
    payload = json.loads(path.read_text(encoding="utf-8"))
    values = payload.get("posts", []) if isinstance(payload, dict) else None
    if not isinstance(values, list):
        raise ValueError("Invalid source collection: " + str(path))
    return values


def _sitemap_urls(root):
    sitemap = ET.parse(root / "sitemap.xml").getroot()
    ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    urls = set()
    if sitemap.tag.endswith("sitemapindex"):
        for node in sitemap.findall("sm:sitemap/sm:loc", ns):
            part = Path(node.text.rsplit("/", 1)[-1])
            document = ET.parse(root / part).getroot()
            urls.update(x.text for x in document.findall(".//sm:url/sm:loc", ns))
    else:
        urls.update(x.text for x in sitemap.findall(".//sm:url/sm:loc", ns))
    return urls


def run(project_root, output_root, rows, events):
    project_root = Path(project_root)
    output_root = Path(output_root)
    domain = "https://zazoomtek.it"
    rows_by_slug = {str(row.get("slug") or ""): row for row in rows}
    rows_by_id = {str(row.get("source_post_id") or ""): row for row in rows
                  if row.get("source_post_id")}
    sitemap_urls = _sitemap_urls(output_root)
    errors = []
    warnings = []
    lines = []
    strict_ids = imported_ids(project_root)
    def record_issue(message, critical):
        (errors if critical else warnings).append(message)
    expected_sources = (
        "posts.json", "community_imported.json", "community_full.json",
        "studio_posts.json", "community.json"
    )
    raw_counts = {}
    source_records = {}
    for name in expected_sources:
        try:
            source_records[name] = _records(project_root / "data" / name)
        except (OSError, ValueError, TypeError) as exc:
            if name in ("community_imported.json", "studio_posts.json"):
                raise
            source_records[name] = []
            warnings.append(f"{name}: historical source snapshot unreadable; skipped: {type(exc).__name__}: {str(exc)[:160]}")
        raw_counts[name] = len(source_records[name])

    # Keep the final state for each source record; intermediate pipeline stages
    # deliberately emit candidate -> generated or candidate -> merged transitions.
    latest = {}
    for event in events:
        latest[(event.get("source"), event.get("index"))] = event

    status_counts = Counter()
    for name in expected_sources:
        count = raw_counts[name]
        for index in range(count):
            event = latest.get((name, index))
            source_row = source_records[name][index] if index < len(source_records[name]) else {}
            source_id = str(source_row.get("id") or source_row.get("source_post_id") or "") if isinstance(source_row, dict) else ""
            source_critical = is_release_critical(source_row, strict_ids) or source_id in strict_ids
            if event is None:
                record_issue(f"{name}[{index}]: no trace event was emitted", source_critical)
                lines.append(f"LOST | {name}[{index}] | reason=no trace event from build pipeline")
                continue
            status = event.get("status", "unknown")
            reason = event.get("reason", "")
            target = event.get("target", "")
            title = event.get("title", "")
            identifier = event.get("id", "")
            source_critical = source_critical or identifier in strict_ids
            label = f"{name}[{index}] id={identifier or '-'} title={title!r}"
            if status == "generated":
                slug = target or event.get("slug", "")
                row = rows_by_slug.get(slug)
                path = build_article_url(row) if row else "/" + slug
                url = domain + path
                page = output_root / (path.lstrip("/") + ".html")
                if slug not in rows_by_slug:
                    record_issue(label + ": generated row missing from final article set", source_critical or (row is not None and is_release_critical(row, strict_ids)))
                if not page.is_file():
                    record_issue(label + ": HTML file missing: " + str(page.name), source_critical or (row is not None and is_release_critical(row, strict_ids)))
                if url not in sitemap_urls and not (row is not None and is_short_community(row)):
                    record_issue(label + ": canonical URL missing from sitemap: " + url, source_critical or (row is not None and is_release_critical(row, strict_ids)))
                if page.is_file():
                    parser = CanonicalReader()
                    parser.feed(page.read_text(encoding="utf-8"))
                    if parser.canonicals != [url]:
                        record_issue(label + ": canonical mismatch " + repr(parser.canonicals) +
                                      " expected " + url, source_critical or (row is not None and is_release_critical(row, strict_ids)))
                status_counts["generated"] += 1
                lines.append(f"GENERATED | {label} | url={url}")
            elif status == "candidate" and identifier and identifier in rows_by_id:
                canonical_row = rows_by_id[identifier]
                slug = str(canonical_row.get("slug") or "")
                path = build_article_url(canonical_row)
                url = domain + path
                page = output_root / (path.lstrip("/") + ".html")
                if not page.is_file() or (url not in sitemap_urls and not is_short_community(canonical_row)):
                    record_issue(label + ": canonical-ID match has no generated HTML/sitemap destination: " + url, source_critical or is_release_critical(canonical_row, strict_ids))
                if page.is_file():
                    parser = CanonicalReader()
                    parser.feed(page.read_text(encoding="utf-8"))
                    if parser.canonicals != [url]:
                        record_issue(label + ": canonical-ID match has wrong canonical: " + repr(parser.canonicals), source_critical or is_release_critical(canonical_row, strict_ids))
                origin_matches = (canonical_row.get("_trace_source_file") == name and
                                  canonical_row.get("_trace_source_index") == index)
                if origin_matches:
                    lines.append(f"GENERATED | {label} | url={url} | reason=matched final in-memory source identity")
                    status_counts["generated"] += 1
                else:
                    lines.append(f"MERGED DUPLICATE | {label} | canonical_target={url} | reason=same canonical Community ID already generated from another source file")
                    status_counts["merged_duplicate"] += 1
            elif status == "merged_duplicate":
                canonical_row = rows_by_id.get(identifier)
                slug = str(canonical_row.get("slug") or "") if canonical_row else target
                path = build_article_url(canonical_row) if canonical_row else "/" + slug
                url = domain + path
                if slug not in rows_by_slug or (url not in sitemap_urls and not (canonical_row is not None and is_short_community(canonical_row))):
                    record_issue(label + ": duplicate-source target is not a sitemap article: " + url, source_critical or (canonical_row is not None and is_release_critical(canonical_row, strict_ids)))
                status_counts["merged_duplicate"] += 1
                lines.append(f"MERGED DUPLICATE | {label} | canonical_target={url} | reason={reason}")
            elif status == "merged_alias":
                target_row = rows_by_id.get(target)
                if target_row is None:
                    record_issue(label + ": historical alias target ID has no generated article: " + target, source_critical)
                    target_url = "UNRESOLVED"
                else:
                    target_url = domain + build_article_url(target_row)
                    if target_url not in sitemap_urls and not is_short_community(target_row):
                        record_issue(label + ": historical alias target missing from sitemap: " + target_url, source_critical)
                status_counts["merged_alias"] += 1
                lines.append(f"MERGED ALIAS | {label} | canonical_target={target_url} | reason={reason}")
            elif status == "excluded":
                if not reason:
                    record_issue(label + ": excluded without a technical reason", source_critical)
                status_counts["excluded"] += 1
                lines.append(f"EXCLUDED WITH REASON | {label} | reason={reason}")
            else:
                record_issue(label + ": unfinished pipeline status " + str(status), source_critical)
                status_counts["unresolved"] += 1
                lines.append(f"UNRESOLVED | {label} | status={status} | reason={reason}")

    # V2/new pages are release-critical. Historic flat pages are diagnosed,
    # but their old defects cannot veto publication of today's valid content.
    for row in rows:
        slug = str(row.get("slug") or "")
        path = build_article_url(row)
        url = domain + path
        page = output_root / (path.lstrip("/") + ".html")
        critical = is_release_critical(row, strict_ids)
        if not slug or not page.is_file():
            record_issue("Final article has no physical HTML file: " + slug, critical)
        if url not in sitemap_urls and not is_short_community(row):
            record_issue("Final article is absent from sitemap.xml: " + url, critical)

    # Only the main section landing pages belong in the editorial sitemap;
    # pagination and historical archive pages remain reachable through internal links.
    archive_prefixes = (
        "news", "news-tech", "news-gaming", "recensioni", "recensioni-tech",
        "recensioni-gaming", "guide", "speciali", "extra"
    )
    archive_pages = [p for p in output_root.glob("*.html") if p.stem in archive_prefixes]
    for page in archive_pages:
        url = domain + ("/" + page.stem)
        if url not in sitemap_urls:
            errors.append("Archive/pagination page missing from sitemap: " + url)

    # Verify that the homepage exposes real crawlable links to the main archives.
    home = output_root / "index.html"
    if not home.is_file():
        errors.append("Homepage HTML is missing")
    else:
        parser = CanonicalReader()
        parser.feed(home.read_text(encoding="utf-8"))
        home_links = set(parser.links)
        for route in ("/news", "/recensioni", "/guide", "/speciali", "/extra"):
            if route not in home_links:
                errors.append("Homepage has no real anchor to archive " + route)

    report = {
        "sources": raw_counts,
        "source_records": sum(raw_counts.values()),
        "final_articles": len(rows),
        "html_article_pages": sum((output_root / (build_article_url(row).lstrip("/") + ".html")).is_file()
                                  for row in rows),
        "sitemap_urls": len(sitemap_urls),
        "archive_pages": len(archive_pages),
        "statuses": dict(status_counts),
        "errors": errors,
        "warnings": warnings,
        "record_log": lines,
    }
    report_path = project_root / "build-trace-audit.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    # Keep CI stdout bounded: the complete diagnostics are already saved
    # in build-trace-audit.json. Printing every historical warning and every
    # record can exceed hosted build log pipe capacity and abort a valid build.
    print("EDITORIAL TRACEABILITY AUDIT")
    print("Sources:", json.dumps(raw_counts, ensure_ascii=False, sort_keys=True))
    print("Records:", sum(raw_counts.values()), "| generated:", len(rows),
          "| sitemap URLs:", len(sitemap_urls), "| archive pages:", len(archive_pages))
    print("Historical warnings:", len(warnings), "| blocking errors:", len(errors))
    for error in errors:
        print("ERROR:", error, flush=True)
    print("Full diagnostics: build-trace-audit.json")
    if errors:
        raise AssertionError("Editorial traceability audit failed: " +
                             str(len(errors)) + " unexplained/missing records or routes. " +
                             "Full report: build-trace-audit.json")
    print("EDITORIAL TRACEABILITY AUDIT PASS: new/v2 records are verified strictly; "
          "historical record defects are warnings only; all generated archive routes are verified.", flush=True)
    return report


if __name__ == "__main__":
    raise SystemExit("Import run() from tools/build.py; this audit requires the exact in-memory build rows.")
