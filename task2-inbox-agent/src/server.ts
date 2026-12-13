import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import { InboxClaudeClient } from "./claude/client.ts";
import { getConfig, TASK2_DIR, type InboxConfig } from "./config.ts";
import { InboxDB } from "./db.ts";
import { EmailDrafter } from "./drafting/drafter.ts";
import { EmailClassifier } from "./email/classifier.ts";
import { AutonomyManager } from "./feedback/autonomy.ts";
import { FeedbackLearningService } from "./feedback/learning.ts";
import { KnowledgeClient } from "./knowledge-client/client.ts";
import type { CustomerEmail, EmailCategory, ReviewActionRequest } from "./types.ts";

const SCREEN2_HTML = `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Support Inbox Copilot · AI Tech Consultant</title>
  <style>
    :root {
      --bg:#060913; --surface:#0f172a; --surface-2:#131c31; --border:#1e293b; --border-hi:#334155;
      --text:#f8fafc; --muted:#94a3b8; --accent:#38bdf8; --indigo:#6366f1;
      --ok:#10b981; --warn:#f59e0b; --err:#ef4444;
    }
    * { box-sizing:border-box; font-family:'Inter',system-ui,-apple-system,'Segoe UI',sans-serif; }
    body {
      margin:0; min-height:100vh; color:var(--text);
      background: radial-gradient(800px 380px at 85% -10%, rgba(99,102,241,.13), transparent 60%), var(--bg);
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
    main { max-width:1320px; margin:22px auto; padding:0 18px; display:grid; grid-template-columns: 370px 1fr; gap:20px; }
    @media (max-width: 960px) { main { grid-template-columns:1fr; } }
    .card {
      background:var(--surface); border:1px solid var(--border); border-radius:14px; padding:18px;
      box-shadow:0 12px 30px -18px rgba(0,0,0,.8);
    }
    h1 { font-size:19px; margin:0 0 3px; letter-spacing:-0.01em; }
    h2 { font-size:15px; margin:0 0 10px; color:#e2e8f0; }
    .list { max-height:600px; overflow:auto; display:flex; flex-direction:column; gap:8px; padding-right:4px; }
    .item {
      padding:11px 12px; border:1px solid var(--border); border-radius:10px; background:#070c18;
      cursor:pointer; font-size:13px; transition:border-color .15s, background .15s;
    }
    .item:hover { border-color:var(--border-hi); background:#0b1222; }
    .item.active { border-color:var(--accent); background:rgba(56,189,248,.07); }
    .badge { display:inline-flex; align-items:center; padding:3px 9px; border-radius:999px; font-size:11px; font-weight:600; }
    .ok { background:rgba(16,185,129,.16); color:#34d399; border:1px solid rgba(16,185,129,.28); }
    .warn { background:rgba(245,158,11,.16); color:#fbbf24; border:1px solid rgba(245,158,11,.28); }
    .err { background:rgba(239,68,68,.16); color:#f87171; border:1px solid rgba(239,68,68,.28); }
    textarea, input, select {
      width:100%; padding:10px 12px; border-radius:9px; border:1px solid var(--border-hi);
      background:#070c18; color:var(--text); margin-bottom:9px; font-size:13px; outline:none;
    }
    textarea:focus, input:focus, select:focus { border-color:var(--accent); }
    button {
      background:linear-gradient(135deg,#38bdf8,#6366f1); color:#fff; border:none;
      padding:9px 14px; border-radius:9px; font-weight:600; cursor:pointer; font-size:13px; transition:opacity .15s;
    }
    button:hover { opacity:.92; }
    button.secondary { background:var(--surface-2); color:#e2e8f0; border:1px solid var(--border-hi); }
    button.danger { background:rgba(239,68,68,.18); color:#fca5a5; border:1px solid rgba(239,68,68,.35); }
    .row { display:flex; gap:8px; flex-wrap:wrap; align-items:center; }
    .muted { color:var(--muted); font-size:12px; }
    .grid2 { display:grid; grid-template-columns:1fr 1fr; gap:16px; }
    @media (max-width:820px){ .grid2 { grid-template-columns:1fr; } }
    .bar-bg { height:6px; border-radius:999px; background:#1e293b; overflow:hidden; margin-top:4px; }
    .bar-fill { height:100%; background:linear-gradient(90deg,#38bdf8,#10b981); }
  </style>
</head>
<body>
  <header>
    <div>
      <h1>Support Inbox Copilot (TypeScript)</h1>
      <div class="muted" id="statusBar">Checking Knowledge Brain connection...</div>
    </div>
    <nav class="nav" id="topNav">
      <a href="/">Portal</a>
      <a href="/kb/">Knowledge Brain</a>
      <a class="active" href="/inbox/">Inbox Copilot</a>
      <a href="/scope/">Scope Builder</a>
    </nav>
  </header>
  <main>
    <section class="card">
      <div class="row" style="justify-content:space-between; margin-bottom:10px;">
        <h2 style="margin:0;">Customer Queue (55)</h2>
        <select id="catFilter" style="width:auto; margin:0; padding:6px 10px;" onchange="loadEmails()">
          <option value="">All Categories</option>
          <option value="how_to">how_to</option>
          <option value="troubleshooting">troubleshooting</option>
          <option value="project_request">project_request</option>
          <option value="refund_cancellation">refund_cancellation</option>
          <option value="complaint">complaint</option>
          <option value="quote_request">quote_request</option>
          <option value="follow_up">follow_up</option>
        </select>
      </div>
      <div id="emailList" class="list"></div>
    </section>

    <section style="display:flex; flex-direction:column; gap:18px;">
      <div class="card" id="workspace">
        <h2>Select an email to draft &amp; review</h2>
        <div class="muted">Inbox Copilot queries Knowledge Brain over HTTP, validates structured draft JSON, and enforces the 20-consecutive-approval gate.</div>
      </div>

      <div class="grid2">
        <div class="card">
          <h2>20-Consecutive-Approval Tracker</h2>
          <div id="autonomyTable" class="muted">Loading...</div>
        </div>
        <div class="card">
          <h2>Feedback &amp; Prompt Versions</h2>
          <div id="learningBox" class="muted">Loading...</div>
        </div>
      </div>
    </section>
  </main>

  <script>
    if (!location.pathname.startsWith('/inbox')) {
      const links = document.querySelectorAll('#topNav a');
      if (links[0]) links[0].href = 'http://127.0.0.1:8000';
      if (links[1]) links[1].href = 'http://127.0.0.1:8001';
      if (links[2]) links[2].href = 'http://127.0.0.1:8002';
      if (links[3]) links[3].href = 'http://127.0.0.1:8003';
    }
    let emails = [];
    let selectedId = null;

    async function loadHealth() {
      const r = await fetch('health');
      const h = await r.json();
      const kbMsg = h.knowledge_brain.ok
        ? 'Knowledge Brain: Connected (' + h.knowledge_brain.active_articles + ' articles)'
        : 'Knowledge service unavailable (' + h.knowledge_brain.status + ')';
      document.getElementById('statusBar').textContent =
        'Mode: ' + h.llm_provider + ' | ' + kbMsg + ' | Active Prompt: ' + h.active_prompt_version;
    }

    async function loadEmails() {
      const cat = document.getElementById('catFilter').value;
      const r = await fetch('emails');
      emails = await r.json();
      const filtered = cat ? emails.filter(e => (e.expected_category === cat || (e.latest_draft && e.latest_draft.category === cat))) : emails;
      const list = document.getElementById('emailList');
      list.innerHTML = filtered.map(e => {
        const badge = e.status === 'pending' ? 'warn' : (e.status === 'rejected' ? 'err' : 'ok');
        return '<div class="item ' + (e.email_id === selectedId ? 'active' : '') + '" onclick="selectEmail(\\'' + e.email_id + '\\')">' +
          '<div class="row" style="justify-content:space-between;"><strong>' + e.email_id + ' · ' + e.sender_name + '</strong><span class="badge ' + badge + '">' + e.status + '</span></div>' +
          '<div style="margin-top:4px;">' + e.subject + '</div>' +
          '<div class="muted">Expected: ' + (e.expected_category || 'n/a') + ' (' + e.split + ')</div></div>';
      }).join('');
    }

    function selectEmail(id) {
      selectedId = id;
      loadEmails();
      renderWorkspace();
    }

    function renderWorkspace() {
      const e = emails.find(x => x.email_id === selectedId);
      if (!e) return;
      const d = e.latest_draft;
      const cites = d ? (JSON.parse(d.evidence_urls_json || '[]').map(u => '<div><a href="' + u + '" target="_blank" style="color:#38bdf8">' + u + '</a></div>').join('')) : '';
      document.getElementById('workspace').innerHTML =
        '<div class="row" style="justify-content:space-between;"><h2>' + e.email_id + ': ' + e.subject + '</h2>' +
        '<button onclick="generateDraft(\\'' + e.email_id + '\\')">Generate / Refresh Draft</button></div>' +
        '<div class="muted" style="margin-bottom:8px;">From: ' + e.sender_name + ' &lt;' + e.sender_email + '&gt;</div>' +
        '<div style="background:#0b1220;padding:10px;border-radius:8px;border:1px solid var(--border);white-space:pre-wrap;font-size:13px;">' + e.body.replace(/</g,'&lt;') + '</div>' +
        (d ? (
          '<div style="margin-top:12px;">' +
          '<div class="row"><span class="badge ok">Category: ' + d.category + '</span>' +
          '<span class="badge ' + (d.risk_level === 'high' ? 'err' : 'warn') + '">Risk: ' + d.risk_level + '</span>' +
          '<span class="badge ' + (d.kb_status === 'kb_unavailable' ? 'err' : 'ok') + '">KB: ' + d.kb_status + '</span>' +
          '<span class="muted">' + d.model_used + ' · ' + d.latency_ms + 'ms · $' + d.cost_usd + '</span></div>' +
          '<div class="muted" style="margin:6px 0;">Autonomy: ' + (d.autonomy_eligible ? 'Eligible' : d.autonomy_blocked_reason) + '</div>' +
          (cites ? '<div style="margin:6px 0;font-size:12px;"><strong>Task 1 Citations:</strong>' + cites + '</div>' : '') +
          '<label class="muted">Suggested Reply (edit below before sending if needed):</label>' +
          '<textarea id="replyBox" rows="7">' + d.suggested_reply.replace(/</g,'&lt;') + '</textarea>' +
          '<input id="reasonBox" placeholder="Optional correction reason (e.g., shortened intro, added billing caveat)" />' +
          '<div class="row">' +
          '<button onclick="submitReview(\\'' + d.draft_id + '\\', \\'approve\\')">Approve &amp; Send</button>' +
          '<button class="secondary" onclick="submitReview(\\'' + d.draft_id + '\\', \\'edit_and_send\\')">Save Edit &amp; Send</button>' +
          '<button class="danger" onclick="submitReview(\\'' + d.draft_id + '\\', \\'reject\\')">Reject</button>' +
          '</div></div>'
        ) : '<div class="muted" style="margin-top:12px;">Click "Generate / Refresh Draft" to call Task 1 Knowledge Brain and draft a structured reply.</div>');
    }

    async function generateDraft(emailId) {
      await fetch('emails/' + emailId + '/draft', { method: 'POST', headers: {'Content-Type':'application/json'}, body: '{}' });
      await loadEmails();
      renderWorkspace();
      await loadHealth();
    }

    async function submitReview(draftId, action) {
      const replyEl = document.getElementById('replyBox');
      const reasonEl = document.getElementById('reasonBox');
      await fetch('drafts/' + draftId + '/review', {
        method: 'POST',
        headers: {'Content-Type':'application/json'},
        body: JSON.stringify({
          action: action,
          final_reply: replyEl ? replyEl.value : '',
          correction_reason: reasonEl ? reasonEl.value : '',
          idempotency_key: draftId + '-' + action + '-' + Date.now()
        })
      });
      await loadEmails();
      renderWorkspace();
      await loadAutonomy();
      await loadLearning();
    }

    async function loadAutonomy() {
      const r = await fetch('autonomy');
      const rows = await r.json();
      document.getElementById('autonomyTable').innerHTML = rows.map(s => {
        const pct = Math.min(100, Math.round((s.consecutive_unchanged / 20) * 100));
        return '<div style="padding:8px 0;border-bottom:1px solid var(--border);font-size:12px;">' +
          '<div class="row" style="justify-content:space-between;"><strong>' + s.category + '</strong>' +
          '<span>' + s.consecutive_unchanged + '/20 ' +
          (s.safety_locked ? '<span class="badge err">Safety Locked</span>' : (s.autonomy_enabled ? '<span class="badge ok">Auto ON</span>' : '<span class="badge warn">Manual</span>')) +
          '</span></div>' +
          '<div class="bar-bg"><div class="bar-fill" style="width:' + pct + '%"></div></div>' +
          '</div>';
      }).join('');
    }

    async function loadLearning() {
      const r = await fetch('learning');
      const d = await r.json();
      document.getElementById('learningBox').innerHTML =
        '<div style="font-size:13px;">Feedback count: <strong>' + d.patterns.total_feedback + '</strong> | Edit rate: <strong>' + (d.patterns.edit_rate * 100).toFixed(1) + '%</strong></div>' +
        '<div class="muted" style="margin-top:6px;">Versions: ' + d.versions.map(v => v.version + (v.is_active ? ' (active)' : '')).join(', ') + '</div>';
    }

    loadHealth();
    loadEmails();
    loadAutonomy();
    loadLearning();
  </script>
</body>
</html>`;

export function seedEmailsFromDisk(db: InboxDB, datasetPath?: string): number {
  const filePath = datasetPath ?? path.join(TASK2_DIR, "data", "customer_emails.json");
  const raw = JSON.parse(fs.readFileSync(filePath, "utf8")) as CustomerEmail[];
  const stmt = db.db.prepare(`
    INSERT OR IGNORE INTO emails
    (email_id, sender_name, sender_email, subject, body, received_at, thread_context, expected_category, expected_risk, expected_behavior, split, status)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending')
  `);
  let inserted = 0;
  for (const e of raw) {
    const info = stmt.run(
      e.email_id,
      e.sender_name,
      e.sender_email,
      e.subject,
      e.body,
      e.received_at,
      e.thread_context ?? "",
      e.expected_category ?? null,
      e.expected_risk ?? null,
      e.expected_behavior ?? null,
      e.split ?? "dev"
    );
    if (Number(info.changes) > 0) inserted += 1;
  }
  return inserted;
}

async function readJsonBody(req: http.IncomingMessage): Promise<Record<string, unknown>> {
  const chunks: Buffer[] = [];
  for await (const chunk of req) {
    chunks.push(Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk));
  }
  const text = Buffer.concat(chunks).toString("utf8").trim();
  if (!text) return {};
  return JSON.parse(text) as Record<string, unknown>;
}

function sendJson(res: http.ServerResponse, status: number, payload: unknown): void {
  res.writeHead(status, {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type",
  });
  res.end(JSON.stringify(payload));
}

export function createInboxServer(config?: InboxConfig, autoSeed = true): {
  server: http.Server;
  db: InboxDB;
  drafter: EmailDrafter;
  autonomy: AutonomyManager;
  learning: FeedbackLearningService;
  kbClient: KnowledgeClient;
} {
  const cfg = config ?? getConfig();
  const db = new InboxDB(cfg.dbPath);
  if (autoSeed) seedEmailsFromDisk(db);

  const kbClient = new KnowledgeClient(cfg);
  const claude = new InboxClaudeClient(cfg);
  const classifier = new EmailClassifier(claude);
  const drafter = new EmailDrafter(db, cfg, classifier, kbClient, claude);
  const autonomy = new AutonomyManager(db, cfg);
  const learning = new FeedbackLearningService(db);

  const server = http.createServer(async (req, res) => {
    const method = req.method ?? "GET";
    const url = new URL(req.url ?? "/", `http://${req.headers.host ?? "127.0.0.1"}`);
    const pathname = url.pathname;

    if (method === "OPTIONS") {
      res.writeHead(204, {
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type",
      });
      res.end();
      return;
    }

    try {
      if (method === "GET" && pathname === "/") {
        res.writeHead(200, { "Content-Type": "text/html; charset=utf-8" });
        res.end(SCREEN2_HTML);
        return;
      }

      if (method === "GET" && pathname === "/health") {
        const kb = await kbClient.health();
        const emailCount = (db.db.prepare("SELECT COUNT(*) as c FROM emails").get() as { c: number }).c;
        const prompt = drafter.getActivePromptVersion();
        sendJson(res, 200, {
          status: "ok",
          service: "inbox-agent-ts",
          llm_provider: cfg.llmProvider,
          email_count: emailCount,
          active_prompt_version: prompt.version,
          knowledge_brain: kb,
        });
        return;
      }

      if (method === "GET" && pathname === "/emails") {
        const rows = db.db.prepare("SELECT * FROM emails ORDER BY email_id ASC").all() as Array<
          Record<string, unknown>
        >;
        const enriched = rows.map((e) => {
          const latestDraft = db.db
            .prepare("SELECT * FROM drafts WHERE email_id = ? ORDER BY created_at DESC LIMIT 1")
            .get(String(e.email_id));
          return { ...e, latest_draft: latestDraft ?? null };
        });
        sendJson(res, 200, enriched);
        return;
      }

      if (method === "POST" && pathname === "/emails") {
        const body = (await readJsonBody(req)) as unknown as CustomerEmail;
        if (!body.email_id || !body.subject || !body.body) {
          sendJson(res, 400, { error: "email_id, subject, and body are required" });
          return;
        }
        db.db
          .prepare(
            `INSERT OR REPLACE INTO emails
            (email_id, sender_name, sender_email, subject, body, received_at, thread_context, split, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'custom', 'pending')`
          )
          .run(
            body.email_id,
            body.sender_name ?? "Customer",
            body.sender_email ?? "customer@example.com",
            body.subject,
            body.body,
            body.received_at ?? new Date().toISOString(),
            body.thread_context ?? ""
          );
        const draft = await drafter.processEmail(body);
        sendJson(res, 201, draft);
        return;
      }

      const draftMatch = pathname.match(/^\/emails\/([^/]+)\/draft$/);
      if (method === "POST" && draftMatch) {
        const emailId = decodeURIComponent(draftMatch[1] ?? "");
        const email = db.db.prepare("SELECT * FROM emails WHERE email_id = ?").get(emailId) as
          | CustomerEmail
          | undefined;
        if (!email) {
          sendJson(res, 404, { error: "Email not found" });
          return;
        }
        const body = await readJsonBody(req);
        const draft = await drafter.processEmail(email, {
          autoSendIfEligible: Boolean(body.auto_send_if_eligible),
        });
        sendJson(res, 200, draft);
        return;
      }

      const reviewMatch = pathname.match(/^\/drafts\/([^/]+)\/review$/);
      if (method === "POST" && reviewMatch) {
        const draftId = decodeURIComponent(reviewMatch[1] ?? "");
        const body = (await readJsonBody(req)) as unknown as ReviewActionRequest;
        if (!body.action) {
          sendJson(res, 400, { error: "action is required" });
          return;
        }
        const result = autonomy.recordReview(draftId, body);
        sendJson(res, 200, result);
        return;
      }

      if (method === "GET" && pathname === "/autonomy") {
        sendJson(res, 200, autonomy.getStates());
        return;
      }

      if (method === "POST" && pathname === "/autonomy/toggle") {
        const body = await readJsonBody(req);
        const result = autonomy.setCategoryAutonomyEnabled(
          body.category as EmailCategory,
          Boolean(body.enabled)
        );
        sendJson(res, result.ok ? 200 : 400, result);
        return;
      }

      if (method === "GET" && pathname === "/learning") {
        sendJson(res, 200, {
          patterns: learning.analyzeCorrectionPatterns(),
          versions: learning.listPromptVersions(),
          feedback: learning.getFeedbackHistory(25),
        });
        return;
      }

      if (method === "POST" && pathname === "/learning/prompts") {
        const body = await readJsonBody(req);
        if (typeof body.instructions !== "string" || typeof body.change_reason !== "string") {
          sendJson(res, 400, { error: "instructions and change_reason required" });
          return;
        }
        const rec = learning.createAndActivatePromptVersion({
          instructions: body.instructions,
          change_reason: body.change_reason,
        });
        sendJson(res, 201, rec);
        return;
      }

      if (method === "POST" && pathname === "/learning/rollback") {
        const body = await readJsonBody(req);
        const ok = learning.rollbackPromptVersion(String(body.version ?? ""));
        sendJson(res, ok ? 200 : 404, { ok });
        return;
      }

      sendJson(res, 404, { error: "Not found" });
    } catch (err) {
      sendJson(res, 500, {
        error: "Internal error",
        details: err instanceof Error ? err.message : String(err),
      });
    }
  });

  return { server, db, drafter, autonomy, learning, kbClient };
}
