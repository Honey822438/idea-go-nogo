# DDR-004: LLM calls go through M5 (`POST /llm`)

- **Date:** 2026-12-04
- **Status:** accepted
- **Deciders:** Person A

## Context
Rule 3 and the NetworkPolicy allow only M5 (`app: tools`) to reach the internet, yet
agents (scorers, ideation, critic) need a hosted LLM (Groq). The spec is silent on how
agents reach the hosted model.

## Options considered
1. Give every agent pod an egress rule to the LLM provider — breaks "only M5 reaches the
   internet" and spreads the API key to many pods.
2. Add an LLM proxy endpoint to M5.

## Decision
M5 exposes `POST /llm` (OpenAI-compatible chat, JSON mode, temperature 0). M5 alone holds
`LLM_API_KEY`, retries 429/5xx with back-off, caps max_tokens, and returns token counts and
cost so callers can write trace records and charge budgets. Model: `openai/gpt-oss-120b`
on Groq (`llama-3.3-70b-versatile` is no longer available on our key).

## Consequences
One key in one Secret; NetworkPolicy unchanged. M5 becomes a dependency of every agent
(single point of failure, so it gets 2 replicas on Kubernetes). Its `/metrics` now also
show LLM calls, tokens and cost.
