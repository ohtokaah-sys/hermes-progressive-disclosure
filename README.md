# Progressive Disclosure for AI Agents

> How we shrunk our agent's system prompt from 239KB to 34KB without losing a single behavioral constraint（口径†）.
> 
> **Stateless compression doesn't work for agent constitutions. Here's what does.**

> **公开边界 · Public scope**（**脱敏公开版 / desensitized public edition**：可识别细节已替换；脱敏处理可能造成信息损失，部分能力与效果无法在此复现或验证）
> 公开：压缩方法论、分层注入补丁、约束清单模板与 grep/API 两类守卫写法、每条数字的口径与日期。
> 不公开：运行时 Agent 源码（prompt 装配 / 记忆工具 / 调度器）、真实 SOUL/MEMORY/USER 全文、私有约束集（55 条，公开子集 25 条）、宿主配置与凭据。
> 可复现：`templates/MEMORY_CONSTRAINTS.txt`（25 个键）可直接套用为你自己的清单——**只发清单，不发逐键存活检查脚本**（见下行「不可复现」）；`src/` 两个补丁可对照上游阅读；`guards/` 两个守卫给的是写法样例（`check_cron_doc.sh`：grep+comm 的 cron 清单比对，漂移即告警并 `exit 1`；`check_plugin_stars.sh`：`gh api`+jq 的星标 / issue 变化监控）——两者都不写仓库/运行时状态、不替运行时拦动作：`check_cron_doc.sh` 漂移时以 `exit 1` 返回非零（`--quick` 另推微信告警，判定标志先于分支初始化），`check_plugin_stars.sh` 无变化静默 `exit 0`、有变化只打印报告；**是否当门禁取决于调用方**，本仓不把它们列为 CI 门禁。
> 不可复现：约束存活检查的脚本未随仓发布（正文只给判据）；239KB→34KB、日均 ¥33、24,579 轮次 0.016% 读取率都依赖私有宪法与单机账目。 本 README 中标注**口径†**的量值（文件字节数、百分比、轮次、金额等）均为 2026-10-28 单台生产机实测，原始账目未发布，脱敏后不可复现；未标注的数字随同句给出日期或命令。
>
> 术语：[docs/GLOSSARY.md](docs/GLOSSARY.md)（14 词）｜ 与 NeMo Guardrails / Portkey / Preloop / OpenClaw 的边界：[docs/COMPARISON.md](docs/COMPARISON.md)

---

## What This Is

A methodology for compressing an agent's behavioral constitution without losing a single constraint: three files, three strategies, and one invariant — **a mechanical guard verifies every LLM-generated summary**. The public edition ships the method, the layered-injection patches' shape, the constraint-list template and two guard writing samples; it does not ship the runtime agent source.

This is the "why and how" companion to a runnable implementation. Everything claimed below is either a **口径†** figure (measured on one production machine, 2026-10-28, not reproducible here) or carries its own command and date.

## Five Minutes: Run It

```bash
make ci                            # 4 steps: citations / release-files / test / baseline-check
# last line expected: SUMMARY pass=4 fail=0 skip=0 of 4 checks
python3 tools/ci_entry.py --list   # step names, one per line (no decoration; feed them to --only)
python3 tools/ci_entry.py --json   # single JSON object on stdout; stderr stays empty on success
```

`make ci` fails for exactly three reasons: Python < 3.9, wrong working directory, or a step that is genuinely red. Read the per-step `pass / fail / skip` on stdout — nothing is inferred from silence.

## What It Does

- **Shows where the size comes from** and why "just summarize it with an LLM" silently drops rules — with the arithmetic of cache-miss cost (口径†, values in `## The Problem`).
- **Gives a layering that survives compression**: hand-curated constitution on top, mechanically-guarded LLM summaries below, full-text fallback when a summary is missing or stale.
- **Makes every published number checkable**: each 口径† value is registered in `tools/citations.tsv` with a command, and `tools/check_citations.py` fails CI if a registered line moves or changes.
- **Ships the parts you can lift today**: `templates/MEMORY_CONSTRAINTS.txt` (25 keys, public subset) plus two guard samples that show the grep / `gh api` style, and the caveat that they write no repo or runtime state.
- **Keeps the repo honest about its own limits** — see the next section and `## Known Limitations` below.

## What It Does Not Do

- **Not a runtime**: `src/` holds the two patches' shape for reading against upstream; there is no runnable agent here.
- **Not reproducible numbers**: the size-reduction, daily-¥ and read-rate figures depend on a private constitution and one machine's ledger; they are dated, marked 口径†, and stated only in `## The Problem` / `## Cost Impact`.
- **Not CI gates by itself**: the two `guards/` samples exit non-zero on drift but are not wired into this repo's CI — whether they block is the caller's decision.
- **Still carries `/tmp` literals**: the working tree has **2 lines / 1 file** in code (`git grep -c "/tmp" -- ':!README.md' | awk -F: '{s+=$2}END{print s}'` → 2, 2026-12-15; without the README exclusion the same command reads 4, because this sentence itself contains two literals). They are usage examples in `tools/check_citations.py`'s docstring (a mutation-copy path), not deployment dependencies — deployment depends on `TMPDIR` only.
- Full limit list: `## Known Limitations`.

## Where the Evidence Is

- **Checks**: `make ci` (4 steps) — `--json` gives one object per run, `--only <step>` runs one step.
- **Numbers and their provenance**: every 口径† figure is registered in `tools/citations.tsv` (file, line, required fragment) and verified by `tools/check_citations.py`; the table in `## The Problem` and `## Cost Impact` is the single place those values are stated.
- **Comparison and vocabulary**: [docs/COMPARISON.md](docs/COMPARISON.md) (boundary vs NeMo Guardrails / Portkey / Preloop / OpenClaw) and [docs/GLOSSARY.md](docs/GLOSSARY.md) (14 terms).
- **Release contents**: `## Files in This Release` — and `tools/check_release_files.py` fails if any listed path disappears.
- **Adaptation steps**: `## How to Adapt for Your Agent`.

---

## The Problem

AI agents accumulate rules. Over months of operation, our agent's behavioral constitution grew to:

| File | Size | Lines |
|------|------|-------|
| SOUL.md (rules & identity) | 103KB | 1,398 <!-- 口径† --> |
| MEMORY.md (context & preferences) | 61KB | 356 <!-- 口径† --> |
| USER.md (user profile) | 75KB | 477 <!-- 口径† --> |
| **Total per session** | **239KB** | **2,231** <!-- 口径† --> |

Every new conversation injected all of it. Our LLM API bill hit ¥100/day during development spikes — not from output, but from **cache-miss tokens**: when the system prompt prefix doesn't match the cache, you pay 120× more (¥3/M vs ¥0.025/M).

The obvious answer — "just summarize with an LLM" — has a fatal flaw: **LLMs silently drop constraints**. A missing rule doesn't throw an error. The agent just behaves wrong, and you discover it days later.

We needed compression that never regresses.

---

## The Architecture

Three files, three strategies, one invariant: **mechanical verification guards every LLM-generated summary**.

```
                    ┌─────────────────────────────┐
                    │     System Prompt (34KB)     │   ← 口径†
                    │  ┌───────────────────────┐   │
                    │  │ SOUL.md v0.7.1 (7.3KB) │   │  ← Manually curated compression · 口径†
                    │  │ "Converged Edition"    │   │    Rules grouped, examples stripped,
                    │  └───────────────────────┘   │    cross-references preserved
                    │  ┌───────────────────────┐   │
                    │  │ MEMORY_SUMMARY (22KB)  │   │  ← LLM-generated summary · 口径†
                    │  │ Regenerated on MEMORY   │   │    Guard block appended mechanically
                    │  │ change + per-/new check │   │
                    │  └───────────────────────┘   │
                    │  ┌───────────────────────┐   │
                    │  │ USER_SUMMARY (4.6KB)   │   │  ← LLM-generated summary · 口径†
                    │  │ Regenerated on USER write │   │    YAML constraint guard enforces
                    │  │ + per-/new check         │   │
                    │  └───────────────────────┘   │
                    └─────────────────────────────┘

    Fallback: if any summary is missing or stale (>24h), inject the full version.
    Guard:   if any constraint is dropped, the mechanical guard appends it back.
```

### Layer 1: SOUL.md — Curated Compression

The agent's behavioral rules are too important to trust to an LLM summary. We manually maintain a "converged edition" (~108 lines, 7.3KB) that preserves every rule reference while stripping examples and rationale（口径†）.

**Key insight**: SOUL rules are a closed set — they grow slowly and deliberately. A human-curated compression is cheaper and more reliable than an LLM one.

```python
# prompt_builder.py — priority path
soul_path = get_hermes_home() / "memories" / "SOUL.md"   # Compressed (7KB)（口径†）
if not soul_path.exists():
    soul_path = get_hermes_home() / "SOUL.md"              # Full (103KB) fallback（口径†）
```

A file watcher (`soul_change_detector.sh`) monitors the full version and alerts when it changes, so the compressed version stays in sync.

### Layer 2: MEMORY.md — LLM Summary + Mechanical Guard

MEMORY grows organically — new facts, preferences, and context are added daily. We use a commercial LLM to generate a summary (~22KB) on every MEMORY write and on `/new` session refresh, but we don't trust it blindly（口径†）.

**The Governance Decay Guard** is the key innovation:

```
WRITE-TIME (plugin hook)              READ-TIME (memory_tool.py)
┌──────────────────────┐              ┌──────────────────────┐
│ MEMORY.md write       │              │ Summary injection     │
│        ↓              │              │        ↓              │
│ 1. Write to disk      │              │ 1. Load summary       │
│ 2. Hook triggers      │              │ 2. grep YAML keys     │
│ 3. Regenerate summary │              │ 3. Append missing     │
│    via DS V3          │              │    constraints        │
│ 4. Append guard block │              │ 4. Inject             │
│    (must-have         │              │                       │
│     constraints)      │              │                       │
└──────────────────────┘              └──────────────────────┘
```

The must-have constraints live in `templates/MEMORY_CONSTRAINTS.txt` in this repository — **25 keys in the public subset**; the private deployment carries 55. After every LLM summary generation a mechanical grep checks that every key in that file exists in the summary. Missing ones are appended. **Caliber**: `grep -vcE '^\s*#|^\s*$' templates/MEMORY_CONSTRAINTS.txt` returns 27 data lines — 25 constraint keys plus 2 guard bookkeeping entries (`MEMORY_CONSTRAINTS.txt` and `Governance Decay Guard`); the private 55 is a deployment figure and is not reproducible here.

This achieves **94% constraint coverage** in the summary — the LLM handles 94% correctly, and the mechanical guard catches the remaining 6%. Combined, zero constraints are lost（口径†）.

### Layer 2b (2026-08): Indexed Summary — the summary must be a table of contents, not an answer

After a month in production, we measured the read-into-full-memory rate of this design: **0.016%** (4 real `memory(read)` calls across 24,579 agent turns). Root cause: the LLM summary was written like an *answer* — it contained the actual facts (emails, decision details, config values). The agent consumed the summary directly and never needed to open the full MEMORY.md. Progressive disclosure had silently collapsed back into "full disclosure of a smaller file."（口径†）

**Fix: rewrite the summary as an index.** Every entry becomes one line — `category | topic | one-line pointer` — that says *what exists*, never *what it is*:

```
## user preferences
- authorization | "act only after explicit go-ahead; opinion ≠ authorization" | query: authorization
- verification | "mechanical verification of numbers; fabrication fatal" | query: verify
```

Three rules enforced in the generation prompt:

1. **No answer-grade detail.** Emails, numbers, decision contents, credentials, config values, personal names → replace with "see original (read query=...)".
2. **Every index line carries 2-4 query keywords** so `memory(read, query=...)` retrieves exactly that entry.
3. **The injection header states the retrieval priority**: index first → `memory(read)` for details → `session_search` only if read misses. Never skip read.

The Governance Decay Guard is unchanged — it still greps the must-have constraint keys and appends missing ones. The index format only changes what the LLM writes, not what the guard enforces. The 24h freshness window and fail-open fallback also stay.

**Key insight**: for progressive disclosure to actually work, the summary must be *unsatisfying* — informative enough to route, too thin to answer. An answer-grade summary is a silent regression the guard cannot see.

### Layer 3: USER.md — YAML Constraint Validation

Same pattern, different enforcement mechanism. `USER_CONSTRAINTS.yaml` lists the constraint entries that must survive compression (43 entries in the private deployment as of 2026-12-13); at injection time a guard appends any entry missing from the summary. Neither the yaml nor the guard ships in this release.

All summaries have a 24-hour freshness window. If stale, the full version is injected instead — the system **fails open**, never silently degrading.

---

## Design Principles

### 1. Mechanical Guard > LLM Trust

> "The enforcer and the violator cannot be the same agent."

LLMs are excellent compressors and terrible auditors. Every LLM-generated output in this system has a **mechanical, grep-based validator** that runs independently. The guard lives in:
- A plugin hook (write-time)
- The injection path (read-time)  
- A cron script (periodic audit)

No single point of LLM trust. No silent regression.

### 2. Fail Open, Never Silent

**Terminology boundary** — this repo is a **context layer**: when a summary is stale or missing it falls back to the full version, i.e. **fail-open**, but it must stay loud (never silent). A **security gate layer** (for example `qing-plugins`' `destructive-gate`) must be **fail-closed**: if it cannot decide, it blocks — an exception never lets anything through. The two are not interchangeable; never carry this section's fail-open default into a gate. If a summary is missing, stale, or corrupted, the system injects the full version. It costs more but preserves correctness. **Never optimize cost at the expense of constraint integrity.**

### 3. Externalize Constraints

The list of things that must never be dropped lives in plain text files (`MEMORY_CONSTRAINTS.txt`, `USER_CONSTRAINTS.yaml`). Adding a new constraint is one line. No code changes, no deployment, no LLM retraining.

### 4. Prefix Cache Stability

A long-lived conversation reuses a cached system prompt prefix every turn. If the prompt changes mid-conversation, the cache invalidates. Our injection code freezes the snapshot at session start and never touches it again — preserving cache across all turns.

---

## Cost Impact

| Metric | Before | After |
|--------|--------|-------|
| System prompt per session | 239KB | 34KB <!-- 口径† --> |
| Cache-hit rate (stable usage) | 97.8% | TBD (observing) <!-- 口径† --> |
| Daily DS API cost (baseline) | ~¥33 | TBD (observing) |

The real savings aren't just in smaller prompts — they're in **cache stability**. A stable, smaller system prompt means more turns share the same prefix, which means more cache hits, which means 120× cheaper input tokens.

---

## How to Adapt for Your Agent

### Prerequisites

- Hermes Agent or any agent framework with pluggable system prompt injection
- A model with prefix caching (most major commercial models)
- Willingness to maintain a curated rule summary

### Step 1: Audit Your Injection

```bash
# Find your current injection size
wc -c ~/.hermes/SOUL.md ~/.hermes/memories/MEMORY.md ~/.hermes/memories/USER.md
```

### Step 2: Curate Your SOUL Compression

Don't use an LLM for this. Your behavioral rules are a closed set — group related rules, strip examples, preserve all rule IDs and cross-references. Target: **keep every rule, drop every example**.

### Step 3: Set Up Summary Generation

Create a cron job that:
1. Reads your full MEMORY.md / USER.md
2. Calls your preferred model for summarization
3. Writes to MEMORY_SUMMARY.md / USER_SUMMARY.md
4. Applies the mechanical guard

### Step 4: Wire the Injection Path

Modify your system prompt builder to:
1. Try the summary file first
2. Check freshness (<24h)
3. Apply constraint guard
4. Fall back to full version if anything fails

### Step 5: Add the Mechanical Guard

Create a constraints file listing every rule/constraint that MUST survive compression. The guard script greps for each key and appends missing ones to the summary.

---

## Related: capability forest

Capabilities come from [hermes-capability-forest](https://github.com/ohtokaah-sys/hermes-capability-forest): each page carries judgement criteria, failure modes, portability notes and evidence anchors (desensitized public subset). **Page count is not copied here** — read it from that repo with `ls capabilities/*.md | wc -l`; if this line and that command disagree, the command wins.

**Cross-repo caliber (no "identical" claim).** The `wide_except` gate caliber is enforced only inside `qing-plugins` (`make ci` → `except_reason`: broad `except` allowed with a `# reason:`; the external `quality_selfcheck` wants zero — the trade-off is registered in that repo's `KNOWN_LIMITS.md` KL-01). This repo is docs + three stdlib check tools and is not wired to that gate. Differences between the two repos are verified per run, never asserted: `make ci` here (prints `citations=`/`release_table_paths=`), `find . -name '*.py' | wc -l` here (how many Python tools are outside that gate), and `python3 tools/kl01_wide_except_diff.py` in `qing-plugins` (its own three-caliber counts).

## Files in This Release

| Path | Purpose |
|------|---------|
| `src/progressive-disclosure.patch` | Injection layering + per-turn retrieval (patch against upstream) — **reference only**: `git apply --check` fails on it (`corrupt patch at line 105`), so it is not an applicable patch; read it as a design record |
| `src/memory-summary-indexed-prompt.md` | Indexed rewrite of the summary prompt — a **prompt spec**, not a diff (`git apply` does not apply here; read it, don't apply it) |
| `guards/check_cron_doc.sh` | Cron list vs docs cross-check (alerts and `exit 1` on drift; blocks no writes) |
| `guards/check_plugin_stars.sh` | Star / open-issue change monitor for the public repos (`gh api` + `jq`); reports drift, blocks nothing |
| `templates/MEMORY_CONSTRAINTS.txt` | Constraints that must survive compaction |
| `examples/SOUL-compressed.md` | Structure example of a compacted SOUL (skeleton, 2.5KB; the real instance, 239KB → 34KB, is not published) <!-- 口径† --> |
| `docs/GLOSSARY.md` | 14 terms used across these repos, each pinned to one meaning |
| `docs/COMPARISON.md` | Where this sits vs NeMo Guardrails / Portkey / Preloop / OpenClaw — and when not to use this repo |
| `tools/check_citations.py` + `tools/citations.tsv` | Both directions: registered rows must contain the claimed text; citations in docs that are not registered fail by default (`--warn-unregistered` downgrades). A doc pointing at a file **that does not exist in this repo** (and carries no external-repo marker on the same line) is counted separately as `MISSING-TARGET` and always fails — `--warn-unregistered` does not downgrade it |
| `tools/check_release_files.py` | Release-table check: every path listed in this table must exist in the repo; **an empty/missing table also fails** (exit 1 = missing path, exit 2 = table absent/empty; `make ci` fails on both) |
| `tools/ci_entry.py` | Single entry point for the four ci steps, pure stdlib Python: same order, same judgments, exit codes 0 (no red; `skip` is bookkeeping only) / 1 (something red) / 2 (the entry itself cannot start, incl. an illegal `status` value in the output layer). `--json` prints one JSON object `{"checks":[…],"summary":{pass,fail,skip,total},"rc":N,"partial":bool}` on stdout, and the `SUMMARY pass=… fail=… skip=… of N checks` line goes to stderr — so stdout stays `json.loads`-able while the last line of the merged output is still that summary. `status` is lowercase only (`pass` / `fail` / `skip`); any value outside that set (e.g. `PASS`) ⇒ exit 2 with `非法 status` on stderr. `--only <s1,s2>` reports the steps it did not run as `skip` (never as `pass`) and sets `"partial": true`; `rc` is decided by `fail` alone, `skip` never makes it non-zero. Needed because `make` does not exist on Windows |
| `ADOPTION.md` | Adoption matrix (desensitized; cells without evidence say 待补充, never a guess) |
| `Makefile` | Check entry: `make ci` delegates to `tools/ci_entry.py`, which runs **four** steps in order — citation check, release-files check, the unittest run (a real run; the case count is whatever its `Ran N tests` line reports), `baseline-check` (the structural-debt baseline must not drift; drift = exit 1) — and prints `SUMMARY`. `make check` is only the first two — **not** an alias of `ci` |

Every count in this table is read from the output of the command, not from the table itself: `make ci`
prints `citations=`, `fail=`, `malformed=`, `docs=`, `unregistered=`, `missing=`,
`release_table_paths=`, `Ran N tests` and `CHECK files=… drift=…` — the output wins over any number
written here.

Runtime files (`agent/prompt_builder.py`, `tools/memory_tool.py`, `cron/scheduler.py`, `soul_change_detector.sh`) belong to the upstream code and a private deployment; they are not part of this repository. This repo ships patches, guards, templates, docs, check tools and an adoption note — nothing else.

---

## Who should use this / Who should not

**Use it if**: your system prompt is already past ~100k characters and still growing; you suspect constraints get eaten by compression (you change a rule and the behavior doesn't move); you can change prompt-assembly code rather than only passing config.

**Don't use it if**: your prompt is a few thousand characters — the per-key survival checks cost more than they save; you need runtime interception (content filtering, blocking calls) — that's a gateway/control-plane job, not assembly-time text; you cannot patch `prompt_builder` — this is patch-shaped, not a drop-in library.

## Known Limitations

- **LLM summary quality varies by model.** The model in use works well for factual content but occasionally drops nuanced preferences. This is why the mechanical guard exists — it catches what the LLM misses.
- **Curated SOUL compression requires maintenance.** When rules change, the compressed version must be updated. The file watcher (`soul_change_detector.sh`) alerts but doesn't auto-sync — by design, since no LLM should be trusted to rewrite behavioral rules.
- **Summary freshness is a gate, not a schedule.** Summaries are regenerated on MEMORY/USER write (plugin hook) and on every `/new` session refresh — not on a fixed cron schedule. The 24h check is a freshness threshold for using an existing summary, not the regeneration cadence.
- **Not a general-purpose compressor.** This is designed for agent constitutions — structured, rule-dense text. It won't help with general conversation context.
- **External enforcement is essential, not optional.** The Governance Decay Guard depends on cron scripts, plugin hooks, and file watchers running independently from the agent. If the host goes down, mechanical guards go down with it. We run these on a dedicated always-on machine with [3-2-1 backup](https://en.wikipedia.org/wiki/Backup#The_3-2-1_rule) for disaster recovery.

---

## Lessons Learned

1. **Don't optimize what you haven't measured.** We spent two weeks building progressive disclosure before realizing our SOUL.md was being injected from the wrong path. Always verify the injection path first.

2. **Cache-miss is the real cost driver, not total tokens.** A 103KB prompt with 98% cache-hit is cheaper than a 34KB prompt with 90% cache-hit. Optimize for cache stability, not just size（口径†）.

3. **LLMs cannot be trusted to audit themselves.** Every guard in this system is a grep command. The LLM generates; the script validates. Never the same agent for both.

4. **Externalized constraints are a superpower.** Adding "never drop Rule X from the summary" is one line in a text file. No deployment and no testing were required — the change only affects injection size and summary quality, never tool execution.

---

## License & Attribution

Part of the Hermes Agent ecosystem. See repository LICENSE for terms.

Built by [ohtokaah-sys](https://github.com/ohtokaah-sys). If you adapt this pattern, I'd love to hear about it — open an issue or DM me.

---

> *"The best compression algorithm for agent constitutions isn't a model — it's a model with a bouncer standing behind it holding a checklist."*

---

---

# AI Agent 渐进式披露系统

> 我们如何将 Agent 的系统提示从 239KB 压缩到 34KB，一条行为约束都没丢（口径†）。
> 
> **对 Agent 的行为宪法来说，无状态的压缩不起作用。以下是我的方案。**

---

## 这是什么

一份「怎么把 Agent 的行为宪法压到能装进上下文、而且一条约束都不丢」的方法论：三个文件、三套策略、一条不变式——**每一份 LLM 生成的摘要都过一道机械核对**。公开版给方法、分层注入补丁的形态、约束清单模板与两个守卫写法样例；不含运行时 Agent 源码。

本文的每个量值要么带 **口径†**（2026-10-28 单台生产机实测，脱敏后不可复现），要么在同行给出命令与日期。

## 五分钟怎么跑

```bash
make ci                            # 四步：citations / release-files / test / baseline-check
# 末行期望：SUMMARY pass=4 fail=0 skip=0 of 4 checks
python3 tools/ci_entry.py --list   # 步名一行一个（无装饰，直接喂 --only）
python3 tools/ci_entry.py --json   # stdout 单个 JSON 对象；成功路径 stderr 0 字节
```

跑不通只有三种原因：Python 低于 3.9、不在仓根跑、某一步真红。逐条看 stdout 的 `pass / fail / skip`，不靠「没报错」猜。

## 能干什么

- **说清那个体积从哪来**，以及为什么「让 LLM 顺手总结一下」会静默丢规则——附缓存未命中的成本算术（口径†，量值见 `## 问题`）。
- **给一套扛得住压缩的分层**：手写收敛的宪法在上，有机械守卫的 LLM 摘要在下，摘要缺失或过期就回退全文。
- **让每个公开数字都可核**：每个 口径† 量值登记在 `tools/citations.tsv`（文件、行号、必须出现的片段），行号漂了或内容变了，`tools/check_citations.py` 直接红。
- **给出今天就能拿走的零件**：`templates/MEMORY_CONSTRAINTS.txt`（25 键，公开子集）+ 两个守卫写法样例，并明说它们不写仓库与运行时状态。
- **对自己的边界不含糊**：见下节与 `## 已知局限`。

## 不能干什么

- **不是运行时**：`src/` 只是两个补丁的形态，供对照上游阅读；这里没有能跑起来的 Agent。
- **数字不可复现**：体积压缩量、每天 ¥ 与读取率都依赖私有宪法与单机账目，已标注日期与 口径†，且只在 `## 问题` / `## 成本影响` 陈述。
- **本身不是 CI 门禁**：`guards/` 两个样例漂移时返回非零，但没有接进本仓 CI——拦不拦由调用方决定。
- **仍有 `/tmp` 字面量**：代码侧 **2 行 / 1 文件**（复跑：`git grep -c "/tmp" -- ':!README.md' | awk -F: '{s+=$2}END{print s}'` → 2，2026-12-15；不排除 README 时同一命令读 4，因为这句说明本身含两处字面量）。落在 `tools/check_citations.py` 的用法示例（变异副本路径）里，不是部署依赖——部署只看 `TMPDIR`。
- 完整清单见 `## 已知局限`。

## 证据在哪

- **检查**：`make ci` 四步；`--json` 一次一个对象，`--only <步名>` 单跑一步。
- **数字与出处**：所有 口径† 量值登记在 `tools/citations.tsv`，由 `tools/check_citations.py` 校验；`## 问题` 与 `## 成本影响` 的表是这些量值的唯一陈述处。
- **对比与术语**：[docs/COMPARISON.md](docs/COMPARISON.md)（与 NeMo Guardrails / Portkey / Preloop / OpenClaw 的边界）、[docs/GLOSSARY.md](docs/GLOSSARY.md)（14 词）。
- **发布内容**：`## 本次发布的文件`——表里任何路径消失，`tools/check_release_files.py` 直接红。
- **适配步骤**：`## 适配你自己的 Agent`。

---

## 问题

AI Agent 会不断积累规则。运行几个月后，我们的 Agent 行为宪法膨胀到了：

| 文件 | 大小 | 行数 |
|------|------|------|
| SOUL.md（规则与身份） | 103KB | 1,398 <!-- 口径† --> |
| MEMORY.md（上下文与偏好） | 61KB | 356 <!-- 口径† --> |
| USER.md（用户画像） | 75KB | 477 <!-- 口径† --> |
| **每次会话总计** | **239KB** | **2,231** <!-- 口径† --> |

每次新会话全部注入。我们的 LLM API 账单在开发高峰日冲到 ¥100/天——不是因为输出 token，而是 **cache-miss token**：当系统提示前缀和缓存不匹配时，你要付 120 倍的价钱（¥3/M vs ¥0.025/M）。

最直观的答案——"用 LLM 摘要一下不就行了"——有一个致命缺陷：**LLM 会悄悄丢掉约束**。丢掉的规则不会报错，Agent 只是行为错了，你几天后才发现。

我们要的是永远不会退行的压缩。

---

## 架构

三个文件，三种策略，一个不变式：**机械验证守卫每一个 LLM 生成的摘要**。

```
                    ┌─────────────────────────────┐
                    │      System Prompt (34KB)    │   ← 口径†
                    │  ┌───────────────────────┐   │
                    │  │ SOUL.md v0.7.1 (7.3KB) │   │  ← 人工维护的收敛版 · 口径†
                    │  │ "收敛版"               │   │    规则归类，案例剥离，
                    │  └───────────────────────┘   │    交叉引用保留
                    │  ┌───────────────────────┐   │
                    │  │ MEMORY_SUMMARY (22KB)  │   │  ← LLM 生成摘要 · 口径†
                    │  │ MEMORY 写入触发         │   │    机械 Guard 追加约束块
                    │  │ + 每次 /new 按需刷新     │   │
                    │  └───────────────────────┘   │
                    │  ┌───────────────────────┐   │
                    │  │ USER_SUMMARY (4.6KB)   │   │  ← LLM 生成摘要 · 口径†
                    │  │ USER 写入触发           │   │    YAML 约束 Guard 校验
                    │  │ + 每次 /new 按需刷新     │   │
                    │  └───────────────────────┘   │
                    └─────────────────────────────┘

    回退：摘要缺失或过期(>24h) → 自动注入全量版。
    Guard：任何约束被丢弃 → 机械追加回去。
```

### 第一层：SOUL.md — 人工维护的收敛版

Agent 的行为规则太重要，不能交给 LLM 压缩。我们手动维护了一份"收敛版"（~108 行，7.3KB），保留全部规则引用，剥离案例和推理过程（口径†）。

**关键洞察**：SOUL 规则是一个闭合集合——增长缓慢且刻意。人工压缩比 LLM 压缩更便宜也更可靠。

```python
# prompt_builder.py — 优先路径
soul_path = get_hermes_home() / "memories" / "SOUL.md"   # 压缩版 (7KB)（口径†）
if not soul_path.exists():
    soul_path = get_hermes_home() / "SOUL.md"              # 全量版 (103KB) 回退（口径†）
```

`soul_change_detector.sh` 监听全量版变更，一旦改动立即通知，确保压缩版同步。

### 第二层：MEMORY.md — LLM 摘要 + 机械 Guard

MEMORY 是持续增长的——新事实、偏好、上下文每天追加。我们用 a commercial LLM 在每次 MEMORY 写入时重新生成摘要（~22KB），并在每次 `/new` 时按需刷新，但绝不盲目信任（口径†）。

**Governance Decay Guard（治理退行守卫）** 是核心创新：

```
WRITE-TIME（写入时，插件 hook）       READ-TIME（读取时，memory_tool.py）
┌──────────────────────┐              ┌──────────────────────┐
│ MEMORY.md 写入        │              │ 摘要注入 system prompt │
│        ↓              │              │        ↓              │
│ 1. 落盘               │              │ 1. 加载摘要            │
│ 2. Hook 触发          │              │ 2. grep 扫描 YAML 键  │
│ 3. DS V3 重新生成摘要  │              │ 3. 追加缺失约束        │
│ 4. 追加 Guard 约束块   │              │ 4. 注入                │
│    (25/55 条约束)     │              │                        │
└──────────────────────┘              └──────────────────────┘
```

必须保留的约束列在 `templates/MEMORY_CONSTRAINTS.txt`：**公开子集 25 个键**，私有部署 55 个。每次 LLM 生成摘要后，机械 grep 检查该文件里的每个键是否存在，缺失的直接追加。

实现了 **94% 的约束覆盖率**——LLM 正确处理 94%，机械 Guard 兜底剩余 6%。两者合力，零丢失（口径†）。

### 第三层：USER.md — YAML 约束校验

同样的模式，不同的执法机制。`USER_CONSTRAINTS.yaml` 列出必须存活过压缩的约束条目（私有部署当前 43 条，2026-12-13）；注入时 Guard 把摘要里缺失的条目追加回去。该 yaml 与 Guard 均不随本发布提供。

所有摘要都有 24 小时新鲜度窗口。过期自动回退全量版——系统 **fail open**，绝不悄悄降级。（口径：24 小时为设计常量，非实测）

---

## 设计原则

### 1. 机械执法 > LLM 信任

> "执法者和违规者不能是同一个 Agent。"

LLM 是优秀的压缩器、糟糕的审计师。这个系统里每一个 LLM 生成的输出，都有一个独立的、基于 grep 的机械校验器。Guard 分布在：
- 插件 hook（写入时）
- 注入路径（读取时）
- cron 脚本（周期性审计）

没有单点 LLM 信任。没有静默退行。

### 2. Fail Open，绝不静默

> **术语边界**：本仓是**上下文层**——摘要过期/缺失时回退全量，属 fail-open，但必须出声（绝不静默）。
> **安全门禁层（如 qing-plugins 的 destructive-gate）必须 fail-closed**：判不了就拦，不因异常而放行。两者不可混用（英文对照见 Design Principles §2）。

摘要缺失、过期或损坏 → 注入全量版。成本高一点，但正确性不丢。**永远不要为了省钱牺牲约束完整性。**

### 3. 约束外置

"绝对不能丢的东西"清单放在纯文本文件里（`MEMORY_CONSTRAINTS.txt`、`USER_CONSTRAINTS.yaml`）。新增一条约束只需一行。不改代码、不部署、不重训模型。

### 4. 前缀缓存稳定性

一个长会话每轮都会复用缓存的系统提示前缀。如果系统提示在会话中途变化，缓存失效。我们的注入代码在会话开始时冻结快照，之后永不触碰——保证跨越全部轮次的前缀缓存稳定。

---

## 成本影响

| 指标 | 之前 | 之后 |
|------|------|------|
| 每次会话系统提示 | 239KB | 34KB <!-- 口径† --> |
| 缓存命中率（稳定使用） | 97.8% | 观察中 <!-- 口径† --> |
| DS API 日均费用（基线） | ~¥33 | 观察中 |

真正的节省不只在于提示变小——在于**缓存稳定性**。更小更稳定的系统提示意味着更多轮次共享同一前缀，更多 cache hit，120 倍便宜。

---

## 适配你自己的 Agent

### 前置条件

- Hermes Agent 或任何支持系统提示注入的 Agent 框架
- 支持前缀缓存的模型（多数主流商用模型）
- 愿意维护一份人工整理的规则摘要

### 第一步：审计当前的注入量

```bash
wc -c ~/.hermes/SOUL.md ~/.hermes/memories/MEMORY.md ~/.hermes/memories/USER.md
```

### 第二步：整理 SOUL 压缩版

不要用 LLM 做这件事。你的行为规则是闭合集合——归类相关规则、剥离案例、保留全部规则 ID 和交叉引用。目标：**保留每一条规则，删除每一个案例**。

### 第三步：搭建摘要生成

创建一个 cron 任务：
1. 读取全量 MEMORY.md / USER.md
2. 调用你选择的模型生成摘要
3. 写入 MEMORY_SUMMARY.md / USER_SUMMARY.md
4. 执行机械 Guard

### 第四步：接入注入路径

修改系统提示构建器：
1. 优先尝试摘要文件
2. 检查新鲜度（<24h）
3. 执行约束 Guard
4. 任何失败回退全量版

### 第五步：搭建机械 Guard

创建约束清单文件，列出所有必须存活过压缩的规则/约束。Guard 脚本逐条 grep，缺失的直接追加到摘要末尾。

---

## 本次发布的文件

| 路径 | 用途 |
|------|------|
| `src/progressive-disclosure.patch` | 分层注入 + 逐轮检索（对上游打补丁）——**仅作参考**：`git apply --check` 在它身上失败（`corrupt patch at line 105`），不是可应用补丁，按设计记录读 |
| `src/memory-summary-indexed-prompt.md` | 摘要提示词索引化重写——**提示词规格文档，不是 diff**（`git apply` 不适用；只读，别拿去打） |
| （未包含）回归执行器 | 原 `tools/run_tests.py` 与**私有回归** Makefile 未随本发布提供；正文描述的用例需自备 runner。仓根 `Makefile` 不是那个回归文件——它是本仓的检查入口（见本节末两行） |
| `guards/check_cron_doc.sh` | cron 清单与文档的机械比对示例（漂移即告警并 `exit 1`；只报告，不阻断写入） |
| `guards/check_plugin_stars.sh` | 公开仓星标 / issue 变化监控示例（`gh api`+`jq`；只报告，不阻断） |
| `templates/MEMORY_CONSTRAINTS.txt` | 必须存活过压缩的约束键（公开子集 25 条；口径：该文件实测 27 个数据行 = 25 条约束键 + 2 行守卫簿记，复算命令见正文 Layer 2） |
| `examples/SOUL-compressed.md` | 压缩后 SOUL 的**结构示例**（骨架，2.5KB，非真实实例） <!-- 口径† --> |
| `docs/GLOSSARY.md` | 14 个跨仓术语，一词一义 |
| `docs/COMPARISON.md` | 与 NeMo Guardrails / Portkey / Preloop / OpenClaw 的分层位置，以及「什么情况下不该用本仓」 |
| `tools/check_citations.py` + `tools/citations.tsv` | 双向核对：登记行是否真含声称内容；文档里未登记的引用默认判红（`--warn-unregistered` 可降级）。文档指向**本仓不存在**的文件、同行又没写外部仓标记 → 单列 `MISSING-TARGET` 判红，`--warn-unregistered` 不降级 |
| `tools/check_release_files.py` | 发布文件表核对：表里列出的每个路径必须真实存在；**表为空/小节缺失也判红**（exit 1=路径缺失，exit 2=表缺失/解析到 0 个路径，两者都让 `make ci` 红） |
| `tools/ci_entry.py` | ci 四步的单入口（纯标准库 Python）：顺序与判据同 `make ci`，退出码 0=没有红（skip 只记账，不算红）/ 1=有红 / 2=入口自身起不来（含输出层校验出非法 status）。`--json` 把 `{"checks":[…],"summary":{pass,fail,skip,total},"rc":N,"partial":bool}` 打到 stdout，`SUMMARY pass=… fail=… skip=… of N checks` 这行改走 stderr——stdout 因此可直接 `json.loads`，而合并输出（`2>&1`）的末行仍是那句摘要。`status` 只许小写（`pass`/`fail`/`skip`），集合外的值（如 `PASS`）⇒ exit 2 且 stderr 报「非法 status」。`--only <s1,s2>` 把没跑的步记 `skip`（绝不当 pass）并在 JSON 顶层标 `"partial": true`，`rc` 只由 `fail` 决定，skip 不导致非 0。要它是因为 Windows 上没有 `make` |
| `Makefile` | 检查入口：`make ci` 转发给 `tools/ci_entry.py`，由它依次跑**四步** = 引用核对 + 发布文件表核对 + 单测（真跑，用例数取回显 `Ran N tests`）+ `baseline-check`（结构债基线不许漂，漂了 exit 1），末行打 `SUMMARY`；`make check` 只是前两步，**不是** ci 的别名；`make list` 列出登记条目 |
| `ADOPTION.md` | 采用矩阵（脱敏；无证据的格子写「待补充」，不填估算值） |

本节所有数字一律取命令回显，不取本表：`make ci` 依次打出 `citations=`、`fail=`、`malformed=`、
`docs=`、`unregistered=`、`missing=`、`release_table_paths=`、`Ran N tests`、`CHECK files=… drift=…`；
表里写死的数字只当示例，**回显优先**。

**Windows / PowerShell 等价命令**（没有 `make` 也能跑同一套判定）：`python tools/ci_entry.py` 就是 `make ci` 跑的那一行（末行 `SUMMARY pass=… fail=… skip=… of N checks`）；机读用 `python tools/ci_entry.py --json`，stdout 是单个 JSON 对象可直接 `ConvertFrom-Json`，摘要行走 stderr；只跑某几步用 `python tools/ci_entry.py --only test,citations`——没选的步记 `skip` 且 JSON 带 `"partial": true`，`rc` 只由 `fail` 决定（skip 不导致非 0）。

运行时文件（`agent/prompt_builder.py`、`tools/memory_tool.py`、`agent/system_prompt.py`、
`cron/scheduler.py`）属于上游代码与私有部署，**不在本仓库**；本仓只发补丁、守卫、模板、文档、检查脚本与采用说明，别的都不发。

**跨仓口径（不做「一致」声明）**：`wide_except` 口径只在 `qing-plugins` 内部执法（权威＝其 `make ci` 的 `except_reason`，允许带 `# reason:` 的宽 except；外部 `quality_selfcheck` 要求 0，取舍见其 `KNOWN_LIMITS.md` KL-01）。本仓是文档 + 三个 stdlib 检查工具（引用核对、发布表核对、ci 单入口），未接该门禁。两仓差异逐次核验、不写死数字：本仓 `make ci` 回显 `citations=` / `release_table_paths=`，本仓 `find . -name '*.py' | wc -l` 给出未纳管工具数，`qing-plugins` 的 `python3 tools/kl01_wide_except_diff.py` 给出其三口径计数。

---

## 谁该用 / 谁不该用

**谁该用**：系统提示已经超过十万字符、还在往上长的 Agent 项目；怀疑「改了规则但行为没变」、约束被压缩吃掉的人；愿意把「压缩后逐键核对存活」当固定工序的团队。

**谁不该用**：提示只有几千字符——压不动多少，工序成本高于收益；要运行时安全拦截（内容过滤、越权调用阻断）——那是网关/控制面的活，本仓只管装配时的文本；不能改 prompt 装配代码、只能调参——本仓是补丁形态，要求能改 `prompt_builder`；要开箱即用的库——本仓给方法与补丁，不给 SDK。

## 已知局限

- **不同模型摘要质量不同。** a commercial LLM 对事实性内容效果好，但偶尔会丢细微偏好。这正是机械 Guard 存在的理由——它兜底 LLM 漏掉的部分。
- **SOUL 压缩版需要人工维护。** 规则变更时压缩版必须同步更新。`soul_change_detector.sh` 会通知但不会自动同步——这是刻意的：行为规则不该交给任何 LLM 自动改写。
- **摘要新鲜度是门限，不是周期。** 摘要在 MEMORY/USER 写入时（插件 hook）和每次 `/new` 会话刷新时重新生成——不是按固定 cron 排程。24h 只是决定是否使用已有摘要的新鲜度阈值，不是生成频率。
- **不是通用压缩器。** 这套系统专为 Agent 行为宪法设计——结构化、规则密集的文本。不适用于普通对话上下文。
- **外部执法者是必需品，不是可选项。** Governance Decay Guard 依赖独立于 Agent 运行的 cron 脚本、插件 hook 和文件监听器。宿主机宕机，机械 Guard 也停。我们运行在专用的常开机器上，配有 [3-2-1 备份](https://en.wikipedia.org/wiki/Backup#The_3-2-1_rule) 机制保障灾难恢复。

---

## 教训

1. **没度量的东西别优化。** 我们花了两周搭建渐进式披露，然后发现 SOUL.md 一直在从错误的路径注入。永远先验证注入路径。

2. **cache-miss 才是真正的成本驱动者，不是 token 总量。** 103KB 提示 + 98% 缓存命中，比 34KB 提示 + 90% 缓存命中更便宜。优化对象是缓存稳定性，不是文本大小（口径†）。

3. **LLM 不能用来审计自己。** 这个系统里的每一个 Guard 都是 grep 命令。LLM 负责生成，脚本负责校验。生成和校验永远不是同一个 Agent。

4. **外置约束是超能力。** "不要把 Rule X 从摘要里丢掉"就是文本文件里的一行。不改代码、不测试、零风险。

---

## 许可与署名

Hermes Agent 生态的一部分。见本仓 `LICENSE`（MIT）。

由 [ohtokaah-sys](https://github.com/ohtokaah-sys) 构建。如果你适配了这个方案，我很想听听——提 issue 或直接 DM。

---

> *"Agent 行为宪法的最好压缩算法不是模型——是一个模型加一个站在后面拿着检查清单的保安。"*
