# ADR-006: AI Provider Abstraction

Status: Accepted

## Decision
All AI provider integrations must implement a common interface.

## Requirements
- Provider-independent application services.
- Structured outputs.
- Versioned prompts.
- Usage tracking.
- Cost tracking.
- Retry and timeout policies.
- Traceable evidence.

## Consequences
Changing AI providers must not require rewriting business logic.
