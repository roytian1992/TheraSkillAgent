# TheraSkillAgent
> [Quick start](#quick-start) · [Documentation](docs/README.md) · [Bilingual principles and Skill cards](resources/README.md) · [Changelog](CHANGELOG.md)

TheraSkillAgent is a local workbench for counseling and psychotherapy training. Learners practice conversations, instructors design courses and review feedback against the transcript, and teams build searchable supervision materials from de-identified sources.

[Illustrated guide](docs/user_guide.en.md) · [Install the app](docs/deployment.en.md) · [Install resources](docs/resource_installation.en.md) · [Offline installation](docs/deployment_offline.en.md) · [中文](README.zh.md)

![The home page and eight workspaces](docs/images/user-guide/en/workbench.png)

After [installing the resources](docs/resource_installation.en.md), try Lin’s fictional case in **Simulation**, or browse `peer pressure` in **Knowledge & indexes**. Send the assistant a de-identified excerpt, check which task it chose and open the retrieved passages to judge their relevance.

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

In **Courses & progress**, start by discussing the teaching goal with the Course Agent, then adapt a bilingual teaching template, its objectives and knowledge cards, and assign approved simulated cases. Learners practise short responses before full sessions, save their reflections, and receive feedback tied to their own dialogue.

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

For a source install, we recommend Python 3.11 or 3.12, Node.js 22.x (22.12 or newer) and npm. For a downloaded package, follow the [wheel instructions](docs/deployment.en.md) or the [Ubuntu offline guide](docs/deployment_offline.en.md).

### 1. Get the source

Open a terminal in an empty directory of your choice. The final `.` means the current directory. Git checks out the default branch, `main`. If you already have the source, continue from its root. For an existing installation, follow the [update instructions](docs/deployment.en.md#6-update-and-recover).

```bash
git clone https://github.com/roytian1992/TheraSkillAgent.git .
git status --short --branch
```

### 2. Start the workbench

Check `python3 --version` first. The commands use your existing `THERASKILL_AGENT_ROOT`. If unset, they create a sibling of your source directory with `-workspace` appended to its name. To choose a different location, set the variable to any writable absolute path first. Keep the `project_root` printed by `status` for future sessions.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
npm ci
npm run build
export THERASKILL_AGENT_ROOT="${THERASKILL_AGENT_ROOT:-${PWD}-workspace}"
theraskill-agent project init "$THERASKILL_AGENT_ROOT"
theraskill-agent status --json
theraskill-agent ui --host 127.0.0.1 --port 5176
```

### 3. Add knowledge and a practice case

Open the [workbench](http://127.0.0.1:5176/). In **Knowledge & indexes → Add knowledge**, select the [knowledge, index and optional case](resources/README.md) from `resources/`, one at a time. Follow the [illustrated instructions](docs/resource_installation.en.md) to verify and activate the index.

- **Browse knowledge** — Leave the question blank, enter `peer pressure` in the tag field and select **Browse records**. Look for `T33`. Browsing works offline.
- **Search in natural language** — [Connect a matching BGE-M3 service](docs/deployment.en.md#4-connect-the-models).
- **Practise a session** — Test the chat model in **Models & connections** and open the installed fictional case in **Simulation**.

See [knowledge and indexes](docs/knowledge_and_indexes.en.md), the [illustrated guide](docs/user_guide.en.md) or [all guides](docs/README.md).

## Development and validation

See [retrieval validation](benchmarks/README.md) for software checks, frozen fixtures and metric definitions. The [extraction tools](extraction/README.zh.md) include a local preview example in Chinese.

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
