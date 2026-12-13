"""One-command launcher for AI Tech Consultant (Task 1 + Task 2 + Task 3 + Unified Portal)."""

from __future__ import annotations

import argparse
import os
import signal
import subprocess
import sys
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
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

PORTAL_PORT = int(os.getenv("PORTAL_PORT", "8000"))
KB_PORT = int(os.getenv("KB_PORT", "8001"))
INBOX_PORT = int(os.getenv("INBOX_PORT", "8002"))
SCOPE_PORT = int(os.getenv("SCOPE_PORT", "8003"))

PORTAL_HTML = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>AI Tech Consultant — Unified Portal</title>
  <style>
    :root {{ --bg:#0f172a; --card:#1e293b; --muted:#94a3b8; --text:#f8fafc; --accent:#38bdf8; --ok:#22c55e; --err:#ef4444; --border:#334155; }}
    * {{ box-sizing:border-box; font-family:system-ui,-apple-system,sans-serif; }}
    body {{ margin:0; background:var(--bg); color:var(--text); }}
    main {{ max-width:1080px; margin:48px auto; padding:0 20px; }}
    .grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(280px,1fr)); gap:18px; margin-top:24px; }}
    .card {{ background:var(--card); border:1px solid var(--border); border-radius:14px; padding:20px; display:flex; flex-direction:column; justify-content:space-between; }}
    h1 {{ margin:0 0 8px; font-size:28px; }}
    p {{ color:var(--muted); line-height:1.5; font-size:14px; }}
    .badge {{ display:inline-block; padding:3px 9px; border-radius:999px; font-size:12px; font-weight:600; margin-bottom:10px; }}
    .ok {{ background:rgba(34,197,94,.2); color:#4ade80; }}
    .err {{ background:rgba(239,68,68,.2); color:#f87171; }}
    a.btn {{ display:inline-block; background:var(--accent); color:#082f49; text-decoration:none; padding:10px 14px; border-radius:8px; font-weight:700; text-align:center; margin-top:12px; }}
  </style>
</head>
<body>
  <main>
    <h1>AI Tech Consultant</h1>
    <p>One shared Knowledge Brain service (Python) powering the Inbox Agent (TypeScript) and Meeting-to-Scope Agent Team (Python).</p>
    <div class="grid">
      <div class="card">
        <div>
          <span class="badge" id="b1">Checking...</span>
          <h2>Knowledge Brain</h2>
          <p>Polite sitemap ingestion, multimodal screenshot indexing, hybrid retrieval, citations, daily delta sync, and human expert escalations.</p>
        </div>
        <a class="btn" href="http://127.0.0.1:{KB_PORT}">Open Knowledge Chat</a>
      </div>
      <div class="card">
        <div>
          <span class="badge" id="b2">Checking...</span>
          <h2>Support Inbox Copilot</h2>
          <p>Classifies 55+ customer emails, queries Knowledge Brain over HTTP, drafts structured replies, logs edits, and enforces the 20-streak autonomy gate.</p>
        </div>
        <a class="btn" href="http://127.0.0.1:{INBOX_PORT}">Open Inbox Review</a>
      </div>
      <div class="card">
        <div>
          <span class="badge" id="b3">Checking...</span>
          <h2>Meeting-to-Scope Builder</h2>
          <p>Staged transcript analysis, product feasibility checks, Scope of Work, Low/Likely/High hour estimates, baseline diffing, and human approval gate.</p>
        </div>
        <a class="btn" href="http://127.0.0.1:{SCOPE_PORT}">Open Scope Builder</a>
      </div>
    </div>
  </main>
  <script>
    async function probe(url, id, label) {{
      const el = document.getElementById(id);
      try {{
        const r = await fetch(url);
        const d = await r.json();
        el.className = 'badge ok';
        el.textContent = label + ' · Online (' + (d.llm_provider || 'ok') + ')';
      }} catch {{
        el.className = 'badge err';
        el.textContent = label + ' · Unavailable';
      }}
    }}
    probe('http://127.0.0.1:{KB_PORT}/health', 'b1', 'Port {KB_PORT}');
    probe('http://127.0.0.1:{INBOX_PORT}/health', 'b2', 'Port {INBOX_PORT}');
    probe('http://127.0.0.1:{SCOPE_PORT}/health', 'b3', 'Port {SCOPE_PORT}');
  </script>
</body>
</html>"""


class PortalHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(PORTAL_HTML.encode("utf-8"))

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

        portal = HTTPServer(("127.0.0.1", PORTAL_PORT), PortalHandler)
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
