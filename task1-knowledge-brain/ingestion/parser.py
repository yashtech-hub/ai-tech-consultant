"""Clean HTML article parser preserving section structure, tables, lists, and image context."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from urllib.parse import urljoin
from lxml import html as lxml_html


NOISE_TAGS = {"nav", "footer", "header", "aside", "script", "style", "noscript", "iframe"}


@dataclass
class ExtractedImage:
    image_id: str
    url: str
    alt_text: str
    surrounding_text: str


@dataclass
class ExtractedSection:
    heading: str
    text: str
    images: list[ExtractedImage] = field(default_factory=list)


@dataclass
class ParsedArticle:
    article_id: str
    url: str
    title: str
    category: str
    folder: str
    lastmod: str
    content_hash: str
    raw_text: str
    sections: list[ExtractedSection]
    images: list[ExtractedImage]


def _clean_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _stable_id(prefix: str, value: str) -> str:
    digest = hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]
    return f"{prefix}-{digest}"


def _format_table(table_elem: lxml_html.HtmlElement) -> str:
    """Convert an HTML table into Markdown while keeping headers attached to rows."""
    rows: list[list[str]] = []
    for tr in table_elem.xpath(".//tr"):
        cells = [_clean_ws(c.text_content()) for c in tr.xpath("./th|./td")]
        if any(cells):
            rows.append(cells)
    if not rows:
        return ""
    header = rows[0]
    lines = ["| " + " | ".join(header) + " |", "| " + " | ".join(["---"] * len(header)) + " |"]
    for row in rows[1:]:
        padded = row + [""] * max(0, len(header) - len(row))
        lines.append("| " + " | ".join(padded[: len(header)]) + " |")
    return "\n".join(lines)


def parse_article_html(
    url: str,
    raw_html: str,
    lastmod: str = "",
    default_category: str = "",
    default_folder: str = "",
) -> ParsedArticle:
    """Extract clean article content, headings, tables, and image placements from HTML."""
    doc = lxml_html.fromstring(raw_html)

    # Remove navigation, footers, scripts, and ad containers
    for tag in NOISE_TAGS:
        for elem in doc.xpath(f"//{tag}"):
            parent = elem.getparent()
            if parent is not None:
                parent.remove(elem)

    # Prefer main/article container if present
    candidates = doc.xpath("//main | //article | //*[@class='article-body']")
    root = candidates[0] if candidates else (doc.body if doc.body is not None else doc)

    # Breadcrumbs -> category & folder
    category = default_category
    folder = default_folder
    breadcrumbs = root.xpath(".//*[contains(@class, 'breadcrumb')]")
    if breadcrumbs:
        crumb_text = _clean_ws(breadcrumbs[0].text_content())
        parts = [p.strip() for p in re.split(r"[>/»]", crumb_text) if p.strip()]
        if len(parts) >= 2 and not category:
            category = parts[0]
            folder = parts[1]

    # Title
    h1s = root.xpath(".//h1")
    title = _clean_ws(h1s[0].text_content()) if h1s else ""
    if not title:
        title_els = doc.xpath("//title")
        title = _clean_ws(title_els[0].text_content()) if title_els else url

    sections: list[ExtractedSection] = []
    all_images: list[ExtractedImage] = []
    current_heading = "Overview"
    current_blocks: list[str] = []
    current_images: list[ExtractedImage] = []

    def flush_section() -> None:
        nonlocal current_blocks, current_images
        joined = "\n\n".join(b for b in current_blocks if b.strip())
        if joined or current_images:
            sections.append(
                ExtractedSection(
                    heading=current_heading,
                    text=joined,
                    images=list(current_images),
                )
            )
        current_blocks = []
        current_images = []

    for elem in root.iter():
        tag = elem.tag.lower() if isinstance(elem.tag, str) else ""
        if tag in {"h2", "h3"}:
            flush_section()
            current_heading = _clean_ws(elem.text_content()) or current_heading
        elif tag == "p":
            txt = _clean_ws(elem.text_content())
            if txt:
                current_blocks.append(txt)
        elif tag in {"ul", "ol"}:
            items = [_clean_ws(li.text_content()) for li in elem.xpath("./li")]
            items = [i for i in items if i]
            if items:
                prefix_fn = (lambda idx: f"{idx + 1}. ") if tag == "ol" else (lambda _: "- ")
                current_blocks.append("\n".join(f"{prefix_fn(i)}{item}" for i, item in enumerate(items)))
        elif tag == "table":
            table_md = _format_table(elem)
            if table_md:
                current_blocks.append(table_md)
        elif tag == "img":
            src = (elem.get("src") or "").strip()
            if not src:
                continue
            img_url = urljoin(url, src)
            alt = _clean_ws(elem.get("alt") or "")
            preceding = current_blocks[-1] if current_blocks else ""
            surrounding = f"Section: {current_heading}. Preceding text: {preceding}"
            img_obj = ExtractedImage(
                image_id=_stable_id("img", f"{url}::{img_url}"),
                url=img_url,
                alt_text=alt,
                surrounding_text=surrounding.strip(),
            )
            current_images.append(img_obj)
            all_images.append(img_obj)

    flush_section()

    raw_text = f"{title}\n\n" + "\n\n".join(
        f"## {s.heading}\n{s.text}" for s in sections if s.text
    )
    content_hash = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()

    return ParsedArticle(
        article_id=_stable_id("art", url),
        url=url,
        title=title,
        category=category,
        folder=folder,
        lastmod=lastmod,
        content_hash=content_hash,
        raw_text=raw_text.strip(),
        sections=sections,
        images=all_images,
    )
