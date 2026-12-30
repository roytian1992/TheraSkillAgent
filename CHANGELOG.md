# Changelog

## 0.6.0rc4.dev7

- Reorganize the bilingual workbench, improve narrow-screen navigation, and keep assistant drafts separate by conversation.
- Install a fictional bilingual practice case directly from the knowledge workspace. Browse the selected index by tag, topic, Skill and step without a running encoder.
- Preserve transcripts through retries, show original speakers and turn counts for separate reviews, and link exact quotes even when the reviewer has no findings.
- Show expert job stages, reopen imported cases in the single-process app, and distinguish user edits from generated drafts in exports.
- Test chat and embedding services separately, keep endpoint defaults in sync, and configure assistant timeouts independently.
- Show the detected speaker roles, preserve original turns in exported bundles, and display normalized text separately.
- Open saved tasks at the relevant step or result, with tool calls and execution details available for inspection.
- Fit knowledge tabs on 320-pixel screens across Chromium, Firefox and WebKit. Show assessment versions, elapsed time and retry options in both languages.
- Keep each role's course tab open across refreshes, label the speakers in feedback, show full source identifiers on demand, and remove repeated practice suggestions.
- Version the training feedback prompt as `learning_judge_v3`. Require explicit observation codes at the objective and behaviour level, with targeted repair instructions and unchanged checks for verbatim evidence.
- Include bilingual illustrated guides and a checksum for the offline ZIP.

## 0.6.0rc4.dev4

- Include the four compiled web apps in wheel builds and check their entry
  assets. The Ubuntu offline bundle includes both verified supervision ZIPs
  and CPU launchers. Supply model weights and a separate model environment.
- Document the matching BGE-M3 service on port 18193, separate code and
  workspace directories, and bilingual checks for a fresh installation.
- Run software tests with isolated fixtures and retain a separate live
  BGE-M3 and optional reranking check for retrieval.
- Add a paired supervision runner that freezes one knowledge snapshot for both
  conditions, shares fixed-prompt evidence on long inputs, rejects oversized
  evidence without clipping, and preserves atomic, resumable attempt records.
- Replace lexical correction recall with development-only BGE-M3 retrieval and
  retain selected correction IDs and the frozen index digest. Remove nested
  adjudication explanations from the no-reasons ablation.
- Restore Skills by recorded parent digest and verify every rollback against its
  lock entry. Make judge checkpoints durable and safe against concurrent writers.
- Reject oversized teaching references explicitly instead of silently changing
  the text used by the judge.
- Bind judge stages to the actual retrieved evidence, model configuration, task
  and optional experiment scope. Record cache hits and per-request diagnostics.
- Reject duplicated selection assignments and unregistered retrieval sources.
  Prevent a second worker from generating an already claimed support turn.
- Use the selected supervision index for search, feedback and support. Ship
  bilingual tags, situation keys, 62 candidate Skills and an independently
  installable knowledge source and BGE-M3 index for local development.
- Add versioned bilingual retrieval tests, alias selectors, optional local
  reranking and a separate opt-in check for off-topic tasks.
- Add bilingual course starters with editable behavioural rubrics, knowledge cards,
  concrete micro-practices, hints, reflection and worked examples.
- Persist micro-practice submissions and run retrieval-grounded LLM judging one
  objective at a time, with exact source quotation checks, bounded retries,
  refresh recovery and independent instructor feedback.
- Complete generated-case-to-course handoff with live approvals, current coverage
  evidence, strict batch membership and idempotent course saving.
- Separate progress by learner, course, rubric and support conditions; retain
  safety concerns and invalidate approvals when their underlying evidence changes.
  See the [learning guide](docs/learning.en.md).

- Make patient generation recoverable by stage, pin supplied facts before review,
  review repairs again, and invalidate reviews after edits or forks. The UI shows
  background jobs, retry and explicit human review overrides with reasons.
- Plan distinct course cases before generation and review coverage using actual
  saved dossiers. Preserve completed cases and stages on batch retry.
- Validate nested extraction schemas and every quotation; review generated claims,
  repair once and re-review. Record sample acceptance or explicit skip decisions.
- Run declared review tools, quarantine unsupported findings, synthesize verified
  evidence, and add resumable transcript jobs and full-transcript session debriefs.
- Add staged expert reviews, teaching dialogue review/repair, real knowledge
  citations in response comparisons, and incremental support conversation memory.
- Diagnose Skill failures from supplied evidence before proposing targeted edits;
  keep the existing behavior comparison and installation gates. See the bilingual
  [workflow guide](docs/workflows.en.md).
- Add a native `simulated-patient-builder` skill and a bilingual patient editor
  for background, recent life events, goals, hidden concerns and disclosure levels.
- Compile authored/generated patients into Persona v2 and record actual retrieval
  grounding or its absence. Patient construction also works without an LLM.
- Save immutable case revisions, reject stale edits, copy cases, and pin existing
  conversations and review sessions to their original case bundle.
- Repair fast-mode state/memory writeback and validate reported fact IDs against
  permitted context. Persona v2 uses the current therapist move for disclosure;
  dual-model cycles complete deferred updates as well.

## 0.5.0 — 2026-10-19

- Behavioral evaluation now drives the production TaskEngine, tools, saved states
  and clarification turns. Twelve bilingual cases check all required evidence
  families and preserve actual traces; runtime changes invalidate old approvals.
- Long TXT/Markdown/SRT/VTT extraction preserves raw offsets and configurable
  overlap. Source samples span the file, and review windows cover all turns by
  default with explicit coverage and failure reports.
- Production retrieval evaluation adds 13 editable cases, concurrency and repeat
  controls, warnings, latency measurements and optional human relevance judgments.
  Required-family evidence survives final selection, selective scope statistics
  avoid broad metadata scans, and CJK exact matches survive fallback timeouts.
- The UI adds readiness checks, live connection tests, resource/report selectors,
  visual schema/case editors, skill ZIP preflight and resource ZIP installation.
- Skills declare runtime tools/dependencies. Missing requirements stop before a
  model call; approved Python scripts have contained paths and complete output
  logs. Context-budget pauses preserve history and can resume with a larger budget.
- Separate knowledge and simulation ZIP64 packages include integrity inventories,
  source provenance and bilingual installation instructions. The manual user kit
  also includes an application wheel, so users do not need Node. Public download
  URLs remain unpublished until the maintainer uploads the resources.

Validation: clean source **230 passed, 6 skipped** (separate simulation material),
four frontends built, and an isolated base wheel smoke passed. Real configured
models completed 12/12 behavior cases and 13/13 retrieval engineering checks.
The retrieval sample used concurrency 2: P50 12.00 s, P95 21.32 s; 8 requests
reported warnings, including broad CJK lexical budget limits and known data gaps.
These checks do not establish expert relevance or clinical validity.

## 0.4.0

### Workflows

- Durable skill tasks with tool traces, interactive questions, approval points,
  checkpoints, cancellation and recovery.
- Source inspection, model-proposed schemas, sample/full extraction and governed
  handoff to knowledge publication and index activation.
- Behavior comparisons with model/index/skill fingerprints and human-reviewed
  gates for replacing skills, publishing knowledge and changing active indexes.
- Courses, assigned scenarios, linked practice/debriefs, instructor feedback and
  progress observations.
- Shared Chinese/English interface preferences and independent output language,
  preserving source text and evidence quotations.

### Deployment and reliability

- One application process and one browser/API port with all six business modules
  managed in process.
- Bounded shared recovery for truncated or empty model output and clearer failed
  task recovery.
- Configurable project directories, seven base Python dependencies, and optional
  retrieval dependencies. Local provider credentials stay outside releases.
- Correct transcript transport contracts, explicit expert routing, durable batch
  generation and stricter validation of practice sessions before scoring.

### Retrieval

- Parallel recall channels, versioned metadata inventories and small-scope caches.
- Read-only Flat FAISS mapping and direct scoped selection; the retrieval extra
  requires `faiss-cpu>=1.13.2`.
- Balanced required-family backfill so abundant QA examples do not crowd out
  method rubrics. Explicit filters and skill boundaries remain enforced.
- Stage timings, planner cache diagnostics and execution-budget warnings in
  bundles, task provenance and knowledge-search results.

### Validation

Local verification includes 228 project checks, eight browser pages, an isolated
base installation and six retrieval cases with real configured models. These are
bounded engineering checks, not clinical evaluation or latency guarantees.
The clean-source run passed 219 checks and skipped six tests requiring separately
distributed simulation resources. It excludes three legacy-host-only checks.

See the [workflow](docs/workflows.en.md) and [deployment](docs/deployment.en.md) guides.
