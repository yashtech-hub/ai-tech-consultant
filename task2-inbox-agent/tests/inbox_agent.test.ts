import assert from "node:assert/strict";
import fs from "node:fs";
import http from "node:http";
import os from "node:os";
import path from "node:path";
import { afterEach, describe, it } from "node:test";
import { getConfig, TASK2_DIR, type InboxConfig } from "../src/config.ts";
import { createInboxServer } from "../src/server.ts";
import type { CustomerEmail } from "../src/types.ts";

function startMockKB(mode: "ok" | "down"): Promise<{ server: http.Server; port: number }> {
  return new Promise((resolve) => {
    const server = http.createServer(async (req, res) => {
      if (mode === "down") {
        res.writeHead(503, { "Content-Type": "application/json" });
        res.end(JSON.stringify({ error: "KB down" }));
        return;
      }
      if (req.url === "/health") {
        res.writeHead(200, { "Content-Type": "application/json" });
        res.end(JSON.stringify({ status: "ok", active_articles: 12 }));
        return;
      }
      if (req.url === "/query") {
        res.writeHead(200, { "Content-Type": "application/json" });
        res.end(
          JSON.stringify({
            request_id: "test-req",
            answer: "Go to Settings > Design Settings > General tab to upload your logo (max 280 px).",
            status: "answered",
            sources: [
              {
                article_id: "art-1",
                title: "How to Upload and Resize Your Website Logo",
                url: "https://support.brilliantdirectories.com/support/solutions/articles/12000001001-upload-website-logo",
                heading: "Uploading the Main Logo",
                relevance: 0.92,
                snippet: "Settings > Design Settings",
                images: [],
              },
            ],
            confidence: 0.92,
            needs_human: false,
            escalation_id: null,
            model_used: "mock-kb",
            latency_ms: 4,
            cost_usd: 0,
          })
        );
        return;
      }
      res.writeHead(404);
      res.end();
    });
    server.listen(0, "127.0.0.1", () => {
      const addr = server.address() as { port: number };
      resolve({ server, port: addr.port });
    });
  });
}

describe("Task 2 Inbox Agent", () => {
  const cleanups: Array<() => void> = [];

  afterEach(() => {
    while (cleanups.length) {
      const fn = cleanups.pop();
      fn?.();
    }
  });

  it("has at least 50 balanced realistic customer emails", () => {
    const emails = JSON.parse(
      fs.readFileSync(path.join(TASK2_DIR, "data", "customer_emails.json"), "utf8")
    ) as CustomerEmail[];
    assert.ok(emails.length >= 50, `Expected >= 50 emails, got ${emails.length}`);
    const categories = new Set(emails.map((e) => e.expected_category));
    assert.equal(categories.size, 7);
  });

  it("calls Task 1 API, drafts structured reply, and enforces 20-consecutive-approval + safety locks", async () => {
    const kb = await startMockKB("ok");
    cleanups.push(() => kb.server.close());

    const tmpDb = path.join(os.tmpdir(), `task2-test-${Date.now()}.db`);
    const cfg: InboxConfig = {
      ...getConfig(),
      dbPath: tmpDb,
      kbApiUrl: `http://127.0.0.1:${kb.port}`,
      llmProvider: "mock",
      autonomyThreshold: 20,
    };

    const { db, drafter, autonomy, learning } = createInboxServer(cfg, true);
    cleanups.push(() => {
      db.close();
      try { fs.unlinkSync(tmpDb); } catch {}
    });

    const howToEmail = db.db
      .prepare("SELECT * FROM emails WHERE email_id = 'EM-001'")
      .get() as unknown as CustomerEmail;

    // Generate 20 consecutive unchanged approvals for how_to
    for (let i = 0; i < 20; i++) {
      const draft = await drafter.processEmail(howToEmail);
      assert.equal(draft.category, "how_to");
      assert.equal(draft.kb_status, "grounded");
      assert.ok(draft.evidence_urls.length > 0);
      const rev = autonomy.recordReview(draft.draft_id, {
        action: "approve",
        final_reply: draft.suggested_reply,
        idempotency_key: `idem-${i}`,
      });
      assert.equal(rev.was_edited, false);
      if (i < 19) {
        assert.equal(rev.category_state.eligible_for_autonomy, false);
      } else {
        assert.equal(rev.category_state.consecutive_unchanged, 20);
        assert.equal(rev.category_state.eligible_for_autonomy, true);
      }
    }

    // Duplicate idempotency key must not increment twice
    const dExtra = await drafter.processEmail(howToEmail);
    const dupRes = autonomy.recordReview(dExtra.draft_id, {
      action: "approve",
      final_reply: dExtra.suggested_reply,
      idempotency_key: "idem-0",
    });
    assert.equal(dupRes.duplicate, true);
    assert.equal(dupRes.category_state.consecutive_unchanged, 20);

    // Enable autonomy on how_to, then verify next draft is autonomy_eligible
    const toggle = autonomy.setCategoryAutonomyEnabled("how_to", true);
    assert.equal(toggle.ok, true);
    const autoDraft = await drafter.processEmail(howToEmail, { autoSendIfEligible: true });
    assert.equal(autoDraft.autonomy_eligible, true);
    assert.equal(autoDraft.requires_human_approval, false);

    // Even if reviewer clicks "approve" with modified text, exact diff check resets streak & disables autonomy!
    const editedRes = autonomy.recordReview(autoDraft.draft_id, {
      action: "approve",
      final_reply: autoDraft.suggested_reply + "\nP.S. Edited by human.",
      correction_reason: "Added personal signoff",
    });
    assert.equal(editedRes.was_edited, true);
    assert.equal(editedRes.category_state.consecutive_unchanged, 0);
    assert.equal(editedRes.category_state.autonomy_enabled, false);

    // Safety-locked categories (refund_cancellation) can NEVER enable autonomy
    const refundLock = autonomy.setCategoryAutonomyEnabled("refund_cancellation", true);
    assert.equal(refundLock.ok, false);

    // Verify prompt versioning & rollback
    const v2 = learning.createAndActivatePromptVersion({
      instructions: "Keep replies under 120 words.",
      change_reason: "Reviewers shortened intros",
    });
    assert.equal(v2.is_active, 1);
    assert.equal(learning.rollbackPromptVersion("v1.0"), true);
  });

  it("handles Task 1 Knowledge Brain unavailability safely without fabricating product steps", async () => {
    const kb = await startMockKB("down");
    cleanups.push(() => kb.server.close());

    const tmpDb = path.join(os.tmpdir(), `task2-down-${Date.now()}.db`);
    const cfg: InboxConfig = {
      ...getConfig(),
      dbPath: tmpDb,
      kbApiUrl: `http://127.0.0.1:${kb.port}`,
      llmProvider: "mock",
    };

    const { db, drafter } = createInboxServer(cfg, true);
    cleanups.push(() => {
      db.close();
      try { fs.unlinkSync(tmpDb); } catch {}
    });

    const email = db.db
      .prepare("SELECT * FROM emails WHERE email_id = 'EM-001'")
      .get() as unknown as CustomerEmail;
    const draft = await drafter.processEmail(email);
    assert.equal(draft.kb_status, "kb_unavailable");
    assert.equal(draft.requires_human_approval, true);
    assert.match(draft.suggested_reply, /temporarily unavailable/i);
  });
});
