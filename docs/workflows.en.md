# TheraSkillAgent workflow guide

[中文](workflows.zh.md) · [Deployment](deployment.en.md)

Run `theraskill-agent ui` and open <http://127.0.0.1:5176/>. The eight workspaces share one application process.

- For training and feedback, open **Simulation**, **Courses & progress**, **Transcript analysis** or **Expert studio**.
- For source materials, use **Knowledge & indexes** and **Knowledge extraction**.
- Start work in **Automated tasks** and compare candidates in **Pre-release checks**.

## Tasks & history

Start work in its workspace, then use **Tasks & history** to follow execution and reopen results:

- **Active & attention**: running, queued, waiting for input or approval, failed, partial, and interrupted runs.
- **History**: completed or cancelled runs.
- **Archived**: records put aside with an option to restore them. Archiving a workflow includes its related extraction steps; groups with running steps cannot be archived.

Task type, status, and keyword filters work together with pagination. Trial extraction, full extraction, and extraction from earlier plans are grouped under their workflow; expand a group to inspect its steps. Explicitly labelled test records are hidden from Active & attention and History by default and remain visible in Archived. Archiving preserves source records, results, and checkpoints. Restarting an archived job brings it back into the current list.

This view combines skill workflows, extraction, expert review/content generation, and course scenario batches. Simulation sessions, micro-practice, standalone patient generation, transcript analysis, and index jobs remain in their respective workspaces. If one source is unavailable, the page identifies it while keeping the other sources accessible.

## Interactive skill tasks

Open Automated tasks, describe a goal and supply text, a local path or an uploaded file. Select an installed skill or let the model select from the catalog. The executor reads the complete `SKILL.md` and asks the model to choose a registered tool, ask a question or finish. Reference files can be read through a tool.

Questions pause execution in a form. Submit an answer to continue the same task. Tools that change data show their arguments and require confirmation; rejecting the request prevents execution. Task history, decisions, results and answers are saved. Refreshing or reopening the task URL restores the view. Interrupted workers require an explicit resume, failed stages retain successful checkpoints, and cancellation reaches child jobs.

Markdown skills do not implicitly grant shell access. Registered capabilities cover text normalization/chunking, source inspection/sampling, retrieval, transcript analysis/review, extraction and index management. Skills requiring additional tools need adapters; extensions use `theraskill_agent.skill_execution.register_tool`. The interface lists the available catalog.

Skill evolution creates a model-generated draft under `data/theraskill/skill-drafts/<task-id>/`, preserving the original and references. A generated draft is not proof of improvement. Follow its evaluation link, establish a baseline for the selected skill, and compare the candidate using identical cases and rubrics. New installations are scanned. Replacing an existing skill, including a bundled name, requires a passing and human-reviewed comparison report. Fingerprints cover the skill and reference files. Previous versions remain available for rollback.

The CLI shares the same task store:

```bash
theraskill-agent task create skill --goal 'Organize this text and preserve its source' \
  --language en --inputs '{"text":"Example text","skill":"transcript-normalizer"}'
theraskill-agent task list
```

Set `TASK_ID` to the ID shown in the list. Pick the single command that applies to its current state. Supply the requested fields for `respond`. Use `cancel` only to stop the task.

```bash
theraskill-agent task show "${TASK_ID:?Set the selected task ID}"
theraskill-agent task respond "$TASK_ID" --values '{"answer":"Additional information"}'
theraskill-agent task retry "$TASK_ID"
theraskill-agent task cancel "$TASK_ID"
```

Creation and resume commands run until completion, failure or a pause for interaction. Service tasks can be inspected in the browser. Stale concurrent edits return a conflict and require a refresh.

## Source to active knowledge

Choose knowledge extraction in **Automated tasks** for general structured knowledge. The bilingual supervision library requires a specific schema, tags and step links. Mixing generic extraction records into it will fail. Follow [editing and rebuilding](knowledge_and_indexes.en.md#3-edit-and-rebuild) to revise its principles. Use a separate workspace for unrelated materials.

1. Inspect and sample the source. The model proposes task-specific fields, evidence fields and rules from the actual samples.
2. Edit the schema/plan and confirm a sample run.
3. Inspect actual outputs, evidence and provenance before confirming full extraction. Return to the plan or request replanning when necessary.
4. Review the full result and confirm handoff to expert governance.
5. Complete candidate structuring, deduplication, adjudication, validation and a preview release. Evaluate the preview against a baseline and obtain human review before promotion.
6. Return to the original task with a promoted release containing every candidate from this task. If a general index is active, supply its matching base knowledge JSONL. The workflow verifies its fingerprint, merges the base corpus with the published delta, and builds a new index.
7. Evaluate the candidate index against a baseline, review the report, then enter its ID and explicitly confirm activation in the original task.

Sample and full runs have separate durable child jobs. Repeated dispatch uses stable request IDs. Source changes prevent continued extraction under the old plan. Governance, promotion and activation remain explicit actions.

**Knowledge & indexes** also supports independent import, construction, verification and search. A device with no active index can bootstrap its first selection. Changing an existing selection requires a passing reviewed report through the UI, tasks and CLI. File integrity verification and behavioral evaluation are separate checks. Restoring the previous active selection does not create a new candidate.

Each operation needs its own reviewed report. Activate an index with the matching report in **Manage versions**. For a skill replacement, check the candidate directory and skill report in **Automated tasks**. In the CLI use `knowledge activate` or `skill install` with the corresponding report ID in `--behavior-report`.

## Pre-release checks and gates

Establish a baseline in Pre-release checks, then run identical cases and rubrics against a preview release, candidate index or skill directory. Each case runs its installed skill through the production TaskEngine, including tools and scripted clarification answers, then calls a model to judge relevance, grounding, task completion, language and boundaries. Mutation and script approvals are never granted automatically by the evaluator.

The interface shows engineering checks, actual answers, citations, score explanations, fingerprints, baseline changes and human decisions. The editable default suite is `configs/theraskill/evaluations/behavior.json`. Its 12 cases execute the same production TaskEngine, tool registry, checkpoints and interactive questions as user tasks. They provide bounded functional checks; production evaluation needs cases representing the intended tasks, users and boundary conditions.

A passing report requires complete cases, successful checks, dimension scores meeting thresholds, a comparable baseline with no excessive regression, and human approval. Approval cannot override failed checks. Changes to knowledge, index manifests, skills/references, LLM/embedding settings or the evaluator invalidate approval or use of old reports. Rerun evaluation after changes. Reports and review history live in `data/theraskill/evaluations/behavior/`.

Model judgments are machine opinions. High scores or no regression do not establish clinical efficacy or prove that a candidate skill is better. Human reviewers should inspect actual outputs and evidence.

## Courses & progress

Start with a teaching template, adapt the behavioural rubric and exercises, then assign approved cases. Learners submit short responses, save reflection and request retrieval-grounded AI feedback; instructors record their own observations and decisions. Full case completion still uses actual session evidence and the configured review gate. Progress compares ratings only under comparable conditions.

See the [complete teaching and learning guide](learning.en.md) for course generation, micro-practices, LLM judging, feedback histories and progress.

## Languages and persistence

Switch Chinese/English in the interface; the preference is saved locally. Reviews, support responses, generation, task questions and results receive an output language. Transcript source language is independent of review language. Source text, evidence quotations, existing user content and JSON field names are preserved. Historical model outputs keep their original language.

Back up the writable project, including tasks, evaluation reports, course databases, sessions, `skills/local/`, configuration and knowledge/index resources. Restart the single application after code upgrades. Preserve data directories.

## Visual editing, long sources and retrieval evaluation

Workflow forms offer file uploads, installed resource/release/report selectors and a visual schema editor, including nested objects and arrays. Full plan JSON remains available under advanced options. Long TXT/Markdown/SRT/VTT inputs are segmented with original character offsets and configurable overlap; samples span the whole source. Review processes full turn windows by default and reports coverage and failed windows.

Behavior cases can be edited as forms. Engineering checks include actual completion, required tools, all required evidence families and consumption of scripted clarification answers. Saved reports retain actual execution traces. Runtime source fingerprints also bind reports to the code under evaluation.

The retrieval panel uses the production skill search path, 13 editable default cases, 1–4 concurrent requests and 1–10 repetitions. Inspect channel warnings, hard-filter checks and P50/P95. Optional human grades range from 0 to 3; identify the annotator and export the case/judgment JSON to preserve them. Unjudged Recall/nDCG are unavailable. Small samples are not latency guarantees.

Upload a skill ZIP to inspect readiness before installation, or run `theraskill-agent skill check transcript-normalizer`. A missing adapter is actionable and never triggers dependency installation. `skill.run_script` requires explicit approval, accepts contained Python scripts only and records complete output files. It executes locally with permissions of the application user; it is not an operating-system sandbox. Context-budget pauses preserve history; answer the requested budget question to continue.

## Evidence checks and recovery

For patient design, revision checks and course batch coverage, see the [simulated patient guide](simulated_patients.en.md).

### Knowledge extraction

Confirm the fields and evidence requirements, run a sample, inspect its actual output, and explicitly accept it before starting a full run. To skip sampling, select that option and provide a reason. The server stores the decision and checks that an accepted sample still matches the source, schema and settings. Editing the form invalidates the previous confirmation.

Schema validation checks nested objects, required fields, array items, types and supported value/length constraints. Unsupported schema constraints are reported rather than ignored. Every provided quotation is checked separately against the original source, with character locations; a valid quote cannot hide another fabricated quote.

The default semantic-review mode reviews extracted claims and other generated content. Pure quotation extraction can use the shorter path; **Always** requests semantic review even for that case. The semantic stage checks whether the evidence supports the output, requests at most one focused repair, and reviews that repair. Rejected results remain in failure records with their drafts and issues, separate from accepted candidates.

Recovery is per source record. An interrupted unfinished record can repeat its internal model stages; completed records are retained. Sample selection spans the source rather than taking only the beginning.

### Transcript analysis and session debriefs

Model evaluation and packaging in the transcript workspace create background jobs. Refreshing restores the input, job and progress. Retry a failed or interrupted job to reuse completed windows and tool results. Packaging reuses the matching review run. Changed text, roles, language, model, skills or knowledge invalidate reuse.

Review skills execute their declared context and knowledge-search tools. Findings need valid turn IDs and exact source quotations; knowledge citations must come from that run's retrieval. Failed evidence checks move content into a separate section, outside the verified synthesis. Cross-window themes cite verified findings. The interface shows coverage, quotations, retrieved references and unresolved items.

Simulation debriefs process the complete transcript in bounded segments, retaining actual turn IDs and every source character. They preserve early findings as well as late ones, validate quotations and expose coverage. Successful segments are cached for retry. Model interpretation remains a reviewable judgement even when its quotation is valid.

### Expert work and Skill improvement

Expert response review separates source evidence, six review dimensions, recommendations and independent checks. Teaching dialogues use a plan, a draft, review and bounded repair with re-review. These jobs reuse successful stages on retry and produce readable reports alongside structured results. The requested dialogue length is a count of individual utterances.

Response comparisons receive actual retrieved knowledge text. Candidate citations are checked against the supplied IDs and quotations. Missing knowledge is recorded as limited evidence; historical session IDs are not attached as if they supported new candidates.

Skill improvement uses the selected Skill, its references, input text and failure evidence to diagnose a problem before proposing focused edits. Stage checkpoints preserve completed diagnosis. The existing behavior comparison and human-reviewed installation gate still govern replacing a Skill; producing a draft does not install it.

The support assistant summarizes messages as they leave its recent context window and persists the summarized-message position. Short-message conversations therefore retain earlier context without repeatedly summarizing all history.

### Where to check progress

- Open recent jobs in the transcript workspace to recover progress and completed windows.
- Expert studio displays the current stage while a job runs. When it finishes, expand the stage history to see which steps reused earlier results.
- Track index builds and verification in **Knowledge & indexes**. Review course generation and coverage checks on the course page.

Include checkpoints and task records in the [workspace backup](deployment.en.md#6-update-and-recover). They may contain source materials and session text. Keep them separate from the source code.
