import type { InboxClaudeClient } from "../claude/client.ts";
import type { ClassificationResult, CustomerEmail } from "../types.ts";

export class EmailClassifier {
  private readonly claude: InboxClaudeClient;

  constructor(claude: InboxClaudeClient) {
    this.claude = claude;
  }

  public async classify(
    email: CustomerEmail,
    modelOverride?: string
  ): Promise<{ result: ClassificationResult; modelUsed: string; costUsd: number; latencyMs: number }> {
    const out = await this.claude.classifyEmail(email, modelOverride);
    return {
      result: out.classification,
      modelUsed: out.model_used,
      costUsd: out.cost_usd,
      latencyMs: out.latency_ms,
    };
  }
}
