import crypto from "node:crypto";
import type { InboxDB } from "../db.ts";
import { nowIso } from "../db.ts";
import type { PromptVersionRecord } from "../types.ts";

export class FeedbackLearningService {
  private readonly db: InboxDB;

  constructor(db: InboxDB) {
    this.db = db;
  }

  public getFeedbackHistory(limit = 50): Array<Record<string, unknown>> {
    const rows = this.db.db
      .prepare("SELECT * FROM feedback_records ORDER BY created_at DESC LIMIT ?")
      .all(limit) as Array<Record<string, unknown>>;
    return rows.map((r) => ({
      ...r,
      retrieved_sources: JSON.parse(String(r.retrieved_sources_json ?? "[]")),
      was_edited: Boolean(r.was_edited),
    }));
  }

  public analyzeCorrectionPatterns(): {
    total_feedback: number;
    edit_rate: number;
    top_reasons: Array<{ reason: string; count: number }>;
    avg_draft_length: number;
    avg_final_length: number;
  } {
    const rows = this.db.db
      .prepare("SELECT generated_draft, final_sent_reply, was_edited, correction_reason FROM feedback_records")
      .all() as Array<{
      generated_draft: string;
      final_sent_reply: string;
      was_edited: number;
      correction_reason: string;
    }>;

    if (rows.length === 0) {
      return { total_feedback: 0, edit_rate: 0, top_reasons: [], avg_draft_length: 0, avg_final_length: 0 };
    }

    const editedCount = rows.filter((r) => r.was_edited === 1).length;
    const reasonCounts = new Map<string, number>();
    let draftLenSum = 0;
    let finalLenSum = 0;

    for (const r of rows) {
      draftLenSum += r.generated_draft.length;
      finalLenSum += r.final_sent_reply.length;
      const reason = (r.correction_reason ?? "").trim();
      if (reason) {
        reasonCounts.set(reason, (reasonCounts.get(reason) ?? 0) + 1);
      }
    }

    const topReasons = Array.from(reasonCounts.entries())
      .map(([reason, count]) => ({ reason, count }))
      .sort((a, b) => b.count - a.count)
      .slice(0, 5);

    return {
      total_feedback: rows.length,
      edit_rate: Number((editedCount / rows.length).toFixed(3)),
      top_reasons: topReasons,
      avg_draft_length: Math.round(draftLenSum / rows.length),
      avg_final_length: Math.round(finalLenSum / rows.length),
    };
  }

  public listPromptVersions(): PromptVersionRecord[] {
    return this.db.db
      .prepare("SELECT * FROM prompt_versions ORDER BY created_at DESC")
      .all() as unknown as PromptVersionRecord[];
  }

  public createAndActivatePromptVersion(params: {
    instructions: string;
    change_reason: string;
  }): PromptVersionRecord {
    const countRow = this.db.db.prepare("SELECT COUNT(*) as c FROM prompt_versions").get() as { c: number };
    const version = `v1.${countRow.c}-${crypto.randomBytes(2).toString("hex")}`;
    const now = nowIso();

    this.db.db.prepare("UPDATE prompt_versions SET is_active = 0").run();
    this.db.db
      .prepare(
        "INSERT INTO prompt_versions (version, instructions, change_reason, is_active, created_at) VALUES (?, ?, ?, 1, ?)"
      )
      .run(version, params.instructions, params.change_reason, now);

    this.db.logAudit("prompt_version_activated", version, { change_reason: params.change_reason });
    return {
      version,
      instructions: params.instructions,
      change_reason: params.change_reason,
      is_active: 1,
      created_at: now,
    };
  }

  public rollbackPromptVersion(targetVersion: string): boolean {
    const exists = this.db.db
      .prepare("SELECT version FROM prompt_versions WHERE version = ?")
      .get(targetVersion);
    if (!exists) return false;
    this.db.db.prepare("UPDATE prompt_versions SET is_active = 0").run();
    this.db.db.prepare("UPDATE prompt_versions SET is_active = 1 WHERE version = ?").run(targetVersion);
    this.db.logAudit("prompt_version_rollback", targetVersion, {});
    return true;
  }
}
