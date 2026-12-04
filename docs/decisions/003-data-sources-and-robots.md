# DDR-003: Data sources (no Reddit / Product Hunt) and robots.txt for official APIs

- **Date:** 2026-12-04
- **Status:** accepted
- **Deciders:** Person A

## Context
Spec 04 lists Hacker News, GitHub, Reddit and Product Hunt. Creating a Reddit API app is
blocked for us ("max clients reached"), and we have no Product Hunt token. We still need
≥3 sources and ≥1,500 cards. Separately, `api.github.com/robots.txt` disallows all
crawlers, although the REST API is offered for programmatic use.

## Options considered
1. Scrape Reddit HTML — rejected: an API exists, spec says avoid scraping where an API exists.
2. Wait for a Reddit key — not possible before the deadline.
3. Use other public, keyless official APIs: Dev.to (Forem API) and Stack Exchange API.

## Decision
Sources: Hacker News (Firebase + Algolia APIs), GitHub REST API (token from env, held only
by M5), Dev.to public API, Stack Exchange API (optional 4th). Reddit and Product Hunt are not used.
M5 checks robots.txt per domain unless `robots: false` is set in `config/tools.yaml`;
that is set only for documented official JSON APIs (HN Firebase/Algolia, GitHub API,
Stack Exchange API). Dev.to is checked against robots.txt.

## Consequences
Fewer "launch" signals (Product Hunt) and fewer consumer complaints (Reddit); Dev.to and
Stack Exchange add developer pain points instead, which skews the KB toward dev tools.
This is listed under known limits. Adding Reddit later is one scout + one allow-list entry.
