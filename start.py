"""One-command launcher for AI Tech Consultant (Task 1 + Task 2 + Task 3 + Unified Portal)."""

from __future__ import annotations

import argparse
import os
import signal
import subprocess
import sys
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import httpx

ROOT_DIR = Path(__file__).resolve().parent


def load_dotenv(env_path: Path) -> None:
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


load_dotenv(ROOT_DIR / ".env")

PORTAL_HOST = os.getenv("PORTAL_HOST", "0.0.0.0")
PORTAL_PORT = int(os.getenv("PORT", os.getenv("PORTAL_PORT", "8000")))
KB_PORT = int(os.getenv("KB_PORT", "8001"))
INBOX_PORT = int(os.getenv("INBOX_PORT", "8002"))
SCOPE_PORT = int(os.getenv("SCOPE_PORT", "8003"))

PORTAL_HTML = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>AI Tech Consultant — Workspace Portal</title>
  <style>
    :root {{
      --bg:#060913; --surface:#0f172a; --surface-2:#131c31; --border:#1e293b; --border-hi:#334155;
      --text:#f8fafc; --muted:#94a3b8; --accent:#38bdf8; --indigo:#6366f1;
      --ok:#10b981; --warn:#f59e0b; --err:#ef4444;
    }}
    * {{ box-sizing:border-box; font-family:'Inter',system-ui,-apple-system,'Segoe UI',sans-serif; }}
    body {{
      margin:0; min-height:100vh; color:var(--text);
      background: radial-gradient(900px 450px at 15% -10%, rgba(56,189,248,.14), transparent 60%),
                  radial-gradient(800px 420px at 85% 0%, rgba(99,102,241,.14), transparent 60%),
                  var(--bg);
    }}
    .topbar {{
      border-bottom:1px solid var(--border); background:rgba(6,9,19,.8); backdrop-filter:blur(10px);
      padding:14px 28px; display:flex; justify-content:space-between; align-items:center;
    }}
    .brand {{ display:flex; align-items:center; gap:10px; font-weight:700; font-size:16px; letter-spacing:-0.01em; }}
    .logo-dot {{ width:10px; height:10px; border-radius:50%; background:linear-gradient(135deg,var(--accent),var(--indigo)); box-shadow:0 0 12px var(--accent); }}
    .pill-muted {{ font-size:12px; color:var(--muted); border:1px solid var(--border); padding:4px 10px; border-radius:999px; background:var(--surface); }}
    main {{ max-width:1160px; margin:48px auto; padding:0 24px; }}
    .hero {{ max-width:760px; margin-bottom:32px; }}
    .eyebrow {{ display:inline-flex; align-items:center; gap:8px; font-size:12px; font-weight:600; color:var(--accent); text-transform:uppercase; letter-spacing:0.08em; margin-bottom:10px; }}
    h1 {{ margin:0 0 12px; font-size:36px; line-height:1.15; letter-spacing:-0.025em; }}
    .subtitle {{ color:var(--muted); font-size:16px; line-height:1.6; margin:0; }}
    .arch-strip {{
      display:flex; align-items:center; gap:10px; flex-wrap:wrap; margin-top:20px;
      padding:12px 16px; border-radius:12px; background:var(--surface); border:1px solid var(--border); font-size:13px; color:var(--muted);
    }}
    .arch-node {{ color:var(--text); font-weight:600; background:var(--surface-2); padding:4px 10px; border-radius:8px; border:1px solid var(--border-hi); }}
    .grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(310px,1fr)); gap:20px; margin-top:28px; }}
    .card {{
      background:linear-gradient(180deg, rgba(19,28,49,.85), rgba(15,23,42,.95));
      border:1px solid var(--border); border-radius:16px; padding:24px;
      display:flex; flex-direction:column; justify-content:space-between;
      transition:transform .18s ease, border-color .18s ease, box-shadow .18s ease;
      box-shadow:0 12px 32px -16px rgba(0,0,0,.7);
    }}
    .card:hover {{ transform:translateY(-3px); border-color:var(--border-hi); box-shadow:0 18px 40px -16px rgba(56,189,248,.18); }}
    .card-top {{ display:flex; justify-content:space-between; align-items:center; margin-bottom:14px; }}
    .icon-box {{
      width:38px; height:38px; border-radius:10px; display:flex; align-items:center; justify-content:center;
      font-weight:700; font-size:15px; background:rgba(56,189,248,.12); color:var(--accent); border:1px solid rgba(56,189,248,.25);
    }}
    .badge {{ display:inline-flex; align-items:center; gap:6px; padding:4px 10px; border-radius:999px; font-size:12px; font-weight:600; }}
    .badge::before {{ content:''; width:7px; height:7px; border-radius:50%; background:currentColor; }}
    .ok {{ background:rgba(16,185,129,.14); color:#34d399; border:1px solid rgba(16,185,129,.25); }}
    .err {{ background:rgba(239,68,68,.14); color:#f87171; border:1px solid rgba(239,68,68,.25); }}
    h2 {{ margin:0 0 8px; font-size:20px; letter-spacing:-0.01em; }}
    .desc {{ color:var(--muted); font-size:14px; line-height:1.55; margin:0 0 16px; }}
    .meta {{ font-size:12px; color:#cbd5e1; background:rgba(2,6,23,.55); border:1px solid var(--border); border-radius:8px; padding:8px 10px; margin-bottom:16px; font-family:ui-monospace,SFMono-Regular,Menlo,monospace; }}
    a.btn {{
      display:flex; align-items:center; justify-content:center; gap:8px;
      background:linear-gradient(135deg, #38bdf8, #6366f1); color:#ffffff; text-decoration:none;
      padding:11px 16px; border-radius:10px; font-weight:600; font-size:14px;
      transition:opacity .15s ease;
    }}
    a.btn:hover {{ opacity:.92; }}
  </style>
</head>
<body>
  <header class="topbar">
    <div class="brand"><span class="logo-dot"></span> AI Tech Consultant</div>
    <div class="pill-muted">Shared Knowledge API · Local Workspace</div>
  </header>
  <main>
    <div class="hero">
      <div class="eyebrow">Connected Operations Suite</div>
      <h1>One Knowledge Brain, Three Workflows</h1>
      <p class="subtitle">A shared Python knowledge service powering a strict TypeScript inbox copilot and a multi-agent meeting-to-scope builder.</p>
      <div class="arch-strip">
        <span class="arch-node">Knowledge Brain (:8001)</span>
        <span>→ HTTP POST /query →</span>
        <span class="arch-node">Support Inbox Copilot (:8002)</span>
        <span>+</span>
        <span class="arch-node">Meeting-to-Scope Builder (:8003)</span>
      </div>
    </div>

    <div class="grid">
      <div class="card">
        <div>
          <div class="card-top">
            <div class="icon-box">KB</div>
            <span class="badge" id="b1">Checking...</span>
          </div>
          <h2>Knowledge Brain</h2>
          <p class="desc">Polite sitemap ingestion, multimodal screenshot indexing, hybrid vector + FTS5 search, citations, daily delta sync, and human escalations.</p>
          <div class="meta" id="m1">Loading KB metrics...</div>
        </div>
        <a class="btn" href="/kb/">Open Knowledge Chat →</a>
      </div>

      <div class="card">
        <div>
          <div class="card-top">
            <div class="icon-box" style="background:rgba(99,102,241,.14);color:#818cf8;border-color:rgba(99,102,241,.3);">IN</div>
            <span class="badge" id="b2">Checking...</span>
          </div>
          <h2>Support Inbox Copilot</h2>
          <p class="desc">Triages 55 customer emails, queries Knowledge Brain over HTTP, drafts grounded replies, logs edits, and enforces the 20-approval autonomy gate.</p>
          <div class="meta" id="m2">Loading Inbox metrics...</div>
        </div>
        <a class="btn" href="/inbox/">Open Inbox Review →</a>
      </div>

      <div class="card">
        <div>
          <div class="card-top">
            <div class="icon-box" style="background:rgba(16,185,129,.12);color:#34d399;border-color:rgba(16,185,129,.28);">SC</div>
            <span class="badge" id="b3">Checking...</span>
          </div>
          <h2>Meeting-to-Scope Builder</h2>
          <p class="desc">Staged transcript analysis, live feasibility checks via Task 1, Low/Likely/High estimates, baseline diffing, and human approval gating.</p>
          <div class="meta" id="m3">Loading Scope metrics...</div>
        </div>
        <a class="btn" href="/scope/">Open Scope Builder →</a>
      </div>
    </div>
  </main>
  <script>
    async function probe(url, badgeId, metaId, label, formatter) {{
      const el = document.getElementById(badgeId);
      const meta = document.getElementById(metaId);
      try {{
        const r = await fetch(url);
        const d = await r.json();
        el.className = 'badge ok';
        el.textContent = label + ' · Online';
        meta.textContent = formatter(d);
      }} catch {{
        el.className = 'badge err';
        el.textContent = label + ' · Unavailable';
        meta.textContent = 'Service not reachable at ' + url;
      }}
    }}
    probe('/kb/health', 'b1', 'm1', 'Port {KB_PORT}', d =>
      `mode=${{d.llm_provider}} · articles=${{d.active_articles}} · chunks=${{d.active_chunks}} · escalations=${{d.open_escalations}}`
    );
    probe('/inbox/health', 'b2', 'm2', 'Port {INBOX_PORT}', d =>
      `mode=${{d.llm_provider}} · emails=${{d.email_count}} · prompt=${{d.active_prompt_version}}`
    );
    probe('/scope/health', 'b3', 'm3', 'Port {SCOPE_PORT}', d =>
      `mode=${{d.llm_provider}} · rate=${{d.currency}} ${{d.hourly_rate}}/hr · kb=${{d.knowledge_brain?.ok ? 'ok' : 'down'}}`
    );
  </script>
</body>
</html>"""


PROXY_ROUTES = {
    "/kb": f"http://127.0.0.1:{KB_PORT}",
    "/inbox": f"http://127.0.0.1:{INBOX_PORT}",
    "/scope": f"http://127.0.0.1:{SCOPE_PORT}",
}


class PortalHandler(BaseHTTPRequestHandler):
    def _proxy(self, method: str) -> None:
        for prefix, target_base in PROXY_ROUTES.items():
            if self.path == prefix:
                self.send_response(302)
                self.send_header("Location", prefix + "/")
                self.end_headers()
                return
            if self.path.startswith(prefix + "/"):
                subpath = self.path[len(prefix):]
                url = target_base + subpath
                length = int(self.headers.get("Content-Length", "0") or "0")
                body = self.rfile.read(length) if length > 0 else None
                fwd_headers = {}
                if "Content-Type" in self.headers:
                    fwd_headers["Content-Type"] = self.headers["Content-Type"]
                if "X-API-Key" in self.headers:
                    fwd_headers["X-API-Key"] = self.headers["X-API-Key"]
                try:
                    with httpx.Client(timeout=45.0) as client:
                        resp = client.request(method, url, content=body, headers=fwd_headers)
                    self.send_response(resp.status_code)
                    ct = resp.headers.get("Content-Type", "application/json")
                    self.send_header("Content-Type", ct)
                    self.end_headers()
                    self.wfile.write(resp.content)
                except Exception as exc:
                    self.send_response(502)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(f'{{"error":"Upstream unavailable","details":"{type(exc).__name__}"}}'.encode("utf-8"))
                return

        if method == "GET" and (self.path == "/" or self.path.startswith("/?")):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(PORTAL_HTML.encode("utf-8"))
            return

        if method == "GET" and self.path == "/health":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"status":"ok","service":"portal"}')
            return

        self.send_response(404)
        self.end_headers()

    def do_GET(self) -> None:
        self._proxy("GET")

    def do_POST(self) -> None:
        self._proxy("POST")

    def log_message(self, format: str, *args) -> None:
        return


def wait_for_health(url: str, name: str) -> None:
    for _ in range(50):
        try:
            r = httpx.get(url, timeout=1.0)
            if r.status_code == 200:
                print(f"[OK] {name} ready at {url.replace('/health', '')}")
                return
        except Exception:
            pass
        time.sleep(0.2)
    print(f"[WARN] {name} did not report healthy within timeout")


def main() -> None:
    parser = argparse.ArgumentParser(description="Start AI Tech Consultant services and Unified Portal.")
    parser.add_argument("--open", action="store_true", help="Automatically open the portal in your default browser.")
    args = parser.parse_args()

    env = os.environ.copy()
    env.setdefault("KB_API_URL", f"http://127.0.0.1:{KB_PORT}")

    procs: list[subprocess.Popen] = []
    try:
        print("Starting Task 1 (Knowledge Brain - Python)...")
        p1 = subprocess.Popen(
            [sys.executable, str(ROOT_DIR / "task1-knowledge-brain" / "app" / "main.py")],
            cwd=str(ROOT_DIR / "task1-knowledge-brain"),
            env=env,
        )
        procs.append(p1)
        wait_for_health(f"http://127.0.0.1:{KB_PORT}/health", "Task 1 Knowledge Brain")

        print("Starting Task 2 (Inbox Agent - TypeScript)...")
        p2 = subprocess.Popen(
            ["node", "src/index.ts"],
            cwd=str(ROOT_DIR / "task2-inbox-agent"),
            env=env,
        )
        procs.append(p2)
        wait_for_health(f"http://127.0.0.1:{INBOX_PORT}/health", "Task 2 Inbox Agent")

        print("Starting Task 3 (Meeting to Scope - Python)...")
        p3 = subprocess.Popen(
            [sys.executable, str(ROOT_DIR / "task3-meeting-to-scope" / "app" / "main.py")],
            cwd=str(ROOT_DIR / "task3-meeting-to-scope"),
            env=env,
        )
        procs.append(p3)
        wait_for_health(f"http://127.0.0.1:{SCOPE_PORT}/health", "Task 3 Meeting to Scope")

        portal = ThreadingHTTPServer((PORTAL_HOST, PORTAL_PORT), PortalHandler)
        portal_url = f"http://127.0.0.1:{PORTAL_PORT}"
        print(f"\nUnified Portal running at: {portal_url}")
        print(f"  - Knowledge Brain:         http://127.0.0.1:{KB_PORT}")
        print(f"  - Support Inbox Copilot:   http://127.0.0.1:{INBOX_PORT}")
        print(f"  - Meeting-to-Scope:        http://127.0.0.1:{SCOPE_PORT}")
        print("Press Ctrl+C to stop all services.\n")
        if args.open:
            webbrowser.open(portal_url)
        portal.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down AI Tech Consultant services...")
    finally:
        for p in procs:
            if p.poll() is None:
                p.terminate()
        for p in procs:
            try:
                p.wait(timeout=5)
            except Exception:
                p.kill()


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    main()
