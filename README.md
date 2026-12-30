# TheraSkillAgent
> **0.6.0rc4.dev4** · [Documentation](docs/README.md) · [Bilingual principles and Skill cards](resources/README.md)

TheraSkillAgent is a local agent workbench for **psychotherapy and counseling training, research, and therapeutic knowledge engineering**.

It connects therapeutic knowledge, dialogue processing, simulated patients, counseling-skill practice, expert review, and course evaluation in one reusable workflow. Researchers can organize and extract knowledge from authorized conversations or other sources. Instructors can create courses and simulated patients. Learners can practice sessions and receive structured feedback. Developers can extend the system through skills, knowledge indexes, and configurable model providers.

TheraSkillAgent is more than a chat interface that generates replies. It models the **process, evidence, interaction, and reflection** involved in psychotherapy training: an agent can ask for clarification, call tools, wait for approval, preserve checkpoints, and record the knowledge release, skill version, model configuration, and evaluation evidence used by a task.

The interface starts with the **Assistant**. A user can describe a question, a dialogue file, or a teaching goal in natural language. The Assistant can answer directly, retrieve knowledge, call a Skill, or move the work into a durable workspace task when more control is needed. Courses, knowledge, and simulation pages remain available for detailed follow-up.

[Illustrated guide](docs/user_guide.en.md) · [Deployment](docs/deployment.en.md) · [Offline installation](docs/deployment_offline.en.md) · [中文](README.zh.md)

## What it is for

Psychotherapy training usually involves four connected activities:

1. **Understand conversations**: turn speech transcripts and inconsistent files into analyzable turns, speaker roles, and evidence spans.
2. **Organize therapeutic knowledge**: extract intervention principles, process rules, therapist skills, and case evidence from authorized conversations, teaching materials, research sources, or structured data, then make them searchable.
3. **Practice and review**: use editable simulated patients to practice empathy, open questions, cognitive reframing, risk awareness, and other skills, then evaluate the process and the response.
4. **Improve courses over time**: version scenarios, knowledge, skills, evaluation cases, and instructor feedback so that training material can be reviewed and refined.

The project puts these activities in one agent runtime, reducing manual handoffs between data work, training applications, and evaluation.

## Core workflow

```mermaid
flowchart LR
  A[Conversation, teaching material, or research source] --> B[Normalize and check quality]
  B --> C[Clarify goal and schema]
  C --> D[Extract therapeutic knowledge and evidence]
  D --> E[Review quality, duplicates, and expert approval]
  E --> F[Build a knowledge index]
  F --> G[Simulated sessions, response review, and course practice]
  G --> H[Evaluate, debrief, and iterate versions]
  H --> E
```

Every step can be started from the browser workbench, CLI, or a skill. When a task needs a schema decision, sample approval, candidate review, or conflict resolution, it pauses with a checkpoint and can resume later.

## Main capabilities

| Workspace | Input | Output |
| --- | --- | --- |
| **Transcript analysis** | TXT, Markdown, JSON, CSV, SRT, VTT, or pasted text | Normalized turns, speaker mapping, risk cues, quality reviews, and traceable analysis bundles |
| **Knowledge extraction** | Conversation files, directories, JSONL, or registered source adapters | Extraction goals, editable schemas, sample results, evidence references, candidate packages, and governance tasks |
| **Knowledge and indexes** | Approved JSONL knowledge | Lexical or hybrid indexes, manifests, retrieval results, activation, and rollback records |
| **Simulated patients** | Training topic, patient dossier, recent events, and learning goals | Versioned patients, gradual-disclosure rules, reusable scenarios, and practice sessions |
| **Skills and tasks** | A natural-language goal, skills, tools, and a knowledge scope | Durable tasks with clarification, tool traces, approvals, checkpoints, retry, and recovery |
| **Expert review** | Therapist responses, conversations, knowledge candidates, or skill drafts | Structured evaluations, evidence citations, quality findings, duplicate checks, and release gates |
| **Courses and evaluation** | Course goals, scenario sets, learner attempts, and instructor feedback | Batch scenarios, practice records, debriefs, behavioral evaluations, regression cases, and learning progress |

## From course preparation to practice

In **Courses and learning progress**, start by discussing the teaching goal with the Course Agent, then adapt a bilingual teaching template, its objectives and knowledge cards, and assign approved simulated cases. Learners practise short responses before full sessions, save their reflections, and receive feedback tied to their own dialogue. See the [Course Agent design](docs/learning.en.md) for the interaction and confirmation flow.

The configured LLM judges one objective at a time using the course rubric and relevant retrieved knowledge. Source quotes are checked, unobserved behaviours remain unscored, and instructors record their decisions separately. Progress keeps track of support conditions, case difficulty and rubric versions. See the [teaching and learning guide](docs/learning.en.md).

## Why an agent and skills are useful here

Psychotherapy training is not a one-shot text-generation problem:

- Risk review, response review, and simulated-patient generation require different knowledge scopes.
- Conversation analysis often needs a speaker mapping, language choice, correction policy, and output schema before it can run.
- Knowledge extraction needs sampling, human confirmation, and governance before a result becomes a release.
- Simulated patients need a background, recent events, hidden concerns, disclosure levels, and an immutable case revision.
- Evaluation needs the original input, tool calls, citations, provider settings, and scoring evidence for later review.

A skill describes a task's purpose, inputs, outputs, tools, knowledge scope, and checks. The agent selects and executes the skill, then interacts with the user when a decision is needed. Built-in skills include:

- **Conversation and text**: `transcript-normalizer`, `transcript-evaluator`, `transcript-quality-reviewer`
- **Knowledge engineering**: `dynamic-knowledge-extraction`, `knowledge-index-manager`
- **Simulation training**: `simulated-patient-builder`, `synthetic-dialogue-builder`
- **Therapeutic response and support**: `therapy-response-reviewer`, `emotional-support`, `cognitive-reframing-support`, `rebt-belief-work-support`, `risk-triage`
- **Runtime operations**: `theraskill-agent-operator`

## Skill, task, workspace, and runtime

These four terms describe different layers of the product:

| Layer | What it does | When you use it |
| --- | --- | --- |
| **Skill** | A reusable method that defines a goal, inputs and outputs, tools, knowledge scope, and checks | Install, inspect, or improve a capability such as transcript normalization, knowledge extraction, or simulated-patient construction |
| **Task** | One durable execution instance with its inputs, plan, tool calls, approvals, checkpoints, and result | Start an extraction, evaluation, skill run, or batch generation and follow it in Tasks & history |
| **Workspace** | A human-facing business entry point that organizes goals and results into an actionable page | Work in transcript analysis, knowledge extraction, simulation, expert review, and other domain screens |
| **Runtime** | The execution foundation that selects skills, calls tools, persists state, waits for interaction, resumes, and audits | Usually used automatically; open **Agent task flows** when you need to inspect or control execution |

The **Agent task flows** screen is therefore not another business workflow and not ordinary chat history. It is the runtime's operator view: create a Task from a goal, let the Agent choose or run a Skill, answer questions when it pauses, and inspect the full execution timeline. A workspace expresses *what needs to be done*, a Skill describes *how to do it*, and a Task records *what happened in this run*.

## Simulated patients and scenario training

A simulated patient is an editable, reusable case revision rather than a fixed persona. A dossier can include:

- background and current concerns;
- life context and recent events;
- patient goals, training goals, and hidden concerns;
- communication style and disclosure preferences;
- event timing, impact, stable IDs, and disclosure levels.

During a session, the patient model receives only the facts allowed at the current interaction state. Instructors can create or edit a patient, fork it into a new scenario, save a new revision, and assign the scenario to a course. See the [simulated patient guide](docs/simulated_patients.en.md).

Complex design and review tasks use separate generation, evidence-checking and repair stages. Patient and transcript jobs show saved progress and resume after failure; course batches expose their plan and coverage. See [evidence checking and recovery](docs/workflows.en.md).

## Interface and runtime

The unified workbench provides:

- **Workspace**: professional work areas and runtime status;
- **Tasks & history**: follow active skill, extraction, expert, and scenario-batch jobs; reopen results, filter history, and archive finished work. Related extraction steps are grouped under their workflow;
- **Models & connections**: configure, test, and save LLM and embedding settings separately;
- **Transcript, extraction, and knowledge workspaces**: process source material and indexes;
- **Simulation Console, Expert Studio, and Support Assistant**: practice sessions, response review, and text-support tasks.

All modules are managed by one local application process. Open `http://127.0.0.1:5176/`; the business modules do not need separate service startup commands.

### Support responses and evidence

The workbench, training feedback and support conversations can share one verified bilingual supervision index. A search returns Chinese principles with English search descriptions and paired tags. In joint mode a relevant principle may also suggest a Skill step.

Support respects explicit choices such as listening, declining an exercise or ending the conversation. The system checks safety before ordinary retrieval. An edit remains a draft until the updated index is built, verified and selected.

## Quick start

For a new installation, use Python 3.11 or 3.12 and Node.js 22.12+. Build all four web apps from the repository root. On macOS use `shasum -a 256` in place of `sha256sum`. See the [macOS setup notes](docs/deployment.en.md#existing-python-39-virtual-environment-on-macos) if your environment uses Python 3.9.

[Source and wheel deployment](docs/deployment.en.md) · [Ubuntu 22.04 offline bundle](docs/deployment_offline.en.md) · [Resource installation and rebuild](docs/resource_installation.en.md)

```bash
git clone --single-branch --branch release/bilingual-retrieval \
  https://github.com/roytian1992/TheraSkillAgent.git TheraSkillAgent-bilingual
cd TheraSkillAgent-bilingual
git rev-parse HEAD
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
npm ci
npm run build

export THERASKILL_AGENT_ROOT="$HOME/TheraSkill-bilingual"
theraskill-agent project init "$THERASKILL_AGENT_ROOT"
theraskill-agent status --json

(cd resources && sha256sum -c tsa-supervision-zh-en.zip.sha256 && sha256sum -c tsa-supervision-bge-m3.zip.sha256)
theraskill-agent knowledge install --archive resources/tsa-supervision-zh-en.zip
theraskill-agent knowledge install --archive resources/tsa-supervision-bge-m3.zip
theraskill-agent index verify --index tsa-supervision-bge-m3
theraskill-agent knowledge activate --index tsa-supervision-bge-m3 --knowledge tsa-supervision-zh-en

theraskill-agent ui --host 127.0.0.1 --port 5176
```

Open the [workbench](http://127.0.0.1:5176/). Installation and resource activation work without model services. To search, [start a matching BGE-M3 server](docs/deployment.en.md#4-connect-the-models) in another terminal, then try `peer pressure` in the knowledge workspace. Set up your chat model in **Models & connections** before starting a conversation.

In each new terminal, activate the virtual environment and export the same `THERASKILL_AGENT_ROOT`. Follow the [versioning guide](docs/knowledge_and_indexes.en.md) when replacing an active index.

## Model configuration

Chat and embedding have separate provider blocks. For these precomputed resources use the exact local BGE-M3 settings below. See [resource setup](docs/resource_installation.en.md) to rebuild for another endpoint.

```yaml
active:
  llm: local_llm
  embedding: local_embedding

llm:
  model: your-llm-model
  base_url: https://your-llm-service/v1
  api_key: ""

embedding:
  model: bge-m3
  revision: cls-sha256-b5e0ce3470abf5ef3831aa1bd5553b486803e83251590ab7ff35a117cf6aad38
  base_url: http://127.0.0.1:18193/v1
  endpoint: http://127.0.0.1:18193/v1/embeddings
  encoding_format: base64
  workers: 1
  batch_size: 32
```

Keep machine-specific settings in `$THERASKILL_AGENT_ROOT/configs/theraskill/providers.local.yaml`. The chat provider uses an OpenAI-compatible API. The default local BGE-M3 service returns 1024-dimensional vectors.

You can inspect or test providers from the CLI:

```bash
theraskill-agent provider list
theraskill-agent provider check --kind llm --live
theraskill-agent provider check --kind embedding --live
```

## Knowledge resources and indexes

The repository includes `examples/knowledge/demo.jsonl`, a small format example that can be indexed lexically without a model:

```bash
theraskill-agent index plan --knowledge examples/knowledge/demo.jsonl --mode lexical
theraskill-agent index build --knowledge examples/knowledge/demo.jsonl --id demo-v1 --mode lexical
theraskill-agent index verify --index demo-v1
theraskill-agent index search --index demo-v1 --query uncertainty
```

The [bilingual supervision resources](resources/README.md) contain 362 candidate principles, 1,842 scenario keys, 647 bilingual tag pairs and a matching BGE-M3 index. The app includes 62 candidate Skill cards. Training materials await expert review.

Use the [knowledge workspace](docs/knowledge_and_indexes.en.md) to inspect matched tags and linked steps. The [simulation console](docs/simulated_patients.en.md) also supports direct authoring.

## Development and validation

```bash
python -m pip install -e '.[dev,retrieval]'
npm ci
npm run build
python scripts/release_source.py --check-git
python -m pytest -q -o addopts='' \
  tests/test_standalone_kernel.py tests/test_theraskill*.py \
  --ignore=tests/test_theraskill_agent_regression.py
```

The repository contains the agent kernel, domain services, prompts, skills, index builders, and browser source. Model weights, original patient material, institutional data, and custom knowledge resources are supplied separately for each deployment.

## Scope

TheraSkillAgent is designed for research, teaching, training, and content engineering around counseling and psychotherapy. Real clinical use requires institutional processes, data authorization, and professional supervision; the repository does not include real patient records or present synthetic scenarios as diagnoses or treatment conclusions.

The software is released under the MIT License. Dataset, research-material, model, and mental-health-content terms remain governed by their respective sources.
