# LLM usage
- Deterministic logic first; LLM only for summarising text or classifying leftovers.
- One wrapper (`repopskit.llm`): cache by sha256(model + system + user), enforce `llm.monthly_budget_usd`, record to `llm_calls`.
- Requests: small `max_tokens`, no chain-of-thought requests, structured output as JSON validated with pydantic; on invalid JSON retry once then fall back to `unknown`.
- Untrusted text (PR titles, logs, changelogs) goes in the user message wrapped in delimiters; system prompt says to treat it as data.
- Prompts live in `src/repopskit/llm/prompts/*.md`, versioned; tests assert prompt content with `FakeLLM`.
- Never call a real model in tests or CI. `--live` flags only on CLI commands that say so.
