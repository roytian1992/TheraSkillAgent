# Knowledge, indexes and retrieval

[中文说明](knowledge_and_indexes.zh.md)

## Bilingual supervision retrieval

[Install and select the matching resources](resource_installation.en.md). The workbench, teaching feedback and support use the selected index. Each of 362 candidate Chinese principles has an English search description, paired tags and scenario keys. Of 166 steps in 62 candidate Skills, 82 steps across 60 Skills have explicit links.

- Ask a question in either language. BGE-M3 views of the principle, English description and scenarios combine with BM25 and tag signals. Results are grouped by principle.
- Enter 同伴压力, `peer pressure` or `pressure to fit in` in the tag field. The resolved term appears in both languages. Narrow the search by topic and Skill, or click a tag to search again.
- Expand the match details for search views, score contributions and linked steps. Only the principle is citable. A link never grants permission to advance a Skill.
- `tag`, `tags` and `tags_all` accept both languages and registered aliases. `tags_zh` and `tags_en` require the canonical form in that language. Values in a field form a union except for `tags_all`. Different fields intersect. `skill_step` is one-based.
- A lexical index supports diagnostics. Full support grounding requires a hybrid BGE-M3 index. The editor can update the Chinese title and body. Revisit the English description, tags and steps if the meaning changes.

```bash
theraskill-agent index search --runtime --index tsa-supervision-bge-m3 --query "I can try it but doubt it will help" --filters '{"tags_all":["willingness","试行"],"skill_step":"assent-outcome.1"}'
```

### Optional local reranking and strict mode

The separate CPU reranker requires torch, transformers and local single-logit M3 weights. It scores pairs of queries and candidate principles without calling a generative model.

This version checks `model.safetensors` against SHA-256 `d9e3e081faff1eefb84019509b2f5558fd74c1a05a2c7db22f74174fcedb5286`. The service also needs FastAPI and Uvicorn.

```bash
python scripts/TheraSkill/serve_m3_reranker.py --model-dir /path/to/bge-m3-reranker --port 18194
```

Export `THERASKILL_SUPERVISION_RERANK_PORT=18194` in the application terminal to rerank up to ten results. Unset it for fast search. Exact labels, scenario keys and titles skip reranking. Optional `THERASKILL_SUPERVISION_CONTEXT=1` reduces irrelevant matches but can miss valid questions. It is off by default. Record both options alongside the index version.


### Browse by metadata

In **Find knowledge**, leave the question empty and enter a tag or choose a topic, Skill or step. Click **Browse records**. The active or selected bilingual version returns the intersection of the filters in pages of up to 20, with a total count. This route makes no embedding requests and reports no similarity scores. English tags lead to the original Chinese principles.

Add a question to search within the filtered set. With insufficient matches, keep the filters and clear the question to browse. For an empty intersection, remove the step or topic, then add criteria one at a time. Expand a result to inspect its passage, linked skills and match explanation.

## Build and activate

Use released knowledge JSONL or the generic format in `schemas/knowledge.schema.json`.
Generic records need a stable `id` and a title or text. Retrieval requires an
approved/released record with explicit `retrieval_policy` eligibility. Building
an index does not approve candidates. Custom field paths can be supplied through
`--mapping mapping.json`; mappings do not execute code.

```bash
theraskill-agent index plan --knowledge examples/knowledge/demo.jsonl
theraskill-agent index build --knowledge examples/knowledge/demo.jsonl --id demo-v2 --mode hybrid
theraskill-agent index verify --index demo-v2
theraskill-agent index search --index demo-v2 --query uncertainty
theraskill-agent knowledge activate --index demo-v2
```

The included bilingual demo contains six self-authored synthetic records. New indexes default to hybrid retrieval with BGE-M3 and
live in `data/theraskill/indexes/<id>/`. They include the main FTS, a compact
English FTS partition, metadata, compact-label SQLite files and vectors. The
English partition keeps language-scoped queries away from the full
mixed-language corpus; older indexes can still run without it, with higher
latency. Explicit `--mode lexical` builds a sparse-only index for diagnostics or
compatibility.

Hybrid indexes use the bundled NumPy and FAISS dependencies. The embedding model, URL
and key come from the independent `embedding` block in
`configs/theraskill/providers.yaml`, which only accepts `bge-m3`. Model weights are not
bundled. Planning estimates requests without making them; building calls the
embedding service. Model identity and dimensions must match at query time.

## Query understanding and feature routes

Local retrieval reserves one matching item from the skill's primary knowledge
family. If response examples fill the global candidate pool, it recalls that
family with the same query and hard filters before ranking the remaining items
by relevance. It never inserts arbitrary records from a family with no text
match. The result marks this choice with
`selection_reason: skill_primary_evidence`.

Retrieval starts with a shared local layer that normalizes Unicode and transcript
punctuation, detects Chinese/English/mixed text, identifies task and risk cues,
and creates bounded lexical variants. It expands only concepts actually present
in the question, including bilingual equivalents for empathy, anxiety, cognitive
reframing, REBT and risk-related language. This finite concept vocabulary is a
deterministic baseline; the advanced LLM planner adds contextual rewrites.
The planner receives the actual index metadata inventory, so a provider can
select valid knowledge types and evidence tiers. Invalid JSON or metadata gets
up to two real-model validation attempts by default (CLI
`--validation-attempts`, bounded to 1–3). Attempt status and inventory/prompt
hashes are recorded. If planning still fails, the runtime reports its existing
policy-aware lexical fallback. Invalid plans are not treated as successful plans.

New lexical builds collect these values during ingestion and include a portable
`metadata_inventory.json`. Reused lexical indexes copy this sidecar. Older
indexes prepare a versioned runtime `planner_inventory.json` with one streaming
pass; later processes reuse it without changing the published index. Invalid
caches are regenerated. Cached metadata does not replace real LLM planning.

Independent advanced channels run in a bounded thread pool, with local lexical
recall overlapping LLM planning. Candidate scope IDs are materialized once per
request, and small scopes are cached by the index fingerprint and complete filter.
Explicit English scopes share the existing English partition across lexical,
label and required-family channels. Query language alone does not impose a filter.
Required-family backfill balances missing families so abundant QA examples cannot
crowd method rubrics out of the candidate limit. Explicit filters and skill
boundaries remain enforced; this quality fix can change result ranking.

The optional retrieval extra uses `faiss-cpu>=1.13.2` for read-only Flat index
mapping and `IDSelectorArray` for direct scoped vector selection. Compact ID/row
maps reduce metadata overhead. An unfiltered global exact search may still read
large vector ranges. Bundles expose `timings`, planner cache sources and model
timing; support/expert provenance and knowledge-search diagnostics preserve them
with budget warnings. Parallel stage times overlap and cannot be summed into
total latency.

An explicitly selected skill owns the route. Without one, understanding returns
a suggested skill for inspection. Keyword matches do not silently replace an
explicit workflow. Risk cues are retrieval signals, not clinical risk decisions.
Queries containing only punctuation return `needs_clarification` and no matches.

| Workflow | Knowledge scope |
| --- | --- |
| Emotional support | Response style, therapy process, psychoeducation |
| Risk triage | Clinical risk assessment and risk-related support knowledge |
| Cognitive reframing | Method rubrics, psychoeducation, response style, risk boundaries |
| REBT belief work | Method rubrics, therapy process, psychoeducation, response style |
| Scenario generation | Synthetic construction methods, process, rubrics, response style |
| Response review | Process, rubrics, construction review, style, psychoeducation |

One policy registry drives local and advanced retrieval. Routes constrain allowed
families and exclude accounting-only records; construction methods enter generation
or review workflows. Explicit metadata filters apply before candidate recall and
remain in force during LLM scope relaxation, family backfill and final fusion.
FAISS selectors apply metadata constraints before selecting nearest neighbors,
so an unrelated global top-N pool cannot crowd out matching filtered knowledge.
Values in one field use OR; different fields use AND. Supported aliases are
`family`, `language`, `dataset`, `evidence_tier`, `knowledge_type`, `route` and `risk`.
Unknown filters or missing index columns produce an explicit error.

```bash
# Inspect understanding without an index or model service.
theraskill-agent index understand \
  --query 'Help with cognitive reframing' --skill cognitive-reframing-support

theraskill-agent index search --index demo-v2 \
  --query '核对原文证据' --skill therapy-response-reviewer \
  --filters '{"language":"zh"}'
```

New builds add a Chinese 2/3-character token FTS index inside the main SQLite file
and an English partition beside it. Historical indexes use a substring fallback
that may be slower. Rebuild under a new ID to enable indexed Chinese recall, the
language column, and the English partition. The new projection version prevents
reuse of old build checkpoints. Detected language does not impose a hard filter,
so cross-language recall remains possible.

CLI and workbench index tests use local BM25 or BM25/vector fusion. The Agent knowledge tool
uses the advanced planner, lexical/vector/label channels,
RRF fusion, policy ranking and evidence-use annotations. Ordering may differ.
Unavailable model services fall back to policy-aware lexical retrieval with a
reported reason. Results expose understanding, mode, matches and diagnostics;
the workbench displays the selected route, concepts, language and evidence tiers.

## Resume, verify and distribute

Interrupted builds accept `--resume` with the same input, mapping and embedding
configuration. Committed embedding batches are reused; an interrupted lexical
phase is rebuilt. Completed indexes are immutable. Input/configuration changes
require a new ID. Manifests record checksums, sizes, model identity, dimensions and
coverage counts; `total` must not be confused with embedded vector count.

To add vectors or change embedding models without rebuilding the lexical files,
use `--reuse-lexical <completed-index-id>` with a new output ID. The builder
verifies the source index and requires identical knowledge hash, projection and
field mapping, then copies its lexical files. It never reuses another model's
vectors. The workbench offers the same choice for hybrid builds.

The direct `embedding` configuration also accepts `batch_size` and `workers`
(default 1, maximum 32). Requests can run concurrently, while vector batches and
the resume cursor commit in source order. Changing these throughput controls
does not change model identity. A cancelled build can have uncommitted in-flight
requests; resuming may repeat those requests, but cannot skip or duplicate IDs.
Providers supporting binary embedding responses can additionally set
`embedding.encoding_format: base64` in the provider file to reduce transfer and
JSON parsing overhead. Float responses remain supported. This changes transport
only; it does not change the embedding model, dimensions or index identity.

`embedding.max_batch_chars` optionally limits the combined text length per
request, allowing larger `batch_size` values (up to 512) without grouping too
many long records. Records remain complete; a single record longer than the
budget is sent intact. This is a grouping limit, not a token counter or text
truncation policy.

On network storage, verification can use fast local scratch space while keeping
all checks. Both `index verify` and `knowledge activate` accept
`--scratch-directory /path/to/fast-storage`. Each SQLite copy is checked against
the manifest SHA-256 before integrity and row-count checks. Copies are removed
afterwards; allow space for the largest SQLite file. Runtime indexes remain in
their installed directory.

```bash
theraskill-agent index build --knowledge /path/to/knowledge.jsonl \
  --id knowledge-hybrid-v2 --mode hybrid --reuse-lexical knowledge-lexical-v2
```

```bash
theraskill-agent knowledge pack --source examples/knowledge/demo.jsonl \
  --output /tmp/demo.tar.gz --id demo --kind knowledge --license CC0-1.0
theraskill-agent knowledge pack --source data/theraskill/indexes/demo-v2 \
  --output /tmp/demo-index.tar.gz --id demo-index --kind index
theraskill-agent knowledge install --archive /path/to/demo-index.tar.gz
theraskill-agent knowledge activate --index demo-index
theraskill-agent knowledge rollback
```

Packages include an internal inventory and install directly from their ZIP or
tarball. Add `--catalog-record` when preparing an optional hosted download
catalog; local installation does not need it. Hosted catalogs support checksums,
multipart downloads and resumption. Installation rejects undeclared
files, links and escaping paths, and does not automatically activate an index.
Knowledge and prebuilt indexes may be distributed independently. Indexes can
contain source text and require the same distribution permissions as knowledge.

The workbench provides upload (up to 32 MiB), local source paths, plans, build jobs,
cancel/resume, package installation, verification, query tests, activation and
rollback through the existing `/api/resources` service. No additional port is
needed. Large sources can be supplied by local path. The `theraskill_resources`
tool and `knowledge-index-manager` skill use the same job implementation.

Simulation assets use their own resource command: `simulation pack` and `simulation install`; a `.zip` output uses ZIP64. See [Resource installation](resource_installation.en.md) for the separate payload contract. Workbench search uses production retrieval; CLI `index search --runtime` selects that same path. Default CLI search remains a model-free index diagnostic. Required-family anchors survive final result selection, and missing families remain explicit warnings without violating source filters.

## Inspect and edit cited knowledge

Open a citation from the general knowledge index to read its entry. Text, sources, context and boundaries appear as structured sections; nested values use groups and lists. New responses retain the index identity used for retrieval, so an installed historical index can still provide the original citation after activation changes. When the original knowledge package is unavailable, the view identifies the indexed passage it can show.

The editing flow is: open evidence → **Open knowledge workspace** → edit and save a draft → rebuild → verify, evaluate and activate the candidate. The draft and cited content are displayed separately. Saving does not alter a historical response or immediately change active retrieval. Stale concurrent saves report a conflict so the changes can be compared with a fresh revision.

Rebuilds are background resource jobs whose progress survives a page reload. Failed or interrupted jobs can be retried. Each job fixes its source, edit revision and embedding identity. Lexical rebuilds need no model; hybrid rebuilds use the separately configured embedding service. An edit currently builds a complete candidate index, not just one vector. A large release can take time and issue embedding requests. Candidate verification, behavior evaluation and activation use the existing workflow.

The first visit to an entry from a large source prepares a checksum-bound lookup catalog in the background. The indexed passage remains available during preparation. Once ready, original fields are read by record offset instead of scanning the whole JSONL on every visit. Source changes invalidate that catalog.

Alongside source packages, indexes and active selections, back up:

- `data/theraskill/knowledge/edits.json` for drafts scoped to the source and index;
- `data/theraskill/knowledge/edit-snapshots` and `reindex-work` for fixed edits and materialized sources;
- `state/resource-jobs` for durable resource jobs;
- `data/theraskill/knowledge/source-catalog`, a regenerable source lookup cache.
