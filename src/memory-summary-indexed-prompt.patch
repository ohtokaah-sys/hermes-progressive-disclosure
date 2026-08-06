Summary generation prompt — indexed form (2026-08)
===================================================

After the 0.016% read-rate finding (see README "Layer 2b"), the MEMORY summary
generation prompt was rewritten from an answer-style summary to an index.
This file shows the production prompt (skeleton, internal details elided).

Design contract
---------------

1. The summary MUST be an index, not an answer:
   - one line per entry: `category | topic | one-line pointer`
   - tells the agent *what exists*, never *what it is*
   - no emails, numbers, decision contents, credentials, config values,
     personal names — replace with "see original (read query=...)"
2. Every index line carries 2-4 query keywords so a subsequent
   `memory(read, query=...)` retrieves exactly that entry.
3. The injection header states the retrieval priority:
   index first -> memory(read) for details -> session_search only if read
   misses. Never skip read.

Generation prompt (skeleton)
----------------------------

```
Compress the following MEMORY.md into an ENTRY INDEX under 5KB (not an answer).

## Indexing rules (2026-08-06)
- Each MEMORY entry -> one index line: "category | topic | one-line pointer"
  — only tells the agent WHAT EXISTS, not WHAT IT IS
- FORBIDDEN: answer-grade detail (specific emails, numbers, decision
  contents, credentials, config values, personal names) — write
  "see original (read query=<keywords>)" instead
- Each index line carries 2-4 query keywords (for memory(read, query=...)
  precise retrieval)

Keep: active projects, key decisions, user preferences, known pitfalls,
environment config — as INDEX LINES.
Drop: completed records, stale config, duplicates.

MEMORY.md source:
{memory_text}

Output structure (no extra explanations):
# MEMORY.md entry index
> generated: {timestamp}
> model: <model>
(format example)
## user preferences
- authorization | "act only after explicit go-ahead; opinion != authorization" | query: authorization
- verification | "mechanical verification of numbers; fabrication fatal" | query: verify
(no emails/numbers/decision contents — topic + pointer + keywords only)

> Note: this is a compressed INDEX of MEMORY.md (< 5KB). Retrieval priority:
> 1) read this index 2) for details (history decisions, config paths,
> preferences) -> memory(action='read', query=<keywords>) 3) only if read
> misses -> session_search. Never skip read in favor of session_search.
```

Mechanical guard interaction
----------------------------

The Governance Decay Guard (55 must-have constraint keys, grep-based) is
unchanged. It still appends missing constraints after every LLM generation.
The indexed format only changes what the LLM writes, never what the guard
enforces. Freshness window (24h) and fail-open fallback (full MEMORY.md
injected when summary missing/stale) are unchanged.
