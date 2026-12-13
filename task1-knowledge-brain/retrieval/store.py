"""Hybrid retrieval engine (Vector cosine + SQLite FTS5 BM25 + RRF + Reranker + Human Overrides)."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from app.db import KnowledgeDB
from retrieval.embeddings import cosine_similarity, embed_text


@dataclass
class RetrievedChunk:
    chunk_id: str
    article_id: str
    url: str
    title: str
    heading: str
    content: str
    image_refs: list[dict[str, Any]]
    score: float
    is_override: bool = False


def _query_terms(text: str) -> set[str]:
    stop = {
        "the", "and", "for", "with", "that", "this", "how", "does", "what",
        "can", "are", "you", "your", "from", "into", "onto", "brilliant", "directories",
    }
    return {t for t in re.findall(r"[a-z0-9]{2,}", text.lower()) if t not in stop}


def _build_fts_query(question: str) -> str:
    terms = sorted(_query_terms(question))[:10]
    if not terms:
        return ""
    return " OR ".join(f'"{t}"' for t in terms)


class RetrievalStore:
    """Retrieves ranked evidence chunks and active human-expert overrides."""

    def __init__(self, db: KnowledgeDB) -> None:
        self.db = db

    def search(
        self,
        question: str,
        top_k: int = 5,
        mode: str = "hybrid_rerank",
    ) -> list[RetrievedChunk]:
        q_vec = embed_text(question)
        q_terms = _query_terms(question)

        with self.db.connect() as conn:
            rows = conn.execute(
                """
                SELECT chunk_id, article_id, url, title, heading, content, image_refs_json, embedding_json
                FROM chunks
                WHERE is_active = 1
                """
            ).fetchall()

            # 1. Vector scores
            vector_ranked: list[tuple[str, float]] = []
            row_map: dict[str, Any] = {}
            for r in rows:
                cid = r["chunk_id"]
                row_map[cid] = r
                emb = json.loads(r["embedding_json"])
                sim = cosine_similarity(q_vec, emb)
                vector_ranked.append((cid, sim))
            vector_ranked.sort(key=lambda x: x[1], reverse=True)

            # 2. FTS5 keyword scores
            fts_query = _build_fts_query(question)
            keyword_ranked: list[tuple[str, float]] = []
            if fts_query:
                try:
                    fts_rows = conn.execute(
                        """
                        SELECT chunk_id, bm25(chunks_fts) AS rank_score
                        FROM chunks_fts
                        WHERE chunks_fts MATCH ?
                        ORDER BY rank_score
                        LIMIT 25
                        """,
                        (fts_query,),
                    ).fetchall()
                    for fr in fts_rows:
                        if fr["chunk_id"] in row_map:
                            # bm25 in SQLite is negative (more negative = better match)
                            keyword_ranked.append((fr["chunk_id"], max(0.0, -float(fr["rank_score"]))))
                except Exception:
                    keyword_ranked = []

            # 3. Combine according to mode
            scores: dict[str, float] = {}
            if mode == "vector":
                for cid, sim in vector_ranked:
                    scores[cid] = sim
            elif mode == "keyword":
                max_kw = max((s for _, s in keyword_ranked), default=1.0) or 1.0
                for cid, kw in keyword_ranked:
                    scores[cid] = kw / max_kw
            else:
                # Reciprocal Rank Fusion (RRF) + direct similarity & term coverage
                rrf_k = 20.0
                for rank_idx, (cid, sim) in enumerate(vector_ranked[:30]):
                    scores[cid] = scores.get(cid, 0.0) + (1.0 / (rrf_k + rank_idx + 1)) * 0.7 + sim * 0.45
                for rank_idx, (cid, _) in enumerate(keyword_ranked[:30]):
                    scores[cid] = scores.get(cid, 0.0) + (1.0 / (rrf_k + rank_idx + 1)) * 0.85

            # Optional reranker: reward exact domain term coverage in title/heading/content
            if mode == "hybrid_rerank" and q_terms:
                for cid in list(scores.keys()):
                    r = row_map[cid]
                    title_terms = _query_terms(f"{r['title']} {r['heading']}")
                    body_terms = _query_terms(r["content"])
                    title_overlap = len(q_terms & title_terms) / len(q_terms)
                    body_overlap = len(q_terms & body_terms) / len(q_terms)
                    # Penalize chunks with zero meaningful term overlap so unrelated queries abstain cleanly
                    if title_overlap == 0 and body_overlap < 0.15:
                        scores[cid] *= 0.35
                    else:
                        scores[cid] += 0.35 * title_overlap + 0.25 * body_overlap

            # Normalize top score cleanly into [0, 1] while preserving absolute signal strength
            ranked_ids = sorted(scores.keys(), key=lambda c: scores[c], reverse=True)[:top_k]
            results: list[RetrievedChunk] = []
            for cid in ranked_ids:
                r = row_map[cid]
                raw_score = scores[cid]
                bounded = round(min(0.99, max(0.0, raw_score)), 4)
                results.append(
                    RetrievedChunk(
                        chunk_id=cid,
                        article_id=r["article_id"],
                        url=r["url"],
                        title=r["title"],
                        heading=r["heading"],
                        content=r["content"],
                        image_refs=json.loads(r["image_refs_json"]),
                        score=bounded,
                    )
                )

            # 4. Also check active, unexpired human expert overrides
            now_iso = datetime.now(timezone.utc).isoformat()
            override_rows = conn.execute(
                """
                SELECT override_id, question, answer, supporting_url, approved_by, scope_note, version
                FROM kb_overrides
                WHERE is_active = 1 AND expires_at > ?
                """,
                (now_iso,),
            ).fetchall()

            for ov in override_rows:
                ov_vec = embed_text(f"{ov['question']} {ov['answer']}")
                sim = cosine_similarity(q_vec, ov_vec)
                ov_terms = _query_terms(f"{ov['question']} {ov['answer']}")
                overlap = (len(q_terms & ov_terms) / len(q_terms)) if q_terms else 0.0
                combined = round(min(0.99, 0.55 * sim + 0.55 * overlap), 4)
                if combined >= 0.32:
                    results.append(
                        RetrievedChunk(
                            chunk_id=f"override::{ov['override_id']}",
                            article_id=f"override-{ov['override_id']}",
                            url=ov["supporting_url"] or "https://support.brilliantdirectories.com/expert-answer",
                            title=f"Expert Knowledge Record (v{ov['version']})",
                            heading=ov["scope_note"] or "Approved Expert Answer",
                            content=f"Q: {ov['question']}\nApproved Answer ({ov['approved_by']}): {ov['answer']}",
                            image_refs=[],
                            score=combined,
                            is_override=True,
                        )
                    )

        results.sort(key=lambda x: x.score, reverse=True)
        return results[:top_k]
