# TheraSkillAgent
> **0.6.0rc4.dev7** · [Documentation](docs/README.md) · [Bilingual principles and Skill cards](resources/README.md)

TheraSkillAgent is a local workbench for counseling and psychotherapy training. Learners practice conversations, instructors design courses and review feedback against the transcript, and teams build searchable supervision materials from de-identified sources.

[Illustrated guide](docs/user_guide.en.md) · [First installation](docs/resource_installation.en.md) · [Deployment and models](docs/deployment.en.md) · [Offline installation](docs/deployment_offline.en.md) · [中文](README.zh.md)

![The home page and eight workspaces](docs/images/user-guide/en/workbench.png)

Try Lin’s fictional case in **Simulation**, or browse `peer pressure` in **Knowledge & indexes**. Send the assistant a de-identified excerpt, check which task it chose and open the retrieved passages to judge their relevance.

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

| Home page entry | Where to start | What you get |
| --- | --- | --- |
| **Simulation** | Choose a fictional case or edit a simulated client profile | Resumable practice sessions, original dialogue and a debrief with quotations |
| **Courses & progress** | Set objectives, select cases and assign work to a learner label | Knowledge cards, micro-practices, reflections, instructor reviews and progress records |
| **Transcript analysis** | Paste text or import TXT, Markdown, JSON, CSV, SRT or VTT files | Speaker mapping, original and normalized turns, and downloadable analysis files |
| **Expert studio** | Open a session or a response for review | A review draft linked to the transcript, revisions and exports |
| **Knowledge & indexes** | Enter a question or filter by topic, tag, skill or step | Supervision principles, matching context and tools to build and verify a candidate index |
| **Knowledge extraction** | Inspect de-identified material and fields, then run a sample | Candidate knowledge with source excerpts for review |
| **Automated tasks** | Describe a goal and choose a skill or let the agent select one | Tool calls, pending decisions, saved progress and results |
| **Pre-release checks** | Select a baseline, a candidate and a shared set of cases | A comparison report for review |

## From course preparation to practice

In **Courses & progress**, start by discussing the teaching goal with the Course Agent, then adapt a bilingual teaching template, its objectives and knowledge cards, and assign approved simulated cases. Learners practise short responses before full sessions, save their reflections, and receive feedback tied to their own dialogue. See the [Course Agent design](docs/learning.en.md) for the interaction and confirmation flow.

The configured LLM judges one objective at a time using the course rubric and relevant retrieved knowledge. Source quotes are checked, unobserved behaviours remain unscored, and instructors record their decisions separately. Progress keeps track of support conditions, case difficulty and rubric versions. See the [teaching and learning guide](docs/learning.en.md).

## Task skills and supervision knowledge

In **Automated tasks**, choose a task skill or let the agent select one for your goal. The runtime reads the instructions, calls registered tools and pauses when a decision or additional input is needed.

| Purpose | Bundled task skills |
| --- | --- |
| Organize and review transcripts | `transcript-normalizer`, `transcript-evaluator`, `transcript-quality-reviewer` |
| Extract and manage knowledge | `dynamic-knowledge-extraction`, `knowledge-index-manager` |
| Prepare simulations | `simulated-patient-builder`, `synthetic-dialogue-builder` |
| Guide evidence selection and decisions to leave ratings blank | `course-feedback-guidance` |
| Review responses and provide support | `therapy-response-reviewer`, `emotional-support`, `cognitive-reframing-support`, `rebt-belief-work-support`, `risk-triage` |
| Manage tasks | `theraskill-agent-operator` |

Supervision Skill cards in **Knowledge & indexes** describe a practice context, counseling action and sequence of steps. Open a match to inspect the linked step and check whether it fits the client's words.

## Following a task

A workspace is where you start an activity. A skill describes how to handle it. The runtime calls the tools and saves each execution as a task.

Start in **Automated tasks**. To provide additional information or confirm a pending action, open the original record in **Tasks & history**. You can also inspect tool calls, reopen results, archive a record or restore it.

## Simulated patients and scenario training

Instructors can edit simulated client profiles and save new versions of a scenario. A profile can include the following details.

- background and current concerns
- life context and recent events
- patient goals, training goals and hidden concerns
- communication style and disclosure preferences
- event timing, impact, stable IDs, and disclosure levels.

During a session, the patient model receives only the facts allowed at the current interaction state. Instructors can create or edit a patient, fork it into a new scenario, save a new revision, and assign the scenario to a course. See the [simulated patient guide](docs/simulated_patients.en.md).

Complex design and review tasks use separate generation, evidence-checking and repair stages. Patient and transcript jobs show saved progress and resume after failure; course batches expose their plan and coverage. See [evidence checking and recovery](docs/workflows.en.md).

## Interface and runtime

- **Workspace** brings together the eight workspaces, items needing attention and resource status.
- **Assistant** accepts de-identified excerpts for case discussions and response reviews.
- **Tasks & history** lets you filter records, handle requests and reopen results.
- **Models & connections** lets you configure and test the conversation model and BGE-M3 separately.

All modules are managed by one local application process. Open `http://127.0.0.1:5176/` to reach all the workspaces.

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

(cd resources && sha256sum -c tsa-supervision-zh-en.zip.sha256 && sha256sum -c tsa-supervision-bge-m3.zip.sha256 && sha256sum -c tsa-simulation-demo-v2.zip.sha256)
theraskill-agent knowledge install --archive resources/tsa-supervision-zh-en.zip
theraskill-agent knowledge install --archive resources/tsa-supervision-bge-m3.zip
theraskill-agent index verify --index tsa-supervision-bge-m3
theraskill-agent knowledge activate --index tsa-supervision-bge-m3 --knowledge tsa-supervision-zh-en
theraskill-agent simulation install --archive resources/tsa-simulation-demo-v2.zip

theraskill-agent ui --host 127.0.0.1 --port 5176
```

Open the [workbench](http://127.0.0.1:5176/). In **Knowledge & indexes**, leave the question blank, enter `peer pressure` in the tag field and search. Browsing by metadata works locally. Free-text searches require a [matching BGE-M3 service](docs/deployment.en.md#4-connect-the-models). Configure a chat model under **Models & connections** before starting a practice session.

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

Use the [knowledge workspace](docs/knowledge_and_indexes.en.md) to inspect matched tags and linked steps. The [Simulation workspace](docs/simulated_patients.en.md) also supports direct authoring.

## Development and validation

```bash
python -m pip install -e '.[dev,retrieval]'
npm ci
npm run build
python scripts/release_source.py --check-git
python -m pytest -q -rs tests
```

The repository contains the agent kernel, domain services, prompts, skills, index builders, and browser source. Model weights, original patient material, institutional data, and custom knowledge resources are supplied separately for each deployment.

## Scope

TheraSkillAgent is designed for research, teaching, training, and content engineering around counseling and psychotherapy. Real clinical use requires institutional processes, data authorization, and professional supervision; the repository does not include real patient records or present synthetic scenarios as diagnoses or treatment conclusions.

The software is released under the MIT License. Dataset, research-material, model, and mental-health-content terms remain governed by their respective sources.
