# SOUL.md — Compressed Edition (Example)

> How we compressed our agent's behavioral constitution from 1,398 lines (103KB) to 108 lines (7.3KB).
> This is a **structural example** — replace with your own SOUL rules.

## Principles

A compressed SOUL.md:
- **Preserves every rule ID** — no dropped constraints
- **Groups related rules** — combat/identity/config in separate blocks
- **Strips examples** — rules are self-describing
- **Keeps cross-references** — "→ MEMORY" or "§2D" links survive

## Structure

```
SOUL.md
├── 🛑 Stop Conditions (halt-on-user, halt-on-error)
├── 🚫 Send Gate (verify-before-send checklist)
├── 🔧 Router (route user intent → correct mode)
├── 📋 Rule Index (numbered anchors → MEMORY expansion)
├── 📦 Send Scan (pre-send 9-item checklist)
└── ⚠️ Integrity Check (SHA256 anchor)
```

## Template

Use this as a starting point:

```markdown
# Your Agent — Compressed Edition

## 🛑 Stop Conditions
- Rule S-1: User says "stop/cancel/nvm" → halt immediately
- Rule S-2: Tool returns error/timeout → report + wait. No auto-retry.

## 🚫 Send Gate
- Rule G-1: Content claims "verified/done" → must have ls/grep/stat output below
- Rule G-2: Content includes counts → must have wc/grep output as evidence

## 🔧 Router
- "plan/design/solution" → ask framework first, then proceed
- "translate" → translate mode
- "audit/review" → auditor mode

## 📋 Rules → MEMORY
- Rule 0B → MEMORY (queue interception)
- Rule 0D → MEMORY (skill gate control)
- Rule 2 → MEMORY (time validation)
- ...

## Integrity
SOUL_INTEGRITY_CHECK: <SHA256>
```

## How We Generate Ours

1. Extract all rule IDs from full SOUL.md: `grep -oP 'Rule \d+[A-Za-z-]*'`
2. For each rule ID: keep the one-line summary, drop the paragraph
3. Group into 5-6 functional blocks
4. Maintain cross-reference anchors
5. Write to `memories/SOUL.md` (injection path priority)

The compressed edition is injected via:
```python
# prompt_builder.py
soul_path = hermes_home / "memories" / "SOUL.md"  # 7KB compressed, first
if not soul_path.exists():
    soul_path = hermes_home / "SOUL.md"            # 103KB full, fallback
```

## Validation

A file watcher and constraint validator ensure the compressed version stays in sync:
- `soul_change_detector.sh` — alerts when full SOUL.md changes
- `validate_soul_constraints.sh` — checks all rule IDs exist in compressed version
