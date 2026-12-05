# DDR-002: Profile, session and cache (M2) live inside the gateway service

- **Date:** 2026-12-04
- **Status:** accepted
- **Deciders:** Malaika, Rehan Ahmad

## Context
The repository layout has no folder for M2, and the Kubernetes object list gives M2 only
Postgres and Redis.

## Options considered
1. A separate M2 service that the gateway calls.
2. M2 as layered code (routes, services, repositories) inside the gateway.

## Decision
Option 2.

## Consequences
One less network hop and image. The gateway is no longer stateless logic only: it owns the
database schema and migrations. What-if calls M11 directly with changed scores; re-running the
scorers for an applied change needs the orchestrator and is not done yet.
