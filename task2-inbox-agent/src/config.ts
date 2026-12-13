import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import type { EmailCategory } from "./types.ts";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
export const TASK2_DIR = path.resolve(__dirname, "..");
export const ROOT_DIR = path.resolve(TASK2_DIR, "..");

function loadDotEnv(envPath: string): void {
  if (!fs.existsSync(envPath)) return;
  const lines = fs.readFileSync(envPath, "utf8").split(/\r?\n/);
  for (const raw of lines) {
    const line = raw.trim();
    if (!line || line.startsWith("#") || !line.includes("=")) continue;
    const idx = line.indexOf("=");
    const key = line.slice(0, idx).trim();
    const val = line.slice(idx + 1).trim().replace(/^["']|["']$/g, "");
    if (key && !(key in process.env)) {
      process.env[key] = val;
    }
  }
}

loadDotEnv(path.join(ROOT_DIR, ".env"));

export interface InboxConfig {
  host: string;
  port: number;
  dbPath: string;
  kbApiUrl: string;
  kbApiKey: string;
  anthropicApiKey: string;
  llmProvider: "anthropic" | "mock";
  fastModel: string;
  primaryModel: string;
  autonomyThreshold: number;
}

export const MODEL_PRICING_PER_1M: Record<string, [number, number]> = {
  "claude-haiku-4-5-20251001": [1.0, 5.0],
  "claude-sonnet-4-5-20250929": [3.0, 15.0],
  "mock-claude-inbox": [0.0, 0.0],
};

// High-risk commercial/reputation/financial categories that must NEVER auto-send
export const SAFETY_LOCKED_CATEGORIES: Record<EmailCategory, string | null> = {
  how_to: null,
  troubleshooting: null,
  follow_up: null,
  project_request: "Scope & pricing commitment risk requires human review",
  refund_cancellation: "Financial & refund policy risk requires human review",
  complaint: "Customer reputation risk requires human review",
  quote_request: "Commercial quote commitment requires human review",
};

export function getConfig(): InboxConfig {
  const apiKey = (process.env.ANTHROPIC_API_KEY ?? "").trim();
  const reqProvider = (process.env.LLM_PROVIDER ?? "auto").trim().toLowerCase();
  const llmProvider: "anthropic" | "mock" =
    reqProvider === "auto" ? (apiKey ? "anthropic" : "mock") : reqProvider === "anthropic" ? "anthropic" : "mock";

  const dataDir = path.join(ROOT_DIR, "data");
  fs.mkdirSync(dataDir, { recursive: true });

  return {
    host: process.env.INBOX_HOST ?? "127.0.0.1",
    port: Number(process.env.INBOX_PORT ?? "8002"),
    dbPath: process.env.INBOX_DB_PATH ?? path.join(dataDir, "inbox_agent.db"),
    kbApiUrl: (process.env.KB_API_URL ?? "http://127.0.0.1:8001").replace(/\/$/, ""),
    kbApiKey: process.env.KB_API_KEY ?? "",
    anthropicApiKey: apiKey,
    llmProvider,
    fastModel: process.env.CLAUDE_FAST_MODEL ?? "claude-haiku-4-5-20251001",
    primaryModel: process.env.CLAUDE_PRIMARY_MODEL ?? "claude-sonnet-4-5-20250929",
    autonomyThreshold: Number(process.env.AUTONOMY_THRESHOLD ?? "20"),
  };
}

export function estimateCostUsd(model: string, inputTokens: number, outputTokens: number): number {
  const [inP, outP] = MODEL_PRICING_PER_1M[model] ?? [3.0, 15.0];
  return Number(((inputTokens * inP + outputTokens * outP) / 1_000_000).toFixed(6));
}
