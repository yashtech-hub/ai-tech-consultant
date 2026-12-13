"""Document chunking strategies (heading-aware vs fixed-size) preserving tables and image context."""

from __future__ import annotations

from typing import Any
from ingestion.parser import ParsedArticle
from retrieval.embeddings import embed_text


def chunk_article(
    article: ParsedArticle,
    image_descriptions: dict[str, dict[str, Any]],
    strategy: str = "heading_aware",
    max_chars: int = 900,
    overlap_chars: int = 120,
) -> list[dict[str, Any]]:
    """Split a parsed article into retrieval chunks with attached metadata and screenshot summaries."""
    chunks: list[dict[str, Any]] = []

    if strategy == "fixed_size":
        text = article.raw_text
        all_img_refs = [
            image_descriptions[img.image_id]
            for img in article.images
            if img.image_id in image_descriptions
        ]
        start = 0
        idx = 0
        while start < len(text):
            end = min(len(text), start + max_chars)
            piece = text[start:end].strip()
            if piece:
                enriched = _attach_image_text(piece, all_img_refs if idx == 0 else [])
                chunks.append(
                    _build_chunk_dict(
                        article=article,
                        heading="Full Article",
                        chunk_index=idx,
                        content=enriched,
                        image_refs=all_img_refs if idx == 0 else [],
                        strategy=strategy,
                    )
                )
                idx += 1
            if end >= len(text):
                break
            start = max(0, end - overlap_chars)
        return chunks

    # Default: heading_aware — preserves section boundaries, prerequisites, and tables
    idx = 0
    for section in article.sections:
        sec_img_refs = [
            image_descriptions[img.image_id]
            for img in section.images
            if img.image_id in image_descriptions
        ]
        body = section.text.strip()
        if not body and not sec_img_refs:
            continue

        if len(body) <= max_chars:
            enriched = _attach_image_text(body, sec_img_refs)
            chunks.append(
                _build_chunk_dict(
                    article=article,
                    heading=section.heading,
                    chunk_index=idx,
                    content=enriched,
                    image_refs=sec_img_refs,
                    strategy=strategy,
                )
            )
            idx += 1
        else:
            # Split long sections on paragraph boundaries while keeping tables whole when possible
            paragraphs = body.split("\n\n")
            buf = ""
            for para in paragraphs:
                if buf and len(buf) + len(para) + 2 > max_chars:
                    enriched = _attach_image_text(buf, sec_img_refs)
                    chunks.append(
                        _build_chunk_dict(
                            article=article,
                            heading=section.heading,
                            chunk_index=idx,
                            content=enriched,
                            image_refs=sec_img_refs,
                            strategy=strategy,
                        )
                    )
                    idx += 1
                    tail = buf[-overlap_chars:] if len(buf) > overlap_chars else buf
                    buf = f"{tail}\n\n{para}".strip()
                else:
                    buf = f"{buf}\n\n{para}".strip() if buf else para
            if buf:
                enriched = _attach_image_text(buf, sec_img_refs)
                chunks.append(
                    _build_chunk_dict(
                        article=article,
                        heading=section.heading,
                        chunk_index=idx,
                        content=enriched,
                        image_refs=sec_img_refs,
                        strategy=strategy,
                    )
                )
                idx += 1

    return chunks


def _attach_image_text(content: str, image_refs: list[dict[str, Any]]) -> str:
    if not image_refs:
        return content
    img_lines = []
    for ref in image_refs:
        note = f" (Note: {ref['uncertainty_note']})" if ref.get("uncertainty_note") else ""
        img_lines.append(f"[Screenshot: {ref['description']}{note}]")
    return f"{content}\n\n" + "\n".join(img_lines)


def _build_chunk_dict(
    article: ParsedArticle,
    heading: str,
    chunk_index: int,
    content: str,
    image_refs: list[dict[str, Any]],
    strategy: str,
) -> dict[str, Any]:
    searchable = f"{article.title} | {heading}\n{content}"
    return {
        "chunk_id": f"{article.article_id}::c{chunk_index}",
        "article_id": article.article_id,
        "url": article.url,
        "title": article.title,
        "heading": heading,
        "chunk_index": chunk_index,
        "content": content,
        "image_refs": image_refs,
        "embedding": embed_text(searchable),
        "chunk_strategy": strategy,
    }
