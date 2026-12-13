"""Sitemap XML parser, URL validator/deduplicator, and incremental manifest diffing."""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlparse
import xml.etree.ElementTree as ET
import httpx


@dataclass(frozen=True)
class SitemapEntry:
    url: str
    lastmod: str = ""


@dataclass(frozen=True)
class SitemapDiff:
    new_entries: list[SitemapEntry]
    changed_entries: list[SitemapEntry]
    unchanged_entries: list[SitemapEntry]
    removed_urls: list[str]


def is_valid_http_url(url: str) -> bool:
    parsed = urlparse(url.strip())
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def parse_sitemap_xml(xml_text: str) -> tuple[list[SitemapEntry], list[str]]:
    """Parse `<urlset>` entries and `<sitemapindex>` child sitemap URLs."""
    root = ET.fromstring(xml_text)
    tag_name = root.tag.lower()

    child_sitemaps: list[str] = []
    entries: list[SitemapEntry] = []
    seen_urls: set[str] = set()

    if tag_name.endswith("sitemapindex"):
        for sm in root:
            if not sm.tag.lower().endswith("sitemap"):
                continue
            loc = ""
            for child in sm:
                if child.tag.lower().endswith("loc") and child.text:
                    loc = child.text.strip()
            if loc and is_valid_http_url(loc) and loc not in seen_urls:
                seen_urls.add(loc)
                child_sitemaps.append(loc)
        return entries, child_sitemaps

    for elem in root:
        if not elem.tag.lower().endswith("url"):
            continue
        loc = ""
        lastmod = ""
        for child in elem:
            ctag = child.tag.lower()
            if ctag.endswith("loc") and child.text:
                loc = child.text.strip()
            elif ctag.endswith("lastmod") and child.text:
                lastmod = child.text.strip()
        if loc and is_valid_http_url(loc) and loc not in seen_urls:
            seen_urls.add(loc)
            entries.append(SitemapEntry(url=loc, lastmod=lastmod))

    return entries, child_sitemaps


async def fetch_sitemap_entries(
    sitemap_url: str,
    max_pages: int = 200,
    timeout_s: float = 20.0,
) -> list[SitemapEntry]:
    """Download sitemap XML (including nested sitemapindex) and return deduplicated entries."""
    headers = {"User-Agent": "AI-Tech-Consultant-KnowledgeBrain/1.0 (+polite-crawler)"}
    all_entries: list[SitemapEntry] = []
    seen: set[str] = set()

    async with httpx.AsyncClient(timeout=timeout_s, headers=headers, follow_redirects=True) as client:
        resp = await client.get(sitemap_url)
        resp.raise_for_status()
        entries, child_sitemaps = parse_sitemap_xml(resp.text)

        for entry in entries:
            if entry.url not in seen:
                seen.add(entry.url)
                all_entries.append(entry)
                if len(all_entries) >= max_pages:
                    return all_entries

        for child_url in child_sitemaps:
            c_resp = await client.get(child_url)
            c_resp.raise_for_status()
            c_entries, _ = parse_sitemap_xml(c_resp.text)
            for entry in c_entries:
                if entry.url not in seen:
                    seen.add(entry.url)
                    all_entries.append(entry)
                    if len(all_entries) >= max_pages:
                        return all_entries

    return all_entries


def diff_against_manifest(
    entries: list[SitemapEntry],
    existing_manifest: dict[str, dict[str, str]],
) -> SitemapDiff:
    """Compare current sitemap entries with stored manifest rows."""
    new_entries: list[SitemapEntry] = []
    changed_entries: list[SitemapEntry] = []
    unchanged_entries: list[SitemapEntry] = []

    current_urls = {e.url for e in entries}
    for entry in entries:
        prev = existing_manifest.get(entry.url)
        if prev is None or prev.get("status") == "removed":
            new_entries.append(entry)
        elif prev.get("status") == "failed":
            changed_entries.append(entry)
        elif entry.lastmod and prev.get("lastmod") and entry.lastmod != prev.get("lastmod"):
            changed_entries.append(entry)
        else:
            unchanged_entries.append(entry)

    removed_urls = [
        url
        for url, row in existing_manifest.items()
        if url not in current_urls and row.get("status") != "removed"
    ]

    return SitemapDiff(
        new_entries=new_entries,
        changed_entries=changed_entries,
        unchanged_entries=unchanged_entries,
        removed_urls=removed_urls,
    )
