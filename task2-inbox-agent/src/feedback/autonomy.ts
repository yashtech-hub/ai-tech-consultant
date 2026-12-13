import crypto from "node:crypto";
import { SAFETY_LOCKED_CATEGORIES, type InboxConfig } from "../config.ts";
import type { InboxDB } from "../db.ts";
import { nowIso } from "../db.ts";
import type {
  ApprovalOutcome,
  CategoryAutonomyState,
  EmailCategory,
  ReviewActionRequest,
} from "../types.ts";

/**
 * Normalize whitespace/line endings so trivial trailing spaces don't cause false diffs,
 * while ANY real wording edit is detected accurately.
 */
export function normalizeReplyText(text: string): string {
  return text.replace(/\r\n/g, "\n").replace(/[ \t]+/g, " ").trim();
}

export function repliesDiffer(generatedDraft: string, finalSentReply: string): boolean {
  return normalizeReplyText(generatedDraft) !== normalizeReplyText(finalSentReply);
}

export class AutonomyManager {
  private readonly db: InboxDB;
  private readonly config: InboxConfig;

  constructor(db: InboxDB, config: InboxConfig) {
    this.db = db;
    this.config = config;
  }

  public getStates(): CategoryAutonomyState[] {
    const rows = this.db.db
      .prepare("SELECT * FROM category_autonomy_state ORDER BY category ASC")
      .all() as Array<Record<string, unknown>>;
    return rows.map((r) => ({
      category: r.category as EmailCategory,
      consecutive_unchanged: Number(r.consecutive_unchanged),
      total_approved: Number(r.total_approved),
      total_edited: Number(r.total_edited),
      total_rejected: Number(r.total_rejected),
      eligible_for_autonomy: Boolean(r.eligible_for_autonomy),
      autonomy_enabled: Boolean(r.autonomy_enabled),
      safety_locked: Boolean(r.safety_locked),
      safety_lock_reason: (r.safety_lock_reason as string | null) ?? null,
      updated_at: String(r.updated_at),
    }));
  }

  public setCategoryAutonomyEnabled(
    category: EmailCategory,
    enabled: boolean
  ): { ok: boolean; error?: string; state?: CategoryAutonomyState } {
    const lockReason = SAFETY_LOCKED_CATEGORIES[category];
    if (enabled && lockReason) {
      return { ok: false, error: `Cannot enable autonomy for ${category}: ${lockReason}` };
    }
    const row = this.db.db
      .prepare("SELECT * FROM category_autonomy_state WHERE category = ?")
      .get(category) as Record<string, unknown> | undefined;
    if (!row) return { ok: false, error: "Category not found" };
    if (enabled && !row.eligible_for_autonomy) {
      return {
        ok: false,
        error: `Category ${category} has streak ${row.consecutive_unchanged}/${this.config.autonomyThreshold}; must reach ${this.config.autonomyThreshold} consecutive unchanged drafts first.`,
      };
    }

    this.db.db
      .prepare("UPDATE category_autonomy_state SET autonomy_enabled = ?, updated_at = ? WHERE category = ?")
      .run(enabled ? 1 : 0, nowIso(), category);
    this.db.logAudit("autonomy_toggled", category, { enabled });
    const updated = this.getStates().find((s) => s.category === category);
    return { ok: true, state: updated };
  }

  public recordReview(
    draftId: string,
    req: ReviewActionRequest
  ): { duplicate: boolean; outcome: ApprovalOutcome; was_edited: boolean; feedback_id: string; category_state: CategoryAutonomyState } {
    if (req.idempotency_key) {
      const existing = this.db.db
        .prepare("SELECT outcome, email_id FROM sent_idempotency WHERE idempotency_key = ?")
        .get(req.idempotency_key) as { outcome: ApprovalOutcome; email_id: string } | undefined;
      if (existing) {
        const dRow = this.db.db
          .prepare("SELECT category FROM drafts WHERE draft_id = ?")
          .get(draftId) as { category: EmailCategory };
        const st = this.getStates().find((s) => s.category === dRow.category)!;
        return {
          duplicate: true,
          outcome: existing.outcome,
          was_edited: existing.outcome === "approved_edited",
          feedback_id: "duplicate-idempotent",
          category_state: st,
        };
      }
    }

    const draft = this.db.db.prepare("SELECT * FROM drafts WHERE draft_id = ?").get(draftId) as
      | Record<string, unknown>
      | undefined;
    if (!draft) {
      throw new Error(`Draft ${draftId} not found`);
    }

    const email = this.db.db
      .prepare("SELECT * FROM emails WHERE email_id = ?")
      .get(String(draft.email_id)) as Record<string, unknown>;

    const category = draft.category as EmailCategory;
    const generatedDraft = String(draft.suggested_reply);
    const finalReply =
      req.action === "approve"
        ? (req.final_reply ?? generatedDraft)
        : (req.final_reply ?? "");

    const actuallyEdited =
      req.action === "edit_and_send" ||
      (req.action === "approve" && repliesDiffer(generatedDraft, finalReply));

    let outcome: ApprovalOutcome = "approved_unchanged";
    if (req.action === "reject") outcome = "rejected";
    else if (req.action === "escalate") outcome = "escalated";
    else if (actuallyEdited) outcome = "approved_edited";

    const feedbackId = `fb-${crypto.randomBytes(5).toString("hex")}`;
    const now = nowIso();

    this.db.db
      .prepare(
        `INSERT INTO feedback_records
        (feedback_id, email_id, draft_id, original_email_subject, predicted_category, retrieved_sources_json,
         generated_draft, human_edited_reply, final_sent_reply, model_version, prompt_version,
         approval_outcome, correction_reason, was_edited, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`
      )
      .run(
        feedbackId,
        String(draft.email_id),
        draftId,
        String(email.subject),
        category,
        String(draft.evidence_urls_json),
        generatedDraft,
        actuallyEdited ? finalReply : null,
        finalReply,
        String(draft.model_used),
        String(draft.prompt_version),
        outcome,
        req.correction_reason ?? "",
        actuallyEdited ? 1 : 0,
        now
      );

    // Update draft and email status
    this.db.db.prepare("UPDATE drafts SET status = ? WHERE draft_id = ?").run(outcome, draftId);
    this.db.db.prepare("UPDATE emails SET status = ? WHERE email_id = ?").run(outcome, String(draft.email_id));

    // Update 20-consecutive-approval counter & auto-disable autonomy on quality regression
    const catRow = this.db.db
      .prepare("SELECT * FROM category_autonomy_state WHERE category = ?")
      .get(category) as Record<string, unknown>;
    const lockReason = SAFETY_LOCKED_CATEGORIES[category];
    let streak = Number(catRow.consecutive_unchanged);
    let totalApproved = Number(catRow.total_approved);
    let totalEdited = Number(catRow.total_edited);
    let totalRejected = Number(catRow.total_rejected);
    let eligible = Boolean(catRow.eligible_for_autonomy);
    let enabled = Boolean(catRow.autonomy_enabled);

    if (outcome === "approved_unchanged") {
      streak += 1;
      totalApproved += 1;
      if (!lockReason && streak >= this.config.autonomyThreshold) {
        eligible = true;
      }
    } else if (outcome === "approved_edited") {
      streak = 0;
      totalEdited += 1;
      eligible = false;
      enabled = false; // Disable autonomy immediately if human had to edit
    } else {
      streak = 0;
      totalRejected += 1;
      eligible = false;
      enabled = false; // Disable autonomy immediately on rejection or escalation
    }

    this.db.db
      .prepare(
        `UPDATE category_autonomy_state
         SET consecutive_unchanged = ?, total_approved = ?, total_edited = ?, total_rejected = ?,
             eligible_for_autonomy = ?, autonomy_enabled = ?, updated_at = ?
         WHERE category = ?`
      )
      .run(streak, totalApproved, totalEdited, totalRejected, eligible ? 1 : 0, enabled ? 1 : 0, now, category);

    if (req.idempotency_key) {
      this.db.db
        .prepare(
          "INSERT INTO sent_idempotency (idempotency_key, email_id, draft_id, outcome, created_at) VALUES (?, ?, ?, ?, ?)"
        )
        .run(req.idempotency_key, String(draft.email_id), draftId, outcome, now);
    }

    this.db.logAudit("review_recorded", draftId, {
      category,
      outcome,
      streak,
      autonomy_enabled: enabled,
    });

    const updatedState = this.getStates().find((s) => s.category === category)!;
    return {
      duplicate: false,
      outcome,
      was_edited: actuallyEdited,
      feedback_id: feedbackId,
      category_state: updatedState,
    };
  }
}
