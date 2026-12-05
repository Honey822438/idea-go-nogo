# DDR-005: Reddit replaced by Dev.to + Stack Exchange

- **Date:** 2026-12-05
- **Status:** accepted (narrows the source part of DDR-003)
- **Deciders:** Person A, Person B

## Context
The spec names Reddit as the main source of user complaints, i.e. of evidence for *Demand & Pain*. Reddit's API needs an app registered on reddit.com/prefs/apps, and creating one was blocked for our accounts ("max clients reached"). No key could be obtained before the 2026-12-05 deadline. Rule 3 requires that only M5 talks to the internet and that it uses official APIs where they exist. Scraping Reddit's HTML is therefore not acceptable.

## Options considered
1. **Scrape old.reddit.com HTML through M5.** Rejected: an official API exists; scraping breaks Reddit's terms of service and our own rule; it is fragile and rate-limited.
2. **Use a third-party Reddit dump (e.g. Pushshift mirrors).** Rejected: the terms are unclear, the data is stale, and the provenance can't be cited per card.
3. **Replace Reddit with keyless official APIs that carry "people asking for / complaining about software":**
   - Stack Exchange (`softwarerecs`, `superuser`, `askubuntu`, and others), where a question is literally a stated need;
   - Dev.to articles, which carry discussions and pain points.

## Decision
Option 3. The scouts (M4) fetch Dev.to and Stack Exchange through M5 next to Hacker News and GitHub. The Stack Exchange scout tags cards `software-request` and `complaint`, so the Demand & Pain scorer and the gap finder (M7) can use them. Each card keeps its URL, retrieval time and date, so every citation stays traceable.

## Consequences
- **Good:**
  - Four sources and 2,611 cards, so the evidence gate (≥3 sources on ≥2 platforms) can be met for most ideas.
  - Requests and complaints are explicit (500 Stack Exchange "software request" cards).
  - No key or terms-of-service risk.
- **Bad:**
  - The audience skews towards developers, and there are fewer consumer and student complaints than Reddit would give. Non-technical ideas get lower demand scores or INSUFFICIENT_EVIDENCE more often.
  - The Stack Exchange cards are old (median age about 12 years), so the recency feature matters more.
- Listed as a limitation in the report. Adding Reddit later is one scout plus one allow-list entry in `config/tools.yaml`. The scorers need no change.
