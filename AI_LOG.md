# AI Build Notes

Here are the five prompts that helped me most while building this project, along with one place where I overruled the assistant's first approach.

## Five Prompts That Worked Well

1. **Lock down the HTTP boundary first**
   > "Write a shared REST contract in `shared-docs/api-contract.md` for the Knowledge Brain before coding the Inbox or Scope apps, so neither downstream app imports Task 1 internals."
   *Why it helped:* Kept the TypeScript and Python apps strictly decoupled and made testing Task 1 failure states straightforward.

2. **Make the crawler safe to interrupt and re-run**
   > "Build an async sitemap crawler with a concurrency limit, exponential backoff on 429/5xx, SQLite manifest checkpoints, removal deactivation, and pre-sync snapshots so bad crawls can roll back."
   *Why it helped:* Prevented duplicate chunks on restarts and made daily incremental updates easy to verify.

3. **Keep Task 2 dependency-free on Node 25**
   > "Write the Inbox Agent in strict TypeScript using Node's built-in `node:sqlite`, `node:test`, and `fetch` so it runs cleanly without native add-on build errors while staying `tsc`-compatible."
   *Why it helped:* Avoided Windows native module compilation issues and kept tests fast.

4. **Close loopholes in the 20-email auto-send rule**
   > "Normalize and diff the generated draft against the final sent reply so clicking Approve after editing resets the streak to zero, and permanently block auto-send on refunds, complaints, quotes, and project requests."
   *Why it helped:* Ensured an edited approval never falsely incremented the autonomy streak and high-risk emails always stay human-reviewed.

5. **Diff follow-up meetings only against approved baselines**
   > "Compare Meeting C strictly against the latest approved project version rather than the previous draft, and return 409 Conflict if anyone tries to send an unapproved proposal."
   *Why it helped:* Stopped unreviewed AI suggestions from quietly turning into client commitments.

## One Decision I Overruled and Rewrote

- **What I rejected:** Early on, the retrieval layer blended vector and keyword ranks without a reranker, and Task 3's feasibility check scanned the full 3-chunk RAG answer string for limitation words like `"custom widget"` or `"webhooks"`.
- **What broke in testing:**
  1. Without reranking and product-name stopwords (`"brilliant"`, `"directories"`), Task 1 dropped from **25/25** to **18/25** because out-of-scope questions that mentioned the product name scored high enough to answer instead of abstaining.
  2. Scanning all 3 chunks in Task 3 caused **5 false classifications** (`16/22`), because sibling sections in the same help article talked about unrelated custom features.
- **How I fixed it:** I added product-name stopwords and overlap reranking in `task1-knowledge-brain/retrieval/store.py`, and scoped `FeasibilityAgent` to inspect the top-ranked evidence snippet and feature-specific phrases, bringing Task 3 back to **22/22**.
