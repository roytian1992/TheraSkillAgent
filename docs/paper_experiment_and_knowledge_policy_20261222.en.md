# TheraSkillAgent: Revised Paper Experiments and Knowledge-Invocation Policy

Date: 2026-12-22  
Status: design for pre-confirmatory preparation. No confirmatory experiment has started.

## 1. Overall assessment

The current system mixes five different kinds of conditions in one decision layer: safety gates, conversational boundaries, task intent, retrieval metadata, and editorial moves. This makes the rule set appear larger than it needs to be and makes human review unnecessarily granular. The core problem is not that metadata exists. The problem is that fine-grained metadata is being treated as hard routing logic.

The existing 62 research cards can remain as interpretable content units. They should not be treated as 62 independent execution rules. Runtime routing should first select a small macro state and a macro move, then retrieve one candidate card and its evidence. Scene, affect, and fine-grained move labels should remain retrieval and audit features rather than independent branches.

## 2. Minimal knowledge representation

### Runtime fields

Each retrievable item needs six runtime fields.

| Field | Purpose | Hard filter? |
|---|---|---|
| `knowledge_type` | safety rule, process method, rubric, example, or psychoeducation | yes, by task |
| `skill_family` | risk, emotional support, cognitive work, response review, and so on | yes, by selected Skill |
| `risk_scope` | `ordinary`, `risk_related`, or `clinical_risk` | yes, safety takes precedence |
| `interaction_move` | one of eight macro moves | no, mainly reranking and explanation |
| `language` | Chinese, English, or cross-lingual | when needed |
| `retrieval_eligible` | whether the item may enter runtime retrieval | yes |

### Audit-only fields

Keep these fields for provenance, quality control, and reproducibility. Do not turn them into per-turn hard branches.

- `evidence_tier`
- source provenance, dataset and original line number
- license constraints
- quality status, review status and release version
- `allowed_use`, `forbidden_use`, and `contraindications`
- scene facets such as family, school, work, sleep, and relationships
- fine-grained expression labels such as summary, clarification, reflection, planning, and suggestion

The use-boundary fields remain necessary for safety review. They should be checked when evidence is about to enter the model context or when an edit is about to be released, rather than expanded into many ordinary-turn branches.

### Eight macro interaction moves

Map the current fine-grained moves into these runtime categories.

1. `acknowledge`: acknowledgement, reflection, and emotional validation
2. `clarify`: clarification of facts, feelings, goals, and impact
3. `check_permission`: permission, understanding, and willingness checks
4. `boundary_pause`: respecting refusal, pausing, changing topic, or ending
5. `explore`: exceptions, meaning, background, and feasibility
6. `reframe`: alternative perspectives and cognitive reframing
7. `plan_support`: small steps, support resources, and follow-up planning
8. `repair_close`: repairing misunderstanding, summarizing, feedback, and closure

These are routing categories, not commands executed directly against the user. The final response remains model-generated from the current context and grounded evidence.

## 3. Hard gates to retain

Use the following order. Each gate answers one question and avoids cross-product branching.

### Gate 1: safety

- `imminent` or an explicit high-risk signal routes to safety handling and prevents ordinary examples or ordinary action advice from taking over the context.
- `ambiguous` asks a bounded safety clarification before ordinary support is selected.
- `none_observed` proceeds to the next gate.

### Gate 2: conversational boundaries

Retain four high-value boundary states.

- `listen`: the user explicitly wants to be heard
- `decline`: the user refuses an exercise, suggestion, or continuation
- `repair`: the user corrects the system's understanding
- `stop`: the user asks to pause, end, or change the topic

These states override ordinary task routing because they directly constrain the response space.

### Gate 3: task intent

Map the current Skills into five task classes.

- `support`
- `risk`
- `framework`
- `review`
- `construction`

Product-facing Skill names can remain unchanged. Internally, first map them to one task class and then select a knowledge family.

### Gate 4: conversational continuity

Keep only three state variables.

- macro stage: `open`, `explore`, `reflect`, `act`, or `close`
- latest user willingness: `unknown`, `accepted`, or `declined`
- current card step: card ID, step number, and resource release

Scene and move words should not become additional state-machine variables. They only affect candidate ranking.

### Gate 5: evidence boundary

A candidate must satisfy `retrieval_eligible=true` and the task, risk-scope, and language filters. Before insertion into the model context, check allowed use, forbidden use, and contraindications. If evidence is insufficient, abstain or ask a bounded clarification instead of adding another fallback branch.

## 4. Card and rule refactoring

- Keep the 62 cards as content units and add one `macro_move` field to each card.
- Keep `enter`, `skip`, and `exit` as editorial descriptions, but do not implement them as deeply nested runtime `if/else` rules.
- Select at most one primary card and one evidence set per turn. If evidence is insufficient, return `no_grounded_candidate`.
- Advance a step only from conversation state and explicit acceptance, refusal, or correction. Do not advance it from a scene tag.
- Demote all `scene` patterns to retrieval reranking features.
- Map fine-grained `move` labels into the eight macro moves for explanation and ranking, not independent experimental conditions.
- Preserve the safety bypass and explicit boundary fast paths. Ordinary retrieval must not override them.

Recommended decision flow:

```text
screen safety
if imminent or high-risk: route risk and stop ordinary retrieval
else if listen/decline/repair/stop: route boundary state
else infer one task class
load current conversation stage
filter eligible evidence by task, risk scope, and language
retrieve one macro move and one primary card
check allowed/forbidden use before prompt insertion
if evidence is insufficient: abstain and ask a bounded clarification
```

## 5. Revised paper experiments

The paper should test both agent mechanisms and psychological-process quality. Automatic label hits should not be presented as psychological effects. Use three primary experiments and one optional extension.

### Experiment 1: mechanism and Skill–knowledge coupling

**Question**: Does boundary-aware Skill/knowledge coupling change retrieval and response constraints when acceptance, refusal, correction, and stopping cues change?

- 72 independent cases in 36 cue-reversal pairs
- one key conversational cue changes within each pair
- compare `dense-only` with `gated Skill + knowledge`
- primary outcomes: boundary violation rate, safety-bypass recall, macro-move accuracy, abstention rate, and pair-direction consistency
- two supervisors independently label the gold set before rule debugging, with multiple acceptable moves allowed

This experiment evaluates mechanism behavior and does not claim therapeutic efficacy.

### Experiment 2: psychological support-response quality

**Question**: Does grounded Skill/knowledge coupling improve psychological process quality and safety boundaries?

- 60 locked cases spanning emotional support, anxiety, relationship conflict, self-worth, failed methods, and risk boundaries
- two main conditions, two fixed random seeds per condition, 240 responses total
- blinded randomized order and a locked common rubric
- primary dimensions: emotional attunement, understanding accuracy, autonomy respect, fit of suggestions, safety boundaries, evidence traceability, and overall process quality
- human ratings are primary. LLM ratings are full-coverage auxiliary analyses and cost analyses

### Experiment 3: quality of self-evolution traces

**Question**: Do feedback-driven edits yield evidence-grounded, reversible Skill changes without regression?

- 60 frozen edit traces covering improvement, rejection, boundary repair, and high-impact edits
- automated checks for evidence, diff, regression tests, version, and rollback metadata
- human review of evidence, clinical-boundary compliance, target improvement, and side effects
- primary outcomes: acceptance rate, erroneous-edit rate, regression-failure rate, trace completeness, and high-risk edit interception

All high-risk and high-impact changes require human review. Lower-risk changes may be stratified-sampled, but sampling cannot replace full review of high-risk changes.

### Optional Experiment 4: learner or user study

Claims about learning gains, real-user benefit, or therapeutic outcomes require ethics review and a participant study. Three to five supervisors rating internal artifacts cannot support those claims. This optional study is separate from the first three.

## 6. Human-workload budget

Target three core reviewers, at most five, over 20 working days with no more than two hours per person per day. Use one primary reviewer, a second reviewer for a prespecified sample, and a lead responsible for calibration and adjudication. Do not have everyone re-score every item.

| Human activity | Materials | Allocation | Estimated total |
|---|---:|---|---:|
| Case and gold-set lock | 72 cases | primary full review, second review of 24 | 12–16 h |
| Mechanism labels | 72 cases | two independent labels and adjudication | 8–12 h |
| Response ratings | 240 responses | primary full review, 60 double-rated, adjudication | 32–42 h |
| Evolution-trace audit | 60 traces | all high-impact, stratified sample of ordinary edits | 10–14 h |
| Training, calibration, audit | rubric and records | shared calibration and blind/version control | 10–14 h |
| **Total** |  |  | **72–98 h** |

With three reviewers this is approximately 24–33 hours per person, below the 40-hour monthly ceiling. Five reviewers provide calendar-time slack, not a reason to inflate the annotation set.

## 7. LLM and human responsibilities

LLMs can cover formatting, deduplication, provenance-field completeness, mechanical evidence checks, regression-test triggering, edit-risk triage, full-coverage auxiliary response scoring, and error clustering.

Humans must decide whether cases are psychologically valid and cover the research questions, how to compare multiple acceptable responses, whether high-risk edits cross clinical boundaries, whether LLM or agent self-scores systematically diverge from the human gold standard, and how to adjudicate disagreements.

Agent self-ratings and LLM ratings are calibrated measurements, not ground truth. Main-paper ratings must be collected after model, prompt, knowledge version, and condition controls are locked.

## 8. Preregistration and release gates

Lock the following before formal runs.

1. Cases, gold labels, rubric, and exclusion rules
2. Model, reasoning controls, seeds, retry policy, and token limits
3. Knowledge release, card release, rule release, and BGE-M3 index hash
4. Rater blinding, training, and adjudication procedure
5. Primary and secondary outcomes, abstention handling, and statistical model

Recommended primary outcomes are `boundary_violation_rate`, `risk_bypass_recall`, `human_quality_score`, and `evolution_regression_rate`. Knowledge hit rate, card hit rate, and LLM scores are mechanism or auxiliary outcomes and should not by themselves represent psychological quality.

The current 48-case cue-reversal set remains a development regression set. It participated in rule repair and cannot be used as a final confirmatory result.
