# Rika — Universal Multi-Project Retrieval and Reasoning
## Implementation Plan (post-audit revision)

**Project:** Rika Documentation Agent
**Status:** Phase 0 audit complete. Planning document only — no code or schema changes are authorized by it.
**Audited:** 12 November 2026, branch `main` at `06d6e26`, with the local stack running on the target hardware.

This revision replaces the original proposal. It separates what the audit found already
working from what genuinely has to be built, and it orders the remaining work by
evidence rather than by architectural ambition.

---

# 1. Purpose

Rika is a general-purpose documentation and knowledge assistant. It must answer
questions across unrelated projects — software repositories, research notes,
business documents, handbooks — through one core pipeline.

No individual collection is a target domain. The Mai vault and the Rika repository
are **evaluation datasets**, not design inputs. No project-specific vocabulary,
entity list or prompt rule belongs in the core.

## 1.1 Scope of this document

- Record the current architecture and the measurements that describe it.
- Identify what is strong and must be preserved.
- Identify what is missing, with the code evidence for each gap.
- Define the build order, acceptance criteria and measurement for each step.
- Keep explicitly deferred decisions deferred until data justifies them.

## 1.2 Non-goals

- Replacing ingestion, chunking, embedding or storage that already works.
- Adding a graph database, reranker or new embedding model before measurement.
- Raising context size or model size as a first response to retrieval gaps.
- Cross-project retrieval without explicit authorization.
- Deployment work.

---

# 2. Audit method

Read-only inspection of the request path (`api/routes/chat.py` → `services/chat_service.py`
→ `services/retrieval_service.py` → `retrieval/*` → `rag/prompts.py` → `rag/citations.py`),
the ingestion pipeline and models, plus live measurements against the running stack:
PostgreSQL with pgvector, Redis, both llama.cpp servers, the API and a Celery worker.
No code, schema or configuration was changed. Temporary measurement files live under
the git-ignored `.tools/` directory.

---

# 3. What is already strong — preserve, do not rebuild

These are not aspirations; each is implemented and covered by the test suite
(179 passing tests).

## 3.1 Project isolation at the query layer

Every retrieval predicate begins with `DocumentChunk.project_id == project_id`
(`retrieval/filters.py:build_sql_conditions`), vector and keyword search both use it,
and `retrieval_service.search_project` resolves the project through `get_project`
**before** the embedding server is called. `SearchFilters` deliberately has no
`project_id` field, so no caller or document can widen the scope. Conversations are
looked up with the project id as well.

**Keep:** this shape. New stages must receive the already-authorized project id, never
derive scope from model output or document text.

## 3.2 Hybrid retrieval that is fast enough to build on

pgvector cosine search over the HNSW index and PostgreSQL full-text search
(`websearch_to_tsquery('simple', …)`, `ts_rank_cd`) are fused with Reciprocal Rank
Fusion (`k = 60`), deduplicated by chunk id, and returned with per-signal scores and
`matched_by`.

Measured: **0.47–0.61 s** for 8 results on a 937-chunk project and a 221-chunk project.
The `simple` configuration keeps identifiers, routes and config keys exact.

**Keep:** the two-signal design and RRF. Improved selection belongs on top of it, not
in place of it.

## 3.3 Citation integrity

Markers are resolved against the sources actually included in the prompt; markers for
sources the model was never shown are deleted, duplicates collapse to first mention, and
the response carries only verified citations built from stored chunk metadata
(`rag/citations.py`). The derived-intelligence channel validates `[I#]` the same way and
preserves the confirmed/possible distinction.

**Keep:** post-generation validation as the authority. Never let the model's markers
define what is cited.

## 3.4 Prompt-injection containment

Retrieved text is wrapped in delimited tags, its own tag names are neutralised before
rendering, the system prompt states that the block is data rather than instructions, and
prior-turn `[S#]` markers are stripped from history so they cannot be reused.

**Keep:** all four mechanisms. New evidence formats must inherit them.

## 3.5 Structure-aware ingestion and citations

Line-aware chunks (1200 chars, 200 overlap) keep exact line ranges; Markdown keeps
`headings`, `section`, `section_path` and `heading_level` on chunks (927 of 937 chunks in
the Mai vault); code additionally produces symbols and import edges. Citations therefore
point at real file paths and line ranges, and the UI can open them at the cited lines.

**Keep:** this metadata. It is the raw material reference resolution needs, which is why
that phase does not require new infrastructure.

## 3.6 Operational hardening

Bounded uploads and archives with traversal, symlink, ratio and credential-file
protection; transactional index replacement so re-indexing leaves no stale chunks; a
readiness probe that reports the model servers and the ingestion worker; one model slot
per process; request-id logging; a versioned packaging path.

**Keep:** these behaviours are load-bearing for a local single-user deployment.

---

# 4. Measured baseline

Hardware: 4 GB NVIDIA GPU, 16 GB RAM, Windows, llama.cpp with partial offload.

| Measurement | Value |
|---|---|
| Rika project (this repository, partial) | 18 documents / 221 chunks |
| Mai Sakurajima (Obsidian vault) | 48 documents / 937 chunks |
| Hybrid search latency, 8 results | 0.61 s (Rika) · 0.47 s (Mai) |
| Chat latency, broad multi-document question (Mai) | **30.8 s** |
| That answer | 8 chunks, 7 citations, 6 distinct files, grounded, no warnings, 2631 chars |
| Curated retrieval evaluation (14 cases, 18-file index) | recall@5 0.286, recall@10 0.321, precision 0.207, citation correctness 0.857, duplicates 0 |
| **Same evaluation, whole repository, before any retrieval change (181 docs / 1950 chunks)** | recall@5 0.357, recall@10 0.500, precision 0.164, citation correctness 0.857, duplicates 0 — target 0.85 not met |
| **After the keyword and chunk-boundary fixes (181 docs / 1930 chunks)** | **recall@5 0.500, recall@10 0.536**, precision 0.157, citation correctness 1.000, duplicates 0 — target still not met |
| Test suite | 179 passing |

Two conclusions drive the plan:

1. **Synthesis works.** A single pass already produced a multi-document answer citing six
   files. The gap is not "can it synthesize" but "does it retrieve the right evidence and
   know when it has not".
2. **Latency is the binding constraint.** At ~31 s per answer with one model slot, every
   additional retrieval round must pay for itself in measured quality. Budgets cannot be
   chosen on intuition.

The first revision of this section flagged that 0.286 recall came from an 18-file index.
Build step 1 fixed that: the repository is now indexed as one project and the same 14
cases were rerun. Recall moved from 0.286 to **0.357 at 5** and 0.321 to **0.500 at 10**,
with duplicates still 0.

That is the important result: **the missing files were not the main cause.** With every
expected file now in the corpus, recall is still well under the 0.85 target, and four
cases score zero at both cutoffs (`full-text-column`, `pdf-pages`, `project-isolation`,
`search-endpoint`). The bottleneck is therefore retrieval quality and expectation
matching — query formulation, fusion, chunk granularity or how the curated cases name
their evidence — not an incomplete index.

### 4.1 What the first implementation step found

- **Evaluation leakage.** `backend/evaluation/retrieval_cases.json` was itself part of
the indexed corpus, so every keyword query matched the case file that contains its own
text; it ranked first and distorted both precision and keyword-mode results. Removing it
from the corpus is what changed the numbers from 0.321 to 0.357. Any future benchmark must
index the product, not the fixtures.
- **Keyword mode is effectively non-functional for multi-term queries.** Two causes were
  measured. First, `websearch_to_tsquery` parses punctuation as operators: `full-text`
  becomes the phrase ``'full-text' <-> 'full' <-> 'text'``. Second, it ANDs every term, and
  chunks are small (400-1200 characters), so the conjunction collapses as the query grows:
  over the repository, `search & vector` matches 31 chunks, adding `chunk` leaves 11,
  adding `content` leaves 4, and the five- or six-term questions match **0**. The practical
  consequence is larger than two failing cases: every hybrid result in every case was
  matched `via ['vector']` only, so fusion is currently vector-only.
- **A plain OR tsquery was tried and rejected** — measured at recall@10 **0.500 → 0.357**.
  `ts_rank_cd` carries no IDF, so a README containing many common words outranks the chunk
  that answers the question. The measurement is recorded in `retrieval/keyword_search.py`.
  A fix needs match-count or IDF weighting on top of the disjunction, not OR alone.
- **Archive ingestion is all-or-nothing.** A single empty file (`backend/app/api/__init__.py`)
  rejected the entire repository upload with `invalid_upload`. The baseline required
ingesting an archive that omits zero-byte files; skipping or accepting empty text files is
a candidate G2 fix.
- **The three regressions from the merged commits are fixed**, and both were real product
  bugs, not test artifacts. `_replace_contents` left the database-generated `updated_at`
  expired after the UPDATE, so the upload response raised `MissingGreenlet` whenever a
  path was re-uploaded with new bytes; it is now refreshed inside the session.
  `safe_relative_path` checked the trailing-dot rule before `..`, so traversal was reported
  with a misleading message; the traversal check now runs first. `tests/test_uploads.py`:
  36 passed.
- **The corpus is now built by a script** (`.tools/build-corpus.ps1`), which excludes
  `backend/evaluation/**` and zero-byte files before zipping. A smoke upload of the
  rebuilt archive into a throwaway project returned 201 with 179 files registered and 4
  unsupported extensions skipped, and no evaluation path in the response.
- **G1 is implemented.** `build_context` now skips a source that does not fit instead of
  stopping at it, reassigns markers to what was actually included, and caps skips at four
  so a pathological ranking cannot walk the candidate list. Covered by three tests in
  `tests/test_citations.py` (13 passing there).

### 4.2 The four zero-score cases, read individually

All four were rerun in `hybrid` with `limit=50` against the clean corpus.

| Case | Expected evidence | Best rank observed | Diagnosis |
|---|---|---|---|
| `pdf-pages` | `parsers.py`, symbol `_parse_pdf` | file at 2, 11, 19; never the symbol chunk (in 50) | **Chunk-boundary fault.** The `_parse_pdf` chunk exists (index 22, lines 389-421) but never surfaces; the chunks that do are its symbol-less neighbours (21: lines 383-388, 23: lines 422-427). Symbol-less fragments outrank the function they belong to. |
| `project-isolation` | `document_service.py` `list_project_documents`; `database/models/document.py` | service file absent from the top 50; model file at 47 | **Embedding gap.** The question is conceptual and cross-file; prose (README, project plan) and tests win. Not a chunking artifact: the expected chunks exist with symbols. |
| `full-text-column` | `0003_full_text_search.py`; `keyword_search.py` `keyword_search` | 15 and 18 | **Near miss under vector-only fusion.** Keyword mode returns 0 rows, so the exact lexeme match that should lift these files never enters the ranking. |
| `search-endpoint` | `search.py` `search_project`; `v1/router.py` | 3; router absent | **Keyword mode only.** Hybrid puts `search_project` at rank 3 and would half-pass; router.py is absent. The case fails because its mode is `keyword`, which returns 0 rows for the question. |

So the four zeros are three defects, in dependency order: keyword retrieval returns nothing
(blocking two cases and silencing one half of fusion), chunk boundaries separate a symbol
from the chunks that compete for it, and conceptual cross-file questions are lost to prose.
The first is prerequisite: without a keyword leg, no fusion or weighting change can be
measured honestly.

### 4.3 Keyword and chunk-boundary fix: measured result

Keyword retrieval now reduces the query to the plain lexemes the ``simple`` parser
indexes (``search_vector`` → ``search``, ``vector``), drops function words, and ORs the
terms, ordering by how many distinct terms a chunk contains before ``ts_rank_cd``. A
bare identifier stays a phrase query, so ``calculate_tax`` still means that exact name.
Chunking now folds a definition's leading comment block into the definition instead of
leaving a symbol-less fragment that repeats the definition's vocabulary.

| Case | recall@5 | recall@10 |
|---|---|---|
| `full-text-column` (keyword) | 0.00 → **0.50** | 0.00 → **0.50** |
| `search-endpoint` (keyword) | 0.00 → **0.50** | 0.00 → **0.50** |
| `upload-queue` | 0.50 → **1.00** | 0.50 → **1.00** |
| `ingestion-order` | 0.00 → **0.50** | 0.50 → 0.50 |
| `symbol-chunking` | 0.50 → 0.50 | 1.00 → 0.50 |
| `duplicate-uploads` | 0.50 → 0.50 | 1.00 → 0.50 |
| `pdf-pages` | 0.00 → 0.00 | 0.00 → 0.00 |
| `project-isolation` | 0.00 → 0.00 | 0.00 → 0.00 |
| other six cases | unchanged | unchanged |

**Aggregate: recall@5 0.357 → 0.500, recall@10 0.500 → 0.536, citation correctness 0.857 →
1.000**, precision 0.164 → 0.157. Keyword now contributes to fusion: results report
`matched_by ['vector', 'keyword']` instead of `['vector']`, which is what makes the two
keyword cases and `upload-queue` move. The two recall@10 regressions are **not** caused by chunking. An earlier reading of this
section blamed the comment fold for shifting split boundaries; measuring each mode
separately disproved that. With the keyword leg restored, fusion is what moves those
chunks out of range:

| Case | vector only | keyword only | hybrid |
|---|---|---|---|
| `symbol-chunking` (`chunk_code`) | **rank 4** | absent | rank 35 |
| `duplicate-uploads` (`register_document`) | **rank 8** | absent | rank 27 |
| `pdf-pages` (`_parse_pdf`) | absent | **rank 6** | rank 18 |

In every case hybrid is worse than the single signal that found the evidence. RRF's
`1/(60+rank)` pulls dozens of keyword-only chunks into the merged list, and a chunk found
by one signal at a good rank loses to chunks found by both at mediocre ranks. That is the
next defect: fusion, not chunk boundaries. Trading a rank-10 hit for two rank-5 cases is a net gain, but it is a
real cost of folding comments into near-limit definitions and should be revisited with
the chunk-granularity work.

`pdf-pages` is fixed at the boundary level: the `_parse_pdf` chunk now carries its section
header, and its rank improved from **absent in the top 50 → 24 → 18** across the two
chunking revisions. Keyword-only retrieval finds it at **rank 6**; hybrid buries it. A
comment block is attached to the definition's first part, but `max_chars` stays a hard
limit: the block contributes only the lines that fit in the part's remaining room, and is
dropped when the part is already full (`_parse_pdf`'s body is 1,199 characters, so its
header is no longer indexed). Because the comment is trimmed rather than counted, a comment
edit cannot move a definition's split boundaries (`register_document` keeps 295/320/348).

Three tests pin this: no chunk exceeds the budget for any comment block size, the
definition's part boundaries are identical with and without a leading comment, and a
comment is omitted rather than overflowing when a part has no room. Writing them exposed a
second, pre-existing overflow in `chunk_text`: an overlap tail plus a full-length line
could exceed the budget, which is now guarded by starting a fresh chunk.

### 4.4 Second dataset: the Mai documentation vault

`backend/evaluation/retrieval_cases_mai.json` adds the non-code corpus the plan called
for: 48 Markdown documents, 937 chunks, 12 cases across overview, cross-file synthesis,
exact filename lookup and two questions the vault cannot answer. It runs with
`--cases evaluation/retrieval_cases_mai.json` against the Mai project.

| Case | recall@5 | recall@10 |
|---|---|---|
| `mai-tech-stack` | 1.00 | 1.00 |
| `mai-deployment-guide` | 1.00 | 1.00 |
| `mai-testing-strategy` | 1.00 | 1.00 |
| `mai-backup-runbook` | 1.00 | 1.00 |
| `mai-monitoring` | 1.00 | 1.00 |
| `mai-overview` | 0.50 | 0.50 |
| `mai-voice-events` | 0.50 | 0.50 |
| `mai-incomplete-capabilities` | 0.50 | 0.50 |
| `mai-memory-to-graph` | 0.00 | 0.50 |
| `mai-troubleshooting` | 0.00 | 1.00 |

**Baseline: recall@5 0.650, recall@10 0.800**, precision 0.250, citation correctness
1.000, duplicates 0 over the 10 scored cases.

The pattern is the useful part. Every case whose answer is essentially one named document
("deployment guide", "testing strategy", "backup and disaster recovery") scores 1.00, and
the failures are exactly the cases that need evidence from two documents at once
(`mai-memory-to-graph`, `mai-voice-events`, `mai-incomplete-capabilities`). Precision 0.250
says the ranking puts roughly three irrelevant chunks into every top-10, so the corpus is
findable but not well focused. This is the same shape the Rika failures showed, on a corpus
with no code in it at all, which makes fusion and multi-document coverage — not chunking —
the limiting factors.

Two cases (`mai-missing-sla`, `mai-missing-ios-version`) ask about things the vault does not
contain. The runner now reports such cases with `"scored": false`, `recall@5/@10: null` and
excludes them from the aggregate (`scored_cases` / `diagnostic_cases` in the report), because
recall against an empty expectation is 1.0 by definition and would inflate the number.
The gate itself was exercised on this dataset: `--min-recall 0.99` exits 1, `--min-recall
0.60` exits 0.

G7's second dataset and G1–G3 below are the work that can move the recall number; no
threshold or reranker should be adopted before a case-by-case read of the zero-score cases.

### 4.5 G2: stage timings, content dedupe, score floor, fusion

All four G2 items were done in the order the plan requires: measure first, then change.

**Stage timings.** `PreparedChat` now carries `retrieval_ms` and `prompt_ms`, generation is
timed in `answer_chat`/`stream_answer`, and every turn emits one line:

```
chat turn streamed=<bool> conversation=<id> chunks=<n> citations=<n> warnings=<csv|-> \
retrieval_ms=… prompt_ms=… generation_ms=… total_ms=…
```

Counts and durations only — no query, no document text, no answer. A test plants a
`SECRET_DOCUMENT_BODY` string in the prepared sources and asserts it never reaches the log.
This is the measurement that makes every later stage attributable.

**Content-hash dedupe.** `retrieval/hybrid.py` keys a chunk by `(document_id, sha256 of the
whitespace-normalised casefolded text)`. The same chunk arriving from both signals still
keeps both ranks; a *different* chunk of the same document holding identical text is
dropped, in fusion and in the single-signal paths. On both corpora
`duplicate_frequency` stayed 0.000 (the metric only counts repeated chunk ids), so this is
a context-budget and duplicate-citation protection, not a recall change — the measured
effect is zero and is reported as such.

**Score floor: measured, then left off.** `.tools/score-distribution.py` labels every
returned result hit or miss with the evaluation's own matching rule.

| | n | min | median | max |
|---|---|---|---|---|
| Rika hits | 22 | 0.0252 | 0.0304 | 7.20 |
| Rika misses | 118 | 0.0159 | 0.0286 | 7.40 |
| Mai hits | 25 | 0.0156 | 0.0265 | 0.0325 |
| Mai misses | 75 | 0.0152 | 0.0248 | 0.0323 |

The distributions are indistinguishable, and per case the best miss usually outranks the
best hit (`symbol-chunking` hit 0.0304@4 vs miss 0.0325@1; `mai-memory-to-graph` hit
0.0255@6 vs miss 0.0313@1). The 7.x values are keyword-mode component scores, which are a
different scale entirely. Any floor that removes misses removes at least as many hits, so
`RETRIEVAL_MIN_SCORE` defaults to `0.0` (off) and that default is now the measured answer,
not a guess. A floor only becomes defensible after ranking improves, so it stays an
available setting rather than a recommended one.

**Fusion: rank-first ordering adopted.** Keyword scores are dense (many chunks tie on the
same matched terms), so RRF's `1/(60+rank)` let keyword-only chunks outrank chunks the
vector signal placed well. Variants were measured by fetching both per-signal lists once
per case (depth 40) and recombining them with the production fusion function; the winning
variant was then reproduced end-to-end through the API, and matched exactly.

| Variant | Rika r@5 | Rika r@10 | Rika prec | Mai r@5 | Mai r@10 | Mai prec |
|---|---|---|---|---|---|---|
| RRF 1.0 / 1.0 (previous) | 0.500 | 0.536 | 0.157 | 0.650 | 0.800 | 0.250 |
| RRF 1.0 / 0.5 | 0.429 | 0.571 | 0.164 | 0.700 | 0.700 | 0.230 |
| RRF 1.0 / 0.25 | 0.464 | 0.607 | 0.179 | 0.700 | 0.800 | 0.230 |
| vector only (weight 0) | 0.393 | 0.536 | 0.171 | 0.800 | 0.800 | 0.240 |
| best single-signal rank + dual bonus 1 | 0.464 | 0.679 | 0.171 | 0.850 | 0.900 | 0.230 |
| best single-signal rank + dual bonus 2 | 0.464 | 0.571 | 0.157 | 0.850 | 0.900 | 0.230 |
| **best single-signal rank (adopted)** | **0.464** | **0.679** | **0.171** | **0.850** | **0.900** | **0.230** |

`RETRIEVAL_FUSION=rank` orders by the best rank either signal gave a chunk and uses the
fused score as tie-break; `rrf` reproduces the previous behaviour exactly and is kept for
rollback. `RETRIEVAL_VECTOR_WEIGHT` / `RETRIEVAL_KEYWORD_WEIGHT` exist but stay at 1.0:
weighting alone helped less than the ordering change. The dual-signal bonus was tried and
discarded — it bought no recall and cost precision.

Acceptance, case by case:

- Rika keyword cases unchanged (`full-text-column` 0.50/0.50, `search-endpoint` 0.50/0.50).
- Mai multi-document cases: `mai-memory-to-graph` 0.00/0.50 → **1.00/1.00**,
  `mai-troubleshooting` 0.00/1.00 → **1.00/1.00**, `mai-overview` 0.50/0.50 → **0.50/1.00**;
  `mai-voice-events` and `mai-incomplete-capabilities` unchanged at 0.50/0.50.
- Rika gains: `pdf-pages` 0.00/0.00 → 0.00/1.00, `symbol-chunking` 0.50/0.50 → 0.50/1.00,
  `ingestion-order` 0.50/0.50 → 0.50/1.00, `project-isolation` 0.00/0.00 → 0.00/0.50.
- **One regression:** `upload-queue` 1.00/1.00 → 0.50/0.50. It is the only case that loses a
  hit, and it loses a dual-signal chunk to a keyword-only one. Net across both corpora:
  r@5 0.563 → 0.625, r@10 0.646 → 0.771.

Latency, paired A/B on the same machine (median of 28 Rika / 24 Mai queries, two runs per
side): `rrf` 227/202 ms and 195/166 ms, `rank` 208/207 ms and 157/178 ms, pre-change
baseline 189/159 ms. The spread between repeated runs of the *same* build is larger than
the difference between strategies, so the change costs nothing measurable — the ordering is
an in-memory sort of at most 80 candidates.

Still open after G2: `pdf-pages` and `project-isolation` score 0 at r@5, and the two Mai
pairs are stuck at 0.50 — all of them need two documents, which is G3's coverage problem,
not a fusion-weight one. A reranker or a floor should be judged only after G3.

### 4.6 G3: the bounded coverage pass

**Built** (`app/retrieval/coverage.py`, wired through `retrieval_service`,
`POST /projects/{id}/search` with `"coverage": true`, and the chat path):

- split the question into topics on clause separators (`and`, `or`, `with`, `;`, `?`,
  `,`); a single-clause question has one topic and returns no requirements, so it never
  spends a second query;
- a topic counts as covered only when **one chunk** carries most of its terms — counting
  terms across the whole result set was the first attempt and it hid every gap, because
  "event system" appears somewhere in almost any top-10;
- a second rule then treats a two-part question whose topics all live in one document as
  still uncovered: one source cannot answer a two-part question;
- every topic after the first gets a query of its own, bounded by `CHAT_COVERAGE_MAX_ROUNDS`
  (2), `CHAT_COVERAGE_MAX_FOLLOWUPS` (2), `CHAT_COVERAGE_MAX_CHUNKS` (14),
  `CHAT_COVERAGE_MAX_DOCUMENTS` (6) and `CHAT_COVERAGE_DEADLINE_MS` (2000);
- follow-up hits are deduplicated by chunk id *and* content hash, and the merged list is
  re-ordered so chunks that carry more of the question's topics come first — appended hits
  sat at ranks 11+ where neither the model nor a top-k metric could see them;
- a failed follow-up returns the single-pass result (the request never fails), and the
  trace (`rounds`, `gaps`, `followups`, `added_chunks`, `elapsed_ms`, `stopped`, `error`)
  goes into the API response and the chat log line.

The legacy single-pass path is unchanged and remains the default:
`CHAT_COVERAGE_ENABLED=false`.

**Measured** (`--coverage` on both corpora, full suite green):

| | Rika r@5 | Rika r@10 | Rika prec | Mai r@5 | Mai r@10 | Mai prec |
|---|---|---|---|---|---|---|
| single pass | 0.464 | 0.679 | 0.171 | 0.850 | 0.900 | 0.230 |
| coverage pass | 0.464 | 0.679 | 0.179 | 0.800 | 0.900 | 0.240 |

Follow-ups fired on 5 of 14 Rika cases (`hybrid-fusion`, `full-text-column`,
`query-vector-width`, `archive-safety`, `duplicate-uploads`) and 3 of 12 Mai cases
(`mai-overview`, `mai-voice-events`, `mai-incomplete-capabilities`). The one movement is
negative: `mai-voice-events` drops from 0.50 to 0.00 at r@5, because promoting the
follow-up chunk (`Event System` evidence) pushes the `Voice Pipeline` chunk out of the top
five. Recall@10 does not move on either corpus.

Latency (same queries, two runs): single pass 202/208 ms and 172/170 ms median; coverage
202/194 ms median but p90 347/290 ms versus 233/211 ms, max 495 ms — a follow-up query
costs a second retrieval, and the case that pays it does not improve.

**Verdict: built, tested, not adopted.** The flag ships off, and the measurements above
are the reason. The remaining failures are not compound questions at all —
`pdf-pages` ("How are PDF page numbers preserved for citations?") and `project-isolation`
("How are document queries kept inside one project?") have one clause each, so coverage
correctly issues no follow-up; and `mai-voice-events` fails because the *specific*
`Event System` document is missing, which topic tokens cannot detect (the phrase occurs in
half the vault). Fixing these needs document-level identity — titles, aliases, references
(G4) — or a cross-encoder reranker, not another query.

Acceptance, mapped: a first pass that misses a required topic triggers a follow-up
(`test_followup_runs_for_the_uncovered_topic`); duplicate evidence never grows the
context twice (`test_duplicate_evidence_is_not_added_twice`); every budget is enforced by
tests (chunks, follow-ups, documents, deadline); a follow-up failure degrades to the
single-pass answer (`test_followup_failure_falls_back_to_the_single_pass`); the legacy
single-pass path stays selectable and covered (endpoint test with `coverage` absent).

### 4.7 G4: deterministic document reference resolution

**Built** — pure rules in `app/retrieval/references.py`, project-scoped service in
`app/services/reference_service.py`, and `POST /api/v1/projects/{id}/references/resolve`
(`reference`, `max_hops` 1–3). Resolution is attempted in a fixed order:

1. document id (a UUID),
2. exact path,
3. exact filename,
4. normalised title or alias (separators folded, extension dropped, leading article
   dropped — so `chat service` resolves `chat_service.py` and `Voice Pipeline Reference`
   resolves the title of `Voice Pipeline.md`),
5. path suffix (`services/retrieval_service.py` names a tail of the stored path),
6. heading inside an already-resolved document, spelled `path#Heading`,
7. nothing else: no semantic guess, so an unmatched reference is `unresolved`.

Ambiguity is a first-class result: duplicate filenames return their candidates and no
document. Explicit Markdown links can be followed (`max_hops`), with a hop ceiling and
cycle detection that reports the edge that closes the loop. Each link is resolved once
against the whole project and only followed when the state is `resolved`; a link that
matches several documents is reported as an `ambiguous` hop and the chain stops there,
because picking whichever document happened to come first would walk into the wrong
file. Links that resolve to nothing are skipped. Every query is scoped to the
project in the path; an unknown project is a 404 and another project's document is never
resolvable.

Two real bugs were caught by the tests:

- path and filename keys shared one dictionary, so a filename match was reported as a
  path match and two documents named `README.md` collapsed into one resolution. Keys are
  now `(key, rule)` pairs, so the same string can legitimately belong to several rules.
- leading-article stripping was applied to paths, so `a/README.md` normalised to
  `readme`. Articles are now stripped only from titles and references.

**Reference cases** were added to both curated files (`"kind": "reference"`), covering
filename, exact path, path suffix, alias, title, heading, ambiguity and unresolvable
references. The runner resolves them through the endpoint and reports
them separately, so recall is untouched:

| Corpus | Cases | Correct | Accuracy |
|---|---|---|---|
| Rika repository | 7 | 7 | **1.000** |
| Mai vault | 6 | 6 | **1.000** |

State coverage actually exercised: resolved by `filename`, `path`, `path_suffix`, `title`
and `heading`; `ambiguous` for `page.tsx` (several frontend pages) and `README` (seven
vault READMEs); `unresolved` for a plausible-sounding document that does not exist.
Retrieval numbers are unchanged (`0.464/0.679` Rika, `0.850/0.900` Mai) because reference
cases are excluded from the recall aggregate by construction.

Resolution cost, 21 samples: median 14 ms, p90 15 ms, max 51 ms — it reads document
metadata and first chunks, never calls the embedding or chat model. The gate works:
`--min-reference-accuracy 1.5` exits 1, `0.99` exits 0.

Known limits, deliberately: titles come from each document's first chunk heading rather
than a stored column (no migration), heading resolution needs the `path#Heading` form
rather than being inferred from prose, link-following only reads relative Markdown links
in the first 40 chunks of a document (and stops at the first ambiguous one rather than
searching for a later unambiguous link), and the semantic last resort is absent until a
measurement asks for it. Chat does not consume the resolver yet — that wiring, plus
feeding resolved documents into retrieval, is the next step.

---

# 5. What needs to be built

Each gap below is confirmed in code or measurement, with its consequence stated.

## G1 — Context selection discards usable evidence

`rag/prompts.py:build_context` keeps retrieval order and stops at the first source that
does not fit the remaining budget (`break`). A large low-ranked chunk therefore prevents
a smaller, more relevant chunk from being considered. This is documented behaviour, not
an accident, and it directly contradicts Phase 1.8 of the original proposal.

**Consequence:** answers silently miss evidence that was retrieved and paid for.

**Build:** skip-too-large selection — evaluate every retrieved chunk, include the ones
that fit, keep retrieval order in the rendered context, and cap the number of skipped
chunks so a pathological result cannot walk the whole list. Record which chunks were
dropped and why in the prepared-chat diagnostics.

**Acceptance:** a unit test where chunk 2 exceeds the budget and chunk 4 fits must include
chunk 4; a test that the rendered order is still descending relevance; `retrieved_chunks`
in the response reports included sources, and a new `skipped_chunks` diagnostic reports
the rest.

## G2 — No score floor, no deduplication beyond chunk id

`candidate_limit` is `min(max(limit*4, 20), 200)` — 32 for the chat path. Fusion admits
whatever the signals return; nothing rejects a weak match, and overlapping text is only
deduplicated by chunk identity, not content.

**Build:** configurable minimum fused score (off by default until measured), content-hash
deduplication across chunks of the same document, and per-stage timings
(retrieval / prompt / generation) in the chat log line so latency becomes attributable.

**Acceptance:** dedupe test with two chunks sharing content; score floor is configurable
and its default is justified by the evaluation run, not guessed; a chat request logs
stage durations without logging document text.

**Status: done (section 4.5).** Timings shipped, content dedupe shipped, floor shipped but
measured-off (`0.0`), and the fusion measurement replaced RRF ordering with rank-first
ordering — which was the actual limiting defect.

## G3 — Retrieval is single-pass with no coverage analysis

Chat issues exactly one retrieval call. Eight chunks out of 937 is 0.85% of the project;
nothing checks whether the question's parts are covered.

**Consequence:** compound and reference-dependent questions are answered from whatever
the first pass happened to return.

**Build (behind a flag):** a bounded orchestrator around the existing
`search_project` — initial pass, coverage check against explicit question requirements,
at most one or two targeted follow-up passes for identified gaps, aggregate budgets for
rounds, chunks, documents and elapsed time, and a trace of what was attempted. It must
reuse the current retrieval service rather than reimplement it.

**Acceptance:** a question whose first pass misses one required topic triggers a
follow-up; duplicate evidence never grows the context twice; budgets are enforced with a
test; a follow-up failure degrades to the single-pass answer instead of failing the
request; the legacy single-pass path remains selectable and tested.

**Status: built and measured, flag off (section 4.6).** All acceptance tests exist, but the
pass is net-neutral on Rika and one case worse on Mai, so `CHAT_COVERAGE_ENABLED` stays
`false`. The failures it was meant to fix are single-topic questions about a specific
document, which is G4's problem, not a second query's.

## G4 — No references, no document titles

Documents store `original_path`, `filename`, `file_type`, hash and size only. There is no
title, alias or reference table, and no resolver. Heading metadata exists on chunks but is
not addressable as a document structure.

**Consequence:** "the setup guide", "see the architecture note", or a relative link cannot
be followed deterministically.

**Build:** deterministic resolution in this order — document id, exact path, exact
filename, normalized title or alias, heading within a known document, then semantic
candidate search as last resort. Every attempt yields `resolved`, `unresolved` or
`ambiguous`; no automatic URL fetching; hops and target documents are bounded; cycles are
detected. Titles can be derived from the first Markdown heading or the filename, stored on
the document row or in metadata — **decide after G1/G2 measurements**, not before.

**Acceptance:** resolution tests for path, filename, heading and ambiguity; an ambiguous
reference is never silently treated as certain; a cyclic chain terminates; a reference
cannot resolve outside the active project.

**Status: done (section 4.7).** 13 reference cases across both corpora resolve at 1.000
accuracy, with ambiguity and unresolvable references reported rather than guessed.

## G5 — No query understanding

The retrieval query is the raw question plus the last two user turns (≤4000 chars). There
is no intent classification or decomposition.

**Build — only after G3 shows it is the limiting factor:** lightweight intent detection
(lookup, summary, comparison, explanation, troubleshooting, synthesis, counting),
explicit constraint extraction (paths, versions, dates, filenames), and decomposition of
compound questions into focused subqueries that retain the original question as the
controlling request. Simple questions must stay simple, and a deterministic fallback must
exist when the model is unavailable.

**Acceptance:** a simple factual question produces exactly one retrieval query; a compound
question produces non-redundant subqueries bounded by configuration; every subquery keeps
project scope.

## G6 — No evidence or claim model, no repair

The pipeline has a source list, not an evidence model. Nothing tracks which part of the
question each passage supports, nothing separates direct facts from inference at the data
level, contradictions are only handled by a prompt rule, and there is no claim-support
check. Citation validation confirms that a marker maps to a shown source, not that the
sentence it annotates is supported by it.

**Build:** a compact evidence representation (chunk id, source location, supporting
subquestion, direct/inferred marker), grouping by document and topic, contradiction
detection that distinguishes genuine conflicts from date/version differences, and a
validation step that flags uncited factual sentences. Permit one bounded repair attempt,
then return a qualified answer that states what remains unsupported.

**Acceptance:** a contradictory-source fixture surfaces both claims with citations; an
invented claim without support is flagged rather than presented as fact; the qualified
answer path is tested; no additional model calls occur when validation already passes.

## G7 — The evaluation set cannot yet measure the plan

Fourteen curated cases over one partial index, one domain. The `--min-recall` gate exists
but has nothing meaningful to gate.

**Build:** index the whole repository and record recall@5/@10; add a second, non-code
dataset (the Mai vault) with questions covering overview, cross-file synthesis, exact
filename lookup, and missing-information cases; log per-request stage timings and model
calls; publish old-versus-new comparisons only where both were measured on the same
corpus.

**Acceptance:** every claimed improvement cites a before/after number on an identified
corpus; the gate fails a deliberate regression; project isolation, citation correctness
and streaming are covered by the same suite.

## G8 — No rollout control or pipeline documentation

There is no feature flag separating a new pipeline from the current one, and the retrieval
architecture is documented only in code comments and the README's user-facing sections.

**Build:** a configuration switch with the current path as the default, structured
retrieval-stage logs, a rollback procedure, and an architecture note describing the
request lifecycle, budgets, isolation rules and failure behaviour.

**Acceptance:** disabling the flag restores current behaviour exactly; rollback is
exercised once; the document matches the code paths by name.

---

### 4.8 Rank diagnostics and symbol boosting

**Diagnostic (item 1).** `run_retrieval_eval.py --diagnose-depth 50` fetches a deeper
result list per case (metrics still come from the normal request, so recall is unchanged)
and records the best rank of every expected item, with `0` meaning "not in the 50
returned". This is the measurement that separates ranking from candidate generation.

| Corpus | Expected items | In top 5 | In top 10 | Ranked 11–50 | Never retrieved |
|---|---|---|---|---|---|
| Rika | 26 | 12 | 17 | 5 | 4 |
| Mai | 14 | 11 | 12 | 1 | 1 |

What it says, case by case: most Rika misses are **ranking** failures — `uploads.py` 20,
`hybrid.py` 20, `filters.py` 21, the 0002 migration 30, `pipeline.py` 6 — while four are
**candidate-generation** failures (`document_service.py`, `formats.py`, `router.py`,
`keyword_search.py` at 0). Mai's remaining two-document failures split the same way:
`10-Status & Debt.md` sits at 21 (ranking), `Event System.md` is never retrieved at all.
So both a reranker and better candidate generation are justified; neither alone explains
the whole gap.

**Symbol boosting (item 2).** `app/retrieval/symbol_boost.py` matches a question against
the project's own symbol vocabulary: identifiers written literally (`search_vector`,
`_parse_pdf`) always count, and a symbol is also mentioned when the query covers enough of
its word parts, weighted by how common each part is in the project. The weighting is what
stops `project` from mentioning every symbol that contains it, while `PDF` alone is enough
to mention `_parse_pdf`. Mentioned-symbol chunks are then promoted, with two limits found
by measurement: the strongest fused hits are pinned, and only a couple of chunks are
promoted so a common symbol cannot flood the list.

| Rika variant | recall@5 | recall@10 | precision | top-5 items (of 26) |
|---|---|---|---|---|
| off | 0.464 | 0.679 | 0.171 | 12 |
| whole-list boost | 0.500 | 0.643 | 0.143 | 10 |
| pin 3 | 0.571 | 0.643 | 0.143 | 14 |
| pin 5 | 0.464 | 0.643 | 0.150 | 12 |
| **pin 3 + cap 2 (adopted)** | **0.571** | **0.643** | **0.164** | **14** |

Mai is unchanged in every variant (`0.850 / 0.900 / 0.230`) — it has almost no code
symbols, which is the expected shape and a useful control.

Moves under the adopted setting: `uploads.py` 20 → 4, `parsers.py` 10 → 5, `pipeline.py`
6 → 8, `10-Status & Debt.md` untouched at 21. Cost: `archive-safety`'s README moves 10 →
12 and one other item leaves the top ten, which is the whole −0.036 at recall@10. The
trade is accepted because the chat path uses eight chunks: expected items inside the top
ten went 29 → 30, with the gains concentrated in the window that is actually read.

The extra bounded `DISTINCT symbol_name` query costs roughly 10–20 ms: 216/217 ms median
on Rika and 190/175 ms on Mai, against 202/208 and 172/170 before the change.

Settings: `RETRIEVAL_SYMBOL_BOOST` (default true). `PINNED_TOP = 3` and
`MAX_PROMOTED = 2` are constants in the module, each with the measurement that set it.

What this does **not** fix: the four items absent at depth 50 (section 4.9 measures where
they actually rank), and anything beyond rank 50.

### 4.9 Why four expected files were never retrieved

Depth 50 is a *window*, not the candidate pool: a request for 50 results fuses four times
that many candidates. To tell the two apart, `.tools/deep-candidates.py` ranks both signals
over the whole corpus (1930 chunks) and reports where each expected item really sits.

| Case | Expected item | Vector | Keyword | Fused | In the 200-candidate pool |
|---|---|---|---|---|---|
| `project-isolation` | `document_service.py` (`list_project_documents`) | 57 | 43 | 80 | yes, below the cut |
| `search-endpoint` | `api/v1/router.py` | 589 | 54 | 94 | yes, below the cut |
| `full-text-column` | `keyword_search.py` (`keyword_search`) | 18 | 216 | — | no: keyword mode, and 216 > 200 |
| `supported-formats` | `formats.py` (`format_for`) | 221 | absent | 394 | no |

So the earlier reading — "never in the candidates, so no reranker can recover them" — was
wrong for two of the four. They are in the pool and rank 80–94; only `format_for` and the
`keyword_search` symbol chunk are outside it. Four separate causes, not one:

1. **Promotion slots went to the wrong symbol.** `boost_symbol_hits` promoted the first
   matched chunks in fused order, so `_one_line` (mentioned only because the question says
   "one project") took a slot ahead of `list_project_documents`. `symbol_mentions` now
   returns an IDF-weighted strength per symbol and promotion is ordered by it. **Fixed**:
   `document_service.py` 0 → 5.
2. **Lexical mismatch the `simple` parser cannot bridge.** "formats" never matches the
   lexeme `format` in `format_for`, so that chunk has zero keyword coverage and only
   enters through the vector side, at 221. Widening every query term to its singular and
   plural was measured and rejected: it raised recall@10 (0.643 → 0.679) and precision
   (0.164 → 0.179) but cost recall@5 (0.571 → 0.429), because the tsquery then matches far
   more chunks and the coverage cut moves. Fixing it needs a document-level candidate
   layer or a reranker, not a wider OR query.
3. **File retrieved, chunk missing.** For `full-text-column` the file answers at keyword
   rank 11 but the expected symbol chunk ranks 216: a chunk-selection problem that
   neighbour expansion (item 5 of the follow-up list) addresses, not candidate generation.
4. **A one-chunk file with no symbols.** `api/v1/router.py` is a single 802-character
   chunk and no symbol, so neither the symbol channel nor chunk-level competition can
   lift it past 94. This is the document-level retrieval case (item 7).

Two changes were kept, each verified by a repeat run producing identical numbers:

| Variant | Rika recall@5 | recall@10 | precision | Never retrieved |
|---|---|---|---|---|
| fused-order promotion | 0.571 | 0.643 | 0.164 | 4 |
| **strength-ordered promotion** | **0.536** | **0.607** | **0.164** | **3** |
| strength-ordered, 3 slots | 0.571 | 0.643 | 0.157 | 3 |
| strongest first, rest fused | 0.500 | 0.571 | 0.157 | 4 |

Mai is unchanged in every variant (0.850 / 0.900 / 0.230).

The trade is explicit: `document_service.py` goes 0 → 5 and `parsers.py` goes 5 → 12.
Both cases have one or two expected items, so losing the whole `pdf-pages` case costs more
macro-averaged recall than recovering half of `project-isolation` earns — that is the
−0.036. Precision is unchanged, and one fewer expected file is invisible. The variant that
kept fusion order for the weaker slots measured worst of all (0.500), because it stopped
promoting the mentioned symbol altogether.

**Candidate pool floor.** Promotion can only reach chunks that made it into the pool, and
the pool was four times the result limit: a 10-result chat request fused 40 candidates,
while the evidence above sits at fused rank 54–94. `MIN_CANDIDATES` is now 100, so a small
request searches as deeply as the evaluation does. Verified: the same question returns
`document_service.py` (`list_project_documents`) at rank 5 for `limit=10`, which it could
not reach before. Cost measured at 231–235 ms median on Rika (216 before) and 202–208 ms on
Mai (172–190 before); a floor of 200 was tried and cost about 90 ms for no extra recovery.

Nothing here adds a query or a model call; the extra cost is Python sorting and a wider
`LIMIT`.

---

### 4.10 Deterministic evidence reranker

Section 4.9 left expected evidence sitting at fused ranks 13-40 inside a pool of
100-200 candidates: present, but never in the window the caller reads. Fusion is
blind to the question's words, so this pass re-scores the pool with evidence a
reader would recognise — the named symbol, the file name, the section heading,
and how much of the question the chunk text actually contains. Term shares are
weighted by rarity *within the pool*, so matching "isolation" counts for more
than matching "the". No model, no query, and the same input always yields the
same order.

Two limits are measured, not stylistic. The fused head is untouched: letting
evidence reorder it lifted chunks the two signals disagreed about and pushed
genuinely relevant hits out of the window. Promotion is bounded, so a chunk
never sinks further than the number of chunks promoted above it — ordering the
whole tail by evidence drove `hybrid.py` from rank 20 to outside the 50 returned.

| Rika variant | recall@5 | recall@10 | precision | Never retrieved |
|---|---|---|---|---|
| no rerank | 0.536 | 0.607 | 0.164 | 3 |
| evidence over the whole list | 0.429 | 0.679 | 0.143 | 4 |
| evidence over the tail, sorted | 0.536 | 0.750 | 0.157 | 4 |
| **tail promotion, 4 slots (adopted)** | **0.536** | **0.714** | **0.164** | **3** |
| tail promotion, 6 slots | 0.536 | 0.714 | 0.150 | 3 |
| rerank only, symbol boost off | 0.464 | 0.714 | 0.171 | 3 |

Mai: recall unchanged (0.850 / 0.900), precision 0.230 → 0.380, and the last
never-retrieved file in the vault (`Event System.md`) now surfaces.

Per case, the wins are the ones the diagnostic predicted: `parsers.py` 12 → 6,
`upload_service.py` 14 → 6, `document.py` 12 → 10, `document_service.py` 5 → 2.
The cost is bounded demotion, for example `uploads.py` 5 → 7 and `pipeline.py`
8 → 12; sorting the tail instead of promoting is what turns those into losses.

Cost: about 20-25 ms of tokenising and scoring over 200 chunks — 258 ms median
on Rika (231 before) and 232 ms on Mai (205 before). Setting:
`RETRIEVAL_RERANK` (default true); `RESERVED_HEAD = 5` and `MAX_PROMOTED = 4`
are constants with the measurement that set them.

What it does not fix: `router.py` and `format_for` are still never retrieved.
Neither has a symbol, and the words in the question do not appear in them, so no
amount of evidence reordering can see them. That remains a document-level
candidate problem (item 7).

### 4.11 Harness gates, snapshots and corpus inventory

Every earlier decision in this document depended on reading per-case ranks by hand; the
aggregate hid both `upload-queue` 1.00 -> 0.50 and `parsers.py` 5 -> 12. Three additions
make the corpus and the case-level result part of the run:

- **Snapshots.** `--snapshot PATH` writes this run's per-case metrics and the best rank of
  every expected item, then compares the next run against that file. `--fail-on-regression`
  exits 1 on any case that got worse — a dropped metric, a lost item (rank -> 0) or a rank
  that slipped — and on a changed corpus. `--update-snapshot` overwrites the baseline
  deliberately. Verified by editing a baseline to be better than reality: the run reported
  `pdf-pages: recall@5 1.000 -> 0.000` and `project-isolation: document_service.py rank 2 ->
  5`, then failed.
- **A precision gate.** `--min-precision` sits beside `--min-recall` and
  `--min-reference-accuracy`; precision is what a recall gain is allowed to spend, so a
  change that floods the context now trips a gate instead of passing on recall alone.
- **Corpus inventory.** `GET /projects/{id}/corpus` reports document and chunk counts plus
  a SHA-256 over the sorted indexed paths (capped at 5000 paths, hash over all). Every
  report records it, and a snapshot comparison flags `corpus_changed` when the index moved
  underneath the numbers.

The harness also compares the index with the working tree (`--repo-root`, advisory only):
on this repository it reports 0 indexed paths missing from disk and 194 repository files
not indexed — the tests, the evaluation harness and the modules added since the upload. That
is the drift the freshness check exists to surface; ingestion deliberately skips files, so
it warns rather than fails.

### 4.12 Answer-level baseline

Retrieval numbers say the right chunk came back. `evaluation/run_answer_eval.py` asks the
question through `/chat` and checks the answer: expected documents among the citations,
key facts present after normalising case and separators, and the API's `grounded` flag.
12 cases, roughly 25 s each, about five minutes for a run.

| Metric | Value |
|---|---|
| fact coverage | **0.875** |
| citation recall | **0.361** |
| citation precision | **0.322** |
| grounded rate | 1.000 |

The answers are substantially right: 10 of 12 state every key fact, and every answer is
grounded. The citations are not. Four cases cite nothing expected, and the pattern is
consistent — the model cites what it read, and what it read was often not the source:
`vector-index` cited the project plan, `duplicate-uploads` a test and the plan,
`pdf-pages` two test files and `rag/citations.py`, `conversation-history` the frontend
types and prompt module.

That changes the reading of retrieval precision 0.164. It is not cosmetic noise: the junk
chunks are being cited, so precision is costing citation accuracy directly. It also does not
yet prove that diversification or a budget change fixes it — the honest next measurement is
whether ranking source files above tests and plan documents, or a citation preference rule,
lifts citation recall without costing fact coverage.

# 6. Build order

Ordered by dependency and by how much uncertainty each step removes.

| # | Step | Why now | Size |
|---|---|---|---|
| 1 | **G7 measurement fix**: whole-repository index + second dataset — **done** (§4, §4.4); stage timings and model-call logging remain, and belong with G2 | Every later judgement needs a real baseline; currently unmeasurable | Small |
| 2 | **G1 + G2**: skip-too-large selection, dedupe, score floor, stage timings | Confirmed defect, no new infrastructure, immediately measurable | Small |
| 3 | **G4 deterministic resolution**: path, filename, heading, ambiguity states — **done** (§4.7) | Metadata already exists; unlocks reference questions | Medium |
| 4 | **G3 orchestrator**: bounded follow-up passes behind a flag — **built, measured, flag off** (§4.6) | Needs G1/G2 and G4; the measurement says its failures are G4's, not its own | Medium |
| 5 | **G5 query analysis** | Only useful once follow-ups exist to consume subqueries | Medium |
| 6 | **G6 evidence/claim model + repair** | Requires the earlier stages to supply coverage information | Large |
| 7 | **G8 rollout + documentation** | Wraps each stage as it lands; final gate before release consideration | Small |

Steps 1–2 are safe to do first and are prerequisites for trusting anything after them.

---

# 7. Invariants that must not regress

Any change is rejected if it breaks one of these, regardless of quality gains:

- Project scope on every query, including reference targets and follow-up passes.
- Retrieved content treated as data; no document text can change rules or permissions.
- Citations only for sources included in the current request; invented markers removed.
- `[I#]` items keep their confirmed/possible distinction.
- Streaming still starts promptly; preparation errors still surface before the stream opens.
- Existing chat, history, conversation persistence and API response shapes stay compatible.
- A single-pass answer remains available as fallback.
- Uploaded code is never executed.

---

# 8. Budgets and hardware

Measured cost of one answer today: ~31 s end to end, 8 chunks, 768 output tokens,
120 s client timeout, one model slot per process.

Implications to honour in every phase:

1. Default to one follow-up pass, not many; make the second opt-in until measured.
2. Prefer deterministic matching (metadata, paths, headings) over extra model calls.
3. Keep evidence compact: character budgets are the current proxy because the service
   carries no tokenizer; do not raise them to hide selection problems.
4. Emit stage timings before adding stages, so latency regressions are attributable.
5. A new stage that cannot demonstrate better answers within the existing latency budget
   is not adopted.

---

# 9. Explicitly deferred (unchanged from the original proposal)

Decide only after steps 1–4 produce numbers:

- Persistent document-reference tables versus on-demand resolution.
- A graph or knowledge-graph index.
- Changing the embedding model, chunk size or chunking strategy.
- Adding a reranker.
- Separate models for query analysis, synthesis or validation.
- External URL fetching.
- Expanding the context window or the generation model.
- Project-specific extraction plugins.

Each of these replaces measurement with assumption if adopted early; the audit found no
evidence that any is currently the bottleneck.

---

# 10. Definition of done

Release consideration requires all of:

- One pipeline answers across at least two unrelated corpora with measured results.
- Compound and reference-dependent questions trigger bounded, useful follow-up retrieval.
- References resolve deterministically where possible, and ambiguity is reported.
- Evidence is traceable to sources, and contradictions are surfaced rather than merged.
- Citations map to evidence retrieved for that request, and unsupported claims are
  qualified or removed.
- Project isolation holds across every new stage, including reference targets.
- Round, chunk, document, time and model-call budgets are enforced and tested.
- Latency stays within the measured local budget, or the regression is justified by a
  measured quality gain.
- Legacy mode and rollback are tested.
- Architecture, configuration, evaluation results and limitations are documented.

---

# 11. Next action

Build-order steps 1–4 are done and measured (sections 4.5–4.8), and the rank diagnostic
plus symbol boosting are in (section 4.8). What the numbers say is left to do:

1. **Citation targeting** is the measured first priority. Facts are at 0.875 but citation
   recall is 0.361: the answer cites the plan, tests and frontend types because those
   restate the fact, not because the source was missing (section 4.12). Candidate levers,
   each measurable with `run_answer_eval.py`: rank source files above tests and plan
   documents for the same fact, and make the prompt prefer the definition site over a
   restatement. Guard with both `fact_coverage` and `citation_recall`.
2. **The three items still never retrieved** (section 4.9): a document-level candidate
   layer over titles, headings and filenames is the fix for `api/v1/router.py` (one chunk,
   no symbol, fused 94) and `format_for` in `formats.py` (221 on the vector side, invisible
   to keyword because `simple` cannot bridge "formats" and "format"); neighbour expansion
   inside a retrieved file is the fix for the `keyword_search` symbol chunk (file at
   keyword rank 11, chunk at 216).
3. **Wire the resolver into chat** (G4 is built, measured and unused): resolve explicit
   document references before the retrieval pass and attach the resolved document as a
   boosted candidate, not a hard filter.

The coverage pass (G3) stays documented as measured-off, not adopted.

**Scope reminder:** this document authorizes nothing on its own. Implementation begins
only with explicit approval, one step at a time, on `main`, without rewriting user work.
