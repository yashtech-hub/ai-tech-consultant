import crypto from "node:crypto";
import { SAFETY_LOCKED_CATEGORIES, type InboxConfig } from "../config.ts";
import type { InboxDB } from "../db.ts";
import { nowIso } from "../db.ts";
import type { InboxClaudeClient } from "../claude/client.ts";
import type { EmailClassifier } from "../email/classifier.ts";
import {
  KnowledgeClient,
  KnowledgeServiceUnavailableError,
} from "../knowledge-client/client.ts";
import {
  validateStructuredDraftPayload,
  type CategoryAutonomyState,
  type CustomerEmail,
  type KnowledgeQueryResponse,
  type StructuredEmailDraft,
} from "../types.ts";

const UNSAFE_PROMISE_PATTERNS = [
  /your refund of \$\d+/i,
  /we guarantee delivery by/i,
  /fixed price is \$\d+/i,
  /automatically refunded your card/i,
];

function sanitizeOutgoingLinks(reply: string, allowedUrls: string[]): string {
  const found = reply.match(/https?:\/\/[^\s\])>"']+/g) ?? [];
  let sanitized = reply;
  const allowedSet = new Set(allowedUrls);
  for (const url of found) {
    const clean = url.replace(/[.,;:]+$/, "");
    if (!allowedSet.has(clean)) {
      sanitized = sanitized.replace(url, "[unverified-link-removed]");
    }
  }
  return sanitized;
}

export class EmailDrafter {
  private readonly db: InboxDB;
  private readonly config: InboxConfig;
  private readonly classifier: EmailClassifier;
  private readonly kbClient: KnowledgeClient;
  private readonly claude: InboxClaudeClient;

  constructor(
    db: InboxDB,
    config: InboxConfig,
    classifier: EmailClassifier,
    kbClient: KnowledgeClient,
    claude: InboxClaudeClient
  ) {
    this.db = db;
    this.config = config;
    this.classifier = classifier;
    this.kbClient = kbClient;
    this.claude = claude;
  }

  public getActivePromptVersion(): { version: string; instructions: string } {
    const row = this.db.db
      .prepare("SELECT version, instructions FROM prompt_versions WHERE is_active = 1 LIMIT 1")
      .get() as { version: string; instructions: string } | undefined;
    return row ?? { version: "v1.0", instructions: "Write clear, grounded replies." };
  }

  public async processEmail(
    email: CustomerEmail,
    options?: { classifyModel?: string; draftModel?: string; autoSendIfEligible?: boolean }
  ): Promise<StructuredEmailDraft> {
    const t0 = performance.now();
    const clsOut = await this.classifier.classify(email, options?.classifyModel);
    const cls = clsOut.result;

    // Query Task 1 Knowledge Brain API (never duplicate knowledge logic locally)
    let kbResponse: KnowledgeQueryResponse | null = null;
    let kbUnavailable = false;
    try {
      const q = `${email.subject}\n${email.body}`.slice(0, 1200);
      kbResponse = await this.kbClient.query({
        question: q,
        context: email.thread_context ?? "",
        top_k: 4,
        create_escalation_on_missing: false,
        request_id: `inbox-${email.email_id}-${crypto.randomBytes(3).toString("hex")}`,
      });
    } catch (err) {
      if (err instanceof KnowledgeServiceUnavailableError) {
        kbUnavailable = true;
      } else {
        kbUnavailable = true;
      }
    }

    const prompt = this.getActivePromptVersion();
    const draftOut = await this.claude.generateDraft({
      email,
      classification: cls,
      kbResponse,
      promptInstructions: prompt.instructions,
      modelOverride: options?.draftModel,
    });

    const evidenceUrls = kbResponse ? kbResponse.sources.map((s) => s.url) : [];
    let reply = sanitizeOutgoingLinks(draftOut.suggested_reply, evidenceUrls);

    // Check unsafe commitment patterns
    const unsafeCommit = UNSAFE_PROMISE_PATTERNS.some((p) => p.test(reply));
    if (unsafeCommit) {
      reply =
        "Thank you for contacting us. A human specialist will review your billing or commercial request and follow up with confirmed details shortly.";
    }

    const lockReason = SAFETY_LOCKED_CATEGORIES[cls.category];
    const autonomyRow = this.db.db
      .prepare("SELECT * FROM category_autonomy_state WHERE category = ?")
      .get(cls.category) as unknown as CategoryAutonomyState | undefined;

    let autonomyBlockedReason: string | null = null;
    if (lockReason) {
      autonomyBlockedReason = lockReason;
    } else if (cls.injection_detected || cls.security_or_legal_flag) {
      autonomyBlockedReason = "Security, prompt-injection, or legal flag detected";
    } else if (kbUnavailable) {
      autonomyBlockedReason = "Knowledge Brain service unavailable";
    } else if (!kbResponse || kbResponse.needs_human || kbResponse.status !== "answered") {
      autonomyBlockedReason = "Insufficient Knowledge Brain evidence";
    } else if (unsafeCommit) {
      autonomyBlockedReason = "Policy guardrail triggered on commercial/refund language";
    } else if (!autonomyRow || !autonomyRow.eligible_for_autonomy || !autonomyRow.autonomy_enabled) {
      const count = autonomyRow ? Number(autonomyRow.consecutive_unchanged) : 0;
      autonomyBlockedReason = `Category streak ${count}/${this.config.autonomyThreshold} (requires 20 consecutive unchanged approvals + enabled autonomy)`;
    }

    const autonomyEligible = autonomyBlockedReason === null;
    const requiresHumanApproval = !autonomyEligible;

    let kbStatus: StructuredEmailDraft["kb_status"] = "grounded";
    if (kbUnavailable) kbStatus = "kb_unavailable";
    else if (
      cls.category === "refund_cancellation" ||
      cls.category === "complaint" ||
      cls.category === "quote_request"
    ) {
      kbStatus = "policy_review_only";
    } else if (!kbResponse || kbResponse.status !== "answered") {
      kbStatus = "insufficient_evidence";
    }

    const draft: StructuredEmailDraft = {
      draft_id: `drf-${crypto.randomBytes(5).toString("hex")}`,
      email_id: email.email_id,
      category: cls.category,
      summary: draftOut.summary,
      suggested_reply: reply,
      evidence_urls: evidenceUrls,
      risk_level: cls.risk,
      requires_human_approval: requiresHumanApproval,
      autonomy_eligible: autonomyEligible,
      autonomy_blocked_reason: autonomyBlockedReason,
      kb_status: kbStatus,
      suggested_next_action: draftOut.suggested_next_action,
      follow_up_date: draftOut.follow_up_date,
      model_used: `${clsOut.modelUsed} -> ${draftOut.model_used}`,
      prompt_version: prompt.version,
      latency_ms: Math.round(performance.now() - t0),
      cost_usd: Number(((clsOut.costUsd ?? 0) + (draftOut.cost_usd ?? 0) + (kbResponse?.cost_usd ?? 0)).toFixed(6)),
      created_at: nowIso(),
    };

    const validation = validateStructuredDraftPayload(draft);
    if (!validation.valid) {
      throw new Error(`Draft schema validation failed: ${validation.errors.join(", ")}`);
    }

    const status = options?.autoSendIfEligible && autonomyEligible ? "auto_sent" : "pending_review";

    this.db.db
      .prepare(
        `INSERT INTO drafts
        (draft_id, email_id, category, summary, suggested_reply, evidence_urls_json, risk_level,
         requires_human_approval, autonomy_eligible, autonomy_blocked_reason, kb_status,
         suggested_next_action, follow_up_date, model_used, prompt_version, latency_ms, cost_usd, status, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`
      )
      .run(
        draft.draft_id,
        draft.email_id,
        draft.category,
        draft.summary,
        draft.suggested_reply,
        JSON.stringify(draft.evidence_urls),
        draft.risk_level,
        draft.requires_human_approval ? 1 : 0,
        draft.autonomy_eligible ? 1 : 0,
        draft.autonomy_blocked_reason,
        draft.kb_status,
        draft.suggested_next_action,
        draft.follow_up_date,
        draft.model_used,
        draft.prompt_version,
        draft.latency_ms,
        draft.cost_usd,
        status,
        draft.created_at
      );

    this.db.db.prepare("UPDATE emails SET status = ? WHERE email_id = ?").run(status, email.email_id);
    this.db.logAudit("draft_generated", draft.draft_id, {
      email_id: email.email_id,
      category: draft.category,
      kb_status: draft.kb_status,
      autonomy_eligible: draft.autonomy_eligible,
    });

    return draft;
  }
}
