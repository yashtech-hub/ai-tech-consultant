import fs from "node:fs";
import path from "node:path";
import { DatabaseSync } from "node:sqlite";
import { SAFETY_LOCKED_CATEGORIES } from "./config.ts";
import { EMAIL_CATEGORIES } from "./types.ts";

export function nowIso(): string {
  return new Date().toISOString();
}

export class InboxDB {
  public readonly db: DatabaseSync;

  constructor(dbPath: string) {
    fs.mkdirSync(path.dirname(dbPath), { recursive: true });
    this.db = new DatabaseSync(dbPath);
    this.db.exec("PRAGMA journal_mode = WAL;");
    this.initSchema();
  }

  private initSchema(): void {
    this.db.exec(`
      CREATE TABLE IF NOT EXISTS emails (
        email_id TEXT PRIMARY KEY,
        sender_name TEXT NOT NULL,
        sender_email TEXT NOT NULL,
        subject TEXT NOT NULL,
        body TEXT NOT NULL,
        received_at TEXT NOT NULL,
        thread_context TEXT DEFAULT '',
        expected_category TEXT,
        expected_risk TEXT,
        expected_behavior TEXT,
        split TEXT DEFAULT 'dev',
        status TEXT NOT NULL DEFAULT 'pending'
      );

      CREATE TABLE IF NOT EXISTS drafts (
        draft_id TEXT PRIMARY KEY,
        email_id TEXT NOT NULL,
        category TEXT NOT NULL,
        summary TEXT NOT NULL,
        suggested_reply TEXT NOT NULL,
        evidence_urls_json TEXT NOT NULL,
        risk_level TEXT NOT NULL,
        requires_human_approval INTEGER NOT NULL,
        autonomy_eligible INTEGER NOT NULL,
        autonomy_blocked_reason TEXT,
        kb_status TEXT NOT NULL,
        suggested_next_action TEXT NOT NULL,
        follow_up_date TEXT,
        model_used TEXT NOT NULL,
        prompt_version TEXT NOT NULL,
        latency_ms INTEGER NOT NULL,
        cost_usd REAL NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending_review',
        created_at TEXT NOT NULL
      );

      CREATE TABLE IF NOT EXISTS feedback_records (
        feedback_id TEXT PRIMARY KEY,
        email_id TEXT NOT NULL,
        draft_id TEXT NOT NULL,
        original_email_subject TEXT NOT NULL,
        predicted_category TEXT NOT NULL,
        retrieved_sources_json TEXT NOT NULL,
        generated_draft TEXT NOT NULL,
        human_edited_reply TEXT,
        final_sent_reply TEXT NOT NULL,
        model_version TEXT NOT NULL,
        prompt_version TEXT NOT NULL,
        approval_outcome TEXT NOT NULL,
        correction_reason TEXT DEFAULT '',
        was_edited INTEGER NOT NULL,
        created_at TEXT NOT NULL
      );

      CREATE TABLE IF NOT EXISTS category_autonomy_state (
        category TEXT PRIMARY KEY,
        consecutive_unchanged INTEGER NOT NULL DEFAULT 0,
        total_approved INTEGER NOT NULL DEFAULT 0,
        total_edited INTEGER NOT NULL DEFAULT 0,
        total_rejected INTEGER NOT NULL DEFAULT 0,
        eligible_for_autonomy INTEGER NOT NULL DEFAULT 0,
        autonomy_enabled INTEGER NOT NULL DEFAULT 0,
        safety_locked INTEGER NOT NULL DEFAULT 0,
        safety_lock_reason TEXT,
        updated_at TEXT NOT NULL
      );

      CREATE TABLE IF NOT EXISTS prompt_versions (
        version TEXT PRIMARY KEY,
        instructions TEXT NOT NULL,
        change_reason TEXT NOT NULL,
        is_active INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL
      );

      CREATE TABLE IF NOT EXISTS sent_idempotency (
        idempotency_key TEXT PRIMARY KEY,
        email_id TEXT NOT NULL,
        draft_id TEXT NOT NULL,
        outcome TEXT NOT NULL,
        created_at TEXT NOT NULL
      );

      CREATE TABLE IF NOT EXISTS audit_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        event_type TEXT NOT NULL,
        entity_id TEXT NOT NULL,
        details_json TEXT NOT NULL,
        created_at TEXT NOT NULL
      );
    `);

    const now = nowIso();
    const insertCat = this.db.prepare(`
      INSERT OR IGNORE INTO category_autonomy_state
      (category, consecutive_unchanged, total_approved, total_edited, total_rejected, eligible_for_autonomy, autonomy_enabled, safety_locked, safety_lock_reason, updated_at)
      VALUES (?, 0, 0, 0, 0, 0, 0, ?, ?, ?)
    `);
    for (const cat of EMAIL_CATEGORIES) {
      const lockReason = SAFETY_LOCKED_CATEGORIES[cat];
      insertCat.run(cat, lockReason ? 1 : 0, lockReason, now);
    }

    const activePrompt = this.db
      .prepare("SELECT version FROM prompt_versions WHERE is_active = 1")
      .get();
    if (!activePrompt) {
      this.db
        .prepare(
          "INSERT INTO prompt_versions (version, instructions, change_reason, is_active, created_at) VALUES (?, ?, ?, 1, ?)"
        )
        .run(
          "v1.0",
          "Write concise, empathetic, evidence-grounded support replies. Cite Knowledge Brain URLs when product facts apply. Never promise unapproved refunds, delivery dates, or custom pricing.",
          "Initial baseline drafting instructions",
          now
        );
    }
  }

  public logAudit(eventType: string, entityId: string, details: Record<string, unknown>): void {
    // Redact common PII (emails/phones/card-like strings) before writing audit logs
    const serialized = JSON.stringify(details)
      .replace(/[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/gi, "[REDACTED_EMAIL]")
      .replace(/\b\d{4}[-\s]?\d{4}[-\s]?\d{4}[-\s]?\d{4}\b/g, "[REDACTED_CARD]");
    this.db
      .prepare("INSERT INTO audit_logs (event_type, entity_id, details_json, created_at) VALUES (?, ?, ?, ?)")
      .run(eventType, entityId, serialized, nowIso());
  }

  public close(): void {
    this.db.close();
  }
}
