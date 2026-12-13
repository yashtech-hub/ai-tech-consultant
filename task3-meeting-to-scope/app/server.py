"""Starlette REST API + Screen 3 (Scope Builder UI) for Task 3: Meeting to Scope."""

from __future__ import annotations

import json
from pathlib import Path
from pydantic import ValidationError
from starlette.applications import Starlette
from starlette.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse
from starlette.routing import Route

from app.config import ScopeSettings, TASK3_DIR, get_settings
from app.db import ScopeDB
from app.pipeline import MeetingScopePipeline
from app.schemas import ApproveVersionRequest, ProcessTranscriptRequest


SCREEN3_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Meeting-to-Scope Builder · AI Tech Consultant</title>
  <style>
    :root {
      --bg:#060913; --surface:#0f172a; --surface-2:#131c31; --border:#1e293b; --border-hi:#334155;
      --text:#f8fafc; --muted:#94a3b8; --accent:#38bdf8; --indigo:#6366f1;
      --ok:#10b981; --warn:#f59e0b; --err:#ef4444;
    }
    * { box-sizing:border-box; font-family:'Inter',system-ui,-apple-system,'Segoe UI',sans-serif; }
    body {
      margin:0; min-height:100vh; color:var(--text);
      background: radial-gradient(800px 380px at 50% -15%, rgba(16,185,129,.11), transparent 60%), var(--bg);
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
    main { max-width:1320px; margin:22px auto; padding:0 18px; display:grid; grid-template-columns: 390px 1fr; gap:20px; }
    @media (max-width: 960px) { main { grid-template-columns:1fr; } }
    .card {
      background:var(--surface); border:1px solid var(--border); border-radius:14px; padding:18px;
      box-shadow:0 12px 30px -18px rgba(0,0,0,.8);
    }
    h1 { font-size:19px; margin:0 0 3px; letter-spacing:-0.01em; }
    h2 { font-size:15px; margin:0 0 10px; color:#e2e8f0; }
    h3 { font-size:14px; margin:16px 0 8px; color:#e2e8f0; }
    textarea, input, select {
      width:100%; padding:10px 12px; border-radius:9px; border:1px solid var(--border-hi);
      background:#070c18; color:var(--text); margin-bottom:9px; font-size:13px; outline:none;
    }
    textarea:focus, input:focus { border-color:var(--accent); }
    button {
      background:linear-gradient(135deg,#38bdf8,#6366f1); color:#fff; border:none;
      padding:9px 14px; border-radius:9px; font-weight:600; cursor:pointer; font-size:13px; transition:opacity .15s;
    }
    button:hover { opacity:.92; }
    button.ok { background:linear-gradient(135deg,#10b981,#059669); color:#fff; }
    button.secondary { background:var(--surface-2); color:#e2e8f0; border:1px solid var(--border-hi); }
    button.warn { background:rgba(245,158,11,.18); color:#fbbf24; border:1px solid rgba(245,158,11,.35); }
    .row { display:flex; gap:8px; flex-wrap:wrap; align-items:center; }
    .badge { display:inline-flex; align-items:center; padding:3px 9px; border-radius:999px; font-size:11px; font-weight:600; }
    .ok-b { background:rgba(16,185,129,.16); color:#34d399; border:1px solid rgba(16,185,129,.28); }
    .warn-b { background:rgba(245,158,11,.16); color:#fbbf24; border:1px solid rgba(245,158,11,.28); }
    .err-b { background:rgba(239,68,68,.16); color:#f87171; border:1px solid rgba(239,68,68,.28); }
    .muted { color:var(--muted); font-size:12px; }
    table { width:100%; border-collapse:collapse; font-size:12.5px; margin-top:8px; background:#070c18; border-radius:10px; overflow:hidden; }
    th { background:var(--surface-2); color:#cbd5e1; font-weight:600; }
    th, td { text-align:left; padding:8px 10px; border-bottom:1px solid var(--border); }
    .box { background:#070c18; border:1px solid var(--border); border-radius:10px; padding:12px; margin-top:8px; font-size:13px; }
    .kpis { display:grid; grid-template-columns:repeat(4,1fr); gap:10px; margin:12px 0; }
    @media (max-width:720px){ .kpis { grid-template-columns:repeat(2,1fr); } }
    .kpi { background:#070c18; border:1px solid var(--border); border-radius:10px; padding:10px 12px; }
    .kpi .lbl { font-size:11px; color:var(--muted); text-transform:uppercase; letter-spacing:.05em; }
    .kpi .val { font-size:18px; font-weight:700; margin-top:3px; color:#f8fafc; }
  </style>
</head>
<body>
  <header>
    <div>
      <h1>Meeting-to-Scope Builder</h1>
      <div class="muted" id="healthLine">Checking Knowledge Brain connection...</div>
    </div>
    <nav class="nav" id="topNav">
      <a href="/">Portal</a>
      <a href="/kb/">Knowledge Brain</a>
      <a href="/inbox/">Inbox Copilot</a>
      <a class="active" href="/scope/">Scope Builder</a>
    </nav>
  </header>
  <main>
    <section class="card">
      <h2>1. Load or Paste Meeting Transcript</h2>
      <div class="row" style="margin-bottom:10px;">
        <button class="secondary" onclick="loadSample('TR-A')">Meeting A (Search)</button>
        <button class="secondary" onclick="loadSample('TR-B')">Meeting B (Checkout)</button>
        <button class="warn" onclick="loadSample('TR-C')">Meeting C (Follow-up)</button>
      </div>
      <input id="projectId" placeholder="Project ID (e.g. proj-trades-search)" value="proj-trades-search" />
      <input id="projectName" placeholder="Project Name" value="Regional Trades Directory — Search & Mobile UX" />
      <div class="row">
        <input id="meetingLabel" style="flex:1;" placeholder="Meeting Label" value="Meeting A" />
        <label class="muted" style="display:flex; align-items:center; gap:5px; margin-bottom:8px;">
          <input type="checkbox" id="isFollowup" style="width:auto; margin:0;" /> Follow-up
        </label>
      </div>
      <textarea id="transcriptText" rows="11" placeholder="Paste meeting transcript with [HH:MM:SS] Speaker: ..."></textarea>
      <button style="width:100%;" onclick="runPipeline()">Run 5-Agent Scope Pipeline</button>

      <h3 style="margin-top:18px;">Saved Projects &amp; Versions</h3>
      <div id="projectsList" class="muted">None yet.</div>
    </section>

    <section class="card" id="outputPane">
      <h2>2. Requirements, Feasibility, Estimates &amp; Approval</h2>
      <div class="muted">Load Meeting A, run the pipeline, approve the baseline, then load Meeting C as a follow-up to inspect scope comparison and out-of-scope flags.</div>
    </section>
  </main>

  <script>
    if (!location.pathname.startsWith('/scope')) {
      const links = document.querySelectorAll('#topNav a');
      if (links[0]) links[0].href = 'http://127.0.0.1:8000';
      if (links[1]) links[1].href = 'http://127.0.0.1:8001';
      if (links[2]) links[2].href = 'http://127.0.0.1:8002';
      if (links[3]) links[3].href = 'http://127.0.0.1:8003';
    }
    let samples = [];
    let currentVersion = null;

    async function loadHealth() {
      const r = await fetch('health');
      const h = await r.json();
      const kbMsg = h.knowledge_brain.ok
        ? 'Knowledge Brain: Connected (' + h.knowledge_brain.active_articles + ' articles)'
        : 'Knowledge service unavailable';
      document.getElementById('healthLine').textContent = 'Mode: ' + h.llm_provider + ' | ' + kbMsg;
    }

    async function loadSamples() {
      const r = await fetch('transcripts/samples');
      samples = await r.json();
    }

    function loadSample(tid) {
      const s = samples.find(x => x.transcript_id === tid);
      if (!s) return;
      document.getElementById('projectId').value = s.project_id;
      document.getElementById('projectName').value = s.project_name;
      document.getElementById('meetingLabel').value = s.meeting_label;
      document.getElementById('isFollowup').checked = s.is_followup;
      document.getElementById('transcriptText').value = s.text;
    }

    async function runPipeline() {
      const pane = document.getElementById('outputPane');
      pane.innerHTML = '<div class="muted">Running Transcript Analyst -> Feasibility (Task 1 API) -> Scope -> Estimation -> Proposal...</div>';
      const r = await fetch('projects/process', {
        method: 'POST',
        headers: {'Content-Type':'application/json'},
        body: JSON.stringify({
          project_id: document.getElementById('projectId').value.trim(),
          project_name: document.getElementById('projectName').value.trim(),
          meeting_label: document.getElementById('meetingLabel').value.trim(),
          transcript_text: document.getElementById('transcriptText').value,
          is_followup: document.getElementById('isFollowup').checked
        })
      });
      currentVersion = await r.json();
      renderVersion(currentVersion);
      loadProjects();
    }

    async function loadProjects() {
      const r = await fetch('projects');
      const list = await r.json();
      document.getElementById('projectsList').innerHTML = list.map(p =>
        '<div class="box"><strong>' + p.project_id + '</strong> (approved v' + p.approved_version + ')<br/>' +
        p.versions.map(v => '<button class="secondary" style="margin:4px 4px 0 0;padding:4px 8px;font-size:11px;" onclick="openVersion(\\'' + p.project_id + '\\',' + v.version + ')">v' + v.version + ' ' + v.meeting_label + ' (' + v.status + ')</button>').join('') +
        '</div>'
      ).join('') || 'No projects yet.';
    }

    async function openVersion(pid, ver) {
      const r = await fetch('projects/' + pid + '/versions/' + ver);
      currentVersion = await r.json();
      renderVersion(currentVersion);
    }

    function renderVersion(v) {
      const statusCls = v.status === 'approved' ? 'ok-b' : 'warn-b';
      const reqRows = v.analysis.requirements.map(req => {
        const fCls = req.feasibility === 'existing_configuration' ? 'ok-b' : (req.feasibility === 'needs_clarification' ? 'err-b' : 'warn-b');
        return '<div class="box"><div class="row" style="justify-content:space-between;"><strong>' + req.req_id + ': ' + req.title + '</strong>' +
          '<span class="badge ' + fCls + '">' + req.feasibility + '</span></div>' +
          '<div class="muted">' + req.source_passage + '</div>' +
          '<div style="margin-top:4px;">' + req.feasibility_notes + '</div>' +
          (req.kb_citations.length ? '<div class="muted">KB Citations: ' + req.kb_citations.join(', ') + '</div>' : '') +
          '</div>';
      }).join('');

      const taskRows = v.estimation.tasks.map(t =>
        '<tr><td>' + t.task_id + '</td><td>' + t.task_name + '</td><td>' + t.low_hours + 'h</td><td><strong>' + t.likely_hours + 'h</strong></td><td>' + t.high_hours + 'h</td><td>' + t.confidence + '</td></tr>'
      ).join('');

      const diffHtml = v.diff ? (
        '<h3>Follow-Up Scope Diff vs Approved Baseline v' + v.diff.baseline_version + '</h3>' +
        '<div class="box"><strong>' + v.diff.summary + '</strong>' +
        v.diff.changes.map(c => {
          const cls = c.change_type === 'removed' || c.change_type === 'potentially_out_of_scope' ? 'err-b' : (c.change_type === 'unchanged' ? 'ok-b' : 'warn-b');
          return '<div style="margin-top:6px;"><span class="badge ' + cls + '">' + c.change_type + '</span> <strong>' + c.req_id + ' (' + c.delta_likely_hours + 'h)</strong>: ' + c.summary + '</div>';
        }).join('') + '</div>'
      ) : (v.baseline_warning ? '<div class="box"><span class="badge warn-b">' + v.baseline_warning + '</span></div>' : '');

      document.getElementById('outputPane').innerHTML =
        '<div class="row" style="justify-content:space-between;">' +
        '<h2>' + v.project_id + ' · v' + v.version + ' (' + v.meeting_label + ')</h2>' +
        '<span class="badge ' + statusCls + '">' + v.status + (v.sent_at ? ' · SENT' : '') + '</span></div>' +
        '<div class="muted">Model: ' + v.model_used + ' | ' + v.latency_ms + 'ms | $' + v.cost_usd + ' | Chunks: ' + v.analysis.chunk_count + '</div>' +
        '<div class="kpis">' +
        '<div class="kpi"><div class="lbl">Requirements</div><div class="val">' + v.analysis.requirements.length + '</div></div>' +
        '<div class="kpi"><div class="lbl">Low / Likely / High</div><div class="val">' + v.estimation.total_low_hours + ' / ' + v.estimation.total_likely_hours + ' / ' + v.estimation.total_high_hours + 'h</div></div>' +
        '<div class="kpi"><div class="lbl">Indicative Total</div><div class="val">' + v.estimation.currency + ' ' + v.estimation.estimated_likely_price + '</div></div>' +
        '<div class="kpi"><div class="lbl">Approval Gate</div><div class="val">' + (v.status === 'approved' ? 'Approved' : 'Locked') + '</div></div>' +
        '</div>' +
        '<div class="row" style="margin-top:10px;">' +
        '<input id="reviewerName" style="width:180px;margin:0;" value="senior-consultant" />' +
        '<button class="ok" onclick="approveVer(\\'' + v.project_id + '\\',' + v.version + ')">Approve Baseline</button>' +
        '<button class="secondary" onclick="sendVer(\\'' + v.project_id + '\\',' + v.version + ')">Send Proposal to Client</button>' +
        '</div><div id="gateMsg" class="muted" style="margin-top:6px;"></div>' +
        diffHtml +
        '<h3>Requirements &amp; Task 1 Feasibility Check</h3>' + reqRows +
        '<h3>Engineering Estimate (' + v.estimation.total_low_hours + 'h / ' + v.estimation.total_likely_hours + 'h / ' + v.estimation.total_high_hours + 'h · ' + v.estimation.currency + ' ' + v.estimation.estimated_likely_price + ')</h3>' +
        '<table><thead><tr><th>ID</th><th>Task</th><th>Low</th><th>Likely</th><th>High</th><th>Confidence</th></tr></thead><tbody>' + taskRows + '</tbody></table>' +
        '<h3>Client Proposal (' + v.proposal.approval_status + ')</h3>' +
        '<div class="box"><strong>Executive Summary:</strong> ' + v.proposal.executive_summary +
        '<br/><br/><strong>Pricing &amp; Effort:</strong> ' + v.proposal.effort_and_pricing_assumptions +
        '<br/><br/><strong>Exclusions:</strong><ul>' + v.scope.explicit_exclusions.map(x => '<li>' + x + '</li>').join('') + '</ul>' +
        '<strong>Open Questions:</strong><ul>' + v.scope.open_questions_and_risks.map(x => '<li>' + x + '</li>').join('') + '</ul></div>';
    }

    async function approveVer(pid, ver) {
      const r = await fetch('projects/' + pid + '/versions/' + ver + '/approve', {
        method: 'POST',
        headers: {'Content-Type':'application/json'},
        body: JSON.stringify({ reviewer: document.getElementById('reviewerName').value || 'reviewer', notes: 'Reviewed scope and estimates' })
      });
      const updated = await r.json();
      renderVersion(updated);
      loadProjects();
    }

    async function sendVer(pid, ver) {
      const r = await fetch('projects/' + pid + '/versions/' + ver + '/send', { method: 'POST' });
      const d = await r.json();
      document.getElementById('gateMsg').textContent = r.ok ? 'Proposal sent at ' + d.sent_at : ('GATE BLOCKED (' + r.status + '): ' + d.error);
      if (r.ok) openVersion(pid, ver);
    }

    loadHealth();
    loadSamples();
    loadProjects();
  </script>
</body>
</html>"""


def create_app(settings: ScopeSettings | None = None) -> Starlette:
    cfg = settings or get_settings()
    db = ScopeDB(cfg.db_path)
    pipeline = MeetingScopePipeline(db, cfg)

    async def ui_home(request: Request) -> HTMLResponse:
        return HTMLResponse(SCREEN3_HTML)

    async def health(request: Request) -> JSONResponse:
        kb = await pipeline.kb_client.health()
        return JSONResponse(
            {
                "status": "ok",
                "service": "meeting-to-scope",
                "llm_provider": cfg.llm_provider,
                "hourly_rate": cfg.hourly_rate,
                "currency": cfg.currency,
                "knowledge_brain": kb,
            }
        )

    async def list_sample_transcripts(request: Request) -> JSONResponse:
        meta_path = TASK3_DIR / "transcripts" / "metadata.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        for item in meta:
            item["text"] = (TASK3_DIR / "transcripts" / item["file"]).read_text(encoding="utf-8")
        return JSONResponse(meta)

    async def process_transcript(request: Request) -> JSONResponse:
        try:
            body = await request.json()
            req = ProcessTranscriptRequest.model_validate(body)
        except (json.JSONDecodeError, ValidationError) as exc:
            return JSONResponse({"error": "Invalid transcript request", "details": str(exc)}, status_code=400)
        res = await pipeline.process_transcript(req)
        return JSONResponse(res, status_code=201)

    async def list_projects(request: Request) -> JSONResponse:
        return JSONResponse(db.list_projects())

    async def get_version(request: Request) -> JSONResponse:
        pid = request.path_params["project_id"]
        ver = int(request.path_params["version"])
        res = db.get_version(pid, ver)
        if not res:
            return JSONResponse({"error": "Version not found"}, status_code=404)
        return JSONResponse(res)

    async def approve_version(request: Request) -> JSONResponse:
        pid = request.path_params["project_id"]
        ver = int(request.path_params["version"])
        try:
            body = await request.json()
            req = ApproveVersionRequest.model_validate(body)
        except (json.JSONDecodeError, ValidationError) as exc:
            return JSONResponse({"error": "Invalid approval payload", "details": str(exc)}, status_code=400)
        res = db.approve_version(pid, ver, req.reviewer, req.notes)
        if not res:
            return JSONResponse({"error": "Version not found"}, status_code=404)
        return JSONResponse(res)

    async def send_version(request: Request) -> JSONResponse:
        pid = request.path_params["project_id"]
        ver = int(request.path_params["version"])
        ok, msg = db.mark_sent(pid, ver)
        if not ok:
            code = 404 if msg == "Version not found" else 409
            return JSONResponse({"error": msg}, status_code=code)
        return JSONResponse({"status": "sent", "sent_at": msg})

    routes = [
        Route("/", ui_home, methods=["GET"]),
        Route("/health", health, methods=["GET"]),
        Route("/transcripts/samples", list_sample_transcripts, methods=["GET"]),
        Route("/projects/process", process_transcript, methods=["POST"]),
        Route("/projects", list_projects, methods=["GET"]),
        Route("/projects/{project_id}/versions/{version}", get_version, methods=["GET"]),
        Route("/projects/{project_id}/versions/{version}/approve", approve_version, methods=["POST"]),
        Route("/projects/{project_id}/versions/{version}/send", send_version, methods=["POST"]),
    ]

    app = Starlette(routes=routes)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.db = db
    app.state.pipeline = pipeline
    return app
