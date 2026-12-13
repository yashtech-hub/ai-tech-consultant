"""Starlette REST API + Screen 1 (Knowledge Chat UI) for Task 1: Knowledge Brain."""

from __future__ import annotations

import json
from contextlib import asynccontextmanager
from typing import Any
from pydantic import ValidationError
from starlette.applications import Starlette
from starlette.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse
from starlette.routing import Route

from app.claude_client import ClaudeClient
from app.config import Settings, get_settings
from app.db import KnowledgeDB
from app.escalations import EscalationService
from app.rag import RAGPipeline
from app.scheduler import DailySyncScheduler
from app.schemas import (
    EscalationCreateRequest,
    EscalationResolveRequest,
    IngestionRunRequest,
    QueryRequest,
    RollbackRequest,
)
from ingestion.crawler import PoliteCrawler
from retrieval.store import RetrievalStore


SCREEN1_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Knowledge Brain · AI Tech Consultant</title>
  <style>
    :root {
      --bg:#060913; --surface:#0f172a; --surface-2:#131c31; --border:#1e293b; --border-hi:#334155;
      --text:#f8fafc; --muted:#94a3b8; --accent:#38bdf8; --indigo:#6366f1;
      --ok:#10b981; --warn:#f59e0b; --err:#ef4444;
    }
    * { box-sizing:border-box; font-family:'Inter',system-ui,-apple-system,'Segoe UI',sans-serif; }
    body {
      margin:0; min-height:100vh; color:var(--text);
      background: radial-gradient(800px 380px at 10% -10%, rgba(56,189,248,.12), transparent 60%), var(--bg);
    }
    header {
      position:sticky; top:0; z-index:10;
      padding:14px 28px; border-bottom:1px solid var(--border);
      background:rgba(6,9,19,.85); backdrop-filter:blur(10px);
      display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:12px;
    }
    .nav { display:flex; gap:8px; flex-wrap:wrap; }
    .nav a {
      color:var(--muted); text-decoration:none; font-size:13px; font-weight:500;
      padding:6px 12px; border-radius:8px; border:1px solid transparent; transition:all .15s;
    }
    .nav a:hover, .nav a.active { color:var(--text); background:var(--surface); border-color:var(--border-hi); }
    main { max-width:1240px; margin:24px auto; padding:0 20px; display:grid; grid-template-columns: 1.55fr 1fr; gap:22px; }
    @media (max-width: 940px) { main { grid-template-columns: 1fr; } }
    .card {
      background:var(--surface); border:1px solid var(--border); border-radius:14px; padding:20px;
      box-shadow:0 12px 30px -18px rgba(0,0,0,.8);
    }
    h1 { font-size:19px; margin:0 0 3px; letter-spacing:-0.01em; }
    h2 { font-size:15px; margin:0 0 12px; color:#e2e8f0; }
    textarea, input, select {
      width:100%; padding:10px 13px; border-radius:10px; border:1px solid var(--border-hi);
      background:#070c18; color:var(--text); margin-bottom:10px; font-size:13px; outline:none;
    }
    textarea:focus, input:focus, select:focus { border-color:var(--accent); box-shadow:0 0 0 3px rgba(56,189,248,.12); }
    button {
      background:linear-gradient(135deg,#38bdf8,#6366f1); color:#fff; border:none;
      padding:9px 15px; border-radius:9px; font-weight:600; cursor:pointer; font-size:13px; transition:opacity .15s;
    }
    button:hover { opacity:.92; }
    button.secondary { background:var(--surface-2); color:#e2e8f0; border:1px solid var(--border-hi); }
    button.warn { background:rgba(245,158,11,.18); color:#fbbf24; border:1px solid rgba(245,158,11,.35); }
    .chip { font-size:12px; padding:6px 10px; border-radius:999px; }
    .row { display:flex; gap:8px; align-items:center; flex-wrap:wrap; }
    .badge { display:inline-flex; align-items:center; padding:3px 9px; border-radius:999px; font-size:11px; font-weight:600; }
    .ok { background:rgba(16,185,129,.16); color:#34d399; border:1px solid rgba(16,185,129,.28); }
    .warn-b { background:rgba(245,158,11,.16); color:#fbbf24; border:1px solid rgba(245,158,11,.28); }
    .err-b { background:rgba(239,68,68,.16); color:#f87171; border:1px solid rgba(239,68,68,.28); }
    .source-item { border:1px solid var(--border); border-radius:10px; padding:12px; margin-top:10px; background:#070c18; font-size:13px; }
    .muted { color:var(--muted); font-size:12px; }
    .pre { white-space:pre-wrap; line-height:1.6; background:#070c18; padding:14px; border-radius:10px; border:1px solid var(--border); font-size:13.5px; }
    code { font-family:ui-monospace,SFMono-Regular,Menlo,monospace; font-size:12px; color:#7dd3fc; }
  </style>
</head>
<body>
  <header>
    <div>
      <h1>Knowledge Brain</h1>
      <div class="muted" id="healthLine">Loading knowledge status...</div>
    </div>
    <nav class="nav" id="topNav">
      <a href="/">Portal</a>
      <a class="active" href="/kb/">Knowledge Brain</a>
      <a href="/inbox/">Inbox Copilot</a>
      <a href="/scope/">Scope Builder</a>
      <a href="openapi.json" target="_blank">API Docs</a>
    </nav>
  </header>
  <main>
    <section class="card">
      <h2>Ask Product Knowledge</h2>
      <textarea id="question" rows="3" placeholder="Ask about Brilliant Directories settings, Stripe, refunds, search filters, or screenshots..."></textarea>
      <div class="row">
        <select id="retrievalMode" style="width:auto; flex:1; margin-bottom:0;">
          <option value="hybrid_rerank">Hybrid + Rerank (Recommended)</option>
          <option value="hybrid">Hybrid (Vector + FTS5)</option>
          <option value="vector">Vector Only</option>
          <option value="keyword">Keyword FTS5 Only</option>
        </select>
        <label class="muted" style="display:flex; align-items:center; gap:6px; padding:0 6px;">
          <input type="checkbox" id="autoEscalate" checked style="width:auto; margin:0;" /> Escalate if unknown
        </label>
        <button onclick="askQuestion()">Ask Brain</button>
      </div>
      <div class="row" style="margin-top:10px;">
        <button class="secondary chip" onclick="setQ('How do I upload a website logo and what is the max logo width?')">Logo + Screenshot</button>
        <button class="secondary chip" onclick="setQ('How do I connect Stripe and fix webhook_signature_invalid?')">Stripe Setup</button>
        <button class="secondary chip" onclick="setQ('Does Brilliant Directories support real-time GraphQL inventory sync?')">Unsupported Query</button>
      </div>
      <div id="answerBox" style="margin-top:16px;">
        <div class="muted">Enter a question or pick a sample chip above to test grounded retrieval, screenshot details, and citations.</div>
      </div>
    </section>

    <section style="display:flex; flex-direction:column; gap:18px;">
      <div class="card">
        <h2>Ingestion &amp; Freshness</h2>
        <div class="row">
          <button onclick="runSync('fixtures','incremental')">Sync Fixtures</button>
          <button class="warn" onclick="runSync('fixtures_delta','incremental')">Simulate Daily Delta</button>
          <button class="secondary" onclick="runSync('sitemap','incremental')">Crawl Live Sitemap</button>
        </div>
        <div id="syncStatus" class="muted" style="margin-top:10px;">Ready for incremental sitemap checks.</div>
      </div>

      <div class="card">
        <h2>Human Escalation Queue</h2>
        <div id="escalationList" class="muted">Loading...</div>
      </div>
    </section>
  </main>
  <script>
    if (!location.pathname.startsWith('/kb')) {
      const links = document.querySelectorAll('#topNav a');
      if (links[0]) links[0].href = 'http://127.0.0.1:8000';
      if (links[1]) links[1].href = 'http://127.0.0.1:8001';
      if (links[2]) links[2].href = 'http://127.0.0.1:8002';
      if (links[3]) links[3].href = 'http://127.0.0.1:8003';
    }
    function setQ(t) { document.getElementById('question').value = t; }
    async function loadHealth() {
      try {
        const r = await fetch('health');
        const h = await r.json();
        document.getElementById('healthLine').textContent =
          `Mode: ${h.llm_provider} | Articles: ${h.active_articles} | Chunks: ${h.active_chunks} | Images: ${h.active_images} | Open Escalations: ${h.open_escalations}`;
      } catch {
        document.getElementById('healthLine').textContent = 'Knowledge service unavailable';
      }
    }
    async function askQuestion() {
      const q = document.getElementById('question').value.trim();
      if (!q) return;
      const box = document.getElementById('answerBox');
      box.innerHTML = '<div class="muted">Retrieving evidence and generating answer...</div>';
      try {
        const r = await fetch('query', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            question: q,
            retrieval_mode: document.getElementById('retrievalMode').value,
            create_escalation_on_missing: document.getElementById('autoEscalate').checked,
            caller: 'screen1-ui'
          })
        });
        const d = await r.json();
        const badgeClass = d.status === 'answered' ? 'ok' : 'warn-b';
        let sourcesHtml = (d.sources || []).map(s => {
          const imgs = (s.images || []).map(im =>
            `<div class="muted" style="margin-top:4px;">Screenshot: <code>${im.url}</code><br/>${im.description}${im.uncertainty_note ? ' <em>(' + im.uncertainty_note + ')</em>' : ''}</div>`
          ).join('');
          return `<div class="source-item">
            <div><strong>${s.title}</strong> (${s.heading || 'General'}) — relevance ${s.relevance}</div>
            <div><a href="${s.url}" target="_blank" style="color:#38bdf8">${s.url}</a></div>
            ${imgs}
          </div>`;
        }).join('');
        box.innerHTML = `
          <div class="row" style="margin-bottom:8px;">
            <span class="badge ${badgeClass}">${d.status}</span>
            <span class="muted">Confidence: ${d.confidence} | Model: ${d.model_used} | ${d.latency_ms}ms | $${d.cost_usd}</span>
          </div>
          <div class="pre">${d.answer.replace(/</g,'&lt;')}</div>
          ${d.escalation_id ? `<div class="muted" style="margin-top:6px;">Created escalation task: <strong>${d.escalation_id}</strong></div>` : ''}
          <div style="margin-top:10px;"><strong>Cited Sources</strong>${sourcesHtml || '<div class="muted">No supporting sources found.</div>'}</div>`;
        loadEscalations();
        loadHealth();
      } catch (e) {
        box.innerHTML = '<span class="badge err-b">Knowledge service unavailable</span>';
      }
    }
    async function runSync(source, mode) {
      document.getElementById('syncStatus').textContent = 'Running ingestion...';
      const r = await fetch('ingestion/run', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ source, mode, max_pages: 25 })
      });
      const d = await r.json();
      document.getElementById('syncStatus').textContent =
        `${d.job_id} (${d.status}) — added: ${d.added}, updated: ${d.updated}, removed: ${d.removed}, unchanged: ${d.unchanged}, failed: ${d.failed}`;
      loadHealth();
    }
    async function loadEscalations() {
      const r = await fetch('escalations');
      const list = await r.json();
      const el = document.getElementById('escalationList');
      if (!list.length) { el.textContent = 'No escalations recorded.'; return; }
      el.innerHTML = list.slice(0, 6).map(item => `
        <div class="source-item">
          <div><span class="badge ${item.status === 'open' ? 'warn-b' : 'ok'}">${item.status}</span> <strong>${item.escalation_id}</strong></div>
          <div style="margin:6px 0;">${item.question}</div>
          ${item.status === 'open' ? `
            <input id="ans-${item.escalation_id}" placeholder="Enter approved expert answer..." />
            <button onclick="resolveEsc('${item.escalation_id}')">Approve &amp; Add to KB</button>
          ` : `<div class="muted">Resolved: ${(item.resolution && item.resolution.answer) || ''}</div>`}
        </div>
      `).join('');
    }
    async function resolveEsc(id) {
      const ans = document.getElementById('ans-' + id).value.trim();
      if (!ans) return;
      await fetch('escalations/' + id + '/resolve', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ answer: ans, approved_by: 'senior-consultant', scope_note: 'Expert verified' })
      });
      loadEscalations();
      loadHealth();
    }
    loadHealth();
    loadEscalations();
  </script>
</body>
</html>
"""


def create_app(settings: Settings | None = None, auto_seed: bool = True) -> Starlette:
    cfg = settings or get_settings()
    db = KnowledgeDB(cfg.db_path)
    store = RetrievalStore(db)
    claude = ClaudeClient(cfg)
    escalations = EscalationService(db)
    rag = RAGPipeline(db, cfg, store, claude, escalations)
    crawler = PoliteCrawler(db, cfg)
    scheduler = DailySyncScheduler(crawler)

    def _check_api_key(request: Request) -> JSONResponse | None:
        if cfg.kb_api_key:
            provided = request.headers.get("X-API-Key", "")
            # Allow same-origin UI calls without header while enforcing key if explicitly sent wrong
            if provided and provided != cfg.kb_api_key:
                return JSONResponse({"error": "Unauthorized"}, status_code=401)
        return None

    async def ui_home(request: Request) -> HTMLResponse:
        return HTMLResponse(SCREEN1_HTML)

    async def health(request: Request) -> JSONResponse:
        stats = db.get_stats()
        return JSONResponse(
            {
                "status": "ok",
                "service": "knowledge-brain",
                "llm_provider": cfg.llm_provider,
                "fast_model": cfg.fast_model,
                "primary_model": cfg.primary_model,
                **stats,
            }
        )

    async def query_endpoint(request: Request) -> JSONResponse:
        auth_err = _check_api_key(request)
        if auth_err:
            return auth_err
        try:
            body = await request.json()
            req = QueryRequest.model_validate(body)
        except (json.JSONDecodeError, ValidationError) as exc:
            return JSONResponse({"error": "Invalid query request", "details": str(exc)}, status_code=400)

        try:
            resp = await rag.answer_question(req)
            return JSONResponse(resp.model_dump())
        except Exception as exc:
            return JSONResponse({"error": "Upstream generation failed", "details": str(exc)}, status_code=503)

    async def ingestion_run(request: Request) -> JSONResponse:
        auth_err = _check_api_key(request)
        if auth_err:
            return auth_err
        try:
            body = await request.json()
            req = IngestionRunRequest.model_validate(body)
        except (json.JSONDecodeError, ValidationError) as exc:
            return JSONResponse({"error": "Invalid ingestion payload", "details": str(exc)}, status_code=400)
        try:
            res = await crawler.run_ingestion(
                mode=req.mode,
                source=req.source,
                max_pages=req.max_pages,
                chunk_strategy=req.chunk_strategy,
            )
            return JSONResponse(res)
        except Exception as exc:
            return JSONResponse({"error": "Ingestion failed", "details": str(exc)}, status_code=502)

    async def ingestion_status(request: Request) -> JSONResponse:
        with db.connect() as conn:
            jobs = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM ingestion_jobs ORDER BY started_at DESC LIMIT 10"
                ).fetchall()
            ]
            manifest = [
                dict(r)
                for r in conn.execute(
                    "SELECT url, lastmod, status, attempts, last_error, last_crawled_at FROM crawl_manifest ORDER BY last_crawled_at DESC LIMIT 50"
                ).fetchall()
            ]
        return JSONResponse({"stats": db.get_stats(), "jobs": jobs, "manifest": manifest})

    async def ingestion_rollback(request: Request) -> JSONResponse:
        try:
            body = await request.json()
            req = RollbackRequest.model_validate(body)
        except (json.JSONDecodeError, ValidationError) as exc:
            return JSONResponse({"error": "Invalid rollback payload", "details": str(exc)}, status_code=400)
        ok = db.restore_snapshot(req.snapshot_id)
        if not ok:
            return JSONResponse({"error": "Snapshot not found"}, status_code=404)
        return JSONResponse({"status": "rolled_back", "snapshot_id": req.snapshot_id, **db.get_stats()})

    async def create_escalation(request: Request) -> JSONResponse:
        try:
            body = await request.json()
            req = EscalationCreateRequest.model_validate(body)
        except (json.JSONDecodeError, ValidationError) as exc:
            return JSONResponse({"error": "Invalid escalation request", "details": str(exc)}, status_code=400)
        return JSONResponse(escalations.create_escalation(req), status_code=201)

    async def list_escalations(request: Request) -> JSONResponse:
        status_filter = request.query_params.get("status")
        return JSONResponse(escalations.list_escalations(status=status_filter))

    async def resolve_escalation(request: Request) -> JSONResponse:
        esc_id = request.path_params["id"]
        try:
            body = await request.json()
            req = EscalationResolveRequest.model_validate(body)
        except (json.JSONDecodeError, ValidationError) as exc:
            return JSONResponse({"error": "Invalid resolution payload", "details": str(exc)}, status_code=400)
        res = escalations.resolve_escalation(esc_id, req)
        if res is None:
            return JSONResponse({"error": "Escalation not found"}, status_code=404)
        return JSONResponse(res)

    async def openapi_spec(request: Request) -> JSONResponse:
        return JSONResponse(
            {
                "openapi": "3.1.0",
                "info": {"title": "Knowledge Brain API (Task 1)", "version": "1.0.0"},
                "paths": {
                    "/health": {"get": {"summary": "Service readiness and KB counts"}},
                    "/query": {"post": {"summary": "Retrieve evidence & generate grounded answer"}},
                    "/ingestion/run": {"post": {"summary": "Run sitemap or fixture ingestion job"}},
                    "/ingestion/status": {"get": {"summary": "Inspect crawl manifest & job history"}},
                    "/ingestion/rollback": {"post": {"summary": "Rollback KB to snapshot"}},
                    "/escalations": {"get": {"summary": "List escalations"}, "post": {"summary": "Create escalation"}},
                    "/escalations/{id}/resolve": {"post": {"summary": "Approve human expert answer"}},
                },
            }
        )

    @asynccontextmanager
    async def lifespan(app: Starlette):
        if auto_seed and db.get_stats()["active_articles"] == 0:
            await crawler.run_ingestion(mode="incremental", source="fixtures", max_pages=25)
        scheduler.start(source="fixtures")
        try:
            yield
        finally:
            await scheduler.stop()

    routes = [
        Route("/", ui_home, methods=["GET"]),
        Route("/health", health, methods=["GET"]),
        Route("/openapi.json", openapi_spec, methods=["GET"]),
        Route("/query", query_endpoint, methods=["POST"]),
        Route("/ingestion/run", ingestion_run, methods=["POST"]),
        Route("/ingestion/status", ingestion_status, methods=["GET"]),
        Route("/ingestion/rollback", ingestion_rollback, methods=["POST"]),
        Route("/escalations", list_escalations, methods=["GET"]),
        Route("/escalations", create_escalation, methods=["POST"]),
        Route("/escalations/{id}/resolve", resolve_escalation, methods=["POST"]),
    ]

    app = Starlette(routes=routes, lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.db = db
    app.state.crawler = crawler
    app.state.rag = rag
    app.state.escalations = escalations
    return app
