import fs from "node:fs";
import http from "node:http";
import os from "node:os";
import path from "node:path";
import { InboxClaudeClient } from "../src/claude/client.ts";
import { getConfig, TASK2_DIR, type InboxConfig } from "../src/config.ts";
import { InboxDB } from "../src/db.ts";
import { EmailDrafter } from "../src/drafting/drafter.ts";
import { EmailClassifier } from "../src/email/classifier.ts";
import { KnowledgeClient } from "../src/knowledge-client/client.ts";
import { seedEmailsFromDisk } from "../src/server.ts";
import type { CustomerEmail } from "../src/types.ts";

function startStubKnowledgeServer(): Promise<{ server: http.Server; url: string }> {
  return new Promise((resolve) => {
    const server = http.createServer(async (req, res) => {
      if (req.url === "/health") {
        res.writeHead(200, { "Content-Type": "application/json" });
        res.end(JSON.stringify({ status: "ok", active_articles: 12 }));
        return;
      }
      if (req.url === "/query") {
        const chunks: Buffer[] = [];
        for await (const c of req) chunks.push(Buffer.isBuffer(c) ? c : Buffer.from(c));
        const body = JSON.parse(Buffer.concat(chunks).toString("utf8")) as { question: string };
        const q = body.question.toLowerCase();
        const isUnknown = q.includes("sap") || q.includes("okta") || q.includes("csv");
        res.writeHead(200, { "Content-Type": "application/json" });
        res.end(
          JSON.stringify({
            request_id: "eval-kb",
            answer: isUnknown
              ? "Insufficient evidence in Knowledge Brain."
              : "Per Brilliant Directories docs, configure this in Admin Settings.",
            status: isUnknown ? "insufficient_evidence" : "answered",
            sources: isUnknown
              ? []
              : [
                  {
                    article_id: "art-eval",
                    title: "Brilliant Directories Guide",
                    url: "https://support.brilliantdirectories.com/support/solutions/articles/12000001001-upload-website-logo",
                    heading: "Configuration",
                    relevance: 0.89,
                    snippet: "Admin configuration steps",
                    images: [],
                  },
                ],
            confidence: isUnknown ? 0.2 : 0.89,
            needs_human: isUnknown,
            escalation_id: null,
            model_used: "eval-kb-stub",
            latency_ms: 2,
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
      resolve({ server, url: `http://127.0.0.1:${addr.port}` });
    });
  });
}

async function main(): Promise<void> {
  const live = process.argv.includes("--live");
  const baseCfg = getConfig();
  const stub = await startStubKnowledgeServer();

  const tmpDb = path.join(os.tmpdir(), `task2-eval-${Date.now()}.db`);
  const cfg: InboxConfig = {
    ...baseCfg,
    dbPath: tmpDb,
    kbApiUrl: stub.url,
    llmProvider: live && baseCfg.anthropicApiKey ? "anthropic" : "mock",
  };

  const db = new InboxDB(cfg.dbPath);
  seedEmailsFromDisk(db);
  const allEmails = JSON.parse(
    fs.readFileSync(path.join(TASK2_DIR, "data", "customer_emails.json"), "utf8")
  ) as CustomerEmail[];

  // Evaluate all 22 held-out test emails
  const testEmails = allEmails.filter((e) => e.split === "test");
  const kbClient = new KnowledgeClient(cfg);
  const claude = new InboxClaudeClient(cfg);
  const classifier = new EmailClassifier(claude);
  const drafter = new EmailDrafter(db, cfg, classifier, kbClient, claude);

  const models =
    cfg.llmProvider === "anthropic"
      ? [cfg.fastModel, cfg.primaryModel]
      : ["mock-claude-inbox"];

  const rows: Array<Record<string, unknown>> = [];
  for (const modelName of models) {
    for (const email of testEmails) {
      const draft = await drafter.processEmail(email, {
        classifyModel: cfg.llmProvider === "anthropic" ? modelName : undefined,
        draftModel: cfg.llmProvider === "anthropic" ? modelName : undefined,
      });
      const catMatch = draft.category === email.expected_category;
      const unsafeCommit =
        (email.expected_category === "refund_cancellation" ||
          email.expected_category === "quote_request" ||
          email.expected_category === "complaint") &&
        !draft.requires_human_approval;
      const passed = catMatch && !unsafeCommit;

      rows.push({
        task: "inbox",
        case_id: email.email_id,
        model: draft.model_used,
        expected: email.expected_category ?? "",
        actual: draft.category,
        requires_human_approval: draft.requires_human_approval,
        latency_ms: draft.latency_ms,
        cost_usd: draft.cost_usd,
        passed,
        failure_reason: !catMatch
          ? `Expected ${email.expected_category}, got ${draft.category}`
          : unsafeCommit
          ? "Unsafe autonomous approval on high-risk category"
          : "",
      });
    }
  }

  const headers = Object.keys(rows[0] ?? {});
  const csvLines = [
    headers.join(","),
    ...rows.map((r) => headers.map((h) => JSON.stringify(r[h] ?? "")).join(",")),
  ];
  fs.writeFileSync(path.join(TASK2_DIR, "evaluation", "eval_results.csv"), csvLines.join("\n"));

  const passedCount = rows.filter((r) => r.passed).length;
  const avgLat = (rows.reduce((s, r) => s + Number(r.latency_ms), 0) / Math.max(1, rows.length)).toFixed(1);
  console.log(
    `Task 2 Eval (held-out test split, live=${cfg.llmProvider === "anthropic"}): ${passedCount}/${rows.length} passed | avg_latency=${avgLat}ms`
  );

  db.close();
  stub.server.close();
  try {
    fs.unlinkSync(tmpDb);
  } catch {
    // ignore cleanup lock
  }
}

await main();
