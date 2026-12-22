# Engineering Reproduction Log · 2026-12-22

## Purpose and boundary

This log records pre-experiment software verification of the local release candidate. It is a development engineering record. It is not a confirmatory study, and no psychological outcome was estimated.

No Qwen, DeepSeek, or Astra completion request was made. Existing BGE-M3 HTTP embeddings were exercised by the retrieval integration test. The BGE service was not started or reconfigured. All test processes used an empty `CUDA_VISIBLE_DEVICES`, and GPU 0 was not changed. No formal cases or labels were created.

## Code and workspace

- Candidate source tree `/project_c20250513/241404044/users/roytian/TheraSkillAgent-v8-rc1`
- Research worktree `/project_c20250513/241404044/users/roytian/TheraSkillAgent`
- Private output root `/project_c20250513/241404044/users/roytian/TheraSkillAgent/artifacts/paper-evaluation/20261222-engineering-ready`
- Candidate package version `0.6.0rc4.dev2`
- Python `3.12.7`, pytest `8.4.2`
- Node `22.23.5`, npm `10.9.9`

The candidate worktree already had local modifications before this task. No broad reset was performed. The task-relevant source changes were later committed locally as `cb45258` on `feature/skill-grounding`. The GitHub push is pending authentication. Private resource archives and test logs remain outside the Git change set.

## Isolation and fixture setup

The test interpreter was `/tmp/tsa-eng-review-20261221-1624/candidate-env/bin/python`. It is an isolated environment with system site packages enabled. `PYTHONNOUSERSITE=1`, `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`, `CUDA_VISIBLE_DEVICES=`, and `PYTHONPATH=.` were set. A private test home at `/tmp/tsa-eng-review-20261221-1624/test-home` supplied `HERMES_HOME`. The locale-development fixture was linked under that test home. `THERASKILL_AGENT_ROOT` was left unset so tests of the default artifact-store path exercised the separate `HERMES_HOME` setting.

The cached Chromium browser was used with runtime libraries extracted under `/tmp/tsa-browser-runtime-20261222/root/usr/lib/x86_64-linux-gnu`. No system package installation was performed.

## Software verification results

### Complete Python candidate suite

Command from `TheraSkillAgent-v8-rc1`:

```bash
env -u THERASKILL_AGENT_ROOT \
  HERMES_HOME=/tmp/tsa-eng-review-20261221-1624/test-home \
  THERASKILL_V8_DIR=/project_c20250513/241404044/users/roytian/TheraSkillAgent/artifacts/v8-rc3/support-v8 \
  PLAYWRIGHT_BROWSERS_PATH=/project_c20250513/241404044/users/roytian/.cache/ms-playwright \
  LD_LIBRARY_PATH=/tmp/tsa-browser-runtime-20261222/root/usr/lib/x86_64-linux-gnu \
  CUDA_VISIBLE_DEVICES= PYTHONNOUSERSITE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=. \
  /tmp/tsa-eng-review-20261221-1624/candidate-env/bin/python \
  -m pytest tests/test_standalone_kernel.py tests/test_theraskill*.py \
  tests/test_workspace_router.py --ignore=tests/test_theraskill_agent_regression.py \
  -p no:cacheprovider --tb=short -q -rs
```

Result was **686 passed, 8 warnings, 0 failed, 0 skipped** in 111.92 seconds. Full output is `artifacts/paper-evaluation/20261222-engineering-ready/python-suite-20261222.log`.

Warnings included Pydantic protected-namespace notices, FAISS SWIG deprecations, and WebSocket deprecations. They did not fail the suite.

### Focused research-runner coverage

```bash
python -m pytest -q tests/test_theraskill_paired_evaluation.py \
  tests/test_theraskill_study_runner.py
```

Result was **15 passed**. The suite uses synthetic clients and checks paired input identity, shared evidence, few-shot split binding, balanced A/E order, interruption recovery, result tampering, concurrency locks, symlink rejection, and private file modes.

### Support dialogue and retrieval linkage

```bash
python -m pytest -q \
  tests/test_theraskill_support_workflows.py::test_research_conditions_complete_real_service_multiturn_flow_without_provider_calls \
  tests/test_theraskill_support_v8.py::test_research_conditions_reach_the_actual_response_payload \
  tests/test_theraskill_support_v8.py::test_v8_retriever_keeps_the_five_registered_resource_conditions_separate
```

Result was **3 passed**. The service test ran five turns per condition across five conditions using deterministic test doubles for routing, retrieval, and response generation. The separate V8 retrieval test exercised the local BGE-M3 integration. This does not estimate response quality.

### Frontend build

`npm run build` completed for `workbench`, `support_assistant`, `simulation_console`, and `expert_studio`. Node/npm and the root manifest version were recorded above. The final export build output is retained in the local candidate package evidence.

## Source export and package verification

`scripts/release_source.py --check-git --manifest ... --export ...` completed successfully. Its allowlist contains **820 source files totalling 14,858,249 bytes**. The export was re-inventoried and every path, size, and SHA-256 matched the source manifest. The check also scanned listed source text for credential-shaped strings. Generated browser output is built after export and is listed separately from this source inventory.

In the exported source copy, `npm ci --prefer-offline --no-audit --no-fund` installed the lockfile workspaces. `npm ls --depth=0` exited successfully with no missing, extraneous, or invalid entries. All four browser applications built again from that clean dependency tree. Node modules were removed from the final source handoff.

The Python wheel and source distribution were built from the exported source. Two builds with `SOURCE_DATE_EPOCH=1797897600` produced byte-identical wheels with SHA-256 `b1c3790866114c7663aa794a20e3140375db2745955a6ce98bf3df74af8565b5`. Source distribution archive hashes differed because generated directory and metadata timestamps are preserved. All **532 file members** had identical paths and contents across both archives. A wheel rebuilt from the sdist had the same **523 non-RECORD wheel member contents** as the reproducible wheel.

Installation checks used a fresh Python virtual environment with system site packages from the tested environment. The candidate wheel resolved its declared dependencies, installed `python-dotenv 1.2.4`, and passed import-path, version, research-runner, Skill-resource, four-frontend-resource, and CLI-help checks. The wheel rebuilt from the sdist passed the corresponding import, asset, and CLI checks. The environment's other Python requirements were supplied by the software-test environment. This does not claim a separate dependency download for every platform.

The final full test suite was also run from `candidate-source/` after clean export and frontend build. It reported **686 passed, 8 warnings, 0 failed, 0 skipped** in 109.46 seconds. Output is `python-suite-export-20261222.log`. The candidate-tree run reported the same count. Package hashes and verification booleans are recorded in `verification-summary.json` and `artifact-manifest.json` under the local output root.

## Failure and recovery history

The first full test run used `THERASKILL_AGENT_ROOT` pointing to the locale-fixture directory. It produced 677 passing tests and 8 failures. Five failures came from the test root overriding the `HERMES_HOME` path expected by artifact and retrieval tests. Three failures were a real regression in direct test construction of `LLMSupportEngine`, where `research_condition` was absent. The engine now defaults to the production condition when that optional attribute is absent.

After that code correction, the affected tests passed. The suite was rerun with an independent `HERMES_HOME` and no `THERASKILL_AGENT_ROOT` override. The full suite passed first at 685 tests. A later private-checkpoint-permission regression test was added, and the final suite passed at 686 tests.

## Interpretation limits

- Digests and locks detect changed inputs and checkpoints under the tested software contract. They do not provide cryptographic signatures or prove that an independent source curator authored the split and visibility manifests.
- The runner checks supplied source-group metadata. It cannot establish the completeness of source-family deduplication, data permission, or the absence of cross-dataset paraphrase overlap.
- Checkpoints can contain transcript content. Local directory permissions are enforced, with no at-rest encryption or key management in this candidate.
- Software tests do not provide expert ratings, psychological validity, clinical safety, or treatment outcomes.
- One synthetic A/E model-endpoint rehearsal was completed separately with DeepSeek-V4-Pro. It had fixed arm order, no seed, and no independent reviewers, so it provides endpoint-path evidence only. Confirmatory data generation and analysis were not started.

## Local delivery inventory

The following materials are generated only under the private output root:

- `source-inventory.json` for allowlisted source files and their digests
- `candidate-source/` for the source export and built frontend assets
- `packages/` for wheel and sdist outputs
- `verification-summary.json` for package import, CLI, assets, and digest checks
- `candidate-source.tar.gz` for local handoff
- `python-suite-20261222.log` for the final full test output

## Latest validation and local handoff

After the source commit, the complete selected candidate suite was rerun with the real RC3 support-v8 directory. The first attempt had an incorrect `THERASKILL_V8_DIR` path and produced three `FileNotFoundError` failures alongside 686 passing tests. Correcting the path yielded **689 passed, 8 warnings, 0 failed, 0 skipped** in 101.57 seconds. The run used Python 3.12.7, pytest 8.4.2, an empty `CUDA_VISIBLE_DEVICES`, the previously existing BGE-M3 service on GPU 1, and the cached Chromium runtime. Log: `../TheraSkillAgent-deliverables/python-suite-current-20261222.log`.

All four frontend workspaces built under Node 22.22.2 and npm 10.9.7. Log: `../TheraSkillAgent-deliverables/frontend-build-current-20261222.log`.

The runtime-integrated resource was packaged separately as `../TheraSkillAgent-deliverables/TheraSkillAgent-support-v8-rc3-private.tar.gz`. It contains the 3,199-example, 62-card support-v8 release and its 3,261 × 1,024 BGE-M3 matrix. The archive was extracted in a temporary directory, checked against the bundle checksums, and loaded through the RC3 `Library`. The runtime verified record counts, hashes, vector norms, card inventory, and step links. Archive SHA-256: `1fe8cfcc585b309a236ea47efe34b1165c9491dc8af2bc48438c35c76f6743b6`. The package is a private research candidate. It preserves source-level license labels and does not claim clinical validation or a blanket redistribution license.

The 42 task-relevant source changes were committed locally on `feature/skill-grounding` with message `Finalize RC3 skill grounding and study safeguards`. The worktree is clean. The configured GPG signing failed, so the local commit is unsigned. Pushing `feature/skill-grounding` was attempted after verifying GitHub's published SSH host key. The environment has no working GitHub account key or HTTPS credential, so GitHub rejected the push. The branch is 64 commits beyond `origin/feat/portable-knowledge-indexes`. A verified local Git bundle is available at `../TheraSkillAgent-deliverables/TheraSkillAgent-feature-skill-grounding.bundle`; its checksum is in the adjacent `.sha256` file.

No confirmatory study was run. No active deployment or GPU 0 was changed. The separate knowledge candidate with 2,801 rows was not packaged as the runtime resource because its manifest still requires a second human review and its flat rows do not match the application's current indexer input schema.

Re-run export, build, package-install, and asset checks after any source change. Never overwrite the historical `20261221-engineering-preflight` evidence directory.

## Later closeout update

The earlier push statement above is historical. After the device key was added to GitHub, the branch was successfully pushed and the remote ref was verified. The current branch head must be read from `git log -1` and `git ls-remote --heads origin refs/heads/feature/skill-grounding`.

The following pre-confirmatory engineering changes were then added.

- `theraskill_agent/runtime_policy.py` defines a small fail-closed policy for safety, conversational boundary, task class, stage, willingness, and evidence availability. The policy is recorded in `RoutingDecision.runtime_policy`. It does not replace the existing LLM router or retrieval implementation.
- `configs/paper_experiment_plan_v1.json` freezes the current three-study design and keeps formal confirmation disabled. `scripts/Simulation/validate_paper_experiment_plan.py` validates the design without running any model call or experiment.
- Focused policy, plan, safety, support-v8, support-workflow and knowledge-browser checks reported 49 passed and 12 skipped. The isolated full candidate suite with the real RC3 support-v8 resource reported **700 passed, 8 warnings, 0 failed** in 114.23 seconds. The command used an empty `CUDA_VISIBLE_DEVICES` and did not change GPU 0.

No confirmatory case generation, human rating, or formal model comparison was run in this update. The private support-v8 resource remains outside Git. The latest commit is unsigned because local GPG signing is unavailable.
