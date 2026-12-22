# Engineering Readiness Before Formal Paper Experiments

TheraSkillAgent supervision self-improvement and support dialogue · Engineering record · 22 December 2026

## Readiness statement

**The paired supervision runner, support-dialogue condition checks, and candidate package have reached development-stage engineering readiness.** The software can execute against frozen inputs, retain audit records, recover after interruption, and be checked in isolation. No confirmatory experiment has started. This record offers no evidence of psychological effects, supervision quality, or clinical validity.

This round used synthetic software-test material. Five-condition, multi-turn support tests used test doubles for response generation. The BGE-M3 integration check accessed the existing service on GPU 1. A DeepSeek-V4-Pro development pair also ran on one synthetic training exchange with two pinned guidance versions. Both arms completed. The API reported `DeepSeek-V4-Pro-0813`, with two requests and 3,775 tokens. Reasoning was present. The order was fixed as A then E, and no random seed was set. This checks endpoint and paired-run execution only. It is not a study comparison or a quality finding. No Qwen or Astra call was made. No confirmatory case was generated. No active deployment or GPU 0 was changed. The code changes were committed locally on `feature/skill-grounding`. A GitHub push is pending usable GitHub authentication. The separate private support-v8 resource archive is outside the Git commit.

## Engineering work completed

### Paired execution for supervision self-improvement

- Added `domains/theraskill/theraskill_simulation/paired_evaluation.py` for A/E scoring on the same case. Both arms bind to one frozen retrieval snapshot, knowledge digest, and explicit selection-or-skip state. Knowledge items must normalize successfully and contain no duplicates.
- Both versions pass a common budget check. When a long transcript needs evidence extraction, one shared evidence artifact is prepared. Both arms receive the same evidence, objectives, and knowledge. Inputs that cannot fit fail before scoring and retain a distinct status. Long knowledge excerpts are never silently clipped.
- Paired inputs can include bounded development examples. The runner accepts at most four examples, requires their source groups to be declared in the frozen partition manifest as `development`, and rejects overlap with evaluated groups. A and E receive identical example content. Source identifiers are removed from the scoring payload.
- Each call records model-configuration, prompt, and input digests, status, available usage fields, call count, and latency. Raw prompts are not written to disk. Stage results and outputs that can contain source quotations remain in a private local directory. Directory permissions are `0700` and record permissions are `0600`. Results are atomically written and synchronized.
- Each pair binds its case, objectives, public transcript, knowledge snapshot, guidance versions, examples, prompts, model controls, and code digests. Resume reuses completed stages. File locks reject concurrent duplicate runs. Corrupt results, stale guidance, and changed checkpoints are rejected.
- Added `study_runner.py` to validate source-group partitions and visibility locks, balance A/E execution order within each split, and limit the run to four independent workers. Manifests contain digests without plaintext cases or source-group names. The complete study run also has an exclusive lock.

### Support dialogue with linked knowledge and Skills

- Development conditions explicitly cover `base`, `examples`, `skill`, `independent`, and `joint`. Product defaults remain unchanged. The condition switch is available only through a code-level constructor parameter.
- The multi-turn integration test exercises the real `SupportSessionService`, SQLite state store, and per-turn persistence path. It completes five turns in each condition, holds routing, prompt, and call count fixed, and checks that payload differences match the declared design.
- BGE-M3 resource retrieval separately verifies the separation and linkage of all five material conditions. This checks where candidate materials and step links enter the request. Retrieval hits are not treated as response-quality evidence.
- Behavior evaluation reports `evidence_available`, `evidence_cited`, and `evidence_used` separately. Evidence counts as used only when a citation is present and validated against the source text.
- Support-step transition checks cover affirmative continuation, negation, questions, quotation, reported speech, and changed intent. Phrase rules serve as a narrow state gate and do not replace evaluation of supervision quality.

### Skill and condition management

- Skill upgrades validate a staged copy before switching the active version. Failed upgrades restore the existing version. Rollback follows parent-content digests and verifies backups and lock entries.
- The correction-memory few-shot path accepts development sources only. The no-reasons ablation also removes nested explanations.
- The root `package.json` and `package-lock.json` versions now match the Python package at `0.6.0rc4.dev2`. This corrects a previous mismatch where the frontend root still reported `0.6.0-rc.2`.

## Software verification

| Check | Result | Boundary |
|---|---:|---|
| Full candidate Python suite | **689 passed, 8 warnings, 0 failed, 0 skipped** | Python 3.12.7 and pytest 8.4.2. The corrected run took 101.57 seconds. Output is in `../TheraSkillAgent-deliverables/python-suite-current-20261222.log` |
| Paired supervision and study runner | 18 passed | Synthetic model client. Covers shared inputs, long-input evidence, development-example splits, order balance, private permissions, resume, missing or mismatched returned models, and concurrent locks |
| Multi-turn support and five-condition linkage | 3 focused checks passed | The five-condition, five-turn software flow uses response-generation doubles. BGE-M3 resource-condition separation is checked separately |
| Four frontend builds | All passed | Node 22.22.2, npm 10.9.7, candidate lockfile. Output is in `../TheraSkillAgent-deliverables/frontend-build-current-20261222.log` |
| Development endpoint rehearsal | Two DeepSeek-V4-Pro requests completed | One synthetic A/E pair. Not a confirmatory case, independent review, or quality comparison. Audit and output summaries remain in a private local directory |
| Confirmatory cases and statistics | Not run | No confirmatory set, human labels, or study conclusions were created |

The full suite ran in an isolated Python environment with `CUDA_VISIBLE_DEVICES` empty. The BGE-M3 software integration test accessed the existing local HTTP service, previously confirmed to run on GPU 1. This round did not start or reconfigure it. Browser tests used the user's cached Chromium and a temporary runtime-library extraction. No system packages were installed. The endpoint rehearsal used the `/v1` API and the key the user restated during this turn. An earlier authentication probe returned `Invalid token`, followed by a successful models query and completed paired request. No credential was written to code or logs. The package `../TheraSkillAgent-deliverables/TheraSkillAgent-support-v8-rc3-private.tar.gz` was extracted into a temporary directory and loaded through the RC3 runtime. Its 3,199 examples, 62 cards, 3,261 × 1,024 BGE-M3 matrix, file hashes, and linked-step checks passed. The archive is a research candidate and preserves per-record license labels.

The first full test pass exposed a real default-condition field regression. The production default now applies when the field is absent. The initial shell environment also pointed `THERASKILL_AGENT_ROOT` at a directory containing only locale-test resources, causing unrelated path tests to fail. The complete suite passed after removing that override and using a separate `HERMES_HOME`. The experiment log records the environment needed to reproduce the run.

## Reproduction entry points and delivery locations

- Primary code is in `TheraSkillAgent-v8-rc1/`. The task-relevant source changes are locally committed on `feature/skill-grounding`; the worktree is clean. The branch also contains its existing development history. GitHub rejected the push because the current environment has no GitHub account credential.
- The research worktree `TheraSkillAgent/` retains its existing work. The engineering records will also be mirrored under its `docs/` directory for convenient access. The candidate code remains in `TheraSkillAgent-v8-rc1/`.
- New runner tests are `tests/test_theraskill_paired_evaluation.py` and `tests/test_theraskill_study_runner.py`.
- This record, its Chinese version, and `docs/experiment_log_20261222.md` describe the environment, commands, logs, and evidence boundaries.
- The machine-readable source inventory, wheel, sdist, installation smoke-test results, and local source archive are in `artifacts/paper-evaluation/20261222-engineering-ready/`. These are private local candidate materials and were not pushed remotely.

## Human inputs still required before research execution

### Source and split provenance

The runner checks consistency between a supplied split manifest and assigned cases. It also checks the digest of public text against an independent visibility lock. It cannot establish that source-family grouping is complete, permissions are valid, transformed items have no near-duplicates, or the manifest was issued by an independent custodian. Before confirmatory data enter the system, a human review must cover source families, permissions, development/selection/audit/confirmatory separation, and blinding.

### Sensitive-data protection

Model requests send the frozen scoring input. Transcript text and stage results can appear in local checkpoints. The candidate uses local directory permissions, with no at-rest encryption, key rotation, or authenticated audit signatures. Sensitive real cases need authorization, de-identification, a controlled-directory assessment, and an approved data-custody plan.

### Supervision and psychological validity

These tests check process constraints and observable request differences. Software digests and source-quote validation do not establish that psychological judgments are correct. Source-text blind review, feedback-quality ratings, qualified supervisor adjudication, reviewer agreement, sample partitioning, and statistical analysis must be completed independently under the protocol. The runner does not generate cases, fabricate review judgments, or automatically approve Skill updates.

### Model-endpoint development rehearsal

One synthetic paired task completed the technical endpoint rehearsal. Its A/E order was fixed and no seed was set, so it cannot support a behavioral-quality or version-effect comparison. Later model studies still need a frozen seed, order, model name, and thinking configuration. Confirmatory case generation and condition comparisons remain disabled until the team freezes materials, review procedures, ethics and data permissions, and analysis rules.

## Handoff instructions for Codex

1. Continue from the current `TheraSkillAgent-v8-rc1/` tree. Check `git status --short` first and edit only task-relevant files. Preserve existing changes.
2. Read this record, its Chinese version, and `docs/experiment_log_20261222.md`. Check the local `verification-summary.json` and source inventory.
3. Any development run must use development-split sources, retain deterministic inputs and output digests, and avoid presenting model suggestions as expert adjudication.
4. Do not run a confirmatory experiment, change an active deployment, or use GPU 0. The user has authorized pushing `feature/skill-grounding`; retry after a valid GitHub credential is available. Keep the private support-v8 resource archive out of Git.
5. If outputs, endpoints, prompts, partitions, resources, or code change, preserve this log and create a new dated verification record.

## Key files

- `domains/theraskill/theraskill_simulation/paired_evaluation.py`
- `domains/theraskill/theraskill_simulation/study_runner.py`
- `domains/theraskill/theraskill_simulation/learning_judge.py`
- `domains/theraskill/theraskill_simulation/feedback_evolution.py`
- `domains/theraskill/theraskill_support/engine.py`
- `domains/theraskill/support_v8.py`
- `theraskill_agent/skills.py`
- `tests/test_theraskill_paired_evaluation.py`
- `tests/test_theraskill_study_runner.py`
- `tests/test_theraskill_support_workflows.py`

## Later engineering closeout on 2026-12-22

After the original RC3 check, the project gained a separate minimal runtime policy in `theraskill_agent/runtime_policy.py`. It validates and records only safety, conversational boundary, task class, conversation stage, user willingness, and evidence availability. Scene facets and fine-grained editorial moves are not expanded into additional runtime branches. The result is stored in `RoutingDecision.runtime_policy` for per-turn audit and study reproducibility. Existing retrieval conditions and active deployment behavior were not replaced.

`configs/paper_experiment_plan_v1.json` and `scripts/Simulation/validate_paper_experiment_plan.py` provide a non-running design lock. The validator checks the three primary studies, human-workload ceiling, disabled confirmatory execution, model and knowledge release locks, blinding, and statistical-plan fields. The design remains `pre_confirmatory_locked_design` and formal confirmation remains disabled.

Focused checks passed 49 tests. Twelve were skipped because browser system libraries or private test resources were unavailable. The full candidate suite with the real RC3 support-v8 resource and isolated environment reported **700 passed, 8 warnings, 0 failed** in 114.23 seconds. It used Python 3.12.7, pytest 8.4.2, an empty `CUDA_VISIBLE_DEVICES`, and did not change GPU 0.

The code was committed and pushed to GitHub on `feature/skill-grounding`. Use `git log -1` and the remote branch to verify the current head. The latest commit remains unsigned because of local GPG configuration.
