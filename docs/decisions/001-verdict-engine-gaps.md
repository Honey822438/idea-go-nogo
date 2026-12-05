# DDR-001: Verdict Engine behaviour where the spec is silent

- **Date:** 2026-12-04
- **Status:** accepted
- **Deciders:** Malaika, Rehan Ahmad

## Context
`docs/spec/02-verdict-engine.md` does not cover some cases the engine must handle.

## Options considered
1. Abstained dimension: treat as 0, drop it and re-weight, or abstain on the whole verdict.
2. Duplicate gate under challenges: use the score before or after penalties.
3. What-would-make-GO: return only the single smallest change, or the smallest per dimension.

## Decision
- Any abstained dimension gives INSUFFICIENT_EVIDENCE (after the gates).
- Gates use scores before challenge penalties, because the spec applies penalties after the gates.
- What-if returns the smallest increase for each dimension, smallest first. For a borderline GO
  the change must reach a stable GO.
- Weakest dimension: the lowest floor breach, else the lowest score; ties go to the heavier weight.

## Consequences
- The engine never guesses a missing score, so INSUFFICIENT_EVIDENCE may appear more often.
- A challenge can lower Differentiation below 3 without failing the duplicate gate.
- In the worked example, Competition 2 to 3 is one of the options but not necessarily the first:
  a heavier dimension may reach a stable GO with a smaller increase.
