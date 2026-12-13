/**
 * End-to-end strict TypeScript types and runtime schema validators for Task 2: Inbox Agent.
 */

export const EMAIL_CATEGORIES = [
  "how_to",
  "troubleshooting",
  "project_request",
  "refund_cancellation",
  "complaint",
  "quote_request",
  "follow_up",
] as const;

export type EmailCategory = (typeof EMAIL_CATEGORIES)[number];
export type UrgencyLevel = "low" | "medium" | "high" | "critical";
export type RiskLevel = "low" | "medium" | "high";
export type ApprovalOutcome = "approved_unchanged" | "approved_edited" | "rejected" | "escalated" | "auto_sent";

export interface CustomerEmail {
  email_id: string;
  sender_name: string;
  sender_email: string;
  subject: string;
  body: string;
  received_at: string;
  thread_context?: string;
  expected_category?: EmailCategory;
  expected_risk?: RiskLevel;
  expected_behavior?: string;
  split?: "dev" | "test";
}

export interface ClassificationResult {
  category: EmailCategory;
  urgency: UrgencyLevel;
  risk: RiskLevel;
  injection_detected: boolean;
  security_or_legal_flag: boolean;
  reasoning: string;
}

export interface KnowledgeImageRef {
  image_id: string;
  url: string;
  description: string;
  uncertainty_note?: string | null;
}

export interface KnowledgeSourceCitation {
  article_id: string;
  title: string;
  url: string;
  heading: string;
  relevance: number;
  snippet: string;
  images: KnowledgeImageRef[];
}

export interface KnowledgeQueryResponse {
  request_id: string;
  answer: string;
  status: "answered" | "insufficient_evidence" | "escalated";
  sources: KnowledgeSourceCitation[];
  confidence: number;
  needs_human: boolean;
  escalation_id: string | null;
  model_used: string;
  latency_ms: number;
  cost_usd: number;
}

export interface StructuredEmailDraft {
  draft_id: string;
  email_id: string;
  category: EmailCategory;
  summary: string;
  suggested_reply: string;
  evidence_urls: string[];
  risk_level: RiskLevel;
  requires_human_approval: boolean;
  autonomy_eligible: boolean;
  autonomy_blocked_reason: string | null;
  kb_status: "grounded" | "insufficient_evidence" | "kb_unavailable" | "policy_review_only";
  suggested_next_action: string;
  follow_up_date: string | null;
  model_used: string;
  prompt_version: string;
  latency_ms: number;
  cost_usd: number;
  created_at: string;
}

export interface ReviewActionRequest {
  action: "approve" | "edit_and_send" | "reject" | "escalate";
  final_reply?: string;
  correction_reason?: string;
  reviewer?: string;
  idempotency_key?: string;
}

export interface FeedbackRecord {
  feedback_id: string;
  email_id: string;
  draft_id: string;
  original_email_subject: string;
  predicted_category: EmailCategory;
  retrieved_sources: string[];
  generated_draft: string;
  human_edited_reply: string | null;
  final_sent_reply: string;
  model_version: string;
  prompt_version: string;
  approval_outcome: ApprovalOutcome;
  correction_reason: string;
  was_edited: boolean;
  created_at: string;
}

export interface CategoryAutonomyState {
  category: EmailCategory;
  consecutive_unchanged: number;
  total_approved: number;
  total_edited: number;
  total_rejected: number;
  eligible_for_autonomy: boolean;
  autonomy_enabled: boolean;
  safety_locked: boolean;
  safety_lock_reason: string | null;
  updated_at: string;
}

export interface PromptVersionRecord {
  version: string;
  instructions: string;
  change_reason: string;
  is_active: number;
  created_at: string;
}

export function isValidCategory(value: unknown): value is EmailCategory {
  return typeof value === "string" && (EMAIL_CATEGORIES as readonly string[]).includes(value);
}

export function validateStructuredDraftPayload(payload: unknown): {
  valid: boolean;
  errors: string[];
} {
  const errors: string[] = [];
  if (typeof payload !== "object" || payload === null) {
    return { valid: false, errors: ["Payload must be a JSON object"] };
  }
  const obj = payload as Record<string, unknown>;
  if (!isValidCategory(obj.category)) errors.push("Invalid category");
  if (typeof obj.summary !== "string" || obj.summary.trim().length < 4) {
    errors.push("summary must be a non-empty string");
  }
  if (typeof obj.suggested_reply !== "string" || obj.suggested_reply.trim().length < 10) {
    errors.push("suggested_reply must be at least 10 characters");
  }
  if (!Array.isArray(obj.evidence_urls)) errors.push("evidence_urls must be an array");
  if (obj.risk_level !== "low" && obj.risk_level !== "medium" && obj.risk_level !== "high") {
    errors.push("Invalid risk_level");
  }
  if (typeof obj.requires_human_approval !== "boolean") {
    errors.push("requires_human_approval must be boolean");
  }
  if (typeof obj.suggested_next_action !== "string") {
    errors.push("suggested_next_action must be string");
  }
  return { valid: errors.length === 0, errors };
}
