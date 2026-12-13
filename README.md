# AI Tech Consultant

A small software team spends most of its week looking up product behavior, answering repetitive support emails, and turning messy client calls into project quotes. This repo solves all three with one shared **Knowledge Brain** API (Python) used by a **Support Inbox Copilot** (TypeScript) and a **Meeting-to-Scope Builder** (Python).

## What Each Folder Does
- **`task1-knowledge-brain/` (Python, port `8001`)** — Crawls the Brilliant Directories Solution Center sitemap politely, parses articles and screenshot descriptions, answers questions with source citations, detects daily updates/removals, and escalates gaps to human experts.
- **`task2-inbox-agent/` (TypeScript, port `8002`)** — Triages 55 customer emails across 7 categories, calls Knowledge Brain over HTTP for facts, drafts structured replies, tracks human edits, and gates auto-sending behind 20 consecutive unchanged approvals (with hard safety locks on refunds, complaints, quotes, and projects).
- **`task3-meeting-to-scope/` (Python, port `8003`)** — Processes long meeting transcripts in stages, checks existing product capabilities through Knowledge Brain before quoting custom work, generates Low/Likely/High hour estimates and proposals, diffs follow-up calls against the approved baseline, and blocks sending until approved.
- **`shared-docs/`** — HTTP API contract (`api-contract.md`) and 10-minute walkthrough guide (`demo-script.md`).
- **`DESIGN.md` · `EVALS.md` · `AI_LOG.md`** — Architecture choices, measured evaluation results, and build notes.

## What You Need Installed
- **Python 3.12+**
- **Node.js 22.6+** (tested on Node 25.8.2 with built-in TypeScript support and `node:sqlite`)

## Simple Setup & Run (Any Computer)

**1. Clone and enter the folder**
```bash
git clone https://github.com/yashtech-hub/ai-tech-consultant.git
cd ai-tech-consultant
```

**2. Create a Python environment and install packages**

*Windows (PowerShell):*
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

*macOS / Linux:*
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

*(Optional)* Open `.env` and add `ANTHROPIC_API_KEY=sk-ant-...` for live Claude API calls. Leaving it blank runs everything in deterministic offline mode so you can test the whole system at zero API cost.

## Quick Start: Run & Open the Web App

Once setup is done, this single command starts all three services and opens the web portal:

```bash
python start.py --open
```

*(Or run `python start.py` and open the URL manually.)*

**Web Pages Available Once Running:**
- **Unified Portal:** `http://127.0.0.1:8000`
- **Knowledge Brain:** `http://127.0.0.1:8000/kb/` (direct: `:8001`)
- **Support Inbox Copilot:** `http://127.0.0.1:8000/inbox/` (direct: `:8002`)
- **Meeting-to-Scope Builder:** `http://127.0.0.1:8000/scope/` (direct: `:8003`)

Press `Ctrl+C` in the terminal to stop all services cleanly.

**VS Code Shortcut:** Open the folder in VS Code and press **`Ctrl+Shift+B`** → **Start AI Tech Consultant**.

## Get a Live Public URL
The portal on port `8000` reverse-proxies `/kb/`, `/inbox/`, and `/scope/` so the entire stack works from **one public URL**:

- **Option A — Cloud Deploy on Render (Permanent URL):**
  1. Push this repo to GitHub and open [dashboard.render.com](https://dashboard.render.com) → **New + → Web Service** (or **Blueprint** using `render.yaml`).
  2. Select `ai-tech-consultant` (Docker runtime), optionally add `ANTHROPIC_API_KEY` under Environment, and click **Deploy**.
  3. Render gives you a live HTTPS URL like `https://ai-tech-consultant.onrender.com`.

- **Option B — Instant Tunnel From Your PC (Zero Cloud Setup):**
  With `python start.py` running locally, open a second terminal and run:
  ```powershell
  npx -y cloudflared tunnel --url http://127.0.0.1:8000
  ```
  It prints a public `https://....trycloudflare.com` URL immediately.

## Run Tests & Evaluations
```bash
# Run all unit tests, integration tests, and offline evaluations
python scripts/verify_all.py

# Compare live Claude Haiku vs. Sonnet (requires ANTHROPIC_API_KEY in .env)
python scripts/verify_all.py --live
```
