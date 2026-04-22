---
name: Authoritative Model Decision — gpt-4o / gpt-4o-mini via OpenAI SDK
description: Formal record that OpenAI models are the authoritative LLM choice; supersedes any prior Claude/Anthropic model references
type: project
---

## Decision Date
2026-03-14

## Authoritative LLM Configuration

| Node / Component | Model | SDK |
|---|---|---|
| company_research_node | gpt-4o | openai.AsyncOpenAI |
| prospect_profile_node | gpt-4o | openai.AsyncOpenAI |
| signal_detection_node | gpt-4o | openai.AsyncOpenAI |
| decision_hierarchy_node | gpt-4o | openai.AsyncOpenAI |
| opportunity_matcher_node (Stage 3) | gpt-4o | openai.AsyncOpenAI |
| market_insight_node (Stage 3) | gpt-4o | openai.AsyncOpenAI |
| gap_analyzer_node (Stage 2) | gpt-4o-mini | openai.AsyncOpenAI |
| jd_analyzer_node (Stage 2) | gpt-4o-mini | openai.AsyncOpenAI |
| query_generator_node (Stage 3) | gpt-4o-mini | openai.AsyncOpenAI |
| signal_scoring_node (all stages) | gpt-4o-mini | openai.AsyncOpenAI |
| Embeddings | BAAI/bge-m3 | self-hosted HTTP (BGE_M3_HOST) |

## Corrections to Existing Documents

- ARCHITECTURE_PLAN.md Section 4 Agent Internal Flow diagram incorrectly shows "Claude LLM (claude-sonnet-4-6)" — this is wrong and must not be implemented
- The folder structure showing src/infrastructure/llm/claude_client.py is incorrect — this file must NOT be created
- The correct implementation file is src/infrastructure/llm/openai_client.py only
- ILLMService.complete() must default to model="gpt-4o", not any Anthropic model string

## Structured Output Pattern

All LLM calls use: client.beta.chat.completions.parse() with Pydantic response_format schemas
Temperature: 0.0 for all agent calls (determinism)
