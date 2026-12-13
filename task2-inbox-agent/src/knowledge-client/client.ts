import type { InboxConfig } from "../config.ts";
import type { KnowledgeQueryResponse } from "../types.ts";

export class KnowledgeServiceUnavailableError extends Error {
  public readonly statusCode: number | null;
  constructor(message: string, statusCode: number | null = null) {
    super(message);
    this.name = "KnowledgeServiceUnavailableError";
    this.statusCode = statusCode;
  }
}

export class KnowledgeClient {
  private readonly baseUrl: string;
  private readonly apiKey: string;
  private readonly timeoutMs: number;

  constructor(config: Pick<InboxConfig, "kbApiUrl" | "kbApiKey">, timeoutMs = 8000) {
    this.baseUrl = config.kbApiUrl.replace(/\/$/, "");
    this.apiKey = config.kbApiKey;
    this.timeoutMs = timeoutMs;
  }

  private headers(): Record<string, string> {
    const h: Record<string, string> = { "Content-Type": "application/json" };
    if (this.apiKey) h["X-API-Key"] = this.apiKey;
    return h;
  }

  public async health(): Promise<{ ok: boolean; status: string; active_articles: number }> {
    try {
      const resp = await fetch(`${this.baseUrl}/health`, {
        method: "GET",
        signal: AbortSignal.timeout(3000),
      });
      if (!resp.ok) {
        return { ok: false, status: `HTTP ${resp.status}`, active_articles: 0 };
      }
      const data = (await resp.json()) as { status?: string; active_articles?: number };
      return {
        ok: data.status === "ok",
        status: data.status ?? "unknown",
        active_articles: Number(data.active_articles ?? 0),
      };
    } catch {
      return { ok: false, status: "unreachable", active_articles: 0 };
    }
  }

  public async query(params: {
    question: string;
    context?: string;
    top_k?: number;
    model?: string;
    create_escalation_on_missing?: boolean;
    request_id?: string;
  }): Promise<KnowledgeQueryResponse> {
    let lastError: unknown = null;

    for (let attempt = 1; attempt <= 3; attempt++) {
      try {
        const resp = await fetch(`${this.baseUrl}/query`, {
          method: "POST",
          headers: this.headers(),
          body: JSON.stringify({
            question: params.question,
            context: params.context ?? "",
            top_k: params.top_k ?? 5,
            model: params.model,
            create_escalation_on_missing: params.create_escalation_on_missing ?? false,
            caller: "inbox-agent-ts",
            request_id: params.request_id,
          }),
          signal: AbortSignal.timeout(this.timeoutMs),
        });

        if (resp.status >= 500 || resp.status === 429) {
          throw new KnowledgeServiceUnavailableError(
            `Knowledge Brain returned HTTP ${resp.status}`,
            resp.status
          );
        }
        if (!resp.ok) {
          const text = await resp.text();
          throw new KnowledgeServiceUnavailableError(
            `Knowledge Brain rejected query (${resp.status}): ${text}`,
            resp.status
          );
        }

        const data = (await resp.json()) as KnowledgeQueryResponse;
        if (typeof data.answer !== "string" || !Array.isArray(data.sources)) {
          throw new KnowledgeServiceUnavailableError("Malformed Knowledge Brain response schema");
        }
        return data;
      } catch (err) {
        lastError = err;
        if (err instanceof KnowledgeServiceUnavailableError && err.statusCode && err.statusCode < 500 && err.statusCode !== 429) {
          throw err;
        }
        if (attempt < 3) {
          await new Promise((r) => setTimeout(r, 250 * 2 ** (attempt - 1)));
        }
      }
    }

    throw new KnowledgeServiceUnavailableError(
      lastError instanceof Error ? lastError.message : "Knowledge Brain unreachable"
    );
  }

  public async createEscalation(params: {
    question: string;
    reason: string;
    retrieved_context?: string;
  }): Promise<{ escalation_id: string }> {
    const resp = await fetch(`${this.baseUrl}/escalations`, {
      method: "POST",
      headers: this.headers(),
      body: JSON.stringify({
        question: params.question,
        reason: params.reason,
        caller: "inbox-agent-ts",
        retrieved_context: params.retrieved_context ?? "",
      }),
      signal: AbortSignal.timeout(this.timeoutMs),
    });
    if (!resp.ok) {
      throw new KnowledgeServiceUnavailableError(`Escalation failed with HTTP ${resp.status}`, resp.status);
    }
    return (await resp.json()) as { escalation_id: string };
  }
}
